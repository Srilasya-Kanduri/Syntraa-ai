"""The only path by which an agent can touch data.

For every call: check the agent owns the tool -> validate arguments -> run it (reads) or
create an approval request (writes). Write handlers are never called from here.
"""
from __future__ import annotations

import logging
import sqlite3
from dataclasses import dataclass

from pydantic import ValidationError

from ..db.database import Database, dumps, new_id, now_iso
from .base import Tool, ToolError

log = logging.getLogger("syntra.tools")


@dataclass
class ToolOutcome:
    status: str                  # ok | error | pending_approval
    result: dict
    approval: dict | None = None


def validate_args(tool: Tool, arguments: dict):
    try:
        return tool.args.model_validate(arguments)
    except ValidationError as error:
        problems = "; ".join(f"{'.'.join(map(str, e['loc'])) or 'arguments'}: {e['msg']}" for e in error.errors()[:6])
        raise ToolError(f"Invalid arguments: {problems}") from None


class ToolExecutor:
    def __init__(self, db: Database):
        self.db = db

    def execute(self, agent, tool_name: str, arguments: dict, *, ws: str, run_id: str, task_id: str) -> ToolOutcome:
        try:
            tool = agent.tools.get(tool_name)
            if tool is None:
                raise ToolError(f"{agent.name} is not permitted to use '{tool_name}'")
            args = validate_args(tool, arguments)
            if tool.is_write:
                outcome = self._propose(agent, tool, args, ws, run_id, task_id)
            else:
                outcome = ToolOutcome("ok", tool.handler(self.db, ws, args))
        except ToolError as error:
            outcome = ToolOutcome("error", {"error": str(error)})
        except Exception:                       # never report success for a crashed tool
            log.exception("Tool %s crashed", tool_name)
            outcome = ToolOutcome("error", {"error": "Internal tool failure. The operation did not happen."})
        self.db.insert("tool_calls", id=new_id("call"), run_id=run_id, task_id=task_id, agent=agent.key,
                       tool=tool_name, arguments=dumps(arguments), result=dumps(outcome.result),
                       status=outcome.status, created_at=now_iso())
        return outcome

    def _propose(self, agent, tool, args, ws, run_id, task_id) -> ToolOutcome:
        summary = tool.preview(self.db, ws, args)           # validates, changes nothing
        arguments = dumps(args.model_dump())
        approval = {"id": new_id("apr"), "tool": tool.name, "agent": agent.key, "summary": summary,
                    "reason": args.reason}
        try:
            self.db.insert("approvals", workspace_id=ws, run_id=run_id, task_id=task_id, arguments=arguments,
                           status="pending", created_at=now_iso(), **approval)
        except sqlite3.IntegrityError:
            raise ToolError("An identical proposal is already waiting for approval") from None
        return ToolOutcome("pending_approval", {
            "status": "PENDING_APPROVAL", "approval_id": approval["id"], "proposed": summary,
            "note": "Nothing has been changed. A human must approve this before it executes."}, approval)
