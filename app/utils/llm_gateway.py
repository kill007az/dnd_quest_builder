"""
LLM Gateway V2 — adapter over the llm_gatewayV2 FastAPI service.

The actual gateway is a separate process (port 8100) that fronts seven
providers and exposes:
  - tools=[...]                                  (native tool-use, canonical tool_calls[])
  - response_format={type:json_schema, schema}   (structured output, validated server-side)
  - cache_system=True                            (prompt caching, opt-in)
  - reasoning="off"|"low"|"medium"|"high"        (reasoning budget knob)
  - capability-aware routing across providers

This module is a thin async adapter on top of the V2 client. It preserves the
same public surface the rest of the codebase already uses:
  - LLMGatewayV2.structured_output(...)          (uses response_format)
  - LLMGatewayV2.tool_call_loop(...)             (uses native tool-use)
  - LLMGatewayV2.complete(...)                   (plain completion)
  - ToolDefinition.from_pydantic(...)            (schema → tool envelope)
  - ToolExecutor                                 (name → callable registry)

The V2 client is sync (httpx). We wrap each call in asyncio.to_thread() so the
async pipeline in app/orchestration/pipeline.py continues to work unchanged.
"""

from __future__ import annotations

import asyncio
import json
import time
import uuid
from typing import Any, TypeVar

from pydantic import BaseModel

from ..schemas.trace import ToolCallRecord
from .logging_utils import get_logger
from .v2_client import LLM, get_llm

logger = get_logger(__name__)

T = TypeVar("T", bound=BaseModel)


# ---------------------------------------------------------------------------
# Tool definition — Pydantic schema → V2 tool envelope
# ---------------------------------------------------------------------------

class ToolDefinition(BaseModel):
    """
    Typed wrapper around a V2 tool envelope. Same shape V2 wants on the wire:
    {"name": ..., "description": ..., "input_schema": {...}}.
    """

    name: str
    description: str = ""
    input_schema: dict[str, Any]

    @classmethod
    def from_pydantic(
        cls, name: str, description: str, schema: type[BaseModel]
    ) -> "ToolDefinition":
        """
        Build a ToolDefinition from a Pydantic model.

        V2 pattern: schemas DRIVE tool definitions. Never hand-write the dict.
        """
        raw_schema = schema.model_json_schema()
        if "type" not in raw_schema:
            raw_schema["type"] = "object"
        return cls(name=name, description=description, input_schema=raw_schema)

    def to_v2_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": self.input_schema,
        }


# ---------------------------------------------------------------------------
# Completion result (kept for backward-compat with existing imports)
# ---------------------------------------------------------------------------

class CompletionResult(BaseModel):
    content: str = ""
    tool_calls: list[dict[str, Any]] = []
    stop_reason: str = ""
    usage_input_tokens: int = 0
    usage_output_tokens: int = 0
    cache_read_input_tokens: int = 0
    cache_creation_input_tokens: int = 0
    provider: str = ""
    model: str = ""
    latency_ms: int = 0
    reasoning_applied: bool = False
    tool_call_dialect: str = ""

    @property
    def total_tokens(self) -> int:
        return self.usage_input_tokens + self.usage_output_tokens


# ---------------------------------------------------------------------------
# Gateway adapter
# ---------------------------------------------------------------------------

