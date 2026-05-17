"""
Worldbuilding generation tools: factions, NPCs, quests, encounters, rewards.
Each tool: validates inputs, calls LLM with structured prompts, validates output.
"""

from __future__ import annotations

import json
from typing import Any

from ..prompts.system_prompts import CAMPAIGN_ARCHITECT_SYSTEM
from ..prompts.generation_prompts import (
    faction_generation_prompt,
    npc_generation_prompt,
    quest_generation_prompt,
)
from ..prompts.planning_prompts import (
    encounter_planning_prompt,
    reward_planning_prompt,
)
from ..schemas.analysis import PartyAnalysis
from ..schemas.campaign import CampaignPlan
from ..schemas.encounters import Encounter
from ..schemas.factions import Faction
from ..schemas.npcs import NPC
from ..schemas.quests import QuestChain
from ..schemas.rewards import RewardPackage
from ..utils.llm_gateway import LLMGatewayV2
from ..utils.logging_utils import get_logger

logger = get_logger(__name__)


# ---------------------------------------------------------------------------
# Pydantic list wrappers (V2 structured-output needs a root model)
# ---------------------------------------------------------------------------

from pydantic import BaseModel, Field


class FactionList(BaseModel):
    """Wrapper so structured_output can return a list of Faction objects."""
    factions: list[Faction] = Field(..., min_length=1)
    generation_reasoning: str = Field(
        ..., description="How factions were designed to serve the central conflict"
    )


class NPCList(BaseModel):
    """Wrapper so structured_output can return a list of NPC objects."""
    npcs: list[NPC] = Field(..., min_length=1)
    generation_reasoning: str = Field(
        ..., description="How NPC choices serve the campaign's narrative needs"
    )


# ---------------------------------------------------------------------------
# Faction generation
# ---------------------------------------------------------------------------

async def generate_factions(
    gateway: LLMGatewayV2,
    campaign_plan: CampaignPlan,
    faction_count: int = 4,
) -> list[Faction]:
    """
    Tool: generate_factions

    Generates politically distinct factions with hidden agendas and
    a web of inter-faction relationships.
    """
    logger.info("Generating %d factions for '%s'", faction_count, campaign_plan.title)

    plan_summary = (
        f"Title: {campaign_plan.title}\n"
        f"Central conflict: {campaign_plan.central_conflict}\n"
        f"Themes: {', '.join(campaign_plan.themes)}\n"
        f"Tone: {campaign_plan.tone.value}\n"
        f"Setting: {campaign_plan.setting_summary}"
    )

    user_prompt = faction_generation_prompt(
        campaign_summary=plan_summary,
        central_conflict=campaign_plan.central_conflict,
        tone=campaign_plan.tone.value,
        existing_faction_names=[],
    )
    user_prompt += f"\n\nGenerate exactly {faction_count} factions."

    messages = [{"role": "user", "content": user_prompt}]

    result = await gateway.structured_output(
        messages=messages,
        system=CAMPAIGN_ARCHITECT_SYSTEM,
        output_schema=FactionList,
        tool_name="return_factions",
        tool_description="Return the list of generated factions.",
        max_tokens=8192,
    )

    logger.info("Generated %d factions", len(result.factions))
    return result.factions


# ---------------------------------------------------------------------------
# NPC generation
# ---------------------------------------------------------------------------

async def generate_npcs(
    gateway: LLMGatewayV2,
    campaign_plan: CampaignPlan,
    factions: list[Faction],
    party_analysis: PartyAnalysis,
    npc_count: int = 6,
) -> list[NPC]:
    """
    Tool: generate_npcs

    Generates important NPCs with layered motivations, secrets,
    relationship graphs, and evolution paths.
    """
    logger.info("Generating %d NPCs", npc_count)

    plan_summary = (
        f"Title: {campaign_plan.title}\n"
        f"Central conflict: {campaign_plan.central_conflict}\n"
        f"Themes: {', '.join(campaign_plan.themes)}"
    )

    factions_summary = "\n".join(
        f"- {f.name} ({f.faction_id}): {f.public_persona}" for f in factions
    )

    needed_roles = [
        "main_villain",
        "patron_or_quest_giver",
        "morally_complex_ally",
        "informant_or_guide",
        "faction_leader",
        "wildcard",
    ][:npc_count]

    user_prompt = npc_generation_prompt(
        campaign_summary=plan_summary,
        factions_summary=factions_summary,
        party_backstory_hooks=party_analysis.backstory_threads,
        npcs_needed=needed_roles,
    )

    messages = [{"role": "user", "content": user_prompt}]

    result = await gateway.structured_output(
        messages=messages,
        system=CAMPAIGN_ARCHITECT_SYSTEM,
        output_schema=NPCList,
        tool_name="return_npcs",
        tool_description="Return the list of generated NPCs.",
        max_tokens=8192,
    )

    logger.info("Generated %d NPCs", len(result.npcs))
    return result.npcs


# ---------------------------------------------------------------------------
# Quest chain generation
# ---------------------------------------------------------------------------

