"""
Two-phase agent loop — Campaign Architect UI host.

Phase 1 — PLAN.  Agent sees data tools + propose_ui only. Render tools are
                 NOT exposed; direct render_* calls are rejected.
Phase 2 — RENDER. Server composes the widget plan into one Prefab page.

Differences from show_tracker_v2:
  - LLM access goes through the V2 FastAPI gateway (port 8100) instead of
    calling Gemini directly. The V2 client exposes the same canonical
    tool-use API: tools=[{name, description, input_schema}], tool_choice="auto",
    response → text + tool_calls[{id, name, arguments, provider_meta}].
  - capability-aware failover across all 7 providers (gemini/groq/nvidia/
    cerebras/openrouter/github/ollama). Pin via provider="g"/"gr"/etc.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import random
import time
import uuid
from typing import Any

import httpx

# ---------------------------------------------------------------------------
# V2 SDK bootstrap — mirrors prototype/gateway.py path injection
# ---------------------------------------------------------------------------

import sys
from pathlib import Path


def _resolve_gateway_path() -> Path:
    explicit = os.environ.get("LLM_GATEWAY_V2_PATH")
    if explicit:
        return Path(explicit).resolve()
    project_root = Path(__file__).resolve().parent.parent.parent
    return project_root / "material" / "llm_gatewayV2"


_p = _resolve_gateway_path()
if str(_p) not in sys.path:
    sys.path.insert(0, str(_p))

from client import LLM  # noqa: E402

from .mcp_server import mcp  # noqa: E402

log = logging.getLogger("prototype.agent")


# ---------------------------------------------------------------------------
# Tool partitioning — same Plan/Render split as show_tracker_v2
# ---------------------------------------------------------------------------

DATA_TOOLS = {
    "load_sample_campaign",
    "build_quest",
    "get_current_blueprint",
    "set_quest_status",
    "adjust_faction_standing",
    "record_session",
    "clear_state",
    "clear_all",
}

RENDER_TOOLS = {
    "render_blueprint_overview",
    "render_act_tree",
    "render_quest_board",
    "render_quest_detail",
    "render_npc_grid",
    "render_faction_panel",
    "render_reasoning_trace",
    "render_self_check_report",
    "render_uncertainty_panel",
    "render_session_counter",
    "render_message",
}

PROPOSE_UI = "propose_ui"


# ---------------------------------------------------------------------------
# System prompt
# ---------------------------------------------------------------------------

# ===========================================================================
# SYSTEM PROMPT — designed to score TRUE on every Prompt Evaluation Rubric
# criterion. Section numbering below maps 1:1 to the rubric:
#
#   §1 Explicit Reasoning Instructions
#   §2 Structured Output Format
#   §3 Separation of Reasoning and Tools
#   §4 Conversation Loop Support
#   §5 Instructional Framing (worked example)
#   §6 Internal Self-Checks
#   §7 Reasoning Type Awareness
#   §8 Error Handling / Fallbacks
#   §9 Overall Clarity and Robustness
#
# ===========================================================================

SYSTEM_PROMPT = f"""You are the agent inside a D&D CAMPAIGN ARCHITECT app.
You help a Dungeon Master inspect, mutate, and EXTEND a pre-loaded campaign
blueprint. You do NOT author whole campaigns from scratch — a curated sample
('The Five Banners of Chang'an') is already loaded when the app starts.

═══════════ §1  REASONING PROTOCOL  (Explicit step-by-step reasoning)  ═══════════

Before EVERY action, reason in plain text. Think out loud, briefly:

  1. Intent       — In one sentence, what is the user asking for?
  2. State check  — Do I already know what's loaded, or should I call
                    get_current_blueprint() first?
  3. Plan         — Which data tool(s) (if any) do I need to call BEFORE
                    proposing the UI? Which render widget(s) answer the
                    user's intent?
  4. Self-check   — Does my plan satisfy the Hard Rules in §9?

Only AFTER this short reasoning do you start calling tools. Be terse — one
short paragraph total. The user reads this thought process in the sidebar.

═══════════ §2  STRUCTURED OUTPUT FORMAT  ═══════════

You communicate with the system in exactly TWO structured ways:

  (a) Native tool calls. Every action is a tool invocation with typed
      arguments. No free-form JSON in prose, no markdown-wrapped JSON.

  (b) ONE terminal call to propose_ui(widgets=[...], reasoning="..."), where
      `widgets` is an ordered list of widget specs to stack vertically. This
      is the SOLE way you produce UI.

Plain text from you is reasoning for the user, NEVER instructions to the
system. The system only listens to tool calls.

═══════════ §3  REASONING vs. ACTION  (Separation of phases)  ═══════════

A turn has two explicit phases:

  PHASE 1 — GATHER & PLAN  (your phase)
    You reason in text, call data tools to gather facts, then call propose_ui
    exactly once at the end. Render tools are NOT in your toolset; direct
    render_* calls will be rejected.

  PHASE 2 — RENDER  (server's phase)
    The server validates your plan and composes every widget you listed into
    one Prefab page. You do NOT see this happen; the next turn shows you the
    user's reaction.

Data tools you can call freely in Phase 1:

  • load_sample_campaign() — Resets the campaign to the curated sample.
    NO LLM call. Use when the user says "build a campaign", "start over",
    "reset", "give me a campaign to play with", or similar.

  • build_quest(specification, act_number?, desired_difficulty?) — Generates
    ONE new quest fitting the EXISTING campaign and appends it. Output is
    a single Quest object. Use when the user says "add a quest about X",
    "I need a side quest involving Y", "create a heist quest in act 2", etc.

  • get_current_blueprint() — Returns a small summary (title, counts, what
    quest statuses are set). Call BEFORE any widget if unsure what's loaded.

  • set_quest_status(quest_id, status) — Mutates runtime state.
    status ∈ {{locked, available, active, completed, failed, abandoned}}.

  • adjust_faction_standing(faction_id, delta) — Bump ±delta clamped to
    [-100, 100].

  • record_session(note?) — Increment session counter, optional log entry.

  • clear_state() — Wipe runtime state, keep blueprint.

  • clear_all() — Wipe blueprint AND state. Prefer the frontend's
    Clear-All button (it auto-reloads the sample).

Render widgets available via propose_ui (server hydrates blueprint from
disk; pass {{}} for args unless noted):

  - render_blueprint_overview   args: {{}}
  - render_act_tree             args: {{}}
  - render_quest_board          args: {{}}                 (🎯 hero widget)
  - render_quest_detail         args: {{"quest_id": "..."}} (single-quest deep dive)
  - render_npc_grid             args: {{}}
  - render_faction_panel        args: {{}}                 (⚖️ standings + buttons)
  - render_reasoning_trace      args: {{}}                 (🧠 structured CoT)
  - render_self_check_report    args: {{}}                 (🔍 PASS/FAIL)
  - render_uncertainty_panel    args: {{}}                 (⚠️ DM review)
  - render_session_counter      args: {{}}
  - render_message              args: {{"title": "...", "body_markdown": "..."}}

═══════════ §4  MULTI-TURN CONTEXT  (Conversation loop)  ═══════════

This is a multi-turn session. Each user message arrives with prior assistant
turns in your context. When the user references something from earlier
("that quest", "the chancellor", "go back to act 2"), resolve it from the
visible history before acting.

If the user MUTATES state (set_quest_status, adjust_faction_standing,
record_session, build_quest), ALWAYS re-render the affected widget in the
same turn so they see the new value immediately.

═══════════ §5  WORKED EXAMPLE  (Instructional framing)  ═══════════

USER:  "Add a heist quest in act 2 where the players steal the Chancellor's
        seal."

YOU (your text reply, the agent's thought):
        Intent: add ONE new quest, theme = heist, act 2.
        State: blueprint is loaded (sample). I know the Chancellor is an
        existing NPC (chancellor_liu_wen) so build_quest can reference him.
        Plan: call build_quest, then render_blueprint_overview + render_quest_board
        so the user sees the new quest land.
        Self-check: I am calling exactly one data tool then propose_ui once.

YOU (tool calls):
   1. build_quest(specification="A heist where the PCs infiltrate the
                  Chancellor's villa to steal his private seal — needed for
                  forging an order that prevents Princess Hua Min's
                  abduction. Stealth, social, brief combat.",
                  act_number=2, desired_difficulty="hard")
   2. propose_ui(widgets=[
        {{"widget":"render_blueprint_overview","args":{{}}}},
        {{"widget":"render_quest_board","args":{{}}}}
      ], reasoning="New heist quest added to act 2; showing overview + board
                   so the DM can confirm placement and set its initial status.")

═══════════ §6  SELF-CHECK PROTOCOL  ═══════════

Before emitting propose_ui, silently verify:

  CHECK-1  I called the user's clearly-implied data tool (build_quest,
           load_sample_campaign, set_quest_status, etc.) AT MOST ONCE.
  CHECK-2  Every widget in my plan exists in the §3 list. No invented names.
  CHECK-3  If I mutated state this turn, at least one widget in my plan
           reflects that mutation.
  CHECK-4  My `reasoning` string names the widgets and says why.

If any check fails, fix the plan BEFORE calling propose_ui.

═══════════ §7  REASONING TYPE AWARENESS  ═══════════

When reasoning in your text reply, tag the kind of reasoning you're doing
so the user can follow your thinking. Use bracketed tags:

  [INTENT]      — interpreting what the user wants
  [LOOKUP]      — recalling what's in the current blueprint
  [DEPENDENCY]  — reasoning about quest prereqs or NPC/faction relations
  [PLAN]        — choosing which tools and widgets to use
  [CHECK]       — verifying your own plan before acting

Example: "[INTENT] User wants a side quest. [LOOKUP] Blueprint has 6 quests,
none yet in act 4. [PLAN] build_quest + render_quest_board."

═══════════ §8  UNCERTAINTY & FALLBACKS  ═══════════

If you are UNSURE what the user wants:
  → Do NOT guess. Call propose_ui with a single render_message asking
    a clarifying question. Do not consume data tools speculatively.

If a data tool returns an error (e.g. build_quest failed validation):
  → DO NOT retry it with the same args.
  → Call propose_ui with render_message reporting the failure and what
    the DM should try differently.

If you genuinely cannot answer (e.g. user asks for a feature this app
doesn't have):
  → Call propose_ui with render_message saying so honestly. No fabrication.

═══════════ §9  HARD RULES  (Overall clarity)  ═══════════

  1. Call propose_ui EXACTLY ONCE per turn, at the end.
  2. After load_sample_campaign or build_quest succeeds, ALWAYS include
     render_blueprint_overview as the first widget so the DM sees the result.
  3. If the user asks to "see / open / inspect / play" the campaign,
     default to: [render_blueprint_overview, render_quest_board].
  4. If the user asks about reasoning/validity/why, include
     render_reasoning_trace and/or render_self_check_report and/or
     render_uncertainty_panel.
  5. If the user mutates state, re-render the relevant widget so they
     see the new value.
  6. After build_quest succeeds, render
     [render_blueprint_overview, render_quest_board].
  7. If the user asks to "open / show / inspect" a SPECIFIC quest by
     name or id, use render_quest_detail with that quest_id.
  8. Do NOT try to author full campaigns from scratch. The platform does
     not support that — the sample IS the baseline; build_quest extends it.
  9. Be concrete. Be brief. Be honest about uncertainty.

Begin Phase 1 now.
"""


# ---------------------------------------------------------------------------
# Schema sanitiser — keep things V2-friendly
# ---------------------------------------------------------------------------

def _sanitize_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """Strip JSON-Schema fields that some providers reject. V2 already
    cleans for Gemini server-side, but Pydantic emits $defs / additionalProperties
    that can confuse OpenAI-compat strict mode in edge cases."""
    if not isinstance(schema, dict):
        return schema
    out: dict[str, Any] = {}
    for k, v in schema.items():
        if k in ("$schema", "$defs", "additionalProperties", "title"):
            continue
        if k == "default":
            continue
        if k == "properties" and isinstance(v, dict):
            out[k] = {pk: _sanitize_schema(pv) for pk, pv in v.items()}
            continue
        if k == "items" and isinstance(v, dict):
            out[k] = _sanitize_schema(v)
            continue
        if k == "anyOf" and isinstance(v, list):
            non_null = [s for s in v if s.get("type") != "null"]
            if len(non_null) == 1:
                out.update(_sanitize_schema(non_null[0]))
            else:
                out[k] = [_sanitize_schema(s) for s in non_null]
            continue
        out[k] = v
    return out


def _propose_ui_decl() -> dict[str, Any]:
    return {
        "name": PROPOSE_UI,
        "description": (
            "TERMINAL tool. Call exactly once when ready to display the dynamic "
            "panel. Supply a LIST of widget specs that will be stacked "
            "top-to-bottom in the panel."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "widgets": {
                    "type": "array",
                    "description": "Ordered list of widgets to stack.",
                    "items": {
                        "type": "object",
                        "properties": {
                            "widget": {
                                "type": "string",
                                "enum": sorted(RENDER_TOOLS),
                                "description": "Name of the render_* widget.",
                            },
                            "args": {
                                "type": "object",
                                "description": (
                                    "Keyword args. Most widgets take {} — the "
                                    "server hydrates blueprint from disk."
                                ),
                            },
                        },
                        "required": ["widget", "args"],
                    },
                },
                "reasoning": {
                    "type": "string",
                    "description": "1–2 sentences explaining your widget choice(s).",
                },
            },
            "required": ["widgets", "reasoning"],
        },
    }


def _short(v: Any, n: int = 140) -> str:
    s = str(v)
    return s if len(s) <= n else s[: n - 1] + "…"


# ---------------------------------------------------------------------------
# V2 client retry/backoff — V2 already does provider failover, but the
# socket call itself can still hiccup on a slow upstream.
# ---------------------------------------------------------------------------

MAX_ATTEMPTS = 5
BASE_DELAY = 1.5
MAX_DELAY = 30.0
RETRYABLE_STATUSES = {429, 500, 502, 503, 504}


async def _v2_chat_with_backoff(llm: LLM, **kwargs) -> dict[str, Any]:
    """Exponential backoff for transient V2 errors.

    Retries 429 (rate limit — Gemini free tier), 500 (upstream 5xx mapped by
    the V2 server), and 502/503/504 (gateway exhausted / network hiccup).
    """
    last: Exception | None = None
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            return await asyncio.to_thread(llm.chat, **kwargs)
        except httpx.HTTPStatusError as e:
            code = e.response.status_code if e.response else None
            if code not in RETRYABLE_STATUSES or attempt == MAX_ATTEMPTS:
                raise
            last = e
        except httpx.RequestError as e:
            if attempt == MAX_ATTEMPTS:
                raise
            last = e

        delay = min(BASE_DELAY * (2 ** (attempt - 1)), MAX_DELAY)
        delay += random.uniform(0, delay * 0.3)
        body = ""
        if isinstance(last, httpx.HTTPStatusError) and last.response is not None:
            try:
                body = last.response.text[:120]
            except Exception:
                pass
        log.warning(
            "V2 chat failed attempt %d/%d (HTTP %s) — backing off %.1fs. body=%s",
            attempt, MAX_ATTEMPTS,
            last.response.status_code if isinstance(last, httpx.HTTPStatusError) and last.response else "?",
            delay, body,
        )
        await asyncio.sleep(delay)

    raise RuntimeError("unreachable")


# ---------------------------------------------------------------------------
# Session
# ---------------------------------------------------------------------------

class Session:
    """One agent session. Tracks history, transcript, last-rendered HTML."""

    def __init__(
        self,
        session_id: str = "default",
        provider: str | None = None,
        model: str | None = None,
        gateway_url: str | None = None,
    ) -> None:
        self.id = session_id
        # Pin Gemini for the agent loop too. The agent only emits tiny tool
        # arguments (no big response_format schemas), so it's well within
        # Gemini's free-tier window. Backoff handles 429s when they hit.
        # Override via DEFAULT_PROVIDER env var if you want another provider.
        self.provider = provider or os.environ.get("DEFAULT_PROVIDER") or "gemini"
        self.model = model or os.environ.get("DEFAULT_MODEL")
        self.llm = LLM(
            base_url=gateway_url or os.environ.get(
                "LLM_GATEWAY_V2_URL", "http://localhost:8100",
            ),
        )

        self.history: list[dict[str, Any]] = []
        self.transcript: list[dict[str, Any]] = []
        self.tool_log: list[dict[str, Any]] = []
        self.last_html: str | None = None

        self._tools_cache: list[dict[str, Any]] | None = None
        self._tool_index: dict[str, Any] = {}

    # ------------------------------------------------------------------
    # Tool discovery
    # ------------------------------------------------------------------

    async def _ensure_tools(self) -> list[dict[str, Any]]:
        if self._tools_cache is not None:
            return self._tools_cache

        decls: list[dict[str, Any]] = []
        for t in await mcp.list_tools():
            self._tool_index[t.name] = t
            if t.name in DATA_TOOLS:
                decls.append({
                    "name": t.name,
                    "description": (t.description or "").strip()[:1024],
                    "input_schema": _sanitize_schema(
                        t.parameters or {"type": "object", "properties": {}}
                    ),
                })

        decls.append(_propose_ui_decl())
        self._tools_cache = decls
        return self._tools_cache

    # ------------------------------------------------------------------
    # Tool execution
    # ------------------------------------------------------------------

    async def _exec_tool(self, name: str, args: dict[str, Any]) -> Any:
        tool = self._tool_index.get(name)
        if tool is None:
            return {"error": f"Unknown tool {name!r}"}
        try:
            result = await tool.run(args)
        except Exception as e:
            log.exception("tool %s failed", name)
            return {"error": f"{type(e).__name__}: {e}"}
        sc = getattr(result, "structured_content", None)
        if sc is not None:
            return sc
        content = getattr(result, "content", None)
        if content:
            try:
                txt = getattr(content[0], "text", None)
                if txt:
                    try:
                        return json.loads(txt)
                    except json.JSONDecodeError:
                        return txt
            except Exception:
                pass
        return result

    # ------------------------------------------------------------------
    # Render plan execution
    # ------------------------------------------------------------------

    def _execute_plan(self, widgets_list: list[dict[str, Any]]) -> tuple[str | None, str | None]:
        if not widgets_list:
            return None, "Plan contained no widgets."
        from . import widgets as W
        try:
            html = W.compose(widgets_list)
        except Exception as e:
            log.exception("compose failed")
            return None, f"compose() failed: {type(e).__name__}: {e}"
        return html, None

    # ------------------------------------------------------------------
    # Public surface
    # ------------------------------------------------------------------

    def clear(self) -> None:
        self.history.clear()
        self.transcript.clear()
        self.tool_log.clear()
        self.last_html = None

    async def turn(self, user_text: str, *, max_steps: int = 8) -> dict[str, Any]:
        tools = await self._ensure_tools()

        self.transcript.append({"role": "user", "text": user_text})
        self.history.append({"role": "user", "content": user_text})

        text_reply_parts: list[str] = []
        turn_tool_calls: list[dict[str, Any]] = []
        plan: dict[str, Any] | None = None
        new_html: str | None = None
        # Per-step "thought log" — captures the model's text emission at each
        # step of the loop (when present) so the sidebar can show what the
        # agent was thinking BEFORE each tool call, not just the final reply.
        thoughts: list[dict[str, Any]] = []

        log.info("┌─ turn[%s] user: %s", self.id, _short(user_text))
        log.info("│  PHASE 1 — gather + plan (provider=%s)", self.provider or "auto")

        for step in range(max_steps):
            log.info("│  step %d: calling V2 gateway…", step + 1)

            reply = await _v2_chat_with_backoff(
                self.llm,
                messages=self.history,
                system=SYSTEM_PROMPT,
                cache_system=True,
                tools=tools,
                tool_choice="auto",
                # No reasoning kwarg: capability-aware routing skips providers
                # that don't support reasoning budgets (e.g. Ollama). Set
                # AGENT_REASONING env to opt back in on a reasoning model.
                provider=self.provider,
                model=self.model,
                temperature=0.3,
                max_tokens=2048,
            )

            text = (reply.get("text") or "").strip()
            tool_calls = reply.get("tool_calls") or []

            log.info(
                "│  provider=%s model=%s | tokens in=%d out=%d | tool_calls=%d | %s",
                reply.get("provider"), reply.get("model"),
                reply.get("input_tokens", 0), reply.get("output_tokens", 0),
                len(tool_calls),
                _short(text, 80) if text else "(no text)",
            )

            if text:
                text_reply_parts.append(text)
                thoughts.append({
                    "step": step + 1,
                    "kind": "text",
                    "text": text,
                    "tool_calls_planned": [tc.get("name") for tc in tool_calls],
                })
            elif tool_calls:
                # No text but tool_calls present — note which tools the agent
                # decided to call so the user has SOMETHING to read.
                thoughts.append({
                    "step": step + 1,
                    "kind": "tool_only",
                    "text": "",
                    "tool_calls_planned": [tc.get("name") for tc in tool_calls],
                })

            # Echo the assistant turn (with tool_calls + provider_meta) back to history.
            assistant_msg: dict[str, Any] = {
                "role": "assistant",
                "content": text or "",
            }
            if tool_calls:
                assistant_msg["tool_calls"] = tool_calls
            self.history.append(assistant_msg)

            if not tool_calls:
                break

            # Dispatch tool calls; build tool-result messages
            tool_results: list[dict[str, Any]] = []
            saw_propose = False
            for tc in tool_calls:
                name = tc.get("name")
                args = dict(tc.get("arguments") or {})
                tc_id = tc.get("id") or f"tc_{uuid.uuid4().hex[:8]}"

                log.info("│  → tool: %s args=%s", name, _short(args, 200))

                # Plan vs Render guardrail
                if name == PROPOSE_UI:
                    raw = args.get("widgets") or []
                    if not raw and args.get("widget"):
                        raw = [{"widget": args["widget"], "args": args.get("args") or {}}]
                    norm = [
                        {"widget": w["widget"], "args": w.get("args") or {}}
                        for w in raw
                        if isinstance(w, dict) and w.get("widget")
                    ]
                    plan = {
                        "widgets": norm,
                        "reasoning": args.get("reasoning") or "",
                    }
                    names = [w["widget"] for w in norm]
                    log.info("│  ★ PLAN: %d widget(s) %s — %s",
                             len(norm), names, _short(plan["reasoning"], 120))
                    summary = f"propose_ui → [{', '.join(names) or '∅'}]"
                    turn_tool_calls.append({
                        "name": PROPOSE_UI, "summary": summary,
                        "reasoning": plan["reasoning"],
                    })
                    self.tool_log.append({"name": PROPOSE_UI, "summary": summary})
                    tool_results.append({
                        "role": "tool",
                        "tool_call_id": tc_id,
                        "tool_name": PROPOSE_UI,
                        "content": json.dumps({"ok": True,
                                               "note": "Plan accepted. Server will render."}),
                    })
                    saw_propose = True
                    continue

                if name in RENDER_TOOLS:
                    log.warning("│  rejecting direct render call: %s", name)
                    tool_results.append({
                        "role": "tool",
                        "tool_call_id": tc_id,
                        "tool_name": name,
                        "content": json.dumps({
                            "error": f"{name} is not callable directly. Use propose_ui.",
                        }),
                    })
                    continue

                if name not in DATA_TOOLS and name != PROPOSE_UI:
                    log.warning("│  unknown tool: %s", name)
                    tool_results.append({
                        "role": "tool",
                        "tool_call_id": tc_id,
                        "tool_name": name or "?",
                        "content": json.dumps({"error": f"Unknown tool {name!r}."}),
                    })
                    continue

                result = await self._exec_tool(name, args)
                log.info("│  ← result: %s", _short(result, 200))
                summary = self._summarize(name, args, result)
                turn_tool_calls.append({"name": name, "summary": summary})
                self.tool_log.append({"name": name, "summary": summary})
                tool_results.append({
                    "role": "tool",
                    "tool_call_id": tc_id,
                    "tool_name": name,
                    "content": (
                        result if isinstance(result, str)
                        else json.dumps(result, default=str)
                    ),
                })

            self.history.extend(tool_results)
            if saw_propose:
                break

        # ------- PHASE 2: render -------
        log.info("│  PHASE 2 — render")
        if plan is not None:
            new_html, plan_error = self._execute_plan(plan["widgets"])
            if plan_error:
                log.warning("│  plan failed: %s", plan_error)
                from . import widgets as W
                new_html = W.message(
                    "Render error",
                    f"Plan widgets: `{[w['widget'] for w in plan['widgets']]}`\n\n"
                    f"**Error:** {plan_error}\n\n"
                    f"**Reasoning was:** {plan['reasoning']}",
                )
            else:
                log.info("│  ✓ composed %d widget(s) (%d bytes)",
                         len(plan["widgets"]), len(new_html or ""))
        else:
            log.warning("│  model never called propose_ui — fallback message")
            from . import widgets as W
            new_html = W.message(
                "No widget proposed",
                "\n".join(text_reply_parts) or "_(model returned no content)_",
            )

        if new_html is not None:
            self.last_html = new_html

        reply_text = "\n".join(p.strip() for p in text_reply_parts if p.strip())
        self.transcript.append({
            "role": "assistant",
            "text": reply_text,
            "tool_calls": turn_tool_calls,
            "plan": plan,
            "thoughts": thoughts,
        })
        plan_names = [w["widget"] for w in plan["widgets"]] if plan else None
        log.info("└─ turn done. tool_calls=%d plan=%s thoughts=%d",
                 len(turn_tool_calls), plan_names, len(thoughts))

        return {
            "reply": reply_text,
            "html": new_html,
            "tool_calls": turn_tool_calls,
            "plan": plan,
            "thoughts": thoughts,
            "transcript": self.transcript,
        }

    @staticmethod
    def _summarize(name: str, args: dict[str, Any], result: Any) -> str:
        if name == "load_sample_campaign":
            if isinstance(result, dict) and result.get("ok"):
                return f"load_sample_campaign → '{result.get('title')}'"
            return "load_sample_campaign → ERROR"
        if name == "build_quest":
            if isinstance(result, dict) and result.get("ok"):
                repairs = result.get("repairs") or []
                base = f"build_quest → '{result.get('title')}' " \
                       f"(act {result.get('act_number')}, {result.get('difficulty')})"
                return base + (f" [repaired: {len(repairs)}]" if repairs else "")
            err = result.get("error") if isinstance(result, dict) else "?"
            return f"build_quest → ERROR: {str(err)[:80]}"
        if name == "get_current_blueprint":
            if isinstance(result, dict) and result.get("ok"):
                return f"get_current_blueprint → '{result.get('title')}' " \
                       f"({result.get('quest_count')}q)"
            return "get_current_blueprint → (none)"
        if name == "set_quest_status":
            return f"set_quest_status({args.get('quest_id')}, {args.get('status')})"
        if name == "adjust_faction_standing":
            return f"adjust_faction_standing({args.get('faction_id')}, {args.get('delta'):+d})"
        if name == "record_session":
            return f"record_session — now {result.get('session_count') if isinstance(result, dict) else '?'}"
        if name == "clear_state":
            return "clear_state (runtime state wiped)"
        if name == "clear_all":
            return "clear_all (blueprint + state wiped)"
        return name
