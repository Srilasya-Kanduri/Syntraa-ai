"""Venue Allocation Agent tools."""
from __future__ import annotations

from ..services.conflicts import (add_minutes, load_events, load_venues, overlaps, venue_fit_problems)
from .base import Args, NoArgs, Tool, ToolError, WriteArgs, get_row
from .events_common import (GET_EVENTS, Time, apply_placements, assert_no_new_conflicts, placement)


def get_venues(db, ws, a: NoArgs):
    venues = list(load_venues(db, ws).values())
    for v in venues:
        v.pop("workspace_id")
        v["bookings"] = db.query("SELECT id event_id, name, start_time, end_time FROM events "
                                 "WHERE venue_id = ? AND start_time IS NOT NULL ORDER BY start_time", (v["id"],))
    return {"venues": venues}


class Availability(Args):
    venue_id: str
    start: Time
    end: Time
    ignore_event_id: str | None = None


def clashes(db, ws, venue_id, start, end, ignore_event_id=None) -> list[dict]:
    return [{"event_id": e["id"], "name": e["name"], "start": e["start_time"], "end": e["end_time"]}
            for e in load_events(db, ws)
            if e["venue_id"] == venue_id and e["id"] != ignore_event_id and e["start_time"]
            and overlaps(start, end, e["start_time"], e["end_time"])]


def check_venue_availability(db, ws, a: Availability):
    venue = get_row(db, "venues", ws, a.venue_id)
    if a.end <= a.start:
        raise ToolError("end must be after start")
    booked = clashes(db, ws, a.venue_id, a.start, a.end, a.ignore_event_id)
    in_hours = a.start[11:] >= venue["open_time"] and a.end[11:] <= venue["close_time"]
    return {"venue": venue["name"], "available": not booked and in_hours,
            "within_opening_hours": in_hours, "clashing_bookings": booked}


class VenueForEvent(Args):
    venue_id: str
    event_id: str


def check_venue_capacity(db, ws, a: VenueForEvent):
    venue = load_venues(db, ws).get(get_row(db, "venues", ws, a.venue_id)["id"])
    event = next(e for e in load_events(db, ws) if e["id"] == get_row(db, "events", ws, a.event_id)["id"])
    problems = venue_fit_problems(event, venue)
    return {"venue": venue["name"], "event": event["name"], "capacity": venue["capacity"],
            "expected": event["expected_participants"], "suitable": not problems, "problems": problems}


class Alternatives(Args):
    event_id: str
    start: Time | None = None


def find_alternative_venues(db, ws, a: Alternatives):
    """Every venue, split into suitable and unsuitable, with the reasons."""
    get_row(db, "events", ws, a.event_id)
    event = next(e for e in load_events(db, ws) if e["id"] == a.event_id)
    start = a.start or event["start_time"]
    suitable, unsuitable = [], []
    for venue in load_venues(db, ws).values():          # ordered smallest first
        problems = venue_fit_problems(event, venue)
        if start:
            end = add_minutes(start, event["duration_min"])
            problems += [f"booked by {c['name']}" for c in clashes(db, ws, venue["id"], start, end, a.event_id)]
            if start[11:] < venue["open_time"] or end[11:] > venue["close_time"]:
                problems.append(f"open only {venue['open_time']}-{venue['close_time']}")
        entry = {"venue_id": venue["id"], "venue": venue["name"], "capacity": venue["capacity"]}
        (unsuitable if problems else suitable).append({**entry, **({"problems": problems} if problems else {})})
    return {"event": event["name"], "slot_checked": start, "suitable": suitable, "unsuitable": unsuitable}


class Allocation(WriteArgs):
    event_id: str
    venue_id: str


def _allocation(db, ws, a: Allocation) -> dict:
    change = {a.event_id: placement(db, ws, a.event_id, a.venue_id, None)}
    if get_row(db, "events", ws, a.event_id)["venue_id"] == a.venue_id:
        raise ToolError("That venue is already allocated to this event")
    assert_no_new_conflicts(db, ws, change)
    return change


def preview_allocation(db, ws, a: Allocation) -> str:
    _allocation(db, ws, a)
    event, venue = get_row(db, "events", ws, a.event_id), get_row(db, "venues", ws, a.venue_id)
    return f"Allocate {venue['name']} to {event['name']}"


def apply_allocation(db, ws, a: Allocation):
    change = _allocation(db, ws, a)
    apply_placements(db, ws, change)
    return {"allocated": change}


TOOLS = [
    GET_EVENTS,
    Tool("get_venues", "List venues with capacity, equipment, opening hours and bookings.", NoArgs, get_venues),
    Tool("check_venue_availability", "Is a venue free in a given time window?", Availability, check_venue_availability),
    Tool("check_venue_capacity", "Does a venue fit an event's size and equipment?", VenueForEvent, check_venue_capacity),
    Tool("find_alternative_venues", "Find venues that fit an event, optionally at a tentative start time.",
         Alternatives, find_alternative_venues),
    Tool("allocate_venue", "Allocate a venue to an event.", Allocation, apply_allocation, preview_allocation),
]