class LLMGatewayV2:
    """
    Adapter over the V2 FastAPI gateway.

    Constructor args match the prior surface so existing call sites
    (api_key, model, max_tokens) keep working. `api_key` is accepted but
    unused — the actual provider keys live in the gateway's own .env.
    """

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        max_tokens: int = 8192,
        base_url: str | None = None,
        default_provider: str | None = None,
        default_reasoning: str | None = None,
        cache_system: bool = True,
    ) -> None:
        # api_key is intentionally unused — provider auth happens inside V2.
        self._llm: LLM = get_llm(base_url=base_url)
        self.model: str | None = model      # None = let gateway pick per provider
        self.max_tokens = max_tokens
        self.default_provider = default_provider
        self.default_reasoning = default_reasoning
        self.cache_system = cache_system

    # ------------------------------------------------------------------
    # Internal: sync→async wrapper for the V2 client's chat()
    # ------------------------------------------------------------------

    async def _chat(
        self,
        *,
        messages: list[dict[str, Any]],
        system: Any = None,
        tools: list[dict[str, Any]] | None = None,
        tool_choice: Any = None,
        response_format: dict[str, Any] | None = None,
        cache_system: bool | None = None,
        reasoning: str | None = None,
        provider: str | None = None,
        model: str | None = None,
        max_tokens: int | None = None,
        temperature: float = 0.7,
    ) -> dict[str, Any]:
        """One thin call into the sync V2 client, hopped onto a thread."""
        kwargs = {
            "messages": messages,
            "system": system,
            "tools": tools,
            "tool_choice": tool_choice,
            "response_format": response_format,
            "cache_system": cache_system if cache_system is not None else self.cache_system,
            "reasoning": reasoning if reasoning is not None else self.default_reasoning,
            "provider": provider if provider is not None else self.default_provider,
            "model": model if model is not None else self.model,
            "max_tokens": max_tokens or self.max_tokens,
            "temperature": temperature,
        }
        # Drop Nones — V2 client also drops them, but this keeps logs clean.
        kwargs = {k: v for k, v in kwargs.items() if v is not None}

        return await asyncio.to_thread(self._llm.chat, **kwargs)

    # ------------------------------------------------------------------
    # Structured output — V2 response_format pattern
    # ------------------------------------------------------------------

    async def structured_output(
        self,
        messages: list[dict[str, Any]],
        system: str,
        output_schema: type[T],
        tool_name: str = "structured_output",
        tool_description: str = "Return the structured output conforming to the schema.",
        temperature: float = 0.7,
        max_tokens: int | None = None,
        provider: str | None = None,
        reasoning: str | None = None,
    ) -> T:
        """
        Force a typed Pydantic output via V2's response_format=json_schema.

        V2 validates the model's output against the schema server-side and
        performs ONE corrective retry before returning. On success the
        validated dict arrives in result["parsed"]; we wrap it back into the
        Pydantic model for the rest of the codebase.

        `tool_name` and `tool_description` are kept on the signature for
        backward compatibility with existing call sites; they're used as the
        response_format `name` / `description` so per-call telemetry still
        identifies which structured output was requested.
        """
        schema_dict = output_schema.model_json_schema()
        if "type" not in schema_dict:
            schema_dict["type"] = "object"

        response_format = {
            "type": "json_schema",
            "schema": schema_dict,
            "name": tool_name,
            "strict": True,
        }

        start = time.monotonic()
        result = await self._chat(
            messages=messages,
            system=system,
            response_format=response_format,
            temperature=temperature,
            max_tokens=max_tokens,
            provider=provider,
            reasoning=reasoning,
        )
        duration_ms = (time.monotonic() - start) * 1000

        parsed = result.get("parsed")
        if parsed is None:
            # V2 normally 503s when validation fails repeatedly; this is the
            # belt-and-braces case where the gateway returned 200 with no
            # parsed payload (e.g. provider returned text only).
            raise ValueError(
                f"V2 gateway returned no parsed output for schema '{tool_name}'. "
                f"provider={result.get('provider')} model={result.get('model')} "
                f"text={(result.get('text') or '')[:200]!r}"
            )

        logger.debug(
            "structured_output [%s] %.0fms | provider=%s model=%s "
            "in=%d out=%d cache_r=%d cache_w=%d reasoning=%s",
            tool_name,
            duration_ms,
            result.get("provider"),
            result.get("model"),
            result.get("input_tokens", 0),
            result.get("output_tokens", 0),
            result.get("cache_read_input_tokens", 0),
            result.get("cache_creation_input_tokens", 0),
            result.get("reasoning_applied"),
        )

        return output_schema.model_validate(parsed)

    # ------------------------------------------------------------------
    # Native tool-calling loop — V2 canonical tool_calls[]
    # ------------------------------------------------------------------

    async def tool_call_loop(
        self,
        messages: list[dict[str, Any]],
        system: str,
        tools: list[ToolDefinition],
        tool_executor: "ToolExecutor",
        max_iterations: int = 10,
        provider: str | None = None,
        reasoning: str | None = None,
        parallel_tools: bool = True,
    ) -> tuple[list[dict[str, Any]], list[ToolCallRecord]]:
        """
        ReACT-style multi-turn loop using V2's native tool-use.

        At each turn:
          1. Send messages + tools, get back canonical tool_calls[].
          2. If no tool_calls, we're done.
          3. Otherwise dispatch each tool (in parallel if parallel_tools=True)
             via tool_executor.
          4. Echo the assistant turn back (with provider_meta — required for
             Gemini's thoughtSignature) and append role="tool" results.
          5. Loop.

        Returns: (final_messages, tool_call_records).
        """
        call_records: list[ToolCallRecord] = []
        current_messages = list(messages)
        v2_tools = [t.to_v2_dict() for t in tools]

        for iteration in range(max_iterations):
            result = await self._chat(
                messages=current_messages,
                system=system,
                tools=v2_tools,
                tool_choice="auto",
                provider=provider,
                reasoning=reasoning,
            )

            text = result.get("text") or ""
            tool_calls = result.get("tool_calls") or []
            stop_reason = result.get("stop_reason")

            # Echo the assistant turn (including provider_meta on tool_calls,
            # which Gemini requires to stay byte-identical on the next turn).
            current_messages.append({
                "role": "assistant",
                "content": text,
                **({"tool_calls": tool_calls} if tool_calls else {}),
            })

            if not tool_calls:
                logger.debug(
                    "tool_call_loop done at iteration %d (stop=%s)",
                    iteration, stop_reason,
                )
                break

            # Dispatch (parallel or sequential)
            tool_results = await self._dispatch_tool_calls(
                tool_calls, tool_executor, call_records, parallel=parallel_tools
            )
            current_messages.extend(tool_results)

        return current_messages, call_records

    async def _dispatch_tool_calls(
        self,
        tool_calls: list[dict[str, Any]],
        executor: "ToolExecutor",
        records: list[ToolCallRecord],
        parallel: bool,
    ) -> list[dict[str, Any]]:
        async def run_one(tc: dict[str, Any]) -> dict[str, Any]:
            call_id = str(uuid.uuid4())[:8]
            t_start = time.monotonic()
            try:
                output = await executor.execute(
                    tc["name"], tc.get("arguments") or {}
                )
                output_str = (
                    output if isinstance(output, str)
                    else json.dumps(output, default=str)
                )
                success, error_msg = True, None
            except Exception as exc:
                output_str = f"ERROR: {exc}"
                success, error_msg = False, str(exc)
                logger.error("Tool %s failed: %s", tc["name"], exc)

            records.append(ToolCallRecord(
                call_id=call_id,
                tool_name=tc["name"],
                input_summary=str(tc.get("arguments"))[:200],
                raw_input=tc.get("arguments") or {},
                output_summary=output_str[:200],
                success=success,
                error_message=error_msg,
                duration_ms=(time.monotonic() - t_start) * 1000,
            ))

            # V2 expects role="tool" with tool_call_id + tool_name
            return {
                "role": "tool",
                "tool_call_id": tc["id"],
                "tool_name": tc["name"],
                "content": output_str,
            }

        if parallel and len(tool_calls) > 1:
            async with asyncio.TaskGroup() as tg:
                tasks = [tg.create_task(run_one(tc)) for tc in tool_calls]
            return [t.result() for t in tasks]
        # Sequential fallback
        return [await run_one(tc) for tc in tool_calls]

    # ------------------------------------------------------------------
    # Plain completion — used for narrative/freeform stages
    # ------------------------------------------------------------------

    async def complete(
        self,
        messages: list[dict[str, Any]],
        system: str,
        temperature: float = 0.7,
        max_tokens: int | None = None,
        provider: str | None = None,
        reasoning: str | None = None,
    ) -> CompletionResult:
        result = await self._chat(
            messages=messages,
            system=system,
            temperature=temperature,
            max_tokens=max_tokens,
            provider=provider,
            reasoning=reasoning,
        )
        return CompletionResult(
            content=result.get("text") or "",
            tool_calls=result.get("tool_calls") or [],
            stop_reason=result.get("stop_reason") or "",
            usage_input_tokens=result.get("input_tokens", 0),
            usage_output_tokens=result.get("output_tokens", 0),
            cache_read_input_tokens=result.get("cache_read_input_tokens", 0),
            cache_creation_input_tokens=result.get("cache_creation_input_tokens", 0),
            provider=result.get("provider") or "",
            model=result.get("model") or "",
            latency_ms=result.get("latency_ms", 0),
            reasoning_applied=bool(result.get("reasoning_applied")),
            tool_call_dialect=result.get("tool_call_dialect") or "",
        )

    # ------------------------------------------------------------------
    # Capability lookup — for diagnostic UIs
    # ------------------------------------------------------------------

    async def capabilities(self) -> dict[str, Any]:
        """Forwards to /v1/capabilities on the gateway."""
        return await asyncio.to_thread(self._llm.capabilities)


# ---------------------------------------------------------------------------
# Tool executor protocol — name → callable registry
# ---------------------------------------------------------------------------

class ToolExecutor:
    """Registry + dispatcher for tools called from the ReACT loop."""

    def __init__(self) -> None:
        self._registry: dict[str, Any] = {}

    def register(self, name: str, fn: Any) -> None:
        self._registry[name] = fn

    async def execute(self, name: str, args: dict[str, Any]) -> Any:
        if name not in self._registry:
            raise ValueError(
                f"Unknown tool: {name}. Registered: {list(self._registry)}"
            )
        fn = self._registry[name]
        if asyncio.iscoroutinefunction(fn):
            return await fn(**args)
        return fn(**args)
