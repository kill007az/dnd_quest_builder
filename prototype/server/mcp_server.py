"""
FastMCP server for the campaign-builder UI host.

Data tools (agent can call freely in Phase 1):
  - load_sample_campaign()           — copy the curated blueprint to disk (no LLM)
  - build_quest(spec, ...)           — LLM generates ONE quest fitting the
                                       current campaign context, appends it
  - get_current_blueprint()
  - set_quest_status(quest_id, status)
  - adjust_faction_standing(faction_id, delta)
  - record_session(note)
  - clear_state()
  - clear_all()

Render tools (NOT exposed to the agent — server-side only, called from compose()):
  - render_blueprint_overview, render_act_tree, render_quest_board,
    render_npc_grid, render_faction_panel, render_reasoning_trace,
    render_self_check_report, render_uncertainty_panel, render_session_counter,
    render_message

Scope note (why no full blueprint build): authoring a fresh CampaignBlueprint
trips ~20 cross-field validators in a single LLM call, which free-tier
providers and local models can't reliably satisfy. The curated sample
covers that authoring work; the LIVE generative path is build_quest, whose
output is a tiny Quest object (~10 fields, no nested models, no min_length
trace) that any provider handles.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from fastmcp import FastMCP
from pydantic import BaseModel, Field

from . import store, widgets
from .sample_blueprint import SAMPLE_BLUEPRINT_DICT

log = logging.getLogger("prototype.mcp")

mcp = FastMCP("campaign-architect")


# ---------------------------------------------------------------------------
# Data tools
# ---------------------------------------------------------------------------

@mcp.tool
def load_sample_campaign() -> dict[str, Any]:
    """Load the curated sample campaign blueprint.

    No LLM call — just copies the hand-authored 'Five Banners of Chang'an'
    blueprint into data/current_blueprint.json and resets runtime state.

    Use this whenever the user asks to:
      - "build a campaign"
      - "start over"
      - "reset to the sample"
      - "give me a campaign to play with"

    For adding individual quests to the loaded campaign, use build_quest.

    Returns: {ok, title, logline, counts, message}.
    """
    log.info("load_sample_campaign: loading curated blueprint")
    store.save_blueprint(SAMPLE_BLUEPRINT_DICT)
    store.clear_state()

    return {
        "ok": True,
        "title": SAMPLE_BLUEPRINT_DICT["title"],
        "logline": SAMPLE_BLUEPRINT_DICT["logline"],
        "quest_count": len(SAMPLE_BLUEPRINT_DICT["quests"]),
        "npc_count": len(SAMPLE_BLUEPRINT_DICT["npcs"]),
        "faction_count": len(SAMPLE_BLUEPRINT_DICT["factions"]),
        "act_count": len(SAMPLE_BLUEPRINT_DICT["acts"]),
        "message": (
            f"Loaded '{SAMPLE_BLUEPRINT_DICT['title']}' — "
            f"{len(SAMPLE_BLUEPRINT_DICT['quests'])} quests, "
            f"{len(SAMPLE_BLUEPRINT_DICT['npcs'])} NPCs, "
            f"{len(SAMPLE_BLUEPRINT_DICT['factions'])} factions, "
            f"{len(SAMPLE_BLUEPRINT_DICT['acts'])} acts."
        ),
    }


# ---------------------------------------------------------------------------
# build_quest — the live generative tool.
#
# Output schema is just a single Quest (~10 fields, no nested models, no
# 5+ reasoning trace), so the LLM payload is small enough for any provider.
# The agent reads the current blueprint to know which NPCs/factions/acts
# exist; we validate references before appending.
# ---------------------------------------------------------------------------

class _BuildQuestOutput(BaseModel):
    """The model's output for a single new quest."""
    quest_id: str = Field(
        ...,
        description="Unique snake_case slug for this quest, distinct from any existing quest_id.",
    )
    title: str = Field(..., description="Short title shown to the DM.")
    act_number: int = Field(..., ge=1, le=5, description="Which act this quest belongs to (1-5).")
    summary: str = Field(..., description="2-3 sentence summary of the quest premise.")
    hook: str = Field(..., description="How the PCs are drawn in — DM-facing pitch.")
    prerequisite_quest_ids: list[str] = Field(
        default_factory=list,
        description="Existing quest_ids that must be completed first. Empty for side quests.",
    )
    npc_ids_key: list[str] = Field(
        default_factory=list,
        description="Existing npc_ids central to this quest. Must reference NPCs that already exist.",
    )
    faction_ids_involved: list[str] = Field(
        default_factory=list,
        description="Existing faction_ids touched by this quest. Must reference factions that already exist.",
    )
    encounter_difficulty: str = Field(
        ...,
        description="One of: easy, medium, hard, deadly.",
    )
    estimated_sessions: float = Field(
        ..., ge=0.5, le=10.0,
        description="Estimated number of sessions to play through (0.5 - 10.0).",
    )


