"""Central Orchestrator: plan -> delegate (parallel where possible) -> evaluate -> consolidate.

No keyword routing and no fixed agent sequence: Claude returns a task graph, this module
validates it and executes it.
"""
from __future__ import annotations

import asyncio
import json
import logging

from pydantic import ValidationError

from ..agents.registry import AGENTS
from ..agents.runner import AgentRunner
from ..db.database import Database, dumps, new_id, now_iso
from ..llm.base import LLMError, LLMProvider
from ..services.history import emit
from ..tools.executor import ToolExecutor
from .models import Plan, PlannedTask, Synthesis

log = logging.getLogger("syntra.orchestrator")


def _tool(name: str, description: str, model) -> dict:
    schema = model.model_json_schema()
    schema.pop("title", None)
    return {"name": name, "description": description, "input_schema": schema}


PLAN_TOOL = _tool("submit_plan", "Submit the execution plan.", Plan)
SYNTHESIS_TOOL = _tool("submit_result", "Submit the consolidated result.", Synthesis)

PLANNER_PROMPT = """You are the Central Orchestrator of SYNTRA, an event operations platform.
Plan how to fulfil the organiser's request by delegating to specialist agents:
{agents}

Planning rules:
- Choose ONLY the agents the request needs. A simple question usually needs one.
- Give each task a self-contained instruction.
- Use depends_on when a task needs another task's output. Leave independent tasks without
  dependencies so they run in parallel.
- Ask for proposed changes in an instruction only if the organiser asked to change something.
- Ask a clarification question only if you truly cannot proceed. Use the recent history to
  resolve references such as "the proposed venue" or "that event".
- Explain for each selected agent why it is needed.
Respond by calling submit_plan."""

SYNTHESIS_PROMPT = """You are the Central Orchestrator of SYNTRA. Evaluate the agent outputs below.
Detect contradictions, missing information and failed tasks, then consolidate the result.
Use only what the agents and the approval list report. Items in pending_approvals have NOT been
executed; say they await approval. Nothing has been emailed or messaged. If a task failed, say so.
Respond by calling submit_result."""


