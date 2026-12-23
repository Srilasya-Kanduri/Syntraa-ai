"""Human approval. This is the ONLY code that calls a write tool's handler."""
from __future__ import annotations

import json

from ..agents.registry import AGENTS
from ..db.database import Database, dumps, now_iso
from ..tools.base import ToolError
from ..tools.executor import validate_args
from .history import emit

ACTOR = "demo-organiser"       # no authentication in this local version


class ApprovalError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def decide(db: Database, approval_id: str, decision: str, modified: dict | None = None) -> dict:
    row = db.one("SELECT * FROM approvals WHERE id = ?", (approval_id,))
    if not row:
        raise ApprovalError("Approval not found", 404)
    if decision not in ("approve", "reject", "modify"):
        raise ApprovalError("decision must be approve, reject or modify")
    if decision == "modify" and not modified:
        raise ApprovalError("modify requires 'arguments'")

    tool = AGENTS[row["agent"]].tools[row["tool"]]
    ws = row["workspace_id"]
    if decision == "modify":                       # a typo must not use up the proposal
        try:
            validate_args(tool, modified)
        except ToolError as error:
            raise ApprovalError(str(error)) from None

    # Atomic claim: only one request can ever move an approval out of 'pending'.
    claimed = db.execute("UPDATE approvals SET status = ?, decided_by = ?, decided_at = ? "
                         "WHERE id = ? AND status = 'pending'",
                         ("rejected" if decision == "reject" else "executing", ACTOR, now_iso(), approval_id))
    if not claimed:
        raise ApprovalError("This proposal has already been decided", 409)

    if decision == "reject":
        _finish(db, row, "rejected", {"message": "Rejected by organiser. Nothing was changed."})
    else:
        try:
            arguments = modified if decision == "modify" else json.loads(row["arguments"])
            args = validate_args(tool, arguments)
            with db.transaction() as tx:
                summary = tool.preview(tx, ws, args)      # re-validate against CURRENT data
                result = tool.handler(tx, ws, args)
                if decision == "modify":
                    tx.execute("UPDATE approvals SET original_arguments = arguments, arguments = ?, summary = ? "
                               "WHERE id = ?", (dumps(args.model_dump()), summary, approval_id))
            _finish(db, row, "executed", result)
        except ToolError as error:
            if decision == "modify":               # the edit was bad: keep the original proposal open
                db.execute("UPDATE approvals SET status = 'pending', decided_by = NULL, decided_at = NULL "
                           "WHERE id = ?", (approval_id,))
                raise ApprovalError(str(error)) from None
            _finish(db, row, "failed", {"error": str(error), "message": "Nothing was changed."})
        except Exception:
            _finish(db, row, "failed", {"error": "Internal failure", "message": "Nothing was changed."})
            raise
    return db.one("SELECT * FROM approvals WHERE id = ?", (approval_id,))


def _finish(db: Database, row: dict, status: str, outcome: dict) -> None:
    db.execute("UPDATE approvals SET status = ?, outcome = ? WHERE id = ?", (status, dumps(outcome), row["id"]))
    db.insert("audit_log", workspace_id=row["workspace_id"], actor=ACTOR, action=f"approval.{status}",
              detail=dumps({"approval_id": row["id"], "tool": row["tool"], "outcome": outcome}),
              created_at=now_iso())
    if row["run_id"]:
        emit(db, row["run_id"], "approval.decided", approval_id=row["id"], status=status, outcome=outcome)
