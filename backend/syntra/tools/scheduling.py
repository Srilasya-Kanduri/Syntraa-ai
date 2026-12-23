"""Scheduling Agent tools."""
from __future__ import annotations

from pydantic import Field

from ..services.conflicts import (add_minutes, find_conflicts, introduced_conflicts, load_events, load_venues,
                                  venue_fit_problems)
from .base import Args, NoArgs, Tool, ToolError, WriteArgs, get_row
from .events_common import (GET_EVENTS, Time, apply_placements, assert_no_new_conflicts, placement)


class Slot(Args):
    event_id: str
    start: Time
    venue_id: str | None = None


def overrides_for(db, ws, items: list[Slot]) -> dict:
    ids = [i.event_id for i in items]
    if len(ids) != len(set(ids)):
        raise ToolError("Each event may appear only once in a timetable")
    return {i.event_id: placement(db, ws, i.event_id, i.venue_id, i.start) for i in items}


class SlotQuery(Args):
    event_id: str
    venue_id: str | None = None
    tentative: list[Slot] = Field(default_factory=list, description="Other not-yet-approved slots to avoid")
    limit: int = Field(12, ge=1, le=40)


def get_available_slots(db, ws, a: SlotQuery):
    """Search every 30 minutes for start times that create no hard conflict for this event."""
    event = get_row(db, "events", ws, a.event_id)
    base = overrides_for(db, ws, a.tentative)
    base.pop(a.event_id, None)
    workspace = db.one("SELECT * FROM workspaces WHERE id = ?", (ws,))
    venues = load_venues(db, ws)
    wanted = a.venue_id or event["venue_id"]
    if a.venue_id:
        get_row(db, "venues", ws, a.venue_id)
    fitting = next(e for e in load_events(db, ws) if e["id"] == a.event_id)
    candidates = [wanted] if wanted else [v["id"] for v in venues.values() if not venue_fit_problems(fitting, v)]
    days = sorted({workspace["start_date"], workspace["end_date"]})
    slots = []
    for day in days:
        for minutes in range(8 * 60, 21 * 60, 30):
            start = f"{day}T{minutes // 60:02d}:{minutes % 60:02d}"
            for venue_id in candidates:
                change = {**base, a.event_id: {"venue_id": venue_id, "start_time": start,
                                               "end_time": add_minutes(start, event["duration_min"])}}
                if not any(a.event_id in c["event_ids"] and c["severity"] == "hard"
                           for c in find_conflicts(db, ws, change)):
                    slots.append({"start": start, "venue_id": venue_id, "venue": venues[venue_id]["name"]})
                    break
            if len(slots) >= a.limit:
                return {"event": event["name"], "slots": slots}
    return {"event": event["name"], "slots": slots,
            "note": None if slots else "No conflict-free slot found with the candidate venues"}


class Timetable(Args):
    proposed: list[Slot] = Field(default_factory=list, max_length=60,
                                 description="Tentative changes to test. Empty = check the current schedule")


def check_schedule_conflicts(db, ws, a: Timetable):
    found = find_conflicts(db, ws, overrides_for(db, ws, a.proposed))
    return {"tested_changes": len(a.proposed),
            "hard": [c for c in found if c["severity"] == "hard"],
            "warnings": [c for c in found if c["severity"] == "warning"]}


def get_judge_availability(db, ws, a: NoArgs):
    """Judges, speakers and mentors: availability window plus current assignments."""
    people = db.query("SELECT id, name, kind, available_from, available_to FROM people "
                      "WHERE workspace_id = ? AND kind != 'volunteer' ORDER BY kind, name", (ws,))
    for person in people:
        person["assignments"] = db.query(
            "SELECT e.id event_id, e.name, e.start_time, e.end_time, a.role FROM assignments a "
            "JOIN events e ON e.id = a.event_id WHERE a.person_id = ? ORDER BY e.start_time", (person["id"],))
    overlapping = [c for c in find_conflicts(db, ws) if c["type"] in ("person_overlap", "person_unavailable")]
    return {"people": people, "current_overlaps": overlapping}


class NewSchedule(WriteArgs):
    items: list[Slot] = Field(min_length=1, max_length=60)


def _schedule(db, ws, a: NewSchedule) -> dict:
    changes = overrides_for(db, ws, a.items)
    assert_no_new_conflicts(db, ws, changes)
    return changes


def preview_schedule(db, ws, a: NewSchedule) -> str:
    changes = _schedule(db, ws, a)
    lines = []
    for event_id, c in changes.items():
        event = get_row(db, "events", ws, event_id)
        venue_id = c.get("venue_id", event["venue_id"])
        where = get_row(db, "venues", ws, venue_id)["name"] if venue_id else "venue to be decided"
        lines.append(f"{event['name']}: {c['start_time'].replace('T', ' ')}-{c['end_time'][11:]}, {where}")
    return f"Apply a timetable for {len(lines)} event(s): " + " | ".join(lines)


def apply_schedule(db, ws, a: NewSchedule):
    changes = _schedule(db, ws, a)
    apply_placements(db, ws, changes)
    return {"scheduled": changes}


class Reschedule(WriteArgs):
    event_id: str
    start: Time
    venue_id: str | None = None


def _reschedule(db, ws, a: Reschedule) -> dict:
    change = {a.event_id: placement(db, ws, a.event_id, a.venue_id, a.start)}
    assert_no_new_conflicts(db, ws, change)
    return change


def preview_reschedule(db, ws, a: Reschedule) -> str:
    _reschedule(db, ws, a)
    event = get_row(db, "events", ws, a.event_id)
    old = (event["start_time"] or "unscheduled").replace("T", " ")
    venue = f" in {get_row(db, 'venues', ws, a.venue_id)['name']}" if a.venue_id else ""
    return f"Move {event['name']} from {old} to {a.start.replace('T', ' ')}{venue}"


def apply_reschedule(db, ws, a: Reschedule):
    change = _reschedule(db, ws, a)
    apply_placements(db, ws, change)
    return {"rescheduled": change}


TOOLS = [
    GET_EVENTS,
    Tool("get_available_slots", "Find conflict-free start times for one event.", SlotQuery, get_available_slots),
    Tool("check_schedule_conflicts", "Check the current or a tentative timetable for conflicts.", Timetable,
         check_schedule_conflicts),
    Tool("get_judge_availability", "Availability and assignments of judges, speakers and mentors.", NoArgs,
         get_judge_availability),
    Tool("create_schedule", "Set times (and optionally venues) for several events at once.", NewSchedule,
         apply_schedule, preview_schedule),
    Tool("reschedule_event", "Move one event.", Reschedule, apply_reschedule, preview_reschedule),
]
