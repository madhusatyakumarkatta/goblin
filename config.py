"""Configuration and lightweight .env loader (no extra dependency required)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def load_dotenv(env_path: Path | None = None, override: bool = False) -> None:
    """Load key=value pairs from .env into os.environ."""
    path = env_path or Path(__file__).resolve().parent / ".env"
    if not path.is_file():
        return

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        if key and (override or key not in os.environ):
            os.environ[key] = value


@dataclass(frozen=True)
class Settings:
    llm_provider: str
    nvidia_api_key: str
    nvidia_base_url: str
    nvidia_model: str
    gemini_api_key: str
    gemini_model: str
    openai_api_key: str
    openai_model: str
    ollama_host: str
    ollama_model: str
    firecrawl_api_key: str
    github_token: str
    user_agent: str
    request_timeout: float
    max_chars: int


from urllib.parse import urlparse


def _validate_api_base_url(url: str, name: str) -> str:
    cleaned = url.strip()
    parsed = urlparse(cleaned)
    host = (parsed.hostname or "").lower()
    is_loopback = host in ("127.0.0.1", "localhost", "::1")
    if parsed.scheme == "https" and host:
        return cleaned
    if parsed.scheme == "http" and is_loopback:
        return cleaned
    raise ValueError(f"{name} must use https:// (or http:// on localhost), got: {cleaned!r}")


def _bounded_float(raw: str, default: float, min_val: float, max_val: float) -> float:
    try:
        val = float(raw)
    except ValueError:
        return default
    return max(min_val, min(max_val, val))


def _bounded_int(raw: str, default: int, min_val: int, max_val: int) -> int:
    try:
        val = int(raw)
    except ValueError:
        return default
    return max(min_val, min(max_val, val))


def get_settings(provider_override: str | None = None) -> Settings:
    load_dotenv()

    nvidia_key = os.getenv("NVIDIA_API_KEY", "").strip()
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    openai_key = os.getenv("OPENAI_API_KEY", "").strip()
    ollama_host = _validate_api_base_url(
        os.getenv("OLLAMA_HOST", "http://127.0.0.1:11434"), "OLLAMA_HOST"
    )
    ollama_model = os.getenv("OLLAMA_MODEL", "llama3.2").strip()
    firecrawl_key = os.getenv("FIRECRAWL_API_KEY", "").strip()
    github_token = os.getenv("GITHUB_TOKEN", "").strip()
    nvidia_base_url = _validate_api_base_url(
        os.getenv("NVIDIA_BASE_URL", "https://integrate.api.nvidia.com/v1"), "NVIDIA_BASE_URL"
    )

    provider = (provider_override or os.getenv("LLM_PROVIDER", "auto")).strip().lower()
    if provider == "auto":
        if nvidia_key:
            provider = "nvidia"
        elif gemini_key:
            provider = "gemini"
        elif openai_key:
            provider = "openai"
        else:
            provider = "none"

    return Settings(
        llm_provider=provider,
        nvidia_api_key=nvidia_key,
        nvidia_base_url=nvidia_base_url,
        nvidia_model=os.getenv("NVIDIA_MODEL", "qwen/qwen4-35b-a3b").strip(),
        gemini_api_key=gemini_key,
        gemini_model=os.getenv("GEMINI_MODEL", "gemini-flash-latest").strip(),
        openai_api_key=openai_key,
        openai_model=os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip(),
        ollama_host=ollama_host,
        ollama_model=ollama_model,
        firecrawl_api_key=firecrawl_key,
        github_token=github_token,
        user_agent=os.getenv(
            "SCRAPER_USER_AGENT",
            "GoblinScraperBot/0.1 (+https://github.com/example/goblin)",
        ).strip(),
        request_timeout=_bounded_float(os.getenv("SCRAPER_TIMEOUT", "15"), 15.0, 1.0, 120.0),
        max_chars=_bounded_int(os.getenv("SCRAPER_MAX_CHARS", "12000"), 12000, 500, 100000),
    )
