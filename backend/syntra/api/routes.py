"""HTTP API. Route handlers stay thin: validation here, logic in services/orchestrator."""
from __future__ import annotations

import asyncio
import json

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from starlette.requests import Request
from starlette.responses import JSONResponse, StreamingResponse
from starlette.routing import Route

from ..agents.registry import AGENTS
from ..db.seed import seed
from ..services import approvals, history, workspaces

SETUP_MESSAGE = ("No Anthropic API key is configured, so the agents cannot run. Copy .env.example to .env, "
                 "set ANTHROPIC_API_KEY, and restart the backend.")


class CommandBody(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    workspace_id: str
    command: str = Field(min_length=3, max_length=2000)


class EmptyBody(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DecisionBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: str
    arguments: dict | None = None


def error(message: str, status: int = 400) -> JSONResponse:
    return JSONResponse({"error": message}, status_code=status)


async def read_body(request: Request, model):
    # Requiring JSON makes browsers preflight cross-site requests, which blocks drive-by POSTs.
    if request.headers.get("content-type", "").split(";")[0] != "application/json":
        raise ValueError("Content-Type must be application/json")
    raw = await request.body()
    if len(raw) > 100_000:
        raise ValueError("Request body too large")
    return model.model_validate(json.loads(raw or b"{}"))


def require_workspace(db, ws: str) -> None:
    if not db.one("SELECT 1 FROM workspaces WHERE id = ?", (ws,)):
        raise LookupError("Unknown workspace")


async def health(request):
    state = request.app.state
    return JSONResponse({"status": "ok", "llm_configured": state.orchestrator is not None,
                         "provider": state.settings.provider, "model": state.settings.model,
                         "setup_message": None if state.orchestrator else SETUP_MESSAGE})


async def list_agents(request):
    return JSONResponse([{"key": a.key, "name": a.name, "responsibilities": a.responsibilities,
                          "tools": [{"name": t.name, "requires_approval": t.is_write} for t in a.tools.values()]}
                         for a in AGENTS.values()])


async def list_workspaces(request):
    return JSONResponse(request.app.state.db.query("SELECT * FROM workspaces ORDER BY start_date"))


async def dashboard(request):
    db, ws = request.app.state.db, request.path_params["ws"]
    require_workspace(db, ws)
    return JSONResponse(workspaces.dashboard(db, ws))


async def data(request):
    db, ws = request.app.state.db, request.path_params["ws"]
    require_workspace(db, ws)
    return JSONResponse(workspaces.section(db, ws, request.path_params["section"]))


async def create_run(request):
    state = request.app.state
    body = await read_body(request, CommandBody)
    if state.orchestrator is None:
        return error(SETUP_MESSAGE, 503)
    require_workspace(state.db, body.workspace_id)
    if state.db.one("SELECT 1 FROM runs WHERE workspace_id = ? AND status IN ('planning','running')",
                    (body.workspace_id,)):
        return error("A command is already running for this event. Wait for it to finish.", 409)
    run_id = state.orchestrator.create_run(body.workspace_id, body.command)
    task = asyncio.create_task(state.orchestrator.execute(run_id))
    state.background.add(task)                          # keep a reference until done
    task.add_done_callback(state.background.discard)
    return JSONResponse({"run_id": run_id}, status_code=202)


async def list_runs(request):
    db, ws = request.app.state.db, request.query_params.get("workspace_id", "")
    require_workspace(db, ws)
    return JSONResponse([history.decode(r) for r in db.query(
        "SELECT id, command, status, plan, result, error, created_at, finished_at, input_tokens, output_tokens "
        "FROM runs WHERE workspace_id = ? ORDER BY created_at DESC, rowid DESC LIMIT 50", (ws,))])


async def get_run(request):
    detail = history.run_detail(request.app.state.db, request.path_params["run_id"])
    return JSONResponse(detail) if detail else error("Run not found", 404)


async def stream_events(request):
    """Server-Sent Events. Replays stored events, then follows until the run finishes."""
    db, run_id = request.app.state.db, request.path_params["run_id"]
    if not db.one("SELECT 1 FROM runs WHERE id = ?", (run_id,)):
        return error("Run not found", 404)
    try:
        last = int(request.headers.get("last-event-id") or request.query_params.get("after") or 0)
    except ValueError:
        return error("Invalid event id")

    async def generate():
        nonlocal last
        idle = 0
        while not await request.is_disconnected():
            status = db.one("SELECT status FROM runs WHERE id = ?", (run_id,))
            batch = history.events_after(db, run_id, last)
            for event in batch:
                last = event["seq"]
                yield f"id: {last}\ndata: {json.dumps(event)}\n\n"
            if not batch:
                if not status or status["status"] not in ("planning", "running"):
                    yield "event: end\ndata: {}\n\n"
                    return
                idle += 1
                if idle % 40 == 0:
                    yield ": keep-alive\n\n"
                await asyncio.sleep(0.25)

    return StreamingResponse(generate(), media_type="text/event-stream", headers={"cache-control": "no-cache"})


async def list_approvals(request):
    db, ws = request.app.state.db, request.query_params.get("workspace_id", "")
    require_workspace(db, ws)
    return JSONResponse([history.decode(r) for r in db.query(
        "SELECT * FROM approvals WHERE workspace_id = ? ORDER BY (status = 'pending') DESC, rowid DESC LIMIT 100",
        (ws,))])


async def decide_approval(request):
    body = await read_body(request, DecisionBody)
    try:
        row = approvals.decide(request.app.state.db, request.path_params["approval_id"], body.decision,
                               body.arguments)
    except approvals.ApprovalError as exc:
        return error(str(exc), exc.status)
    return JSONResponse(history.decode(row))


async def activity(request):
    db, ws = request.app.state.db, request.query_params.get("workspace_id", "")
    require_workspace(db, ws)
    return JSONResponse(workspaces.activity(db, ws))


async def reset_demo(request):
    state = request.app.state
    await read_body(request, EmptyBody)
    if state.background:
        return error("Wait for running commands to finish before resetting", 409)
    seed(state.db, reset=True)
    return JSONResponse({"reset": True})


async def on_bad_request(request, exc):
    if isinstance(exc, ValidationError):
        return error("; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors()), 422)
    return error(str(exc), 404 if isinstance(exc, LookupError) else 400)


ROUTES = [
    Route("/api/health", health), Route("/api/agents", list_agents), Route("/api/workspaces", list_workspaces),
    Route("/api/workspaces/{ws}/dashboard", dashboard), Route("/api/workspaces/{ws}/data/{section}", data),
    Route("/api/runs", create_run, methods=["POST"]), Route("/api/runs", list_runs, methods=["GET"]),
    Route("/api/runs/{run_id}", get_run), Route("/api/runs/{run_id}/events", stream_events),
    Route("/api/approvals", list_approvals),
    Route("/api/approvals/{approval_id}/decision", decide_approval, methods=["POST"]),
    Route("/api/activity", activity), Route("/api/admin/reset", reset_demo, methods=["POST"]),
]
