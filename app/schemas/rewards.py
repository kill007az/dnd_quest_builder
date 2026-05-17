"""Reward schemas — progression-aware, rarity-validated, economy-balanced."""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field, model_validator


class RewardType(str, Enum):
    GOLD = "gold"
    MAGIC_ITEM = "magic_item"
    INFORMATION = "information"     # Lore / intelligence
    FACTION_STANDING = "faction_standing"
    PROPERTY = "property"           # Land, buildings, ships
    ALLY = "ally"                   # NPC joins or assists
    TITLE = "title"                 # Social rank
    ABILITY = "ability"             # Unique power / boon
    CONSUMABLE = "consumable"       # Potions, scrolls
    STORY = "story"                 # Emotional / narrative payoff


class MagicItemRarity(str, Enum):
    COMMON = "common"
    UNCOMMON = "uncommon"
    RARE = "rare"
    VERY_RARE = "very_rare"
    LEGENDARY = "legendary"
    ARTIFACT = "artifact"


class CampaignStage(str, Enum):
    EARLY = "early"         # Acts 1–2, level 1–5
    MID = "mid"             # Acts 2–3, level 6–12
    LATE = "late"           # Acts 3+, level 13–20


class Reward(BaseModel):
    """
    A single reward item with progression context.
    Balance validator checks rarity vs campaign stage.
    """

    reward_id: str
    type: RewardType
    name: str
    description: str

    # Typing for magic items
    rarity: MagicItemRarity | None = None
    requires_attunement: bool = False
    attunement_condition: str | None = None

    # Economy
    gold_value_estimate: int | None = Field(
        None, ge=0, description="GP equivalent for economy balance checks"
    )

    # Campaign context
    campaign_stage: CampaignStage = CampaignStage.EARLY
    recipients: list[str] = Field(
        default_factory=list,
        description="'party' or specific character names. Empty = any",
    )
    narrative_significance: str = Field(
        ..., description="Why this reward matters to the story, not just stats"
    )
    progression_impact: str = Field(
        ...,
        description="How this shifts party capability — used by balance validator",
    )
    thematic_fit: str = Field(
        ..., description="Why this reward matches the quest/arc themes"
    )

    # Faction context
    faction_source_id: str | None = None

    @model_validator(mode="after")
    def magic_item_needs_rarity(self) -> "Reward":
        if self.type == RewardType.MAGIC_ITEM and self.rarity is None:
            raise ValueError("Magic item rewards must specify rarity")
        return self

    @model_validator(mode="after")
    def attunement_detail(self) -> "Reward":
        if self.requires_attunement and not self.attunement_condition:
            self.attunement_condition = "standard attunement during a short rest"
        return self

    def is_stage_appropriate(self) -> bool:
        """Rough guard: legendary/artifact items should not appear in early campaigns."""
        if self.rarity in (MagicItemRarity.LEGENDARY, MagicItemRarity.ARTIFACT):
            return self.campaign_stage in (CampaignStage.LATE,)
        if self.rarity == MagicItemRarity.VERY_RARE:
            return self.campaign_stage in (CampaignStage.MID, CampaignStage.LATE)
        return True


class RewardPackage(BaseModel):
    """
    A grouped set of rewards for a quest or arc.
    Validated as a whole for total value and stage appropriateness.
    """

    package_id: str
    quest_id: str
    rewards: list[Reward] = Field(..., min_length=1)
    total_gold_value: int = Field(0, ge=0)
    campaign_stage: CampaignStage
    design_reasoning: str = Field(
        ..., description="Balance reasoning for this reward package"
    )

    @model_validator(mode="after")
    def compute_total_gold(self) -> "RewardPackage":
        computed = sum(r.gold_value_estimate or 0 for r in self.rewards)
        if self.total_gold_value == 0:
            self.total_gold_value = computed
        return self

    def inappropriate_rewards(self) -> list[Reward]:
        return [r for r in self.rewards if not r.is_stage_appropriate()]
