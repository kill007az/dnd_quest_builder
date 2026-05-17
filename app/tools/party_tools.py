"""
Party analysis and missing-information detection tools.
Each tool: validates input → calls LLM → validates output.
No manual JSON parsing at any stage.
"""

from __future__ import annotations

import json

from ..prompts.system_prompts import MISSING_INFO_SYSTEM, PARTY_ANALYST_SYSTEM
from ..schemas.analysis import MissingInformation, PartyAnalysis
from ..schemas.characters import PartyComposition
from ..schemas.campaign import CampaignInput
from ..utils.llm_gateway import LLMGatewayV2
from ..utils.logging_utils import get_logger

logger = get_logger(__name__)


async def analyze_party(
    gateway: LLMGatewayV2,
    party: PartyComposition,
) -> PartyAnalysis:
    """
    Tool: analyze_party

    Structured reasoning over party composition.
    Produces PartyAnalysis validated by Pydantic — no raw dict return.
    """
    logger.info("Analyzing party: %d characters, avg level %.1f",
                party.party_size, party.average_level)

    party_json = party.model_dump_json(indent=2)

    messages = [
        {
            "role": "user",
            "content": (
                f"Analyse this D&D party and return a complete PartyAnalysis.\n\n"
                f"Party:\n{party_json}\n\n"
                f"Work through all reasoning stages before generating the analysis. "
                f"Use the exact labels: [ROLE MAPPING], [GAP DETECTION], "
                f"[CR CALCULATION], [BACKSTORY HOOKS], [RECOMMENDATION]."
            ),
        }
    ]

    analysis = await gateway.structured_output(
        messages=messages,
        system=PARTY_ANALYST_SYSTEM,
        output_schema=PartyAnalysis,
        tool_name="return_party_analysis",
        tool_description="Return the complete structured party analysis.",
    )

    logger.info(
        "Party analysis complete: coverage=%.0f%%, difficulty=%s",
        analysis.role_coverage.coverage_score * 100,
        analysis.recommended_encounter_difficulty,
    )
    return analysis


async def detect_missing_info(
    gateway: LLMGatewayV2,
    party: PartyComposition,
    campaign_input: CampaignInput,
) -> MissingInformation:
    """
    Tool: detect_missing_info

    Determines what information is missing before planning can safely proceed.
    Returns structured clarification questions — never silently hallucinate.
    """
    logger.info("Detecting missing campaign information")

    party_json = party.model_dump_json(indent=2)
    input_json = campaign_input.model_dump_json(indent=2)

    messages = [
        {
            "role": "user",
            "content": (
                f"Determine what campaign planning information is missing or ambiguous.\n\n"
                f"Party:\n{party_json}\n\n"
                f"Campaign Input:\n{input_json}\n\n"
                f"For each missing REQUIRED field, generate a targeted clarification question. "
                f"Never assume values for missing required fields. "
                f"State any non-blocking defaults you're applying and why."
            ),
        }
    ]

    result = await gateway.structured_output(
        messages=messages,
        system=MISSING_INFO_SYSTEM,
        output_schema=MissingInformation,
        tool_name="return_missing_info",
        tool_description="Return the structured missing information report.",
    )

    logger.info(
        "Missing info check: sufficient=%s, missing=%d fields, %d questions",
        result.has_sufficient_info,
        len(result.missing_fields),
        len(result.clarification_questions),
    )
    return result
