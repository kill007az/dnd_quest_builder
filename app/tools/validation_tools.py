"""
Validation tools — structured self-checking before final output.
Every validation pass returns a typed ValidationReport.
"""

from __future__ import annotations

import json

from ..prompts.system_prompts import VALIDATION_SYSTEM
from ..prompts.validation_prompts import balance_validation_prompt, consistency_validation_prompt
from ..schemas.analysis import PartyAnalysis
from ..schemas.encounters import Encounter
from ..schemas.factions import Faction
from ..schemas.npcs import NPC
from ..schemas.quests import QuestChain
from ..schemas.rewards import RewardPackage
from ..schemas.validation import ValidationReport
from ..utils.llm_gateway import LLMGatewayV2
from ..utils.logging_utils import get_logger

logger = get_logger(__name__)


async def validate_balance(
    gateway: LLMGatewayV2,
    encounters: list[Encounter],
    rewards: list[RewardPackage],
    party_analysis: PartyAnalysis,
) -> ValidationReport:
    """
    Tool: validate_balance

    Checks encounter XP budgets and reward rarities against party capability.
    Returns a ValidationReport — critical issues block final output.
    """
    logger.info(
        "Running balance validation: %d encounters, %d reward packages",
        len(encounters),
        len(rewards),
    )

    encounters_json = json.dumps(
        [e.model_dump() for e in encounters], indent=2, default=str
    )
    rewards_json = json.dumps(
        [r.model_dump() for r in rewards], indent=2, default=str
    )
    analysis_json = party_analysis.model_dump_json(indent=2)

    user_prompt = balance_validation_prompt(
        encounters_json=encounters_json,
        rewards_json=rewards_json,
        party_analysis_json=analysis_json,
    )

    messages = [{"role": "user", "content": user_prompt}]

    report = await gateway.structured_output(
        messages=messages,
        system=VALIDATION_SYSTEM,
        output_schema=ValidationReport,
        tool_name="return_balance_validation_report",
        tool_description="Return the balance validation report.",
        max_tokens=4096,
    )

    logger.info(
        "Balance validation: valid=%s | critical=%d warnings=%d",
        report.is_valid,
        report.critical_count,
        report.warning_count,
    )
    return report


async def validate_consistency(
    gateway: LLMGatewayV2,
    npcs: list[NPC],
    factions: list[Faction],
    quest_chains: list[QuestChain],
    lore_elements: list[str] | None = None,
) -> ValidationReport:
    """
    Tool: validate_consistency

    Checks NPC/faction/quest narrative consistency.
    Catches contradictions that would break immersion or player trust.
    """
    logger.info(
        "Running consistency validation: %d NPCs, %d factions, %d quest chains",
        len(npcs),
        len(factions),
        len(quest_chains),
    )

    npcs_json = json.dumps([n.model_dump() for n in npcs], indent=2, default=str)
    factions_json = json.dumps([f.model_dump() for f in factions], indent=2, default=str)
    quests_json = json.dumps(
        [chain.model_dump() for chain in quest_chains], indent=2, default=str
    )

    user_prompt = consistency_validation_prompt(
        npcs_json=npcs_json,
        factions_json=factions_json,
        quests_json=quests_json,
        lore_elements=lore_elements or [],
    )

    messages = [{"role": "user", "content": user_prompt}]

    report = await gateway.structured_output(
        messages=messages,
        system=VALIDATION_SYSTEM,
        output_schema=ValidationReport,
        tool_name="return_consistency_validation_report",
        tool_description="Return the consistency validation report.",
        max_tokens=4096,
    )

    logger.info(
        "Consistency validation: valid=%s | critical=%d warnings=%d",
        report.is_valid,
        report.critical_count,
        report.warning_count,
    )
    return report
