"""
Minimal V2-client adapter for the prototype.

Same V2 principles as the main app, but stripped to ONE method
(`structured_output`) since the prototype's sole task is a single
schema-validated generation.

The V2 client itself is sync (httpx); we hop onto a worker thread so the
build_campaign() async surface stays clean.
"""

from __future__ import annotations

import asyncio
import copy
import logging
import os
import random
import sys
from pathlib import Path
from typing import Any, TypeVar

import httpx
from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)

log = logging.getLogger("prototype.gateway")


# ---------------------------------------------------------------------------
# Exponential backoff for transient gateway/provider errors
# ---------------------------------------------------------------------------
# 429 = rate-limited (Gemini's free tier hits this readily)
# 502/503/504 = V2 gateway exhausted provider list / upstream hiccup
# 500 = upstream provider 5xx mapped to gateway 500

_RETRYABLE_STATUSES = {429, 500, 502, 503, 504}
_MAX_ATTEMPTS = 5
_BASE_DELAY = 1.5
_MAX_DELAY = 30.0


async def _chat_with_backoff(llm, **kwargs) -> dict[str, Any]:
    """Wrap a sync llm.chat() in to_thread + exponential backoff."""
    last: Exception | None = None
    for attempt in range(1, _MAX_ATTEMPTS + 1):
        try:
            return await asyncio.to_thread(llm.chat, **kwargs)
        except httpx.HTTPStatusError as exc:
            code = exc.response.status_code if exc.response is not None else None
            if code not in _RETRYABLE_STATUSES or attempt == _MAX_ATTEMPTS:
                raise
            last = exc
        except httpx.RequestError as exc:
            if attempt == _MAX_ATTEMPTS:
                raise
            last = exc

        # Exponential backoff with jitter
        delay = min(_BASE_DELAY * (2 ** (attempt - 1)), _MAX_DELAY)
        delay += random.uniform(0, delay * 0.3)
        body = ""
        if isinstance(last, httpx.HTTPStatusError) and last.response is not None:
            try:
                body = last.response.text[:120]
            except Exception:
                pass
        log.warning(
            "V2 chat failed attempt %d/%d (HTTP %s) — backing off %.1fs. body=%s",
            attempt, _MAX_ATTEMPTS,
            last.response.status_code if isinstance(last, httpx.HTTPStatusError) and last.response else "?",
            delay, body,
        )
        await asyncio.sleep(delay)

    raise RuntimeError("unreachable")


# ---------------------------------------------------------------------------
# Schema flattener for V2 / Gemini compatibility
# ---------------------------------------------------------------------------
# Gemini's responseSchema is a subset of OpenAPI 3.0 — no $ref, no $defs,
# no $schema, no additionalProperties, no title, no const. Pydantic emits
# all of these for nested models, so we inline + strip BEFORE sending.
# This is independent of the gateway's own cleaning (which is per-provider);
# making the payload portable here means the same schema works for any
# capability-aware failover target.

_STRIP_KEYS = {
    "$schema", "$defs", "additionalProperties", "title", "default",
    # Gemini's responseSchema is a subset of OpenAPI 3.0 and rejects these:
    "pattern",            # regex constraint — silent INVALID_ARGUMENT on Gemini
    "examples", "example",
    "const",
    # Pydantic v2 metadata that no provider needs:
    "discriminator",
}


def _flatten_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """Inline $defs/$ref and strip non-OpenAPI-3.0 fields.

    Subtle: 'title' is both a JSON-Schema metadata key AND a possible FIELD
    name (e.g. CampaignBlueprint.title). The walker tracks `keys_are_fields`
    so it only strips metadata keys at schema-node levels, never at field-
    name levels (i.e. inside the value of 'properties').
    """
    defs = schema.get("$defs", {}) or {}

    def _walk(node: Any, keys_are_fields: bool = False) -> Any:
        if isinstance(node, dict):
            # Resolve $ref by inlining the referenced definition
            if "$ref" in node and len(node) == 1:
                ref = node["$ref"]
                if isinstance(ref, str) and ref.startswith("#/$defs/"):
                    name = ref.rsplit("/", 1)[-1]
                    target = defs.get(name)
                    if target is not None:
                        return _walk(copy.deepcopy(target))
                return {}
            # Collapse anyOf=[X, {"type":"null"}] into nullable X
            if not keys_are_fields and "anyOf" in node and isinstance(node["anyOf"], list):
                variants = [_walk(v) for v in node["anyOf"]]
                non_null = [v for v in variants if v.get("type") != "null"]
                if len(non_null) == 1:
                    flat = non_null[0]
                    rest = {k: _walk(v) for k, v in node.items()
                            if k not in {"anyOf"} | _STRIP_KEYS}
                    rest.update(flat)
                    return rest
                node = {**node, "anyOf": non_null}

            out: dict[str, Any] = {}
            for k, v in node.items():
                # Only strip metadata at schema-node levels — never at the
                # field-name level inside `properties`.
                if not keys_are_fields and k in _STRIP_KEYS:
                    continue
                # Recursing INTO 'properties' means the next dict's keys are
                # field names; everything else is metadata.
                child_keys_are_fields = (k == "properties")
                out[k] = _walk(v, keys_are_fields=child_keys_are_fields)
            return out
        if isinstance(node, list):
            return [_walk(x) for x in node]
        return node

    flat = _walk(schema)
    if isinstance(flat, dict) and "type" not in flat and "properties" in flat:
        flat["type"] = "object"
    return flat