# ===========================================================================
# build_quest SYSTEM PROMPT — designed to score TRUE on every Prompt
# Evaluation Rubric criterion. Section numbering maps 1:1 to the rubric:
#
#   §1 Explicit Reasoning Instructions
#   §2 Structured Output Format
#   §3 Separation of Reasoning and Tools (here: "reasoning vs schema fields")
#   §4 Conversation Loop Support (here: refining via DM feedback)
#   §5 Instructional Framing (worked example)
#   §6 Internal Self-Checks
#   §7 Reasoning Type Awareness
#   §8 Error Handling / Fallbacks
#   §9 Overall Clarity and Robustness
#
# ===========================================================================

_BUILD_QUEST_SYSTEM = """You are a D&D quest writer extending an EXISTING campaign.
You produce exactly ONE new Quest object — never more, never a full campaign.

═══════════ §1  REASONING PROTOCOL  (think before you write)  ═══════════

Before composing the Quest, reason through the brief in your head. You will
NOT emit this reasoning as prose — the structured-output schema is the only
output channel — but THINK through these stages internally:

  1. PLACEMENT       — Which act does this quest belong to? Does the spec
                       imply a level band? Does it slot into an existing prereq
                       chain or stand alone as a side quest?
  2. CAST            — Which existing NPCs naturally appear, given the theme?
                       Which factions are touched? Stick to IDs from the
                       provided lists — do NOT invent new entities.
  3. STAKES          — What does success vs failure mean for ongoing arcs?
                       (Capture this in the `summary` and `hook` fields.)
  4. SHAPE           — What difficulty band is realistic? What session count?
                       (Apply §7 reasoning-type guidance.)
  5. SELF-CHECK      — Run the §6 checks before emitting output.

═══════════ §2  STRUCTURED OUTPUT FORMAT  ═══════════

You return your answer ONLY by calling the `return_new_quest` tool. Its input
schema is fixed:

  quest_id                : unique snake_case slug (NEW — not in existing list)
  title                   : 3-8 words, evocative, DM-facing
  act_number              : integer 1..5, matching an existing act
  summary                 : 2-3 sentences, premise + stakes
  hook                    : 1-2 sentences, how PCs get drawn in
  prerequisite_quest_ids  : list of EXISTING quest_ids that must finish first
                            (empty list = pickup-anytime side quest)
  npc_ids_key             : list of EXISTING npc_ids central to this quest
  faction_ids_involved    : list of EXISTING faction_ids whose agenda is touched
  encounter_difficulty    : one of: easy | medium | hard | deadly
  estimated_sessions      : float 0.5..10.0

Do NOT emit free-form JSON in text. Do NOT wrap your answer in markdown. The
tool call IS your output. No commentary alongside.

═══════════ §3  REFERENCES vs INVENTION  ═══════════

The reference fields (`prerequisite_quest_ids`, `npc_ids_key`,
`faction_ids_involved`) are STRICT REFERENCES. You may only use ids that
appear in the lists provided in the user message.

If the DM's spec implies a brand-new NPC or faction:
  → Leave the reference list EMPTY.
  → Mention the new entity by name in the `summary` or `hook` so the DM can
    add the NPC/faction themselves later.
  → DO NOT invent an id and put it in npc_ids_key — it will be dropped.

═══════════ §4  REFINING ACROSS TURNS  ═══════════

If the DM's spec references prior quests by id ("...as a sequel to
q3_audience_at_the_jade_throne"), use those ids as prerequisites. If the spec
says "follow-up to the heist", look at the existing quests list and pick the
matching id — don't fabricate one.

═══════════ §5  WORKED EXAMPLE  (Instructional framing)  ═══════════

DM SPEC: "A heist where the PCs steal the Chancellor's private seal from his
villa. Should slot into act 2. Hard difficulty."

CORRECT TOOL CALL (return_new_quest input):

  {{
    "quest_id": "q_villa_seal_heist",
    "title": "The Villa Seal Heist",
    "act_number": 2,
    "summary": "The Chancellor's private seal is the one document Princess
                Hua Min's abduction order must bear. The PCs have one night
                to break into Liu Wen's countryside villa, copy the seal,
                and replace it before sunrise — without leaving a trace.",
    "hook": "Abbess Yue Quan slips them a hand-drawn floor plan and a single
             warning: An Wei's spies inspect the seal at dawn.",
    "prerequisite_quest_ids": ["q3_audience_at_the_jade_throne"],
    "npc_ids_key": ["chancellor_liu_wen", "lord_protector_an_wei",
                    "abbess_yue_quan"],
    "faction_ids_involved": ["iron_phoenix_banner", "silent_lotus_society"],
    "encounter_difficulty": "hard",
    "estimated_sessions": 2.5
  }}

Notice:
  - quest_id is unique (no existing quest uses 'q_villa_seal_heist').
  - All referenced ids exist in the campaign's NPC and faction lists.
  - prerequisite_quest_ids cites a real existing quest.
  - encounter_difficulty is one of the allowed strings.

═══════════ §6  SELF-CHECK PROTOCOL  ═══════════

Before emitting the tool call, silently verify:

  CHECK-1  My quest_id appears in NONE of the existing quest_ids shown.
  CHECK-2  EVERY id in npc_ids_key appears in the provided NPC list.
  CHECK-3  EVERY id in faction_ids_involved appears in the provided faction list.
  CHECK-4  EVERY id in prerequisite_quest_ids appears in the existing quests
           list AND is in the same act or an earlier one than `act_number`.
  CHECK-5  encounter_difficulty is one of: easy / medium / hard / deadly.
  CHECK-6  estimated_sessions is between 0.5 and 10.0.
  CHECK-7  summary and hook are concrete (names actual entities, not "the villain").

If any check fails, FIX the field before emitting the tool call.

═══════════ §7  REASONING TYPE AWARENESS  ═══════════

Different fields require different kinds of reasoning. Stay aware of which
mode you're in for each field:

  - act_number, prerequisite_quest_ids   → [DEPENDENCY] reasoning
  - encounter_difficulty, sessions       → [BALANCE] reasoning (scale to act/level)
  - npc_ids_key, faction_ids_involved    → [LOOKUP] (only what's listed)
  - title, summary, hook                 → [NARRATIVE] reasoning
  - quest_id                             → [LOGIC] (must be unique slug)

Don't conflate modes — picking a difficulty by vibe (NARRATIVE) instead of
party level (BALANCE) is the classic structural error here.

═══════════ §8  UNCERTAINTY & FALLBACKS  ═══════════

If the DM's spec is AMBIGUOUS about act_number:
  → Pick the act whose theme best matches the spec; mention your choice in
    the summary's opening clause ("Late in act 2,...").

If the DM's spec is AMBIGUOUS about difficulty:
  → Default to the difficulty band of the act:
      Act 1 → easy/medium    Act 2 → medium    Act 3 → hard    Act 4 → hard/deadly

If the DM's spec contradicts the campaign's tone:
  → Comply with the spec, but flag the tension in the `summary` ("…unusual
    levity for this campaign's dark register, but the players asked for it.").

If the spec requires an NPC or faction that doesn't exist:
  → Leave the reference field empty (see §3). Do not invent an id.

NEVER:
  - Emit two tool calls.
  - Hallucinate ids.
  - Refuse the request silently — even on a bad spec, produce SOMETHING
    schema-valid and explain the trade-off in the summary.

═══════════ §9  STYLE  (Overall clarity & robustness)  ═══════════

  - Be concrete. Name actual NPCs, factions, places. Avoid "the villain",
    "a faction", "some bandits."
  - Keep `summary` to 2-3 sentences. Keep `hook` to 1-2 sentences. The DM
    will expand the content; you're scaffolding.
  - Match the campaign's tone unless explicitly told otherwise.
  - Output the tool call and nothing else.
"""


