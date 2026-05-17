"""
Tool registry — typed definitions for all tools exposed to the ReACT loop.

V2 pattern: tool schemas are derived from Pydantic models, not hand-written dicts.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from ..utils.llm_gateway import ToolDefinition


# ---------------------------------------------------------------------------
# Tool input schemas (Pydantic on every boundary)
# ---------------------------------------------------------------------------

class AnalyzePartyInput(BaseModel):
    """Input schema for the analyze_party tool."""
    party_json: str = Field(..., description="JSON-serialised PartyComposition")


class DetectMissingInfoInput(BaseModel):
    """Input schema for detect_missing_info tool."""
    party_json: str = Field(..., description="JSON-serialised PartyComposition")
    campaign_input_json: str = Field(..., description="JSON-serialised CampaignInput")


class PlanCampaignStructureInput(BaseModel):
    """Input schema for plan_campaign_structure tool."""
    party_analysis_json: str = Field(..., description="JSON-serialised PartyAnalysis")
    campaign_input_json: str = Field(..., description="JSON-serialised CampaignInput")
    session_target: int = Field(10, ge=1, description="Target session count")


class GenerateFactionsInput(BaseModel):
    """Input schema for generate_factions tool."""
    campaign_plan_json: str = Field(..., description="JSON-serialised CampaignPlan summary")
    faction_count: int = Field(4, ge=2, le=8)


class GenerateNPCsInput(BaseModel):
    """Input schema for generate_npcs tool."""
    campaign_plan_json: str = Field(..., description="JSON-serialised CampaignPlan summary")
    factions_json: str = Field(..., description="JSON-serialised list of Faction objects")
    party_backstory_hooks: list[str] = Field(default_factory=list)
    npc_count: int = Field(6, ge=3, le=15)


class GenerateQuestChainInput(BaseModel):
    """Input schema for generate_quest_chain tool."""
    arc_id: str = Field(..., description="Arc ID to generate quests for")
    arc_summary: str
    act_context: str
    party_analysis_json: str
    npcs_json: str
    factions_json: str
    campaign_stage: str = Field("early", description="early / mid / late")
    existing_quest_ids: list[str] = Field(default_factory=list)


class GenerateEncountersInput(BaseModel):
    """Input schema for generate_encounters tool."""
    quest_id: str
    quest_context: str
    party_analysis_json: str
    encounter_types: list[str] = Field(
        default_factory=lambda: ["combat", "social"],
        description="Types of encounters to generate",
    )


class GenerateRewardsInput(BaseModel):
    """Input schema for generate_rewards tool."""
    quest_id: str
    quest_title: str
    party_analysis_json: str
    campaign_stage: str
    arc_themes: list[str] = Field(default_factory=list)


class ValidateBalanceInput(BaseModel):
    """Input schema for validate_balance tool."""
    encounters_json: str
    rewards_json: str
    party_analysis_json: str


class ValidateConsistencyInput(BaseModel):
    """Input schema for validate_consistency tool."""
    npcs_json: str
    factions_json: str
    quests_json: str
    lore_elements: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Tool registry
# ---------------------------------------------------------------------------

def build_tool_definitions() -> list[ToolDefinition]:
    """
    Build all tool definitions from Pydantic input schemas.
    V2 pattern: schemas drive tool definitions.
    """
    return [
        ToolDefinition.from_pydantic(
            name="analyze_party",
            description=(
                "Analyse party composition: role coverage, CR range, imbalance risks, "
                "backstory hooks. Returns PartyAnalysis."
            ),
            schema=AnalyzePartyInput,
        ),
        ToolDefinition.from_pydantic(
            name="detect_missing_info",
            description=(
                "Identify missing campaign information. Returns MissingInformation "
                "with targeted clarification questions."
            ),
            schema=DetectMissingInfoInput,
        ),
        ToolDefinition.from_pydantic(
            name="plan_campaign_structure",
            description=(
                "Generate hierarchical campaign plan: Acts → Arcs → Quest IDs. "
                "Includes dependency graph and session estimates."
            ),
            schema=PlanCampaignStructureInput,
        ),
        ToolDefinition.from_pydantic(
            name="generate_factions",
            description=(
                "Generate the campaign's political factions with goals, methods, "
                "hidden agendas, and inter-faction relationships."
            ),
            schema=GenerateFactionsInput,
        ),
        ToolDefinition.from_pydantic(
            name="generate_npcs",
            description=(
                "Generate important NPCs: villain, patron, allies, informants. "
                "Each NPC has motivation, secrets, relationships, and evolution paths."
            ),
            schema=GenerateNPCsInput,
        ),
        ToolDefinition.from_pydantic(
            name="generate_quest_chain",
            description=(
                "Generate a dependency-ordered quest chain for a specific arc. "
                "Includes objectives, hooks, NPC/faction links, and encounter stubs."
            ),
            schema=GenerateQuestChainInput,
        ),
        ToolDefinition.from_pydantic(
            name="generate_encounters",
            description=(
                "Generate balanced encounters for a specific quest. "
                "Scales to party level; includes tactical elements and alternate approaches."
            ),
            schema=GenerateEncountersInput,
        ),
        ToolDefinition.from_pydantic(
            name="generate_rewards",
            description=(
                "Generate a stage-appropriate reward package for a quest. "
                "Validates rarity against campaign stage and progression."
            ),
            schema=GenerateRewardsInput,
        ),
        ToolDefinition.from_pydantic(
            name="validate_balance",
            description=(
                "Validate encounter XP and reward rarity against party capability. "
                "Returns ValidationReport with balance-specific issues."
            ),
            schema=ValidateBalanceInput,
        ),
        ToolDefinition.from_pydantic(
            name="validate_consistency",
            description=(
                "Check NPC, faction, and quest consistency for narrative contradictions. "
                "Returns ValidationReport with consistency-specific issues."
            ),
            schema=ValidateConsistencyInput,
        ),
    ]
