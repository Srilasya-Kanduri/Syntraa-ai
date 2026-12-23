"""Real tools against a real SQLite database, including the approval gate."""
import pytest

from syntra.agents.registry import AGENTS
from syntra.services import approvals
from syntra.services.conflicts import find_conflicts
from syntra.tools.executor import ToolExecutor


def run(db, agent, tool, args, ws="kreya"):
    return ToolExecutor(db).execute(AGENTS[agent], tool, args, ws=ws, run_id=None or "r", task_id="t")


def test_four_workspaces_have_distinct_data(db):
    names = {ws: {r["name"] for r in db.query("SELECT name FROM events WHERE workspace_id = ?", (ws,))}
             for ws in ("kreya", "srk", "technova", "connect")}
    assert all(names.values())
    assert not set.intersection(*names.values())
    for ws in names:
        assert any(c["severity"] == "hard" for c in find_conflicts(db, ws))


def test_incomplete_srk_teams_come_from_data(db):
    result = run(db, "registration", "find_incomplete_registrations", {}, "srk").result
    assert {t["team"] for t in result["incomplete_teams"]} == {"LoopLegends", "PixelPioneers"}


def test_duplicate_detection(db):
    groups = run(db, "registration", "find_duplicate_registrations", {}).result["duplicate_groups"]
    assert [g["email"] for g in groups] == ["keerthi.demo@example.com"]


def test_judge_overlap_detected(db):
    result = run(db, "scheduling", "get_judge_availability", {}, "srk").result
    assert any("Prof. A. Srinivas" in c["message"] for c in result["current_overlaps"])


def test_agent_cannot_use_another_agents_tool(db):
    outcome = run(db, "monitoring", "allocate_venue", {"event_id": "kr-e2", "venue_id": "kr-v6", "reason": "because"})
    assert outcome.status == "error" and "not permitted" in outcome.result["error"]


@pytest.mark.parametrize("args", [
    {"event_id": "sk-e1", "venue_id": "kr-v6", "reason": "cross workspace"},
    {"event_id": "kr-e2", "venue_id": "kr-v6", "reason": "extra", "workspace_id": "srk"},
    {"event_id": "kr-e2", "reason": "missing venue"},
])
def test_bad_or_cross_workspace_arguments_rejected(db, args):
    assert run(db, "venue", "allocate_venue", args).status == "error"
    assert db.query("SELECT * FROM approvals") == []


def test_write_tool_only_creates_a_proposal(db):
    outcome = run(db, "venue", "allocate_venue", {"event_id": "kr-e5", "venue_id": "kr-v1", "reason": "Fits the show"})
    assert outcome.status in ("pending_approval", "error")
    outcome = run(db, "venue", "allocate_venue", {"event_id": "kr-e2", "venue_id": "kr-v6", "reason": "Fits 140 dancers"})
    assert outcome.status == "pending_approval"
    assert db.one("SELECT venue_id FROM events WHERE id = 'kr-e2'")["venue_id"] is None


def test_unsuitable_allocation_is_not_even_proposed(db):
    outcome = run(db, "venue", "allocate_venue", {"event_id": "kr-e3", "venue_id": "kr-v4", "reason": "Too small"})
    assert outcome.status == "error" and "capacity" in outcome.result["error"]


def propose(db):
    args = {"event_id": "kr-e2", "venue_id": "kr-v6", "reason": "Fits 140 dancers"}
    return run(db, "venue", "allocate_venue", args).approval["id"]


def venue_of(db, event="kr-e2"):
    return db.one("SELECT venue_id FROM events WHERE id = ?", (event,))["venue_id"]


def test_approve_executes_once_and_persists(db):
    approval = propose(db)
    assert approvals.decide(db, approval, "approve")["status"] == "executed"
    assert venue_of(db) == "kr-v6"
    with pytest.raises(approvals.ApprovalError):
        approvals.decide(db, approval, "approve")
    assert db.query("SELECT * FROM audit_log WHERE action = 'approval.executed'")


def test_reject_changes_nothing(db):
    approval = propose(db)
    assert approvals.decide(db, approval, "reject")["status"] == "rejected"
    assert venue_of(db) is None
    with pytest.raises(approvals.ApprovalError):
        approvals.decide(db, approval, "approve")


def test_duplicate_proposal_refused(db):
    propose(db)
    args = {"event_id": "kr-e2", "venue_id": "kr-v6", "reason": "Fits 140 dancers"}
    assert run(db, "venue", "allocate_venue", args).status == "error"


def test_modify_is_validated_and_recorded(db):
    approval = propose(db)
    row = approvals.decide(db, approval, "modify",
                           {"event_id": "kr-e2", "venue_id": "kr-v2", "reason": "Organiser prefers Hall B"})
    assert row["status"] == "executed" and row["original_arguments"]
    assert venue_of(db) == "kr-v2"


def test_stale_proposal_fails_instead_of_corrupting_data(db):
    approval = propose(db)
    db.execute("UPDATE venues SET capacity = 10 WHERE id = 'kr-v6'")   # world changed after proposal
    assert approvals.decide(db, approval, "approve")["status"] == "failed"
    assert venue_of(db) is None


def test_slots_and_schedule_proposal(db):
    slots = run(db, "scheduling", "get_available_slots", {"event_id": "sk-e5"}, "srk").result["slots"]
    assert slots
    items = [{"event_id": "sk-e5", "start": slots[0]["start"], "venue_id": slots[0]["venue_id"]}]
    outcome = run(db, "scheduling", "create_schedule", {"items": items, "reason": "Fill missing slot"}, "srk")
    assert outcome.status == "pending_approval"
    approvals.decide(db, outcome.approval["id"], "approve")
    assert db.one("SELECT start_time FROM events WHERE id = 'sk-e5'")["start_time"] == slots[0]["start"]


def test_notification_is_queued_never_sent(db):
    outcome = run(db, "communication", "create_notification", {
        "segment": "pending_submissions", "title": "Submission reminder",
        "body": "Please upload your project before the deadline.", "reason": "Organiser asked"}, "srk")
    approvals.decide(db, outcome.approval["id"], "approve")
    assert db.one("SELECT delivery_status d FROM announcements WHERE title = 'Submission reminder'")["d"] == "queued_not_sent"


def test_readiness_report_is_evidence_based(db):
    report = run(db, "monitoring", "generate_readiness_report", {}, "technova").result
    assert 0 <= report["score"] <= 100 and report["hard_conflicts"]


@pytest.mark.parametrize("bad", [{"event_id": "kr-e2"},
                                 {"event_id": "kr-e2", "venue_id": "kr-v4", "reason": "Too small a room"}])
def test_bad_modification_keeps_proposal_pending(db, bad):
    approval = propose(db)
    with pytest.raises(approvals.ApprovalError):
        approvals.decide(db, approval, "modify", bad)
    assert db.one("SELECT status FROM approvals WHERE id = ?", (approval,))["status"] == "pending"
    assert venue_of(db) is None


def test_venue_fix_not_blocked_by_unrelated_judge_clash(db):
    outcome = run(db, "venue", "allocate_venue",
                  {"event_id": "kr-e4", "venue_id": "kr-v6", "reason": "Ends the Auditorium A double booking"})
    assert outcome.status == "pending_approval"
