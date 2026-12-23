"""Deterministic conflict detection. The LLM never decides whether two things clash: this does.

`overrides` lets callers test a tentative timetable ({event_id: {venue_id, start_time,
end_time}}) without writing anything to the database.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta

TIME_FORMAT = "%Y-%m-%dT%H:%M"


def parse_time(value: str) -> datetime:
    return datetime.strptime(value, TIME_FORMAT)


def add_minutes(value: str, minutes: int) -> str:
    return (parse_time(value) + timedelta(minutes=minutes)).strftime(TIME_FORMAT)


def overlaps(a_start: str, a_end: str, b_start: str, b_end: str) -> bool:
    return a_start < b_end and b_start < a_end      # ISO strings sort chronologically


def load_events(db, ws: str, overrides: dict | None = None) -> list[dict]:
    events = db.query("SELECT * FROM events WHERE workspace_id = ? ORDER BY start_time, name", (ws,))
    for event in events:
        event["equipment"] = json.loads(event["equipment"])
        event.update((overrides or {}).get(event["id"], {}))
    return events


def load_venues(db, ws: str) -> dict[str, dict]:
    venues = db.query("SELECT * FROM venues WHERE workspace_id = ? ORDER BY capacity", (ws,))
    for venue in venues:
        venue["equipment"] = json.loads(venue["equipment"])
    return {venue["id"]: venue for venue in venues}


def venue_fit_problems(event: dict, venue: dict) -> list[str]:
    problems = []
    if venue["capacity"] < event["expected_participants"]:
        problems.append(f"capacity {venue['capacity']} is below {event['expected_participants']} expected")
    missing = sorted(set(event["equipment"]) - set(venue["equipment"]))
    if missing:
        problems.append("missing equipment: " + ", ".join(missing))
    return problems


def find_conflicts(db, ws: str, overrides: dict | None = None) -> list[dict]:
    """severity: 'hard' blocks a proposal; 'warning' is reported but does not block."""
    events = load_events(db, ws, overrides)
    venues = load_venues(db, ws)
    found: list[dict] = []

    def add(kind, severity, message, *ids, subject=""):
        found.append({"type": kind, "severity": severity, "message": message,
                      "event_ids": sorted(ids), "subject": subject})

    people: dict[str, list[dict]] = {}
    for row in db.query("SELECT a.event_id, a.role, p.* FROM assignments a JOIN people p ON p.id = a.person_id "
                        "WHERE a.workspace_id = ?", (ws,)):
        people.setdefault(row["event_id"], []).append(row)
    attendees: dict[str, set] = {}
    for row in db.query("SELECT event_id, participant_id FROM registrations "
                        "WHERE workspace_id = ? AND status != 'rejected'", (ws,)):
        attendees.setdefault(row["event_id"], set()).add(row["participant_id"])

    for event in events:
        name, eid = event["name"], event["id"]
        venue = venues.get(event["venue_id"])
        start, end = event["start_time"], event["end_time"]
        if venue:
            for problem in venue_fit_problems(event, venue):
                add("venue_unsuitable", "hard", f"{name} in {venue['name']}: {problem}", eid, subject=venue["id"])
            if start and (start[11:] < venue["open_time"] or end[11:] > venue["close_time"] or start[:10] != end[:10]):
                add("outside_venue_hours", "hard",
                    f"{name} ({start[11:]}-{end[11:]}) is outside {venue['name']} hours "
                    f"{venue['open_time']}-{venue['close_time']}", eid, subject=venue["id"])
        else:
            add("no_venue", "warning", f"{name} has no venue", eid)
        if not start:
            add("unscheduled", "warning", f"{name} has no time slot", eid)
            continue
        for person in people.get(eid, []):
            if start < person["available_from"] or end > person["available_to"]:
                add("person_unavailable", "hard",
                    f"{person['name']} ({person['role']}) is not available for {name} at {start}",
                    eid, subject=person["id"])

    timed = [e for e in events if e["start_time"]]
    for index, a in enumerate(timed):
        for b in timed[index + 1:]:
            if not overlaps(a["start_time"], a["end_time"], b["start_time"], b["end_time"]):
                continue
            pair = f"{a['name']} and {b['name']}"
            if a["venue_id"] and a["venue_id"] == b["venue_id"]:
                add("venue_overlap", "hard", f"{pair} overlap in {venues[a['venue_id']]['name']}",
                    a["id"], b["id"], subject=a["venue_id"])
            others = {p["id"]: p for p in people.get(b["id"], [])}
            for person in people.get(a["id"], []):
                if person["id"] in others:
                    add("person_overlap", "hard",
                        f"{person['name']} ({person['role']}) is assigned to overlapping {pair}",
                        a["id"], b["id"], subject=person["id"])
            shared = attendees.get(a["id"], set()) & attendees.get(b["id"], set())
            if shared:
                add("participant_overlap", "warning",
                    f"{len(shared)} participant(s) registered for both {pair}, which overlap", a["id"], b["id"])
    return found


def conflict_key(conflict: dict) -> tuple:
    return (conflict["type"], tuple(conflict["event_ids"]), conflict["subject"])


VENUE_CHECKS = {"venue_unsuitable", "outside_venue_hours", "venue_overlap"}
TIME_CHECKS = VENUE_CHECKS | {"person_overlap", "person_unavailable"}


def introduced_conflicts(db, ws: str, overrides: dict) -> list[dict]:
    """Hard conflicts that block a change: ones it CREATES, or ones it claims to set but leaves broken.

    A venue-only change is not blocked by an older judge clash it has nothing to do with.
    """
    before = {conflict_key(c) for c in find_conflicts(db, ws)}

    def left_broken(conflict: dict) -> bool:
        return any(conflict["type"] in (TIME_CHECKS if "start_time" in overrides[i] else VENUE_CHECKS)
                   for i in conflict["event_ids"] if i in overrides)

    return [c for c in find_conflicts(db, ws, overrides)
            if c["severity"] == "hard" and (conflict_key(c) not in before or left_broken(c))]
