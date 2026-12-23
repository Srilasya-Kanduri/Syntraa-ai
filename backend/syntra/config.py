"""Backend configuration. Every setting comes from environment variables / .env.

The Anthropic API key is read here and nowhere else; it is never sent to the browser.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]
PLACEHOLDER_KEY = "paste-your-key-here"


@dataclass
class Settings:
    api_key: str = ""
    provider: str = "anthropic"
    model: str = "claude-sonnet-5-6"
    orchestrator_model: str = ""          # optional override; falls back to `model`
    base_url: str = "https://api.anthropic.com"
    effort: str = ""                      # "", low, medium, high
    max_tokens: int = 8000                # includes the model's thinking tokens
    timeout_seconds: float = 120.0
    max_retries: int = 3
    max_agent_turns: int = 10
    db_path: Path = field(default_factory=lambda: PROJECT_ROOT / "data" / "syntra.db")
    host: str = "127.0.0.1"
    port: int = 8000

    @property
    def llm_configured(self) -> bool:
        return bool(self.api_key) and self.api_key != PLACEHOLDER_KEY


def load_settings() -> Settings:
    load_dotenv(PROJECT_ROOT / ".env", encoding="utf-8-sig")  # -sig: tolerate Notepad's BOM
    env = os.environ.get
    defaults = Settings()
    return Settings(
        api_key=env("ANTHROPIC_API_KEY", "").strip(),
        provider=env("LLM_PROVIDER", "") or defaults.provider,
        model=env("SYNTRA_MODEL", "") or defaults.model,
        orchestrator_model=env("SYNTRA_ORCHESTRATOR_MODEL", ""),
        base_url=(env("ANTHROPIC_BASE_URL", "") or defaults.base_url).rstrip("/"),
        effort=env("SYNTRA_EFFORT", ""),
        max_tokens=int(env("SYNTRA_MAX_TOKENS", "") or defaults.max_tokens),
        timeout_seconds=float(env("SYNTRA_TIMEOUT_SECONDS", "") or defaults.timeout_seconds),
        max_retries=int(env("SYNTRA_MAX_RETRIES", "") or defaults.max_retries),
        max_agent_turns=int(env("SYNTRA_MAX_AGENT_TURNS", "") or defaults.max_agent_turns),
        db_path=Path(env("SYNTRA_DB_PATH", "") or defaults.db_path),
        host=env("SYNTRA_HOST", "") or defaults.host,
        port=int(env("SYNTRA_PORT", "") or defaults.port),
    )
