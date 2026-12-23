"""Tool definition types shared by all tool modules."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from pydantic import BaseModel, ConfigDict, Field


class ToolError(Exception):
    """An expected failure. The message is returned to the model so it can correct itself."""


class Args(BaseModel):
    """Base for tool arguments. Unknown keys are rejected.

    Note there is deliberately no workspace field anywhere: the workspace is injected by the
    executor, so a model cannot read or change another event's data.
    """
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class NoArgs(Args):
    pass


class WriteArgs(Args):
    reason: str = Field(min_length=5, max_length=500, description="Why this change is justified")


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    args: type[Args]
    handler: Callable[[Any, str, Any], Any]                 # (db, workspace_id, args)
    preview: Callable[[Any, str, Any], str] | None = None   # set only for write tools

    @property
    def is_write(self) -> bool:
        return self.preview is not None

    def schema(self) -> dict:
        """JSON schema in the shape the Claude Messages API expects."""
        schema = self.args.model_json_schema()
        schema.pop("title", None)
        note = " REQUIRES HUMAN APPROVAL: calling this only creates a proposal." if self.is_write else ""
        return {"name": self.name, "description": self.description + note, "input_schema": schema}


def get_row(db, table: str, ws: str, row_id: str) -> dict:
    """Fetch a row and enforce the workspace boundary. `table` is always a code literal."""
    row = db.one(f"SELECT * FROM {table} WHERE id = ? AND workspace_id = ?", (row_id, ws))
    if not row:
        raise ToolError(f"No record '{row_id}' in {table} for this event workspace")
    return row
