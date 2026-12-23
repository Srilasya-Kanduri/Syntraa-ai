# Architecture

```
Browser (React)  --POST /api/runs-->  API  -->  Orchestrator --plan--> Claude
      ^                                              |
      |  Server-Sent Events                          v   task graph
      +------------- run_events table <---- Agent runners (one per task) --> Claude
                                                     |
                                              Tool executor  -- reads --> SQLite
                                                     |  writes
                                              approvals (pending) -- Approve --> handler --> SQLite
```

**Run lifecycle:** `planning -> running -> completed | completed_with_errors | failed`, or
`needs_clarification`. **Task:** `assigned/waiting -> running -> completed | failed`. The UI shows
*Needs approval* when a finished task still has a pending proposal.

**Shared context.** Each task stores ID, run ID, agent, instruction, dependencies, input context,
output, status, error and timestamps (`agent_tasks`). A dependent task receives its upstream reports,
including structured `data` such as a tentative timetable.

**Safety.** Per-agent tool allow-list; `extra="forbid"` argument validation; workspace injected by the
backend; writes gated; one open proposal per identical operation; audit log; Host header check;
JSON-only POSTs; React escapes all model text.

**Swapping parts.** New LLM: implement `LLMProvider` and register it in `llm/base.py`. PostgreSQL:
reimplement `db/database.py` (the SQL also uses `?` placeholders and `rowid` ordering, which need changing).
