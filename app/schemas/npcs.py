"""NPC schemas — every important character is a validated, dependency-tracked object."""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field, model_validator


class NPCRole(str, Enum):
    VILLAIN = "villain"
    ALLY = "ally"
    PATRON = "patron"
    ANTAGONIST = "antagonist"
    INFORMANT = "informant"
    NEUTRAL = "neutral"
    WILD_CARD = "wild_card"
    MIRROR = "mirror"          # Reflects a PC's possible future


class NPCDisposition(str, Enum):
    FRIENDLY = "friendly"
    INDIFFERENT = "indifferent"
    SUSPICIOUS = "suspicious"
    HOSTILE = "hostile"
    FEARFUL = "fearful"


class NPCEvolutionState(BaseModel):
    """How an NPC changes across the campaign based on player choices."""

    trigger: str = Field(..., description="What event causes this evolution")
    new_disposition: NPCDisposition
    new_motivation: str | None = None
    narrative_consequence: str = Field(
        ..., description="What changes in the world / story"
    )


class NPCRelationship(BaseModel):
    target_npc_id: str
    relationship_type: str = Field(
        ...,
        description="e.g. 'rival', 'mentor', 'lover', 'blackmailer', 'sibling'",
    )
    is_known_to_players: bool = False


class NPCStats(BaseModel):
    """Combat statistics for NPCs that might fight the party."""

    challenge_rating: float = Field(..., ge=0.0, le=30.0)
    hit_points: int = Field(..., ge=1)
    armor_class: int = Field(..., ge=5, le=30)
    notable_abilities: list[str] = Field(default_factory=list)
    is_legendary: bool = False
    legendary_actions: list[str] = Field(default_factory=list)
    lair_actions: list[str] = Field(default_factory=list)


class NPC(BaseModel):
    """
    A fully specified NPC with motivation, secrets, relationships,
    and possible narrative evolution paths.
    """

    npc_id: str = Field(..., description="Unique slug, e.g. 'lord_halverson'")
    name: str
    role: NPCRole
    faction_id: str | None = Field(None, description="Primary faction affiliation")
    location: str = Field(..., description="Where players typically find this NPC")

    # Motivation stack — surface vs. hidden
    public_motivation: str = Field(
        ..., description="What this NPC appears to want"
    )
    true_motivation: str = Field(
        ..., description="Their real driving need — revealed over time"
    )
    hidden_agenda: str = Field(
        ...,
        description="Active plans the NPC is pursuing without player knowledge",
    )

    # Personality
    personality_traits: list[str] = Field(..., min_length=2, max_length=5)
    ideals: list[str] = Field(default_factory=list)
    bonds: list[str] = Field(default_factory=list)
    flaws: list[str] = Field(default_factory=list)
    dialogue_style: str = Field(
        ...,
        description="How this NPC speaks, e.g. 'clipped military precision', 'folksy riddles'",
    )

    # Secrets — ranked by reveal timing
    secrets: list[str] = Field(
        default_factory=list,
        description="Ordered from soonest to latest reveal",
    )

    # Relationships
    relationships: list[NPCRelationship] = Field(default_factory=list)

    # Campaign integration
    quest_ids_involved: list[str] = Field(
        default_factory=list,
        description="Quests this NPC is part of",
    )
    initial_disposition: NPCDisposition = NPCDisposition.INDIFFERENT
    possible_evolutions: list[NPCEvolutionState] = Field(
        default_factory=list,
        description="How this NPC can change based on player choices",
    )

    # Optional combat stats
    combat_stats: NPCStats | None = None

    # Design notes
    thematic_purpose: str = Field(
        ...,
        description="Why this NPC exists in the campaign's thematic architecture",
    )

    @model_validator(mode="after")
    def villain_has_stats(self) -> "NPC":
        if self.role == NPCRole.VILLAIN and self.combat_stats is None:
            # Warning rather than hard error — some villains are purely political
            pass
        return self

    def surface_summary(self) -> str:
        """What a player observing this NPC would notice."""
        return (
            f"{self.name} ({self.role.value}) — {self.public_motivation}. "
            f"Style: {self.dialogue_style}."
        )