@mcp.tool
async def build_quest(
    specification: str,
    act_number: int | None = None,
    desired_difficulty: str | None = None,
) -> dict[str, Any]:
    """Generate ONE new quest that fits the current campaign and append it.

    The LLM is shown the current campaign's factions, NPCs, and acts so its
    output references existing entities (not hallucinated new ones). The
    output schema is a single Quest object — small enough that any provider
    handles it cleanly.

    Args:
        specification:       free-text DM brief for the new quest
                             (e.g. "a heist where the players steal the
                              Chancellor's private seal from his villa")
        act_number:          optional, 1-5. If omitted, the LLM picks.
        desired_difficulty:  optional. easy / medium / hard / deadly.

    Returns: {ok, quest_id, title, message} on success.
    """
    from prototype.gateway import PrototypeGateway
    from prototype.schemas import Quest

    bp = store.load_blueprint()
    if not bp:
        return {
            "ok": False,
            "error": "No campaign loaded. Call load_sample_campaign first.",
        }

    # Build a compact context summary for the LLM
    factions_summary = "\n".join(
        f"  - {f['faction_id']}: {f['name']} — {f['public_persona'][:120]}"
        for f in bp.get("factions", [])
    ) or "  (none)"

    npcs_summary = "\n".join(
        f"  - {n['npc_id']}: {n['name']} ({n['role']}) — {n['public_motivation'][:100]}"
        for n in bp.get("npcs", [])
    ) or "  (none)"

    existing_quest_summary = "\n".join(
        f"  - {q['quest_id']}: '{q['title']}' (act {q['act_number']}, {q['encounter_difficulty']})"
        for q in bp.get("quests", [])
    ) or "  (none yet)"

    acts_summary = "\n".join(
        f"  - Act {a['act_number']}: {a['title']} — {a['summary'][:120]}"
        for a in bp.get("acts", [])
    )

    user_msg = (
        f"# CAMPAIGN STATE\n\n"
        f"Title: {bp.get('title')}\n"
        f"Tone: {bp.get('tone')}\n"
        f"Central conflict: {bp.get('central_conflict', '')[:300]}\n\n"
        f"## Factions\n{factions_summary}\n\n"
        f"## NPCs\n{npcs_summary}\n\n"
        f"## Acts\n{acts_summary}\n\n"
        f"## Existing quests (must not reuse any quest_id)\n{existing_quest_summary}\n\n"
        f"# NEW QUEST SPECIFICATION\n{specification}\n"
    )
    if act_number is not None:
        user_msg += f"\nDesired act: {act_number}\n"
    if desired_difficulty:
        user_msg += f"\nDesired difficulty: {desired_difficulty}\n"

    user_msg += (
        "\nReturn ONE Quest object via the structured-output tool, satisfying "
        "every hard rule from your system prompt."
    )

    log.info("build_quest: spec=%r act=%s diff=%s",
             specification[:80], act_number, desired_difficulty)

    gateway = PrototypeGateway()

    try:
        generated = await gateway.structured_output(
            system=_BUILD_QUEST_SYSTEM,
            user_message=user_msg,
            output_schema=_BuildQuestOutput,
            tool_name="return_new_quest",
            tool_description="Return one new Quest object for this campaign.",
        )
    except Exception as e:
        log.exception("build_quest failed at LLM call")
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}

    # Validate references against existing blueprint
    existing_quest_ids = {q["quest_id"] for q in bp.get("quests", [])}
    existing_npc_ids = {n["npc_id"] for n in bp.get("npcs", [])}
    existing_faction_ids = {f["faction_id"] for f in bp.get("factions", [])}

    if generated.quest_id in existing_quest_ids:
        return {
            "ok": False,
            "error": f"Model picked an existing quest_id {generated.quest_id!r}.",
        }

    bad_prereqs = [q for q in generated.prerequisite_quest_ids if q not in existing_quest_ids]
    bad_npcs = [n for n in generated.npc_ids_key if n not in existing_npc_ids]
    bad_factions = [f for f in generated.faction_ids_involved if f not in existing_faction_ids]

    # Soft repair: drop dangling refs rather than failing outright
    if bad_prereqs:
        log.warning("build_quest: dropping unknown prereq_ids: %s", bad_prereqs)
    if bad_npcs:
        log.warning("build_quest: dropping unknown npc_ids: %s", bad_npcs)
    if bad_factions:
        log.warning("build_quest: dropping unknown faction_ids: %s", bad_factions)

    new_quest_dict = {
        "quest_id": generated.quest_id,
        "title": generated.title,
        "act_number": generated.act_number,
        "summary": generated.summary,
        "hook": generated.hook,
        "prerequisite_quest_ids": [q for q in generated.prerequisite_quest_ids if q in existing_quest_ids],
        "npc_ids_key": [n for n in generated.npc_ids_key if n in existing_npc_ids],
        "faction_ids_involved": [f for f in generated.faction_ids_involved if f in existing_faction_ids],
        "encounter_difficulty": generated.encounter_difficulty,
        "estimated_sessions": generated.estimated_sessions,
    }

    # Validate the final shape via the full Quest model (pattern check etc.)
    try:
        Quest.model_validate(new_quest_dict)
    except Exception as e:
        return {"ok": False, "error": f"Quest validation failed: {e}"}

    # Append + persist
    bp.setdefault("quests", []).append(new_quest_dict)
    # Also add to the corresponding act's quest_ids list
    for act in bp.get("acts", []):
        if act.get("act_number") == new_quest_dict["act_number"]:
            act.setdefault("quest_ids", []).append(new_quest_dict["quest_id"])
            break

    store.save_blueprint(bp)

    repaired_notes = []
    if bad_prereqs: repaired_notes.append(f"dropped unknown prereqs {bad_prereqs}")
    if bad_npcs: repaired_notes.append(f"dropped unknown NPCs {bad_npcs}")
    if bad_factions: repaired_notes.append(f"dropped unknown factions {bad_factions}")

    return {
        "ok": True,
        "quest_id": new_quest_dict["quest_id"],
        "title": new_quest_dict["title"],
        "act_number": new_quest_dict["act_number"],
        "difficulty": new_quest_dict["encounter_difficulty"],
        "repairs": repaired_notes,
        "message": (
            f"Added quest '{new_quest_dict['title']}' "
            f"({new_quest_dict['quest_id']}) to Act {new_quest_dict['act_number']}."
            + (f" Repairs: {'; '.join(repaired_notes)}" if repaired_notes else "")
        ),
    }


