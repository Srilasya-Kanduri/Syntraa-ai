# Test results (23 December 2026)

Environment: Linux, Python 3.13, Node 22, Chrome. **Not** Windows.

## Not tested
- **The real Claude API.** No key was available, so planning quality and the six natural-language
  workflows are unverified. Run `python scripts/live_check.py` to fill in `LIVE_TEST_RESULTS.md`.
- **Windows, `start.bat`, `pip install` and `npm install`.** Package downloads were unavailable.
  The frontend was built with the same esbuild, Tailwind and React versions listed in package.json.
- **`npm run typecheck`** with the real React types.

## Workflows requested, and what was checked offline
The model was replaced by a script (`tests/fakes.py`); tools, database and server were real.

| Workflow | Checked offline | With real Claude |
|---|---|---|
| 1 Incomplete SRK teams | Query returns LoopLegends and PixelPioneers | Not run |
| 2 KREYA venues | Capacity, equipment and overlap checks; proposal gate | Not run |
| 3 SRK schedule and judges | Judge overlap found; slot search; schedule approval | Not run |
| 4 Multi-agent | Dependencies, handoffs, parallel start | Not run |
| 5 Approval | Approve, reject, modify, no double run, persists after restart | Not run |
| 6 TECHNOVA readiness | Report computed from data | Not run |

A browser run (scripted model) submitted a command, watched the Theatre, approved a proposal, confirmed
the database change, opened every page, and found no console errors or sideways scrolling at 390 px.

## Automated test output
```
tests/test_http_and_provider.py::test_without_key_commands_are_refused_honestly PASSED
tests/test_http_and_provider.py::test_every_workspace_and_section_is_served PASSED
tests/test_http_and_provider.py::test_command_stream_and_approval_over_http PASSED
tests/test_http_and_provider.py::test_cross_site_and_unknown_host_requests_blocked PASSED
tests/test_http_and_provider.py::test_provider_request_shape_and_retry PASSED
tests/test_http_and_provider.py::test_provider_auth_error_is_not_retried PASSED
tests/test_http_and_provider.py::test_provider_unreachable PASSED
tests/test_orchestrator.py::test_only_planned_agents_run PASSED
tests/test_orchestrator.py::test_dependencies_pass_outputs_and_independent_tasks_overlap PASSED
tests/test_orchestrator.py::test_proposal_waits_for_approval PASSED
tests/test_orchestrator.py::test_failed_agent_is_reported_and_dependents_skipped PASSED
tests/test_orchestrator.py::test_report_without_tool_use_is_rejected PASSED
tests/test_orchestrator.py::test_invalid_plan_fails_without_running_agents PASSED
tests/test_orchestrator.py::test_cycle_is_rejected PASSED
tests/test_orchestrator.py::test_clarification PASSED
tests/test_orchestrator.py::test_history_is_given_to_the_planner PASSED
tests/test_orchestrator.py::test_orchestrator_can_add_one_follow_up_round PASSED
tests/test_orchestrator.py::test_agent_can_report_after_a_failed_tool_call PASSED
tests/test_tools_and_approvals.py::test_four_workspaces_have_distinct_data PASSED
tests/test_tools_and_approvals.py::test_incomplete_srk_teams_come_from_data PASSED
tests/test_tools_and_approvals.py::test_duplicate_detection PASSED
tests/test_tools_and_approvals.py::test_judge_overlap_detected PASSED
tests/test_tools_and_approvals.py::test_agent_cannot_use_another_agents_tool PASSED
tests/test_tools_and_approvals.py::test_bad_or_cross_workspace_arguments_rejected[args0] PASSED
tests/test_tools_and_approvals.py::test_bad_or_cross_workspace_arguments_rejected[args1] PASSED
tests/test_tools_and_approvals.py::test_bad_or_cross_workspace_arguments_rejected[args2] PASSED
tests/test_tools_and_approvals.py::test_write_tool_only_creates_a_proposal PASSED
tests/test_tools_and_approvals.py::test_unsuitable_allocation_is_not_even_proposed PASSED
tests/test_tools_and_approvals.py::test_approve_executes_once_and_persists PASSED
tests/test_tools_and_approvals.py::test_reject_changes_nothing PASSED
tests/test_tools_and_approvals.py::test_duplicate_proposal_refused PASSED
tests/test_tools_and_approvals.py::test_modify_is_validated_and_recorded PASSED
tests/test_tools_and_approvals.py::test_stale_proposal_fails_instead_of_corrupting_data PASSED
tests/test_tools_and_approvals.py::test_slots_and_schedule_proposal PASSED
tests/test_tools_and_approvals.py::test_notification_is_queued_never_sent PASSED
tests/test_tools_and_approvals.py::test_readiness_report_is_evidence_based PASSED
tests/test_tools_and_approvals.py::test_bad_modification_keeps_proposal_pending[bad0] PASSED
tests/test_tools_and_approvals.py::test_bad_modification_keeps_proposal_pending[bad1] PASSED
tests/test_tools_and_approvals.py::test_venue_fix_not_blocked_by_unrelated_judge_clash PASSED
============================== 39 passed in 5.42s ==============================
```
