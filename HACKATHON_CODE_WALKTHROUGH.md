# Code walkthrough for judges

## The one-minute explanation
"The organiser types a request. Claude, as Orchestrator, returns a task graph. Our backend validates
it and runs the tasks, in parallel where nothing depends on anything else. Each agent is its own
Claude conversation with its own instructions and tools. Reads run immediately. Writes only create a
proposal that a human approves. The screen is drawn from events the backend records."

## Where the agentic AI happens (show these, in this order)
All paths are under `backend/syntra/`.

| # | File | Look for | What to say |
|---|---|---|---|
| 1 | `orchestrator/orchestrator.py` | `PLANNER_PROMPT`, `_plan` | Claude chooses agents. There is no keyword matching. |
| 2 | `orchestrator/models.py` | `Plan.check_graph` | The plan is checked: known agents, real dependencies, no cycles. |
| 3 | `orchestrator/orchestrator.py` | `_run_tasks`, `_run_one` | Parallel execution and passing results between agents. |
| 4 | `agents/registry.py` | `AGENTS` | Five different instructions and tool sets. |
| 5 | `agents/runner.py` | `AgentRunner.run` | The tool-use loop: model, tool, result, model. |
| 6 | `tools/executor.py` | `execute`, `_propose` | Permissions, validation, and writes becoming proposals. |
| 7 | `services/approvals.py` | `decide` | The only place a write runs. |
| 8 | `services/conflicts.py` | `find_conflicts` | Clashes are computed by code, not guessed by the model. |
| 9 | `llm/anthropic_provider.py` | `complete` | The real Claude API call, with retries. |

## How the Orchestrator selects and delegates
It receives the request, the list of agents with their tools, the event list, recent history and open
proposals. It must call `submit_plan` with the agents, a reason for each, and tasks with `depends_on`.
After the tasks finish it calls `submit_result`, and may add one follow-up round if something is missing.

## How agents use tools
We send each agent's tool schemas (generated from Pydantic models) to Claude. Claude returns
`tool_use` blocks. We execute them and return `tool_result` blocks until it calls `submit_report`.
The workspace ID is never a tool argument: the backend supplies it, so an agent cannot reach another event.

## How approval works
A write tool call runs only its `preview` function, which validates and describes the change. A
`pending` row is stored. On Approve, the row is claimed atomically (so it runs at most once),
re-validated against current data inside a transaction, then applied and audited.

## Live demo script (about 4 minutes)
1. Dashboard for KREYA: point out the 3 hard conflicts (they are planted in the demo data).
2. Command Centre: run the multi-agent KREYA example. Open an agent in the Theatre and show its tool calls.
3. Show that the dashboard is unchanged, then Approve a proposal and show the change.
4. SRK: "Find all teams with incomplete registrations". Only one agent should be needed.
5. Activity: show the audit log.

Claude's plans vary between runs, so rehearse with your own key first.

## Likely questions
- **Is it scripted?** No. Without a key the app refuses commands. The scripted model in `tests/` is
  used only by automated tests and is never imported by the app.
- **What stops hallucinated actions?** Proposals shown on screen come from the database, not model text.
- **Why not LangChain or a similar framework?** The orchestration is short enough to read and explain.
- **Why Starlette?** It is the foundation FastAPI is built on. See `docs/FEATURES.md`.
- **Limitations?** No login, no message sending, single server process, SQLite.
