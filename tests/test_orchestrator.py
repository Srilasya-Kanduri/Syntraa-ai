"""Orchestration machinery with a scripted model: delegation, parallelism, handoffs, failures."""
import asyncio
import json

from fakes import ScriptedProvider, call, plan
from syntra.orchestrator.orchestrator import Orchestrator
from syntra.services.history import run_detail


def go(db, settings, provider, ws="kreya", command="test command"):
    orchestrator = Orchestrator(db, provider, settings)
    run_id = orchestrator.create_run(ws, command)
    asyncio.run(orchestrator.execute(run_id))
    events = [e["type"] for e in db.query("SELECT type FROM run_events WHERE run_id = ? ORDER BY seq", (run_id,))]
    return run_detail(db, run_id), events


def test_only_planned_agents_run(db, settings):
    provider = ScriptedProvider(plan(("t1", "registration", [])),
                                {"Registration Agent": [[("find_incomplete_registrations", {})]]})
    detail, events = go(db, settings, provider, "srk")
    assert detail["run"]["status"] == "completed"
    assert [t["agent"] for t in detail["tasks"]] == ["registration"]
    assert detail["tool_calls"][0]["result"]["incomplete_teams"]
    assert {"plan.created", "task.started", "tool.result", "run.completed"} <= set(events)


def test_dependencies_pass_outputs_and_independent_tasks_overlap(db, settings):
    provider = ScriptedProvider(
        plan(("s", "scheduling", []), ("v", "venue", ["s"]), ("c", "communication", []),
             ("m", "monitoring", ["s", "v"])),
        {"Scheduling Agent": [[("get_events", {})]], "Venue Allocation Agent": [[("get_venues", {})]],
         "Communication Agent": [[("get_target_audience", {"segment": "all"})]],
         "Monitoring and Coordination Agent": [[("detect_conflicts", {})]]})
    detail, events = go(db, settings, provider)
    tasks = {t["task_key"]: t for t in detail["tasks"]}
    assert all(t["status"] == "completed" for t in tasks.values())
    assert tasks["v"]["input_context"]["upstream_results"]["s"]["output"]["summary"] == "Scheduling Agent done"
    assert events.count("handoff") == 3
    started = events.index("task.completed")
    assert events[:started].count("task.started") == 2        # s and c ran side by side


def test_proposal_waits_for_approval(db, settings):
    args = {"event_id": "kr-e2", "venue_id": "kr-v6", "reason": "Fits the competition"}
    provider = ScriptedProvider(plan(("t1", "venue", [])),
                                {"Venue Allocation Agent": [[("get_venues", {})], [("allocate_venue", args)]]})
    detail, events = go(db, settings, provider)
    assert detail["approvals"][0]["status"] == "pending" and "approval.requested" in events
    assert db.one("SELECT venue_id FROM events WHERE id = 'kr-e2'")["venue_id"] is None


def test_failed_agent_is_reported_and_dependents_skipped(db, settings):
    provider = ScriptedProvider(
        plan(("a", "scheduling", []), ("b", "venue", ["a"]), ("c", "registration", [])),
        {"Registration Agent": [[("get_registration_statistics", {})]]}, fail_agent="Scheduling Agent")
    detail, _ = go(db, settings, provider)
    status = {t["task_key"]: t["status"] for t in detail["tasks"]}
    assert status == {"a": "failed", "b": "failed", "c": "completed"}
    assert detail["run"]["status"] == "completed_with_errors"


def test_report_without_tool_use_is_rejected(db, settings):
    settings.max_agent_turns = 3
    detail, _ = go(db, settings, ScriptedProvider(plan(("t1", "monitoring", []))))
    assert detail["tasks"][0]["status"] == "failed"


def test_invalid_plan_fails_without_running_agents(db, settings):
    detail, events = go(db, settings, ScriptedProvider(plan(("t1", "hacker", []))))
    assert detail["run"]["status"] == "failed" and detail["tasks"] == [] and "run.failed" in events


def test_cycle_is_rejected(db, settings):
    bad = plan(("a", "venue", ["b"]), ("b", "scheduling", ["a"]))
    assert go(db, settings, ScriptedProvider(bad))[0]["run"]["status"] == "failed"


def test_clarification(db, settings):
    bad = {"objective": "x", "reasoning_summary": "y", "clarification_question": "Which event?"}
    detail, _ = go(db, settings, ScriptedProvider(bad))
    assert detail["run"]["status"] == "needs_clarification"
    assert detail["run"]["result"]["summary"] == "Which event?"


def test_history_is_given_to_the_planner(db, settings):
    step = {"Venue Allocation Agent": [[("get_venues", {})]]}
    go(db, settings, ScriptedProvider(plan(("t1", "venue", [])), step), command="Find venues")
    second = ScriptedProvider(plan(("t1", "venue", [])), step)
    go(db, settings, second, command="Allocate the proposed venue")
    context = json.loads(second.requests[0]["messages"][0]["content"].split("Context (JSON):\n")[1])
    assert context["recent_history"][-1]["command"] == "Find venues"


def test_orchestrator_can_add_one_follow_up_round(db, settings):
    class WithFollowUp(ScriptedProvider):
        asked = 0

        async def complete(self, **kwargs):
            if [t["name"] for t in kwargs["tools"]] == ["submit_result"]:
                self.asked += 1
                extra = [{"key": "x", "agent": "monitoring", "instruction": "Verify the result", "depends_on": ["t1"]}]
                return self._reply([call("submit_result", {"summary": "s", "follow_up_tasks": extra})])
            return await super().complete(**kwargs)

    provider = WithFollowUp(plan(("t1", "venue", [])), {"Venue Allocation Agent": [[("get_venues", {})]],
                            "Monitoring and Coordination Agent": [[("detect_conflicts", {})]]})
    detail, events = go(db, settings, provider)
    assert [t["task_key"] for t in detail["tasks"]] == ["t1", "followup1"]
    assert provider.asked == 2 and events.count("plan.extended") == 1      # no endless loop


def test_agent_can_report_after_a_failed_tool_call(db, settings):
    step = {"Venue Allocation Agent": [[("allocate_venue", {"event_id": "nope", "venue_id": "kr-v6",
                                                           "reason": "testing failure"})]]}
    detail, _ = go(db, settings, ScriptedProvider(plan(("t1", "venue", [])), step))
    assert detail["tasks"][0]["status"] == "completed"
    assert detail["tool_calls"][0]["status"] == "error" and detail["approvals"] == []
