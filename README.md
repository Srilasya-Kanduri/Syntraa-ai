# SYNTRA AI

Multi-agent college event orchestration: a Claude-powered Central Orchestrator plans each request,
delegates to five specialist agents that call real tools on a SQLite database, and asks a human to
approve every change. All event data is **illustrative demo data**.

## Run it on Windows (VS Code)

**Prerequisites:** [Python 3.11+](https://www.python.org/downloads/) (tick *Add python.exe to PATH*),
VS Code with the Python extension, and an Anthropic API key from https://console.anthropic.com.
Node.js is **not** needed to run the app: a built frontend is included.

### Easiest way
1. Extract the ZIP, then in VS Code choose **File > Open Folder** and pick `SYNTRA-AI`.
2. In the terminal run `.\start.bat` (or double-click `start.bat`).
3. On first run Notepad opens `.env`. Set `ANTHROPIC_API_KEY=sk-ant-...`, save and close it.
4. Open http://localhost:8000.

### Manual steps (PowerShell, project root)
```powershell
py -3 -m venv .venv                                   # create the virtual environment
.\.venv\Scripts\Activate.ps1                          # activate it
python -m pip install -r backend\requirements.txt     # backend dependencies
copy .env.example .env                                # then put your key in .env
python run.py --seed                                  # create database + demo data
python run.py                                         # start backend + built frontend
```
If activation is blocked, run `Set-ExecutionPolicy -Scope Process RemoteSigned` first, or call
`.\.venv\Scripts\python.exe` directly. To debug in VS Code press **F5** (*SYNTRA backend*).

### Changing the frontend (optional, needs Node.js 20+)
```powershell
cd frontend
npm install
npm run dev      # rebuilds dist on every change; keep the backend running and refresh the browser
npm run build    # production build
npm run typecheck
```

### Tests
```powershell
python -m pytest                # offline, no key needed
python scripts\live_check.py    # six workflows against real Claude (uses API credits)
```
**Run `live_check.py` before the hackathon.** It has not yet been run against the real API
(see [docs/TEST_RESULTS.md](docs/TEST_RESULTS.md)).

## Environment variables
Put them in `.env` in the project root. Only the first is required. The key stays on the backend.

| Name | Default | Purpose |
|---|---|---|
| `ANTHROPIC_API_KEY` | none | Your Claude API key |
| `LLM_PROVIDER` | `anthropic` | Provider to use |
| `SYNTRA_MODEL` | `claude-sonnet-5-6` | Model for the agents |
| `SYNTRA_ORCHESTRATOR_MODEL` | same as above | Model for the Orchestrator |
| `ANTHROPIC_BASE_URL` | `https://api.anthropic.com` | API endpoint |
| `SYNTRA_EFFORT` | model default | `low`, `medium`, `high` |
| `SYNTRA_MAX_TOKENS` | `8000` | Output limit per model call, including thinking |
| `SYNTRA_TIMEOUT_SECONDS` | `120` | Timeout per model call |
| `SYNTRA_MAX_RETRIES` | `3` | Retries on rate limit or server error |
| `SYNTRA_MAX_AGENT_TURNS` | `10` | Tool loop limit per task |
| `SYNTRA_DB_PATH` | `data/syntra.db` | Database file |
| `SYNTRA_HOST` / `SYNTRA_PORT` | `127.0.0.1` / `8000` | Server address |

## Layout
```
backend/syntra/
  orchestrator/   planning, task graph, consolidation
  agents/         registry of the five agents + tool-use loop
  tools/          what agents can do, and the permission/approval gate
  services/       approvals, conflicts, readiness, history
  llm/            provider abstraction + Claude client
  db/             schema.sql, database layer, demo seed data
  api/            HTTP routes and Server-Sent Events
frontend/src/     React + TypeScript UI (dist/ is the built copy)
tests/  scripts/  docs/
```
Read [HACKATHON_CODE_WALKTHROUGH.md](HACKATHON_CODE_WALKTHROUGH.md) before presenting. Also:
[architecture](docs/ARCHITECTURE.md), [API](docs/API.md), [feature status](docs/FEATURES.md).

## Troubleshooting
- *"No Anthropic API key is configured"*: check the file is named `.env` (not `.env.txt`), then restart.
- *Claude API error 401*: wrong key. *404 model*: change `SYNTRA_MODEL`. *429*: rate limit; wait.
- *Token limit*: raise `SYNTRA_MAX_TOKENS`.
- *Port in use*: set `SYNTRA_PORT=8010`.

**Local demo only:** there is no login. Do not expose the server to a network or the internet.
