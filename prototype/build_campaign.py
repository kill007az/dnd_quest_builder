"""
The single task: build_campaign(brief) -> CampaignBlueprint.

This is the entire prototype. One function, one prompt, one structured output.
Supports multi-turn refinement via BuildBrief.previous_output_json + dm_feedback.
"""

from __future__ import annotations

from .gateway import PrototypeGateway
from .schemas import BuildBrief, CampaignBlueprint
from .system_prompt import CAMPAIGN_BUILDER_SYSTEM_PROMPT


def _format_user_message(brief: BuildBrief) -> str:
    """
    Build the user message, including the multi-turn context markers
    described in SECTION 6 of the system prompt.
    """
    parts: list[str] = []

    parts.append("## BRIEF\n")
    parts.append(f"Party: {brief.party_summary}\n")
    parts.append(f"Preferences: {brief.preferences}\n")

    # Multi-turn context markers — these are documented in SECTION 6 of the prompt.
    if brief.previous_output_json:
        parts.append("\n<PREVIOUS_OUTPUT>\n")
        parts.append(brief.previous_output_json)
        parts.append("\n</PREVIOUS_OUTPUT>\n")

    if brief.dm_feedback:
        parts.append("\n<DM_FEEDBACK>\n")
        parts.append(brief.dm_feedback)
        parts.append("\n</DM_FEEDBACK>\n")

    parts.append(
        "\n## INSTRUCTION\n"
        "Produce ONE CampaignBlueprint via the return_campaign_blueprint tool, "
        "following the reasoning protocol in your system prompt. "
        "Reasoning, self-checks, and uncertainty handling are mandatory."
    )

    return "".join(parts)


async def build_campaign(
    brief: BuildBrief,
    gateway: PrototypeGateway,
) -> CampaignBlueprint:
    """
    The prototype's single public function.

    1. Format the brief into the rubric-aware user message.
    2. Force structured output through the single system prompt.
    3. Return the Pydantic-validated CampaignBlueprint.
    """
    user_message = _format_user_message(brief)

    blueprint = await gateway.structured_output(
        system=CAMPAIGN_BUILDER_SYSTEM_PROMPT,
        user_message=user_message,
        output_schema=CampaignBlueprint,
    )

    return blueprint