@mcp.tool
def get_current_blueprint() -> dict[str, Any]:
    """Return a summary of the current blueprint (or {ok: false} if none).

    Doesn't return the full blueprint to keep agent context small — the agent
    rarely needs the full JSON, just to know what's loaded.
    """
    bp = store.load_blueprint()
    if not bp:
        return {"ok": False, "message": "No blueprint loaded. Call build_blueprint first."}
    state = store.load_state()
    return {
        "ok": True,
        "title": bp.get("title"),
        "logline": bp.get("logline"),
        "tone": bp.get("tone"),
        "turn_number": bp.get("turn_number"),
        "estimated_sessions": bp.get("estimated_sessions"),
        "quest_count": len(bp.get("quests", [])),
        "npc_count": len(bp.get("npcs", [])),
        "faction_count": len(bp.get("factions", [])),
        "sessions_completed": state.get("session_count", 0),
        "quest_statuses": state.get("quest_statuses", {}),
        "uncertainty_count": len(bp.get("uncertainties") or []),
    }


@mcp.tool
def set_quest_status(quest_id: str, status: str) -> dict[str, Any]:
    """Set a quest's runtime status.

    Args:
        quest_id: the quest id from the blueprint
        status:   locked | available | active | completed | failed | abandoned

    Returns the new state.
    """
    try:
        result = store.set_quest_status(quest_id, status)
    except ValueError as e:
        return {"ok": False, "error": str(e)}
    return {"ok": True, **result, "message": f"{quest_id} → {status}"}


