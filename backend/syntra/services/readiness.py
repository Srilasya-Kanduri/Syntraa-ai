"""Readiness score computed from data (used by the dashboard and the Monitoring Agent)."""
from __future__ import annotations

from .conflicts import find_conflicts


def readiness_report(db, ws: str) -> dict:
    def ratio(done_sql: str, total_sql: str) -> tuple[int, int]:
        return db.one(done_sql, (ws,))["n"], db.one(total_sql, (ws,))["n"]

    events = "SELECT COUNT(*) n FROM events WHERE workspace_id = ?"
    conflicts = find_conflicts(db, ws)
    hard = [c for c in conflicts if c["severity"] == "hard"]
    clean_events = db.one(events, (ws,))["n"] - len({i for c in hard for i in c["event_ids"]})
    areas = [
        ("Venues allocated", *ratio(events + " AND venue_id IS NOT NULL", events)),
        ("Events scheduled", *ratio(events + " AND start_time IS NOT NULL", events)),
        ("Events free of hard conflicts", clean_events, db.one(events, (ws,))["n"]),
        ("Registrations confirmed", *ratio(
            "SELECT COUNT(*) n FROM registrations WHERE workspace_id = ? AND status = 'confirmed'",
            "SELECT COUNT(*) n FROM registrations WHERE workspace_id = ?")),
        ("Checklist items done", *ratio(
            "SELECT COUNT(*) n FROM checklist WHERE workspace_id = ? AND status = 'done'",
            "SELECT COUNT(*) n FROM checklist WHERE workspace_id = ?")),
    ]
    rows = [{"area": a, "done": d, "total": t, "percent": round(100 * d / t) if t else 100} for a, d, t in areas]
    return {"score": round(sum(r["percent"] for r in rows) / len(rows)),
            "method": "Unweighted average of the area percentages",
            "areas": rows, "hard_conflicts": [c["message"] for c in hard],
            "warnings": [c["message"] for c in conflicts if c["severity"] == "warning"]}
