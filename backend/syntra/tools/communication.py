"""Communication Agent tools. SYNTRA has no email/WhatsApp integration: nothing is ever 'sent'."""
from __future__ import annotations

from typing import Literal

from pydantic import Field

from ..db.database import new_id, now_iso
from .base import Args, NoArgs, Tool, ToolError, WriteArgs, get_row
from .events_common import GET_EVENTS, Time

Segment = Literal["all", "event", "pending_submissions", "incomplete_teams", "pending_registrations",
                  "volunteers", "judges", "speakers", "mentors"]


class Audience(Args):
    segment: Segment
    event_id: str | None = Field(None, description="Required when segment is 'event'")


def audience_rows(db, ws: str, segment: str, event_id: str | None) -> list[dict]:
    base = "SELECT DISTINCT p.id, p.name, p.email FROM participants p "
    if segment == "event":
        if not event_id:
            raise ToolError("event_id is required for segment 'event'")
        get_row(db, "events", ws, event_id)
        return db.query(base + "JOIN registrations r ON r.participant_id = p.id "
                        "WHERE p.workspace_id = ? AND r.event_id = ? AND r.status != 'rejected'", (ws, event_id))
    queries = {
        "all": base + "WHERE p.workspace_id = ?",
        "pending_submissions": base + "JOIN submissions s ON s.team_id = p.team_id "
                                      "WHERE p.workspace_id = ? AND s.status = 'pending'",
        "incomplete_teams": base + "JOIN teams t ON t.id = p.team_id WHERE p.workspace_id = ? AND (t.status = "
                                   "'pending' OR (SELECT COUNT(*) FROM participants m WHERE m.team_id = t.id) "
                                   "< t.required_size)",
        "pending_registrations": base + "JOIN registrations r ON r.participant_id = p.id "
                                        "WHERE p.workspace_id = ? AND r.status = 'pending'",
    }
    if segment in queries:
        return db.query(queries[segment], (ws,))
    return db.query("SELECT id, name, NULL email FROM people WHERE workspace_id = ? AND kind = ?",
                    (ws, segment[:-1]))


def get_target_audience(db, ws, a: Audience):
    rows = audience_rows(db, ws, a.segment, a.event_id)
    return {"segment": a.segment, "count": len(rows), "without_email": sum(1 for r in rows if not r["email"]),
            "sample_names": [r["name"] for r in rows[:8]]}


class Draft(Audience):
    title: str = Field(min_length=3, max_length=140)
    body: str = Field(min_length=10, max_length=3000)
    channel: Literal["email", "whatsapp", "notice_board", "sms"] = "notice_board"


def draft_announcement(db, ws, a: Draft):
    """Validates a draft and resolves its audience. Persists nothing."""
    count = len(audience_rows(db, ws, a.segment, a.event_id))
    return {"draft": {"title": a.title, "body": a.body, "channel": a.channel, "segment": a.segment,
                      "event_id": a.event_id}, "recipient_count": count,
            "status": "DRAFT ONLY - not saved and not sent"}


class Notification(WriteArgs):
    segment: Segment
    event_id: str | None = None
    title: str = Field(min_length=3, max_length=140)
    body: str = Field(min_length=10, max_length=3000)
    send_at: Time | None = None


def _audience_count(db, ws, a: Notification) -> int:
    count = len(audience_rows(db, ws, a.segment, a.event_id))
    if not count:
        raise ToolError("The target audience is empty")
    if db.one("SELECT 1 FROM announcements WHERE workspace_id = ? AND title = ? AND body = ?", (ws, a.title, a.body)):
        raise ToolError("An identical announcement already exists")
    return count


def preview_notification(db, ws, a: Notification) -> str:
    return (f"Queue announcement '{a.title}' for {_audience_count(db, ws, a)} recipient(s) "
            f"[{a.segment}] (saved in SYNTRA, not sent)")


def apply_notification(db, ws, a: Notification):
    announcement_id = new_id("ann")
    db.insert("announcements", id=announcement_id, workspace_id=ws, title=a.title, body=a.body,
              audience=a.segment, recipient_count=_audience_count(db, ws, a), send_at=a.send_at,
              delivery_status="queued_not_sent", created_at=now_iso())
    return {"announcement_id": announcement_id, "delivery_status": "queued_not_sent"}


def get_communication_history(db, ws, a: NoArgs):
    return {"announcements": db.query("SELECT title, body, audience, recipient_count, delivery_status, send_at, "
                                      "created_at FROM announcements WHERE workspace_id = ? "
                                      "ORDER BY created_at DESC LIMIT 30", (ws,))}


TOOLS = [
    GET_EVENTS,
    Tool("get_target_audience", "Count and sample the recipients in a segment.", Audience, get_target_audience),
    Tool("draft_announcement", "Prepare an announcement draft without saving it.", Draft, draft_announcement),
    Tool("create_notification", "Save and queue an announcement in SYNTRA.", Notification, apply_notification,
         preview_notification),
    Tool("get_communication_history", "Previous announcements.", NoArgs, get_communication_history),
]
