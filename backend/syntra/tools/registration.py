"""Registration Agent tools."""
from __future__ import annotations

import re
from typing import Literal

from pydantic import Field

from .base import Args, NoArgs, Tool, ToolError, WriteArgs, get_row

EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def participant_problems(p: dict) -> list[str]:
    problems = [f"missing {f}" for f in ("name", "email", "phone", "college") if not p[f]]
    if p["email"] and not EMAIL.match(p["email"]):
        problems.append("invalid email format")
    return problems


class ParticipantFilter(Args):
    event_id: str | None = Field(None, description="Only participants registered for this event")
    team_id: str | None = None
    limit: int = Field(50, ge=1, le=200)
    offset: int = Field(0, ge=0)


def get_participants(db, ws, a: ParticipantFilter):
    sql, params = "FROM participants p WHERE p.workspace_id = ?", [ws]
    if a.event_id:
        get_row(db, "events", ws, a.event_id)
        sql += " AND EXISTS (SELECT 1 FROM registrations r WHERE r.participant_id = p.id AND r.event_id = ?)"
        params.append(a.event_id)
    if a.team_id:
        get_row(db, "teams", ws, a.team_id)
        sql += " AND p.team_id = ?"
        params.append(a.team_id)
    total = db.one("SELECT COUNT(*) n " + sql, tuple(params))["n"]
    rows = db.query("SELECT p.id, p.name, p.email, p.college, p.team_id " + sql + " ORDER BY p.name LIMIT ? OFFSET ?",
                    (*params, a.limit, a.offset))
    return {"total": total, "returned": len(rows), "participants": rows}


class Search(Args):
    query: str = Field(min_length=2, max_length=80, description="Part of a name, email or college")


def search_participants(db, ws, a: Search):
    like = f"%{a.query}%"
    rows = db.query("SELECT id, name, email, college, team_id FROM participants WHERE workspace_id = ? AND "
                    "(name LIKE ? OR email LIKE ? OR college LIKE ?) LIMIT 50", (ws, like, like, like))
    return {"matches": rows}


class ParticipantId(Args):
    participant_id: str


def validate_registration(db, ws, a: ParticipantId):
    person = get_row(db, "participants", ws, a.participant_id)
    regs = db.query("SELECT r.id registration_id, r.status, e.name event FROM registrations r "
                    "JOIN events e ON e.id = r.event_id WHERE r.participant_id = ?", (a.participant_id,))
    problems = participant_problems(person)
    return {"participant": person, "registrations": regs, "problems": problems, "valid": not problems}


def find_incomplete_registrations(db, ws, a: NoArgs):
    teams = []
    for team in db.query("SELECT * FROM teams WHERE workspace_id = ? ORDER BY name", (ws,)):
        members = db.query("SELECT * FROM participants WHERE team_id = ?", (team["id"],))
        issues = []
        if len(members) < team["required_size"]:
            issues.append(f"has {len(members)} of {team['required_size']} required members")
        if team["status"] == "pending":
            issues.append("team status is pending")
        issues += [f"{m['name']}: {', '.join(p)}" for m in members if (p := participant_problems(m))]
        if issues:
            teams.append({"team_id": team["id"], "team": team["name"], "status": team["status"], "issues": issues})
    people = [{"participant_id": p["id"], "name": p["name"], "issues": issues}
              for p in db.query("SELECT * FROM participants WHERE workspace_id = ? AND team_id IS NULL", (ws,))
              if (issues := participant_problems(p))]
    return {"incomplete_teams": teams, "incomplete_individuals": people}


def find_duplicate_registrations(db, ws, a: NoArgs):
    groups: dict[str, list] = {}
    for p in db.query("SELECT id, name, email FROM participants WHERE workspace_id = ? AND email IS NOT NULL", (ws,)):
        groups.setdefault(p["email"].lower(), []).append(p)
    return {"duplicate_groups": [{"email": k, "records": v} for k, v in groups.items() if len(v) > 1]}


def get_registration_statistics(db, ws, a: NoArgs):
    count = lambda sql: db.one(sql, (ws,))["n"]
    return {
        "participants": count("SELECT COUNT(*) n FROM participants WHERE workspace_id = ?"),
        "teams": count("SELECT COUNT(*) n FROM teams WHERE workspace_id = ?"),
        "registrations_by_status": {r["status"]: r["n"] for r in db.query(
            "SELECT status, COUNT(*) n FROM registrations WHERE workspace_id = ? GROUP BY status", (ws,))},
        "per_event": db.query(
            "SELECT e.id event_id, e.name, e.expected_participants, COUNT(r.id) registered FROM events e "
            "LEFT JOIN registrations r ON r.event_id = e.id AND r.status != 'rejected' "
            "WHERE e.workspace_id = ? GROUP BY e.id ORDER BY e.name", (ws,)),
    }


class StatusChange(WriteArgs):
    record_type: Literal["team", "registration"]
    record_id: str
    status: Literal["pending", "confirmed", "rejected"]


def _status_target(db, ws, a: StatusChange) -> dict:
    table = "teams" if a.record_type == "team" else "registrations"
    row = get_row(db, table, ws, a.record_id)
    if row["status"] == a.status:
        raise ToolError(f"Status is already '{a.status}'")
    if a.record_type == "team" and a.status == "confirmed":
        size = db.one("SELECT COUNT(*) n FROM participants WHERE team_id = ?", (a.record_id,))["n"]
        if size < row["required_size"]:
            raise ToolError(f"Cannot confirm: team has {size} of {row['required_size']} required members")
    return row


def preview_status(db, ws, a: StatusChange) -> str:
    row = _status_target(db, ws, a)
    label = row["name"] if a.record_type == "team" else a.record_id
    return f"Change {a.record_type} '{label}' status from {row['status']} to {a.status}"


def apply_status(db, ws, a: StatusChange):
    table = "teams" if a.record_type == "team" else "registrations"
    db.execute(f"UPDATE {table} SET status = ? WHERE id = ? AND workspace_id = ?", (a.status, a.record_id, ws))
    return {"updated": a.record_id, "status": a.status}


TOOLS = [
    Tool("get_participants", "List participants, optionally by event or team.", ParticipantFilter, get_participants),
    Tool("search_participants", "Search participants by name, email or college.", Search, search_participants),
    Tool("validate_registration", "Check one participant's record for problems.", ParticipantId, validate_registration),
    Tool("find_incomplete_registrations", "Find incomplete teams and participant records.", NoArgs,
         find_incomplete_registrations),
    Tool("find_duplicate_registrations", "Find participants registered twice (same email).", NoArgs,
         find_duplicate_registrations),
    Tool("get_registration_statistics", "Registration counts overall and per event.", NoArgs,
         get_registration_statistics),
    Tool("update_registration_status", "Change a team or registration status.", StatusChange, apply_status,
         preview_status),
]
