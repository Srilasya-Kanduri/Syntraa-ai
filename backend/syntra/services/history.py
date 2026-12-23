"""Execution events and history. The Orchestration Theatre renders only what is written here."""
from __future__ import annotations

import json

from ..db.database import Database, dumps, now_iso

JSON_COLUMNS = ("plan", "result", "depends_on", "input_context", "output", "arguments",
                "original_arguments", "outcome", "data", "detail", "equipment")


def emit(db: Database, run_id: str, type: str, /, **data) -> None:
    db.insert("run_events", run_id=run_id, type=type, data=dumps(data), created_at=now_iso())


def decode(row: dict) -> dict:
    for column in JSON_COLUMNS:
        if isinstance(row.get(column), str):
            try:
                row[column] = json.loads(row[column])
            except json.JSONDecodeError:
                pass
    return row


def events_after(db: Database, run_id: str, seq: int) -> list[dict]:
    return [decode(r) for r in db.query("SELECT * FROM run_events WHERE run_id = ? AND seq > ? ORDER BY seq",
                                        (run_id, seq))]


def run_detail(db: Database, run_id: str) -> dict | None:
    run = db.one("SELECT * FROM runs WHERE id = ?", (run_id,))
    if not run:
        return None
    fetch = lambda sql: [decode(r) for r in db.query(sql, (run_id,))]
    return {"run": decode(run),
            "tasks": fetch("SELECT * FROM agent_tasks WHERE run_id = ? ORDER BY created_at, rowid"),
            "tool_calls": fetch("SELECT * FROM tool_calls WHERE run_id = ? ORDER BY rowid"),
            "approvals": fetch("SELECT * FROM approvals WHERE run_id = ? ORDER BY rowid")}


def recover_interrupted(db: Database) -> None:
    """After a restart nothing is still running; say so instead of showing a spinner forever."""
    for run in db.query("SELECT id FROM runs WHERE status IN ('planning','running')"):
        db.execute("UPDATE agent_tasks SET status = 'failed', error = 'Server restarted' "
                   "WHERE run_id = ? AND status IN ('assigned','running','waiting')", (run["id"],))
        db.execute("UPDATE runs SET status = 'failed', error = 'Server restarted during execution', "
                   "finished_at = ? WHERE id = ?", (now_iso(), run["id"]))
        emit(db, run["id"], "run.failed", error="Server restarted during execution")
    db.execute("UPDATE approvals SET status = 'failed', outcome = ? WHERE status = 'executing'",
               (dumps({"error": "Server restarted; the transaction was not committed or its result is unknown. "
                                "Check the data before proposing again."}),))
