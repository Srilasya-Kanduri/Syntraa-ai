# Feature status

## Completed
Orchestrator with dynamic planning, dependencies, parallel tasks, one follow-up round and clarification;
five agents with separate tools; all requested tools (plus duplicate detection and submission status);
approve / reject / modify with audit; four distinct demo workspaces; Command Centre; Orchestration
Theatre driven by recorded events; dashboard; activity history; provider abstraction.

## Different from the requested stack
The preferred libraries were not available where the project was built and could not be installed.

| Requested | Used | Effect |
|---|---|---|
| FastAPI | Starlette + Pydantic | No auto-generated Swagger page; see API.md |
| Anthropic SDK | Direct HTTPS calls to the Messages API | Same API, our own retry code |
| Vite | esbuild (`frontend/build.mjs`) | No hot reload; refresh the browser |
| Framer Motion | CSS animations | |
| Lucide icons | Custom SVG mark | No icon library |

## Not done
- No email, SMS or WhatsApp sending. Announcements are saved as `queued_not_sent`; `send_at` is stored
  but nothing runs on a schedule.
- No login or roles; a single local `demo-organiser` approves.
- No forms to add or edit event data by hand, and no import from spreadsheets.
- Only the Claude provider is implemented. PostgreSQL is not implemented.
- Volunteer assignments can be read but no tool changes them. Resources are venue equipment only.
- Readiness is a simple unweighted average. The schedule search is greedy, not an optimiser.
- No cancel button for a running command.
