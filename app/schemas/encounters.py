"""
Encounter schemas — fully typed, CR-validated, tactically described.
Balance validation happens at generation time using party analysis.
"""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field, field_validator, model_validator


class EncounterType(str, Enum):
    COMBAT = "combat"
    SOCIAL = "social"
    STEALTH = "stealth"
    EXPLORATION = "exploration"
    PUZZLE = "puzzle"
    CHASE = "chase"
    NEGOTIATION = "negotiation"
    MIXED = "mixed"


class EncounterDifficulty(str, Enum):
    TRIVIAL = "trivial"
    EASY = "easy"
    MEDIUM = "medium"
    HARD = "hard"
    DEADLY = "deadly"


class TerrainFeature(BaseModel):
    name: str
    description: str
    mechanical_effect: str = Field(
        ..., description="How this terrain affects combat/interaction mechanically"
    )
    can_be_exploited: bool = True


class Enemy(BaseModel):
    """A single enemy type in an encounter."""

    name: str
    cr: float = Field(..., ge=0.0, le=30.0)
    count: int = Field(..., ge=1)
    role: str = Field(
        ...,
        description="tactical role: bruiser / controller / ranged / support / minion / boss",
    )
    special_abilities: list[str] = Field(default_factory=list)
    tactics: str = Field(
        ..., description="How this enemy fights — informs DM play"
    )
    morale_threshold: str = Field(
        ...,
        description="When/if this enemy flees, surrenders, or fights to the death",
    )

    @field_validator("cr")
    @classmethod
    def cr_sane(cls, v: float) -> float:
        valid = {0, 0.125, 0.25, 0.5} | set(range(1, 31))
        # Approximate check
        if v < 0 or v > 30:
            raise ValueError(f"CR {v} out of range")
        return v

    @property
    def xp_value(self) -> int:
        """Approximate XP from DMG table."""
        cr_xp = {
            0: 10, 0.125: 25, 0.25: 50, 0.5: 100,
            1: 200, 2: 450, 3: 700, 4: 1100, 5: 1800,
            6: 2300, 7: 2900, 8: 3900, 9: 5000, 10: 5900,
            11: 7200, 12: 8400, 13: 10000, 14: 11500, 15: 13000,
            16: 15000, 17: 18000, 18: 20000, 19: 22000, 20: 25000,
            21: 33000, 22: 41000, 23: 50000, 24: 62000, 25: 75000,
            26: 90000, 27: 105000, 28: 120000, 29: 135000, 30: 155000,
        }
        return cr_xp.get(self.cr, int(self.cr * 1000)) * self.count


class EncounterReward(BaseModel):
    description: str
    is_guaranteed: bool = True
    condition: str | None = None


class Encounter(BaseModel):
    """
    A fully specified encounter with tactical depth, narrative purpose,
    and balance validation data.
    """

    encounter_id: str
    title: str
    type: EncounterType
    quest_id: str = Field(..., description="Which quest this encounter belongs to")
    difficulty: EncounterDifficulty
    narrative_purpose: str = Field(
        ..., description="Why this encounter exists in the story"
    )

    # Combat setup (optional for non-combat)
    enemies: list[Enemy] = Field(default_factory=list)
    environment: str
    terrain_features: list[TerrainFeature] = Field(default_factory=list)
    tactical_elements: list[str] = Field(
        default_factory=list,
        description="Tactical wrinkles: ambush, hostage, environmental hazard, etc.",
    )

    # Player options
    alternate_approaches: list[str] = Field(
        default_factory=list,
        description="Non-combat paths: sneak past, negotiate, trick, etc.",
    )
    success_conditions: list[str] = Field(..., min_length=1)
    failure_consequences: str
    partial_success_outcome: str | None = None

    # Balance data
    party_size_assumed: int = Field(..., ge=1, le=8)
    avg_party_level_assumed: float = Field(..., ge=1.0, le=20.0)
    total_encounter_xp: int = Field(0, ge=0)
    scaling_notes: str = Field(
        ...,
        description="How to adjust if party is smaller/larger or higher/lower level",
    )

    # Rewards
    rewards: list[EncounterReward] = Field(default_factory=list)

    # Design notes
    design_reasoning: str = Field(
        ...,
        description="Balance and encounter-design reasoning trace",
    )

    @model_validator(mode="after")
    def compute_xp_if_missing(self) -> "Encounter":
        if self.total_encounter_xp == 0 and self.enemies:
            self.total_encounter_xp = sum(e.xp_value for e in self.enemies)
        return self

    @model_validator(mode="after")
    def combat_needs_enemies(self) -> "Encounter":
        if self.type == EncounterType.COMBAT and not self.enemies:
            raise ValueError("Combat encounters must define at least one enemy")
        return self

    def xp_per_player(self) -> float:
        if self.party_size_assumed == 0:
            return 0.0
        return self.total_encounter_xp / self.party_size_assumed
