"""TEST DOUBLE ONLY. The application never imports this.

ScriptedProvider replaces Claude with a fixed script so tests can check the machinery around
the model (delegation, tools, approvals, events) offline. It says nothing about how well
Claude itself plans; use scripts/live_check.py with a real key for that.
"""
import asyncio
import itertools
import json

from syntra.llm.base import LLMError, LLMProvider, LLMResponse

_ids = itertools.count(1)


def call(name, arguments):
    return {"type": "tool_use", "id": f"toolu_{next(_ids)}", "name": name, "input": arguments}


class ScriptedProvider(LLMProvider):
    """plan: dict for submit_plan.  agents: {agent name: [steps]}; a step is a list of
    (tool, args) tuples, or a function taking earlier tool results and returning such a list."""

    def __init__(self, plan, agents=None, fail_agent=None):
        self.plan, self.agents, self.fail_agent = plan, agents or {}, fail_agent
        self.requests = []

    async def complete(self, *, system, messages, tools, model):
        self.requests.append({"system": system, "messages": json.loads(json.dumps(messages)),
                              "tools": [t["name"] for t in tools]})
        await asyncio.sleep(0.01)          # yield like a real network call would
        names = [t["name"] for t in tools]
        if names == ["submit_plan"]:
            return self._reply([call("submit_plan", self.plan)])
        if names == ["submit_result"]:
            results = json.loads(messages[0]["content"])["task_results"]
            text = " | ".join((r["output"] or {}).get("summary") or r["error"] for r in results.values())
            return self._reply([call("submit_result", {"summary": text})])

        agent = system.split("You are the ")[1].split(" of SYNTRA")[0]
        if agent == self.fail_agent:
            raise LLMError("Simulated provider outage")
        turn = sum(1 for m in messages if m["role"] == "assistant")
        steps = self.agents.get(agent, [])
        if turn < len(steps):
            results = [json.loads(b["content"]) for m in messages if m["role"] == "user"
                       and isinstance(m["content"], list) for b in m["content"]]
            step = steps[turn](results) if callable(steps[turn]) else steps[turn]
            return self._reply([call(n, a) for n, a in step])
        return self._reply([call("submit_report", {"summary": f"{agent} done"})])

    def _reply(self, content):
        return LLMResponse(content, "tool_use", {"input_tokens": 1, "output_tokens": 1})


def plan(*tasks, **extra):
    """plan(("t1", "venue", []), ("t2", "monitoring", ["t1"]))"""
    return {"objective": "test objective", "reasoning_summary": "test plan",
            "selected_agents": [{"agent": a, "reason": "needed"} for _, a, _ in tasks],
            "tasks": [{"key": k, "agent": a, "instruction": f"Do {k} work", "depends_on": d} for k, a, d in tasks],
            **extra}