# ---------------------------------------------------------------------------
# Path injection so `from client import LLM` resolves the V2 SDK
# (same trick agent5.py uses — see material/agent5.py:50)
# ---------------------------------------------------------------------------

def _resolve_gateway_path() -> Path:
    explicit = os.environ.get("LLM_GATEWAY_V2_PATH")
    if explicit:
        p = Path(explicit).resolve()
        if not p.exists():
            raise FileNotFoundError(f"LLM_GATEWAY_V2_PATH={p} does not exist")
        return p
    project_root = Path(__file__).resolve().parent.parent
    candidate = project_root / "material" / "llm_gatewayV2"
    if not candidate.exists():
        raise FileNotFoundError(
            f"Could not find llm_gatewayV2 at {candidate}. "
            f"Set LLM_GATEWAY_V2_PATH to override."
        )
    return candidate


_path = _resolve_gateway_path()
if str(_path) not in sys.path:
    sys.path.insert(0, str(_path))

from client import LLM  # noqa: E402


# ---------------------------------------------------------------------------
# Gateway
# ---------------------------------------------------------------------------

class PrototypeGateway:
    """One method, one purpose: extract a typed Pydantic model from the LLM."""

    def __init__(
        self,
        base_url: str | None = None,
        provider: str | None = None,
        model: str | None = None,
        max_tokens: int = 6000,
        cache_system: bool = True,
        reasoning: str | None = None,
    ) -> None:
        self._llm = LLM(
            base_url=base_url or os.environ.get(
                "LLM_GATEWAY_V2_URL", "http://localhost:8100"
            )
        )
        # Provider selection:
        #   - PROTOTYPE_PROVIDER env  -> hard pin
        #   - DEFAULT_PROVIDER env    -> hard pin
        #   - otherwise "gemini"      -> Gemini (free tier, generous quota)
        #
        # Pinned Gemini works for build_quest because:
        #   - Quest output schema is small (~10 fields, no nested models),
        #     so the responseSchema-OpenAPI-3.0-subset constraints don't bite.
        #   - The flattener (_flatten_schema) strips $ref / pattern / title
        #     metadata so Gemini accepts the schema cleanly.
        #   - The backoff loop (_chat_with_backoff) retries 429s with jitter
        #     so free-tier rate limits resolve themselves.
        self.provider = (
            provider
            or os.environ.get("PROTOTYPE_PROVIDER")
            or os.environ.get("DEFAULT_PROVIDER")
            or "gemini"
        )
        self.model = model
        # max_tokens caps the OUTPUT budget. Groq's free tier (llama-3.3-70b)
        # checks TPM against this number, not actual usage, so values >~6000
        # bust the whole per-minute bucket in one request. 6000 leaves room
        # for a full blueprint with reasoning trace + self-checks.
        self.max_tokens = max_tokens
        self.cache_system = cache_system
        # reasoning default is None: with capability-aware routing, asking
        # for reasoning skips providers that don't support it (Ollama, base
        # Llama, etc.). The schema validator does most of the structural
        # work, so reasoning is opt-in via env or constructor.
        self.reasoning = reasoning

    async def structured_output(
        self,
        system: str,
        user_message: str,
        output_schema: type[T],
        tool_name: str = "return_campaign_blueprint",
        tool_description: str = "Return the complete campaign blueprint.",
        prior_messages: list[dict] | None = None,
    ) -> T:
        """
        Force structured output via V2's response_format=json_schema.

        V2 validates the output against the schema server-side and does one
        corrective retry before returning. On success, result["parsed"] holds
        the validated dict — we wrap it back into the Pydantic model.
        """
        raw_schema = output_schema.model_json_schema()
        schema_dict = _flatten_schema(raw_schema)

        response_format = {
            "type": "json_schema",
            "schema": schema_dict,
            "name": tool_name,
            "strict": True,
        }

        messages = list(prior_messages or [])
        messages.append({"role": "user", "content": user_message})

        kwargs = {
            "messages": messages,
            "system": system,
            "response_format": response_format,
            "cache_system": self.cache_system,
            "reasoning": self.reasoning,
            "provider": self.provider,
            "model": self.model,
            "max_tokens": self.max_tokens,
            "temperature": 0.7,
        }
        kwargs = {k: v for k, v in kwargs.items() if v is not None}

        # Sync V2 client → thread + exponential backoff on retryable HTTP codes.
        # Surface the upstream response body verbatim on final failure so a
        # 502/503 isn't an opaque error.
        try:
            result = await _chat_with_backoff(self._llm, **kwargs)
        except httpx.HTTPStatusError as exc:
            body = ""
            try:
                body = exc.response.text[:500]
            except Exception:
                pass
            raise RuntimeError(
                f"V2 gateway returned HTTP {exc.response.status_code} "
                f"(provider={self.provider!r}, schema={tool_name!r}) "
                f"after {_MAX_ATTEMPTS} attempts. Body: {body}"
            ) from exc

        parsed = result.get("parsed")
        if parsed is None:
            raise ValueError(
                f"V2 gateway returned no parsed output. "
                f"provider={result.get('provider')} model={result.get('model')} "
                f"stop_reason={result.get('stop_reason')} "
                f"text={(result.get('text') or '')[:200]!r}"
            )

        return output_schema.model_validate(parsed)