class Orchestrator:
    def __init__(self, db: Database, provider: LLMProvider, settings):
        self.db, self.provider, self.settings = db, provider, settings
        self.model = settings.orchestrator_model or settings.model
        self.runner = AgentRunner(provider, ToolExecutor(db), settings.model, settings.max_agent_turns)

    def create_run(self, ws: str, command: str) -> str:
        run_id = new_id("run")
        self.db.insert("runs", id=run_id, workspace_id=ws, command=command, status="planning",
                       model=self.model, created_at=now_iso())
        self.db.insert("audit_log", workspace_id=ws, actor="demo-organiser", action="command",
                       detail=dumps({"run_id": run_id, "command": command}), created_at=now_iso())
        emit(self.db, run_id, "run.received", command=command)
        return run_id

    # ------------------------------------------------------------------ pipeline
    async def execute(self, run_id: str) -> None:
        run = self.db.one("SELECT * FROM runs WHERE id = ?", (run_id,))
        usage = {"input_tokens": 0, "output_tokens": 0}
        try:
            plan = await self._plan(run, usage)
            self.db.execute("UPDATE runs SET plan = ? WHERE id = ?", (dumps(plan.model_dump()), run_id))
            emit(self.db, run_id, "plan.created", **plan.model_dump())

            if not plan.tasks:
                status = "needs_clarification" if plan.clarification_question else "completed"
                text = plan.clarification_question or plan.direct_answer
                return self._finish(run_id, status, {"summary": text, "highlights": [], "conflicts": [],
                                                     "unresolved": []}, usage)

            self.db.execute("UPDATE runs SET status = 'running' WHERE id = ?", (run_id,))
            outputs = await self._run_tasks(run, plan.tasks, {}, usage)
            synthesis = await self._synthesise(run, plan, outputs, usage)

            if synthesis.follow_up_tasks:                        # one evaluation round, no loops
                extra = [t for t in synthesis.follow_up_tasks if t.agent in AGENTS]
                for i, task in enumerate(extra, 1):
                    task.key, task.depends_on = f"followup{i}", [d for d in task.depends_on if d in outputs]
                emit(self.db, run_id, "plan.extended", tasks=[t.model_dump() for t in extra])
                outputs = await self._run_tasks(run, extra, outputs, usage)
                synthesis = await self._synthesise(run, plan, outputs, usage, final=True)

            failed = [k for k, o in outputs.items() if o["status"] != "completed"]
            status = "failed" if len(failed) == len(outputs) else "completed_with_errors" if failed else "completed"
            result = synthesis.model_dump(exclude={"follow_up_tasks"})
            self._finish(run_id, status, result, usage)
        except LLMError as error:
            self._fail(run_id, str(error), usage)
        except Exception:
            log.exception("Run %s crashed", run_id)
            self._fail(run_id, "Internal error while executing the request. See the server log.", usage)

    def _finish(self, run_id, status, result, usage) -> None:
        self.db.execute("UPDATE runs SET status = ?, result = ?, finished_at = ?, input_tokens = ?, "
                        "output_tokens = ? WHERE id = ?",
                        (status, dumps(result), now_iso(), usage["input_tokens"], usage["output_tokens"], run_id))
        emit(self.db, run_id, "run.completed", status=status, result=result)

    def _fail(self, run_id, message, usage) -> None:
        self.db.execute("UPDATE agent_tasks SET status = 'failed', error = ? WHERE run_id = ? AND status "
                        "IN ('assigned','waiting','running')", (message, run_id))
        self.db.execute("UPDATE runs SET status = 'failed', error = ?, finished_at = ?, input_tokens = ?, "
                        "output_tokens = ? WHERE id = ?",
                        (message, now_iso(), usage["input_tokens"], usage["output_tokens"], run_id))
        emit(self.db, run_id, "run.failed", error=message)

    async def _structured_call(self, system, user_text, tool, model_cls, usage):
        """Ask for one tool call, validate it, and give the model two chances to correct itself."""
        messages = [{"role": "user", "content": user_text}]
        problem = ""
        for _ in range(3):
            response = await self.provider.complete(system=system, messages=messages, tools=[tool], model=self.model)
            for key in usage:
                usage[key] += response.usage.get(key, 0)
            messages.append({"role": "assistant", "content": response.content})
            calls = response.tool_uses
            if not calls:
                problem = f"no {tool['name']} call"
                messages.append({"role": "user", "content": f"Please respond by calling {tool['name']}."})
                continue
            try:
                return model_cls.model_validate(calls[0].get("input") or {})
            except ValidationError as error:
                problem = str(error)[:600]
                messages.append({"role": "user", "content": [
                    {"type": "tool_result", "tool_use_id": c["id"], "is_error": True,
                     "content": f"Invalid: {problem}. Call {tool['name']} again."} for c in calls]})
        raise LLMError(f"The Orchestrator could not produce a valid response ({problem})")

    def _context(self, ws: str) -> dict:
        workspace = self.db.one("SELECT * FROM workspaces WHERE id = ?", (ws,))
        history = []
        for r in self.db.query("SELECT command, result, status FROM runs WHERE workspace_id = ? AND status "
                               "!= 'planning' ORDER BY created_at DESC, rowid DESC LIMIT 4", (ws,)):
            summary = json.loads(r["result"])["summary"] if r["result"] else None
            history.append({"command": r["command"], "status": r["status"], "summary": (summary or "")[:900]})
        return {"workspace": workspace, "recent_history": history[::-1],
                "events": self.db.query("SELECT id, name, category FROM events WHERE workspace_id = ?", (ws,)),
                "pending_approvals": self.db.query(
                    "SELECT summary, tool FROM approvals WHERE workspace_id = ? AND status = 'pending'", (ws,))}

    async def _plan(self, run, usage) -> Plan:
        emit(self.db, run["id"], "run.planning")
        agents = "\n".join(f"- {a.key}: {a.responsibilities} Tools: {', '.join(a.tools)}" for a in AGENTS.values())
        text = f"Organiser request: {run['command']}\n\nContext (JSON):\n{dumps(self._context(run['workspace_id']))}"
        return await self._structured_call(PLANNER_PROMPT.format(agents=agents), text, PLAN_TOOL, Plan, usage)

    async def _run_tasks(self, run, tasks: list[PlannedTask], outputs: dict, usage) -> dict:
        """Execute the task graph. A task starts as soon as all of its dependencies have finished."""
        run_id = run["id"]
        outputs = dict(outputs)
        ids = {t.key: new_id("task") for t in tasks}
        for t in tasks:
            status = "waiting" if t.depends_on else "assigned"
            self.db.insert("agent_tasks", id=ids[t.key], run_id=run_id, task_key=t.key, agent=t.agent,
                           instruction=t.instruction, depends_on=dumps(t.depends_on), status=status,
                           created_at=now_iso())
            emit(self.db, run_id, "task.assigned", task_id=ids[t.key], key=t.key, agent=t.agent,
                 instruction=t.instruction, depends_on=t.depends_on, status=status)

        pending = {t.key: t for t in tasks}
        running: dict[asyncio.Task, str] = {}
        while pending or running:
            for key, task in list(pending.items()):
                if all(d in outputs for d in task.depends_on):
                    del pending[key]
                    running[asyncio.create_task(self._run_one(run, task, ids[key], outputs, usage))] = key
            done, _ = await asyncio.wait(running, return_when=asyncio.FIRST_COMPLETED)
            for finished in done:
                outputs[running.pop(finished)] = finished.result()
        return outputs

    async def _run_one(self, run, task: PlannedTask, task_id: str, outputs: dict, usage) -> dict:
        run_id, agent = run["id"], AGENTS[task.agent]

        def on_event(kind, **data):
            emit(self.db, run_id, kind, task_id=task_id, key=task.key, agent=agent.key, **data)

        def close(status, output=None, error=None):
            self.db.execute("UPDATE agent_tasks SET status = ?, output = ?, error = ?, finished_at = ? WHERE id = ?",
                            (status, dumps(output) if output else None, error, now_iso(), task_id))
            return {"agent": agent.key, "status": status, "output": output, "error": error}

        blocked = [d for d in task.depends_on if outputs[d]["status"] != "completed"]
        if blocked:
            message = f"Skipped because task(s) {', '.join(blocked)} did not complete"
            on_event("task.failed", error=message)
            return close("failed", error=message)

        for dep in task.depends_on:
            on_event("handoff", from_agent=outputs[dep]["agent"], to_agent=agent.key, from_key=dep)
        context = {
            "organiser_request": run["command"],
            "workspace": self.db.one("SELECT * FROM workspaces WHERE id = ?", (run["workspace_id"],)),
            "upstream_results": {d: outputs[d] for d in task.depends_on},
        }
        self.db.execute("UPDATE agent_tasks SET status = 'running', input_context = ?, started_at = ? WHERE id = ?",
                        (dumps(context), now_iso(), task_id))
        on_event("task.started")
        try:
            result = await self.runner.run(agent, instruction=task.instruction, context=context,
                                           ws=run["workspace_id"], run_id=run_id, task_id=task_id,
                                           on_event=on_event)
        except LLMError as error:
            on_event("task.failed", error=str(error))
            return close("failed", error=str(error))
        except Exception:
            log.exception("Agent task %s crashed", task_id)
            on_event("task.failed", error="Internal error")
            return close("failed", error="Internal error")
        for key in usage:
            usage[key] += result.usage.get(key, 0)
        needs = self.db.one("SELECT COUNT(*) n FROM approvals WHERE task_id = ? AND status = 'pending'", (task_id,))
        on_event("task.completed", summary=result.report.summary, needs_approval=needs["n"] > 0)
        return close("completed", output=result.report.model_dump())

    async def _synthesise(self, run, plan, outputs, usage, final=False) -> Synthesis:
        emit(self.db, run["id"], "run.synthesizing")
        payload = {"request": run["command"], "objective": plan.objective, "task_results": outputs,
                   "pending_approvals": self.db.query(
                       "SELECT summary, reason FROM approvals WHERE run_id = ? AND status = 'pending'", (run["id"],))}
        note = "\nThis is the final round: leave follow_up_tasks empty." if final else ""
        result = await self._structured_call(SYNTHESIS_PROMPT + note, dumps(payload), SYNTHESIS_TOOL,
                                             Synthesis, usage)
        if final:
            result.follow_up_tasks = []
        return result
