"""Settings, read once from the environment (docker compose passes `.env` to this container only)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROVIDERS = ("anthropic", "openai", "compatible")
DEFAULT_URL = {"anthropic": "https://api.anthropic.com/v1", "openai": "https://api.openai.com/v1", "compatible": ""}
# Only Anthropic has a default model: names elsewhere change too often to guess one.
DEFAULT_MODEL = {"anthropic": "claude-opus-5-6", "openai": "", "compatible": ""}


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, "").strip() or default


@dataclass(frozen=True)
class Settings:
    provider: str
    api_key: str = field(repr=False)
    base_url: str
    model: str
    max_requests: int = 20
    timeout: float = 300
    agent_url: str = "http://agent:8090"
    gateway_url: str = "http://web:8081"
    allowed_hosts: tuple[str, ...] = ("localhost", "127.0.0.1", "[::1]")
    samples_dir: Path = ROOT / "samples"
    my_files_dir: Path = ROOT / "my-files"
    static_dir: Path = ROOT / "frontend" / "dist"

    @property
    def missing(self) -> str | None:
        """What still has to be put into `.env` before a run can start."""
        if not self.base_url:
            return "base_url"
        # A local OpenAI-compatible server usually needs no key.
        if not self.api_key and self.provider != "compatible":
            return "api_key"
        if not self.model:
            return "model"
        return None


def load() -> Settings:
    keys = {"anthropic": _env("ANTHROPIC_API_KEY"), "openai": _env("OPENAI_API_KEY"), "compatible": _env("LLM_API_KEY")}
    provider = _env("OUTBOX_PROVIDER").lower()
    if not provider:
        if _env("LLM_BASE_URL"):
            provider = "compatible"
        elif keys["openai"] and not keys["anthropic"]:
            provider = "openai"
        else:
            provider = "anthropic"
    if provider not in PROVIDERS:
        raise SystemExit(f"OUTBOX_PROVIDER must be one of {', '.join(PROVIDERS)} (got {provider!r})")
    urls = {"anthropic": _env("ANTHROPIC_BASE_URL"), "openai": _env("OPENAI_BASE_URL"), "compatible": _env("LLM_BASE_URL")}
    hosts = tuple(h.strip().lower() for h in _env("OUTBOX_ALLOWED_HOSTS").split(",") if h.strip())
    return Settings(
        provider=provider,
        api_key=keys[provider],
        base_url=(urls[provider] or DEFAULT_URL[provider]).rstrip("/"),
        model=_env("OUTBOX_MODEL", DEFAULT_MODEL[provider]),
        max_requests=int(_env("OUTBOX_MAX_REQUESTS", "20")),
        timeout=float(_env("OUTBOX_TIMEOUT", "300")),
        agent_url=_env("OUTBOX_AGENT_URL", "http://agent:8090").rstrip("/"),
        gateway_url=_env("OUTBOX_GATEWAY_URL", "http://web:8081").rstrip("/"),
        allowed_hosts=Settings.allowed_hosts + hosts,
        samples_dir=Path(_env("OUTBOX_SAMPLES_DIR", str(ROOT / "samples"))),
        my_files_dir=Path(_env("OUTBOX_MY_FILES_DIR", str(ROOT / "my-files"))),
        static_dir=Path(_env("OUTBOX_STATIC_DIR", str(ROOT / "frontend" / "dist"))),
    )
