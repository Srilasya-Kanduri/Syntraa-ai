"""Shared fixtures. No test needs an API key or network access."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(Path(__file__).parent))

from syntra.config import Settings          # noqa: E402
from syntra.db.database import Database     # noqa: E402
from syntra.db.seed import seed             # noqa: E402


@pytest.fixture
def db(tmp_path):
    database = Database(tmp_path / "test.db")
    seed(database)
    return database


@pytest.fixture
def settings(tmp_path):
    return Settings(db_path=tmp_path / "test.db")
