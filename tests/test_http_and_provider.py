"""Real HTTP: a live uvicorn server, plus a local stand-in for the Claude API wire format."""
import asyncio
import json
import threading
import time
import urllib.error
import urllib.request
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
import uvicorn

from fakes import ScriptedProvider, plan
from syntra.llm.anthropic_provider import AnthropicProvider
from syntra.llm.base import LLMError
from syntra.main import create_app


@contextmanager
def serve(app):
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=0, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        time.sleep(0.02)
    try:
        yield f"http://127.0.0.1:{server.servers[0].sockets[0].getsockname()[1]}"
    finally:
        server.should_exit = True
        thread.join(5)


def request(url, body=None, headers=None):
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(url, data=data, headers={"content-type": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=10) as response:
            raw = response.read().decode()
            return response.status, raw if "event-stream" in response.headers["content-type"] else json.loads(raw)
    except urllib.error.HTTPError as error:
        raw = error.read().decode()
        return error.code, json.loads(raw) if raw.startswith("{") else raw


def test_without_key_commands_are_refused_honestly(settings):
    with serve(create_app(settings)) as base:
        assert request(base + "/api/health")[1]["llm_configured"] is False
        status, body = request(base + "/api/runs", {"workspace_id": "kreya", "command": "Do things"})
        assert status == 503 and "API key" in body["error"]
        assert request(base + "/api/runs?workspace_id=kreya")[1] == []


def test_every_workspace_and_section_is_served(settings):
    with serve(create_app(settings)) as base:
        workspaces = request(base + "/api/workspaces")[1]
        assert len(workspaces) == 4
        for ws in (w["id"] for w in workspaces):
            assert request(f"{base}/api/workspaces/{ws}/dashboard")[0] == 200
            for section in ("events", "venues", "participants", "teams", "people", "tasks", "announcements"):
                assert request(f"{base}/api/workspaces/{ws}/data/{section}")[0] == 200
        assert request(base + "/api/workspaces/nope/dashboard")[0] == 404
        assert request(base + "/api/workspaces/kreya/data/secrets")[0] == 404


def test_command_stream_and_approval_over_http(settings):
    args = {"event_id": "kr-e2", "venue_id": "kr-v6", "reason": "Fits the competition"}
    provider = ScriptedProvider(plan(("t1", "venue", [])), {"Venue Allocation Agent": [[("allocate_venue", args)]]})
    with serve(create_app(settings, provider)) as base:
        status, body = request(base + "/api/runs", {"workspace_id": "kreya", "command": "Allocate a venue"})
        assert status == 202
        stream = request(f"{base}/api/runs/{body['run_id']}/events")[1]
        assert "plan.created" in stream and "run.completed" in stream and "event: end" in stream
        approval = request(f"{base}/api/runs/{body['run_id']}")[1]["approvals"][0]
        url = f"{base}/api/approvals/{approval['id']}/decision"
        assert request(url, {"decision": "yes please"})[0] == 400
        assert request(url, {"decision": "approve"})[1]["status"] == "executed"
        assert request(url, {"decision": "approve"})[0] == 409
    with serve(create_app(settings, provider)) as base:        # restart: the change persisted
        events = request(base + "/api/workspaces/kreya/data/events")[1]
        assert next(e for e in events if e["name"] == "Solo Dance Competition")["venue"] == "Mini Theatre"


def test_cross_site_and_unknown_host_requests_blocked(settings):
    with serve(create_app(settings)) as base:
        assert request(base + "/api/admin/reset", {}, {"content-type": "text/plain"})[0] == 400
        assert request(base + "/api/admin/reset", {})[0] == 200
        assert request(base + "/api/health", headers={"host": "evil.example"})[0] == 400


@contextmanager
def fake_claude(responses):
    seen = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["content-length"])))
            seen.append((self.path, dict(self.headers), body))
            status, payload = responses[min(len(seen), len(responses)) - 1]
            self.send_response(status)
            self.send_header("content-type", "application/json")
            self.send_header("retry-after", "0")
            self.end_headers()
            self.wfile.write(json.dumps(payload).encode())

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{server.server_port}", seen
    finally:
        server.shutdown()


OK = {"content": [{"type": "tool_use", "id": "t", "name": "x", "input": {}}], "stop_reason": "tool_use", "usage": {}}


def complete(settings, url):
    settings.api_key, settings.base_url = "test-key", url
    return asyncio.run(AnthropicProvider(settings).complete(system="s", messages=[], tools=[], model="m"))


def test_provider_request_shape_and_retry(settings):
    with fake_claude([(529, {"error": {"message": "overloaded"}}), (200, OK)]) as (url, seen):
        assert complete(settings, url).tool_uses[0]["name"] == "x"
    path, headers, body = seen[-1]
    assert len(seen) == 2 and path == "/v1/messages"
    assert {k.lower(): v for k, v in headers.items()}["x-api-key"] == "test-key"
    assert body["tool_choice"] == {"type": "auto"} and "temperature" not in body


def test_provider_auth_error_is_not_retried(settings):
    with fake_claude([(401, {"error": {"message": "invalid x-api-key"}})]) as (url, seen):
        with pytest.raises(LLMError, match="401"):
            complete(settings, url)
    assert len(seen) == 1


def test_provider_unreachable(settings):
    settings.max_retries = 0
    with pytest.raises(LLMError, match="Could not reach"):
        complete(settings, "http://127.0.0.1:1")
