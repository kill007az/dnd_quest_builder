"""
Shared bootstrap for the llm_gatewayV2 client.

The V2 gateway is a separate FastAPI service (default http://localhost:8100)
that fronts seven free providers (Ollama, Gemini, NVIDIA NIM, Groq, Cerebras,
OpenRouter, GitHub Models). Its Python SDK lives in
`material/llm_gatewayV2/client.py` and ships as a single `LLM` class.

This module:
  1. Adds material/llm_gatewayV2 to sys.path (same trick agent5.py uses)
  2. Re-exports `LLM` for the rest of the codebase to import
  3. Exposes a `get_llm()` singleton

If the gateway folder moves, override with env var:
  LLM_GATEWAY_V2_PATH=/abs/path/to/llm_gatewayV2
"""

from __future__ import annotations

import os
import sys
from pathlib import Path


def _resolve_gateway_path() -> Path:
    explicit = os.environ.get("LLM_GATEWAY_V2_PATH")
    if explicit:
        p = Path(explicit).resolve()
        if not p.exists():
            raise FileNotFoundError(f"LLM_GATEWAY_V2_PATH={p} does not exist")
        return p

    # Default: <project_root>/material/llm_gatewayV2
    project_root = Path(__file__).resolve().parent.parent.parent
    candidate = project_root / "material" / "llm_gatewayV2"
    if candidate.exists():
        return candidate

    raise FileNotFoundError(
        f"Could not locate llm_gatewayV2 at {candidate}. "
        f"Set LLM_GATEWAY_V2_PATH to override."
    )


_gateway_path = _resolve_gateway_path()
if str(_gateway_path) not in sys.path:
    sys.path.insert(0, str(_gateway_path))

# Imported AFTER the path injection above — this is intentional.
from client import LLM  # noqa: E402,F401  (re-exported)


_singleton: LLM | None = None


def get_llm(base_url: str | None = None, timeout: float = 600.0) -> LLM:
    """
    Return the process-wide LLM client.

    The V2 client itself is cheap (just an httpx wrapper) — the singleton is
    for consistency, not performance. Pass base_url to override the default
    http://localhost:8100.
    """
    global _singleton
    if _singleton is None or base_url is not None:
        _singleton = LLM(base_url=base_url or os.environ.get(
            "LLM_GATEWAY_V2_URL", "http://localhost:8100"
        ), timeout=timeout)
    return _singleton


__all__ = ["LLM", "get_llm"]
