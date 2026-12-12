"""Gemini support for OpenUltron (added by the OpenUltron-Gemini launcher).

The API key is read from the environment at call time. It is loaded by
ultron_desktop.load_env() from ~/.openjarvis/cloud-keys.env, where the user
enters it themselves. The key is never logged, printed, or stored here.
Original project: OpenUltron (Apache-2.0), built on Stanford OpenJarvis.
"""

from __future__ import annotations

import os
from typing import Any

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
DEFAULT_GEMINI_MODEL = "gemini-2.5-flash"


def gemini_config(env: dict[str, str] | None = None) -> tuple[str, str] | None:
    """Return (api_key, model) or None when no key is configured."""
    source = os.environ if env is None else env
    key = (source.get("GEMINI_API_KEY") or "").strip()
    if not key:
        return None
    model = (source.get("GEMINI_MODEL") or "").strip() or DEFAULT_GEMINI_MODEL
    return key, model


def gemini_headers(api_key: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}


def build_gemini_body(
    model: str,
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]] | None = None,
    stream: bool = False,
    max_tokens: int = 700,
) -> dict[str, Any]:
    """OpenAI-compatible chat body. No reasoning_effort: Gemini rejects 'none'."""
    body: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "max_tokens": max_tokens,
    }
    if tools:
        body["tools"] = tools
    if stream:
        body["stream"] = True
    return body
