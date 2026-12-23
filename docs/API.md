# HTTP API (JSON)

| Method and path | Purpose |
|---|---|
| GET `/api/health` | Status, model, whether a key is configured |
| GET `/api/agents` | Agents, responsibilities, tools and which need approval |
| GET `/api/workspaces` | The four events |
| GET `/api/workspaces/{ws}/dashboard` | Metrics |
| GET `/api/workspaces/{ws}/data/{section}` | events, venues, participants, teams, people, tasks, announcements |
| POST `/api/runs` `{workspace_id, command}` | Start a run. 202, 503 (no key), 409 (already running) |
| GET `/api/runs?workspace_id=` | Run history |
| GET `/api/runs/{id}` | Run, tasks, tool calls, approvals |
| GET `/api/runs/{id}/events?after=` | Server-Sent Events stream |
| GET `/api/approvals?workspace_id=` | Proposals |
| POST `/api/approvals/{id}/decision` `{decision, arguments?}` | approve, reject or modify. 409 if already decided |
| GET `/api/activity?workspace_id=` | Tasks, tool calls, audit log |
| POST `/api/admin/reset` `{}` | Reload demo data |