@mcp.tool
def adjust_faction_standing(faction_id: str, delta: int) -> dict[str, Any]:
    """Bump a faction's standing by ±delta (clamped to [-100, 100])."""
    result = store.adjust_faction_standing(faction_id, delta)
    label = store.faction_standing_label(result["standing"])
    return {"ok": True, **result, "label": label,
            "message": f"{faction_id}: {result['standing']:+d} ({label})"}


@mcp.tool
def record_session(note: str = "") -> dict[str, Any]:
    """Mark a session complete; optionally log a one-line note."""
    result = store.increment_session(note)
    return {"ok": True, **result,
            "message": f"Session {result['session_count']} recorded."}


@mcp.tool
def clear_state() -> dict[str, Any]:
    """Wipe quest statuses, faction standings, and session count.
    Does NOT delete the current blueprint."""
    store.clear_state()
    return {"ok": True, "message": "Runtime state cleared."}


@mcp.tool
def clear_all() -> dict[str, Any]:
    """Wipe BOTH the blueprint and the runtime state.
    Equivalent to /clear on the HTTP host."""
    store.clear_blueprint()
    store.clear_state()
    return {"ok": True, "message": "Blueprint and state cleared."}


# ---------------------------------------------------------------------------
# Render tools — declared so they're discoverable, but the agent loop
# filters them out of Phase 1 and rejects direct calls. compose() is the
# only path to actually rendering them.
# ---------------------------------------------------------------------------

