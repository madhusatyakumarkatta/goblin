"""Minimal REST adapters for Gemini, OpenAI, and local Ollama (JSON responses)."""

from __future__ import annotations

import json
import re
from typing import Any

import httpx

from config import Settings


def _extract_json_object(raw: str) -> dict[str, Any]:
    """Parse a JSON object from model output, tolerating <think> tags and code fences."""
    cleaned = re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL | re.IGNORECASE).strip()
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, flags=re.DOTALL)
    if fenced:
        cleaned = fenced.group(1)
    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start == -1 or end <= start:
            raise ValueError(f"Model did not return valid JSON:\n{raw}")
        parsed = json.loads(cleaned[start : end + 1])

    if not isinstance(parsed, dict):
        raise ValueError(f"Expected a JSON object from model, got {type(parsed).__name__}")
    return parsed


def list_nvidia_models(settings: Settings, limit: int = 40) -> list[str]:
    """Query the NVIDIA NIM OpenAI-compatible /models endpoint."""
    if not settings.nvidia_api_key:
        raise RuntimeError("NVIDIA_API_KEY is missing. Add it to .env first.")
    endpoint = f"{settings.nvidia_base_url.rstrip('/')}/models"
    with httpx.Client(timeout=30.0) as client:
        resp = client.get(
            endpoint,
            headers={"Authorization": f"Bearer {settings.nvidia_api_key}"},
        )
        resp.raise_for_status()
        data = resp.json()
    ids = sorted(str(item["id"]) for item in data.get("data", []) if "id" in item)
    return ids[:limit]


def call_llm_json(settings: Settings, system_prompt: str, user_prompt: str) -> dict[str, Any]:
    """Send a system + user prompt to the configured LLM and return a parsed JSON object."""
    provider = settings.llm_provider

    if provider == "nvidia":
        if not settings.nvidia_api_key:
            raise RuntimeError("NVIDIA_API_KEY is missing. Add it to .env or pass --provider none.")
        endpoint = f"{settings.nvidia_base_url.rstrip('/')}/chat/completions"
        # Omit response_format because some NIM models reject json_object mode;
        # _extract_json_object strips <think> blocks and markdown fences safely.
        body = {
            "model": settings.nvidia_model,
            "temperature": 0.1,
            "max_tokens": 4096,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        with httpx.Client(timeout=120.0) as client:
            resp = client.post(
                endpoint,
                headers={
                    "Authorization": f"Bearer {settings.nvidia_api_key}",
                    "Content-Type": "application/json",
                },
                json=body,
            )
            resp.raise_for_status()
            data = resp.json()
        choice = (data.get("choices") or [{}])[0]
        message = choice.get("message") or {}
        text = message.get("content")
        if not isinstance(text, str) or not text.strip():
            reason = choice.get("finish_reason") or "unknown"
            raise RuntimeError(
                f"NVIDIA model {settings.nvidia_model!r} returned empty content (finish_reason={reason}). "
                "Try a non-reasoning or faster model via /model (e.g. qwen/qwen4-35b-a3b)."
            )
        return _extract_json_object(text)

    if provider == "gemini":
        if not settings.gemini_api_key:
            raise RuntimeError("GEMINI_API_KEY is missing. Add it to .env or pass --provider none.")
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{settings.gemini_model}:generateContent"
        )
        body = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {
                "temperature": 0.1,
                "responseMimeType": "application/json",
            },
        }
        with httpx.Client(timeout=60.0) as client:
            resp = client.post(
                url,
                headers={
                    "x-goog-api-key": settings.gemini_api_key,
                    "Content-Type": "application/json",
                },
                json=body,
            )
            resp.raise_for_status()
            data = resp.json()
        text = data["candidates"][0]["content"]["parts"][0]["text"]
        return _extract_json_object(text)

    if provider == "openai":
        if not settings.openai_api_key:
            raise RuntimeError("OPENAI_API_KEY is missing. Add it to .env or pass --provider none.")
        body = {
            "model": settings.openai_model,
            "temperature": 0.1,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        with httpx.Client(timeout=60.0) as client:
            resp = client.post(
                "https://api.openai.com/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {settings.openai_api_key}",
                    "Content-Type": "application/json",
                },
                json=body,
            )
            resp.raise_for_status()
            data = resp.json()
        text = data["choices"][0]["message"]["content"]
        return _extract_json_object(text)

    if provider == "ollama":
        body = {
            "model": settings.ollama_model,
            "stream": False,
            "format": "json",
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        endpoint = f"{settings.ollama_host.rstrip('/')}/api/chat"
        with httpx.Client(timeout=120.0) as client:
            resp = client.post(endpoint, json=body)
            resp.raise_for_status()
            data = resp.json()
        text = data["message"]["content"]
        return _extract_json_object(text)

    raise ValueError(
        f"Unsupported LLM provider: {provider!r} (choose: nvidia, gemini, openai, ollama, none)"
    )
