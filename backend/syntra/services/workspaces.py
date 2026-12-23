"""Read models for the dashboard, data browser and activity centre. All derived from the database."""
from __future__ import annotations

from ..tools.communication import get_communication_history
from .conflicts import find_conflicts, load_events, load_venues
from .history import decode
from .readiness import readiness_report


def dashboard(db, ws: str) -> dict:
    one = lambda sql: db.one(sql, (ws,))["n"]
    events, venues = load_events(db, ws), load_venues(db, ws)
    days = db.one("SELECT start_date, end_date FROM workspaces WHERE id = ?", (ws,))
    day_count = 1 if days["start_date"] == days["end_date"] else 2
    utilisation = []
    for venue in venues.values():
        booked = sum(e["duration_min"] for e in events if e["venue_id"] == venue["id"] and e["start_time"])
        minutes = lambda t: int(t[:2]) * 60 + int(t[3:])
        open_minutes = (minutes(venue["close_time"]) - minutes(venue["open_time"])) * day_count
        utilisation.append({"venue": venue["name"], "percent": round(100 * booked / open_minutes)})
    conflicts = find_conflicts(db, ws)
    report = readiness_report(db, ws)
    return {
        "participants": one("SELECT COUNT(*) n FROM participants WHERE workspace_id = ?"),
        "teams": one("SELECT COUNT(*) n FROM teams WHERE workspace_id = ?"),
        "pending_registrations": one("SELECT COUNT(*) n FROM registrations WHERE workspace_id = ? AND status = 'pending'"),
        "events": len(events),
        "scheduled": sum(1 for e in events if e["start_time"]),
        "with_venue": sum(1 for e in events if e["venue_id"]),
        "hard_conflicts": [c["message"] for c in conflicts if c["severity"] == "hard"],
        "pending_approvals": one("SELECT COUNT(*) n FROM approvals WHERE workspace_id = ? AND status = 'pending'"),
        "venue_utilisation": utilisation,
        "readiness": {"score": report["score"], "areas": report["areas"]},
        "agent_activity": db.query(
            "SELECT t.agent, COUNT(*) tasks, SUM(t.status = 'failed') failed FROM agent_tasks t "
            "JOIN runs r ON r.id = t.run_id WHERE r.workspace_id = ? GROUP BY t.agent", (ws,)),
        "recent_runs": db.query("SELECT id, command, status, created_at FROM runs WHERE workspace_id = ? "
                                "ORDER BY created_at DESC, rowid DESC LIMIT 5", (ws,)),
    }


def section(db, ws: str, name: str) -> list[dict]:
    queries = {
        "events": "SELECT e.name, e.category, e.expected_participants AS expected, e.start_time, e.end_time, "
                  "v.name AS venue FROM events e LEFT JOIN venues v ON v.id = e.venue_id "
                  "WHERE e.workspace_id = ? ORDER BY e.start_time IS NULL, e.start_time",
        "venues": "SELECT name, capacity, equipment, open_time, close_time FROM venues WHERE workspace_id = ?",
        "participants": "SELECT p.name, p.email, p.college, t.name AS team, (SELECT COUNT(*) FROM registrations r "
                        "WHERE r.participant_id = p.id) AS registrations FROM participants p "
                        "LEFT JOIN teams t ON t.id = p.team_id WHERE p.workspace_id = ? ORDER BY p.name",
        "teams": "SELECT t.name, t.status, (SELECT COUNT(*) FROM participants p WHERE p.team_id = t.id) AS members, "
                 "t.required_size AS required, s.problem_statement, s.status AS submission FROM teams t "
                 "LEFT JOIN submissions s ON s.team_id = t.id WHERE t.workspace_id = ? ORDER BY t.name",
        "people": "SELECT p.name, p.kind, p.available_from, p.available_to, (SELECT COUNT(*) FROM assignments a "
                  "WHERE a.person_id = p.id) AS assignments FROM people p WHERE p.workspace_id = ? ORDER BY p.kind",
        "tasks": "SELECT title, owner, due_date, status FROM checklist WHERE workspace_id = ? ORDER BY due_date",
    }
    if name == "announcements":
        return get_communication_history(db, ws, None)["announcements"]
    if name not in queries:
        raise LookupError("Unknown section")
    return [decode(r) for r in db.query(queries[name], (ws,))]


def activity(db, ws: str) -> dict:
    return {
        "tool_calls": [decode(r) for r in db.query(
            "SELECT c.* FROM tool_calls c JOIN runs r ON r.id = c.run_id WHERE r.workspace_id = ? "
            "ORDER BY c.rowid DESC LIMIT 100", (ws,))],
        "tasks": [decode(r) for r in db.query(
            "SELECT t.id, t.run_id, t.agent, t.instruction, t.status, t.error, t.created_at FROM agent_tasks t "
            "JOIN runs r ON r.id = t.run_id WHERE r.workspace_id = ? ORDER BY t.rowid DESC LIMIT 100", (ws,))],
        "audit": [decode(r) for r in db.query(
            "SELECT * FROM audit_log WHERE workspace_id = ? ORDER BY id DESC LIMIT 100", (ws,))],
    }