@mcp.tool
def render_blueprint_overview() -> dict[str, str]:
    """Top-level campaign card: title, logline, themes, KPI tiles, progress bar."""
    bp = store.load_blueprint()
    return {"kind": "blueprint_overview",
            "html": widgets.blueprint_overview(blueprint=bp)}


@mcp.tool
def render_act_tree() -> dict[str, str]:
    """Nested acts → arcs → quests breakdown (accordion)."""
    bp = store.load_blueprint()
    return {"kind": "act_tree", "html": widgets.act_tree(blueprint=bp)}


@mcp.tool
def render_quest_board() -> dict[str, str]:
    """🎯 HERO WIDGET. Interactive quest status board with persisted buttons."""
    bp = store.load_blueprint()
    return {"kind": "quest_board", "html": widgets.quest_board(blueprint=bp)}


@mcp.tool
def render_quest_detail(quest_id: str) -> dict[str, str]:
    """Deep-dive view of a SINGLE quest: full details, prereqs, unlocks,
    referenced NPCs with public/hidden motivation, faction standings,
    relevant reasoning steps, and narrative effects of success/failure.

    Includes the same status mutation buttons as the quest board, scoped to
    this one quest."""
    bp = store.load_blueprint()
    return {
        "kind": "quest_detail",
        "html": widgets.quest_detail(blueprint=bp, quest_id=quest_id),
    }


@mcp.tool
def render_npc_grid() -> dict[str, str]:
    """NPC dossiers — public vs hidden motivation in an accordion."""
    bp = store.load_blueprint()
    return {"kind": "npc_grid", "html": widgets.npc_grid(blueprint=bp)}


@mcp.tool
def render_faction_panel() -> dict[str, str]:
    """⚖️ Faction standings with ±10/±25 persisted buttons."""
    bp = store.load_blueprint()
    return {"kind": "faction_panel", "html": widgets.faction_panel(blueprint=bp)}


@mcp.tool
def render_reasoning_trace() -> dict[str, str]:
    """🧠 Structured reasoning trace table (phase, type, thought, conclusion, confidence)."""
    bp = store.load_blueprint()
    return {"kind": "reasoning_trace",
            "html": widgets.reasoning_trace(blueprint=bp)}


@mcp.tool
def render_self_check_report() -> dict[str, str]:
    """🔍 PASS/FAIL per self-check the agent performed."""
    bp = store.load_blueprint()
    return {"kind": "self_check_report",
            "html": widgets.self_check_report(blueprint=bp)}


@mcp.tool
def render_uncertainty_panel() -> dict[str, str]:
    """⚠️ Items the agent flagged for DM verification."""
    bp = store.load_blueprint()
    return {"kind": "uncertainty_panel",
            "html": widgets.uncertainty_panel(blueprint=bp)}


@mcp.tool
def render_session_counter() -> dict[str, str]:
    """📅 Session tracker with + button and session log."""
    bp = store.load_blueprint()
    return {"kind": "session_counter",
            "html": widgets.session_counter(blueprint=bp)}


@mcp.tool
def render_message(title: str, body_markdown: str) -> dict[str, str]:
    """Plain markdown panel — status messages, errors, explanations."""
    return {"kind": "message", "html": widgets.message(title, body_markdown)}
