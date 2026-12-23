"""Monitoring and Coordination Agent tools (all read-only)."""
from __future__ import annotations

from ..services.readiness import readiness_report
from .base import NoArgs, Tool
from .events_common import GET_EVENTS, current_conflicts


def get_event_status(db, ws, a: NoArgs):
    workspace = db.one("SELECT * FROM workspaces WHERE id = ?", (ws,))
    counts = db.one("SELECT COUNT(*) total, COUNT(venue_id) with_venue, COUNT(start_time) scheduled "
                    "FROM events WHERE workspace_id = ?", (ws,))
    return {"workspace": workspace, "events": counts}


def get_pending_tasks(db, ws, a: NoArgs):
    return {
        "checklist": db.query("SELECT title, owner, due_date, status FROM checklist "
                              "WHERE workspace_id = ? AND status != 'done' ORDER BY due_date", (ws,)),
        "approvals_waiting": db.query("SELECT summary, agent, created_at FROM approvals "
                                      "WHERE workspace_id = ? AND status = 'pending'", (ws,)),
    }


def get_submission_status(db, ws, a: NoArgs):
    return {"submissions": db.query(
        "SELECT t.name team, s.problem_statement, s.status, s.link FROM submissions s "
        "JOIN teams t ON t.id = s.team_id WHERE s.workspace_id = ? ORDER BY s.status, t.name", (ws,))}


def generate_readiness_report(db, ws, a: NoArgs):
    return readiness_report(db, ws)


TOOLS = [
    GET_EVENTS,
    Tool("get_event_status", "Overall event dates and how many events have venues and times.", NoArgs,
         get_event_status),
    Tool("get_pending_tasks", "Unfinished checklist items and proposals awaiting approval.", NoArgs,
         get_pending_tasks),
    Tool("get_submission_status", "Project submissions per team (hackathon-style events).", NoArgs,
         get_submission_status),
    Tool("detect_conflicts", "All current venue, people, participant and scheduling conflicts.", NoArgs,
         current_conflicts),
    Tool("generate_readiness_report", "Evidence-based readiness score across all areas.", NoArgs,
         generate_readiness_report),
]