async def generate_quest_chain(
    gateway: LLMGatewayV2,
    arc_id: str,
    arc_summary: str,
    act_context: str,
    party_analysis: PartyAnalysis,
    npcs: list[NPC],
    factions: list[Faction],
    campaign_stage: str = "early",
    existing_quest_ids: list[str] | None = None,
) -> QuestChain:
    """
    Tool: generate_quest_chain

    Generates a dependency-ordered quest chain for a specific arc.
    Dependencies are explicit and validated by QuestChain's model_validator.
    """
    logger.info("Generating quest chain for arc: %s", arc_id)

    npc_ids = [n.npc_id for n in npcs]
    faction_ids = [f.faction_id for f in factions]
    analysis_summary = (
        f"Party size: {party_analysis.party_size}, "
        f"avg level: {party_analysis.average_level:.1f}, "
        f"combat: {party_analysis.strength.combat.value}, "
        f"social: {party_analysis.strength.social.value}, "
        f"stealth: {party_analysis.strength.stealth.value}"
    )

    user_prompt = quest_generation_prompt(
        arc_summary=arc_summary,
        act_context=act_context,
        party_analysis_summary=analysis_summary,
        npcs_available=npc_ids,
        factions_available=faction_ids,
        campaign_stage=campaign_stage,
        existing_quest_ids=existing_quest_ids or [],
    )

    messages = [{"role": "user", "content": user_prompt}]

    chain = await gateway.structured_output(
        messages=messages,
        system=CAMPAIGN_ARCHITECT_SYSTEM,
        output_schema=QuestChain,
        tool_name="return_quest_chain",
        tool_description="Return the complete quest chain for this arc.",
        max_tokens=8192,
    )

    logger.info(
        "Quest chain generated: '%s' | %d quests", chain.name, len(chain.quests)
    )
    return chain


# ---------------------------------------------------------------------------
# Encounter generation
# ---------------------------------------------------------------------------

async def generate_encounters(
    gateway: LLMGatewayV2,
    quest_id: str,
    quest_context: str,
    party_analysis: PartyAnalysis,
    encounter_types: list[str] | None = None,
) -> list[Encounter]:
    """
    Tool: generate_encounters

    Generates balanced, tactically rich encounters for a quest.
    Each encounter is Pydantic-validated for combat-encounter constraints.
    """
    if encounter_types is None:
        encounter_types = ["combat", "social"]

    logger.info(
        "Generating encounters for quest %s: types=%s", quest_id, encounter_types
    )

    analysis_json = party_analysis.model_dump_json(indent=2)

    class EncounterList(BaseModel):
        encounters: list[Encounter] = Field(..., min_length=1)
        design_reasoning: str

    all_encounters: list[Encounter] = []

    for enc_type in encounter_types:
        user_prompt = encounter_planning_prompt(
            quest_context=quest_context,
            party_analysis_json=analysis_json,
            encounter_type=enc_type,
        )

        messages = [{"role": "user", "content": user_prompt}]

        result = await gateway.structured_output(
            messages=messages,
            system=CAMPAIGN_ARCHITECT_SYSTEM,
            output_schema=EncounterList,
            tool_name="return_encounters",
            tool_description=f"Return the {enc_type} encounters for this quest.",
            max_tokens=4096,
        )
        all_encounters.extend(result.encounters)

    logger.info(
        "Generated %d encounters for quest %s", len(all_encounters), quest_id
    )
    return all_encounters


# ---------------------------------------------------------------------------
# Reward generation
# ---------------------------------------------------------------------------

async def generate_rewards(
    gateway: LLMGatewayV2,
    quest_id: str,
    quest_title: str,
    party_analysis: PartyAnalysis,
    campaign_stage: str,
    arc_themes: list[str] | None = None,
) -> RewardPackage:
    """
    Tool: generate_rewards

    Generates a stage-appropriate, narrative-meaningful reward package.
    Validates rarity against campaign stage via RewardPackage model_validator.
    """
    logger.info("Generating rewards for quest: %s [stage: %s]", quest_id, campaign_stage)

    analysis_json = party_analysis.model_dump_json(indent=2)
    themes = arc_themes or []

    user_prompt = reward_planning_prompt(
        quest_title=quest_title,
        party_analysis_json=analysis_json,
        campaign_stage=campaign_stage,
        arc_themes=themes,
    )

    messages = [{"role": "user", "content": user_prompt}]

    package = await gateway.structured_output(
        messages=messages,
        system=CAMPAIGN_ARCHITECT_SYSTEM,
        output_schema=RewardPackage,
        tool_name="return_reward_package",
        tool_description="Return the reward package for this quest.",
        max_tokens=4096,
    )

    # Warn on stage-inappropriate rewards but don't crash
    inappropriate = package.inappropriate_rewards()
    if inappropriate:
        logger.warning(
            "Quest %s has %d stage-inappropriate rewards: %s",
            quest_id,
            len(inappropriate),
            [r.name for r in inappropriate],
        )

    logger.info("Reward package: %d rewards, ~%d gp", len(package.rewards), package.total_gold_value)
    return package
