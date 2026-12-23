"""Event/venue reads and the shared 'change venue or time' logic used by write tools."""
from __future__ import annotations

from typing import Annotated

from pydantic import AfterValidator, Field

from ..services.conflicts import (add_minutes, find_conflicts, introduced_conflicts, load_events,
                                  load_venues, parse_time)
from .base import NoArgs, Tool, ToolError, get_row


def _valid_time(value: str) -> str:
    parse_time(value)  # raises ValueError for anything that is not YYYY-MM-DDTHH:MM
    return value


Time = Annotated[str, AfterValidator(_valid_time), Field(description="Local time as YYYY-MM-DDTHH:MM")]


def placement(db, ws: str, event_id: str, venue_id: str | None, start: str | None) -> dict:
    """Build the override for one event. End time is always derived from the event duration."""
    event = get_row(db, "events", ws, event_id)
    change: dict = {}
    if venue_id:
        get_row(db, "venues", ws, venue_id)
        change["venue_id"] = venue_id
    if start:
        workspace = db.one("SELECT * FROM workspaces WHERE id = ?", (ws,))
        if not workspace["start_date"] <= start[:10] <= workspace["end_date"]:
            raise ToolError(f"{start[:10]} is outside the event dates "
                            f"{workspace['start_date']} to {workspace['end_date']}")
        change["start_time"] = start
        change["end_time"] = add_minutes(start, event["duration_min"])
    return change


def assert_no_new_conflicts(db, ws: str, overrides: dict) -> None:
    problems = introduced_conflicts(db, ws, overrides)
    if problems:
        raise ToolError("Rejected, this change would leave hard conflicts: "
                        + "; ".join(p["message"] for p in problems[:8]))


def apply_placements(db, ws: str, overrides: dict) -> None:
    for event_id, change in overrides.items():
        for column in ("venue_id", "start_time", "end_time"):   # fixed column list
            if column in change:
                db.execute(f"UPDATE events SET {column} = ? WHERE id = ? AND workspace_id = ?",
                           (change[column], event_id, ws))


def get_events(db, ws, a: NoArgs):
    workspace = db.one("SELECT start_date, end_date FROM workspaces WHERE id = ?", (ws,))
    venues = load_venues(db, ws)
    events = load_events(db, ws)
    for e in events:
        e.pop("workspace_id")
        e["venue_name"] = venues[e["venue_id"]]["name"] if e["venue_id"] else None
        e["assigned_people"] = db.query(
            "SELECT p.id, p.name, a.role FROM assignments a JOIN people p ON p.id = a.person_id "
            "WHERE a.event_id = ?", (e["id"],))
    return {"event_dates": workspace, "events": events}


def current_conflicts(db, ws, a: NoArgs):
    found = find_conflicts(db, ws)
    return {"hard": [c for c in found if c["severity"] == "hard"],
            "warnings": [c for c in found if c["severity"] == "warning"]}


GET_EVENTS = Tool("get_events", "List all events with time, venue, size, equipment and assigned people.",
                  NoArgs, get_events)
