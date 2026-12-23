"""Run the six demo workflows against the REAL Claude API and record what actually happened.

Usage (from the project root, after setting your key in .env):
    python scripts/live_check.py
Uses a temporary database, so your demo data is not touched. Costs API credits.
"""
import asyncio
import sys
import tempfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from syntra.config import load_settings                      # noqa: E402
from syntra.db.database import Database                      # noqa: E402
from syntra.db.seed import seed                              # noqa: E402
from syntra.llm.base import factory                          # noqa: E402
from syntra.orchestrator.orchestrator import Orchestrator    # noqa: E402
from syntra.services import approvals                        # noqa: E402
from syntra.services.history import run_detail               # noqa: E402

# (test name, workspace, command or list of follow-on commands, agents that must take part)
WORKFLOWS = [
    ("1 Registration", "srk", "Find all teams with incomplete registrations in SRK Hackathon.", {"registration"}),
    ("2 Venue allocation", "kreya", "Find suitable venues for all KREYA competitions.", {"venue"}),
    ("3 Scheduling", "srk", "Prepare a presentation schedule for SRK Hackathon and check judge availability.",
     {"scheduling"}),
    ("4 Multi-agent", "kreya", "Prepare a schedule for KREYA, check venue availability, identify conflicts, "
     "and draft participant announcements.", {"scheduling", "venue", "communication"}),
    ("5 Approval", "kreya", ["Recommend a venue for the Solo Dance Competition. Do not change anything yet.",
                              "Allocate the proposed venue to the selected event."], {"venue"}),
    ("6 Readiness", "technova", "Give me a readiness report for TECHNOVA.", {"monitoring"}),
]


def snapshot(db):
    return (db.query("SELECT * FROM events ORDER BY id"), db.query("SELECT * FROM announcements ORDER BY id"),
            db.query("SELECT id, status FROM teams ORDER BY id"),
            db.query("SELECT id, status FROM registrations ORDER BY id"))


async def main(provider=None, report_path=ROOT / "docs" / "LIVE_TEST_RESULTS.md") -> bool:
    settings = load_settings()
    provider = provider or factory(settings)
    if provider is None:
        print("No ANTHROPIC_API_KEY set. Add it to .env first.")
        return False
    with tempfile.TemporaryDirectory() as folder:
        lines = [f"# Live test results\n\nRun {datetime.now():%Y-%m-%d %H:%M} with `{settings.model}`.\n"]
        all_passed = True
        for name, ws, command, required in WORKFLOWS:
            print(f"Running test {name} ...", flush=True)
            db = Database(Path(folder) / f"test{name[0]}.db")     # fresh data for every test
            seed(db)
            orchestrator = Orchestrator(db, provider, settings)
            before = snapshot(db)
            commands = [command] if isinstance(command, str) else command
            for text in commands:
                run_id = orchestrator.create_run(ws, text)
                await orchestrator.execute(run_id)
            detail = run_detail(db, run_id)
            run = detail["run"]
            agents = {t["agent"] for t in detail["tasks"]}
            checks = {
                "run finished without errors": run["status"] == "completed",
                f"used {', '.join(sorted(required))}": required <= agents,
                "tools were called": bool(detail["tool_calls"]),
                "no data changed before approval": snapshot(db) == before,
            }
            if name.startswith("5"):
                pending = [a for a in detail["approvals"] if a["status"] == "pending"]
                checks["a proposal was created"] = bool(pending)
                if pending:
                    done = approvals.decide(db, pending[0]["id"], "approve")
                    checks["approval executed and persisted"] = done["status"] == "executed" and snapshot(db) != before
            passed = all(checks.values())
            all_passed &= passed
            lines.append(f"\n## {name}: {'PASS' if passed else 'FAIL'}\n\nCommand: {' -> '.join(commands)}\n")
            lines += [f"- [{'x' if ok else ' '}] {label}" for label, ok in checks.items()]
            lines.append(f"- Agents: {', '.join(sorted(agents)) or 'none'}")
            lines.append(f"- Tools: {', '.join(c['tool'] for c in detail['tool_calls']) or 'none'}")
            lines.append(f"- Proposals: {len(detail['approvals'])}")
            lines.append(f"- Result: {(run['result'] or {}).get('summary') or run['error']}")
            print("  PASS" if passed else f"  FAIL: {[k for k, v in checks.items() if not v]} {run['error'] or ''}")
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\nWritten to {report_path}")
    return all_passed


if __name__ == "__main__":
    sys.exit(0 if asyncio.run(main()) else 1)
