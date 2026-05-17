"""
Campaign structure planning tool.
Implements hierarchical decomposition: Campaign → Acts → Arcs → Quest IDs.
"""

from __future__ import annotations

import json
import uuid

from ..prompts.system_prompts import CAMPAIGN_ARCHITECT_SYSTEM
from ..prompts.planning_prompts import campaign_planning_prompt
from ..schemas.analysis import PartyAnalysis
from ..schemas.campaign import CampaignInput, CampaignPlan, CampaignLength
from ..utils.llm_gateway import LLMGatewayV2
from ..utils.logging_utils import get_logger

logger = get_logger(__name__)


def _estimate_sessions(length: CampaignLength | None) -> int:
    mapping = {
        CampaignLength.ONE_SHOT: 1,
        CampaignLength.SHORT: 4,
        CampaignLength.MEDIUM: 10,
        CampaignLength.LONG: 20,
        CampaignLength.MEGA: 35,
    }
    return mapping.get(length, 10)  # type: ignore[arg-type]


async def plan_campaign_structure(
    gateway: LLMGatewayV2,
    party_analysis: PartyAnalysis,
    campaign_input: CampaignInput,
    session_target: int | None = None,
) -> CampaignPlan:
    """
    Tool: plan_campaign_structure

    Hierarchical campaign decomposition.
    Reasoning chain: Narrative → Dependency → Balance → Progression → Worldbuilding.
    Output validated by CampaignPlan Pydantic model including:
    - cycle detection on dependency graph
    - session count consistency check
    """
    if session_target is None:
        session_target = _estimate_sessions(campaign_input.length)

    logger.info("Planning campaign structure: target %d sessions", session_target)

    analysis_json = party_analysis.model_dump_json(indent=2)
    input_json = campaign_input.model_dump_json(indent=2)

    user_prompt = campaign_planning_prompt(
        party_analysis_json=analysis_json,
        campaign_input_json=input_json,
        session_count=session_target,
    )

    messages = [{"role": "user", "content": user_prompt}]

    plan = await gateway.structured_output(
        messages=messages,
        system=CAMPAIGN_ARCHITECT_SYSTEM,
        output_schema=CampaignPlan,
        tool_name="return_campaign_plan",
        tool_description=(
            "Return the complete hierarchical campaign plan with acts, arcs, "
            "and dependency graph."
        ),
        max_tokens=8192,
    )

    logger.info(
        "Campaign plan generated: '%s' | %d acts | %d arcs | ~%d sessions",
        plan.title,
        len(plan.acts),
        len(plan.all_arc_ids()),
        plan.estimated_total_sessions,
    )
    return plan
