"""Faction schemas — political and organizational actors in the campaign world."""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field, field_validator


class FactionAlignment(str, Enum):
    LAWFUL_GOOD = "lawful_good"
    NEUTRAL_GOOD = "neutral_good"
    CHAOTIC_GOOD = "chaotic_good"
    LAWFUL_NEUTRAL = "lawful_neutral"
    TRUE_NEUTRAL = "true_neutral"
    CHAOTIC_NEUTRAL = "chaotic_neutral"
    LAWFUL_EVIL = "lawful_evil"
    NEUTRAL_EVIL = "neutral_evil"
    CHAOTIC_EVIL = "chaotic_evil"


class RelationshipType(str, Enum):
    ALLIED = "allied"
    FRIENDLY = "friendly"
    NEUTRAL = "neutral"
    SUSPICIOUS = "suspicious"
    HOSTILE = "hostile"
    AT_WAR = "at_war"
    SECRET_ALLY = "secret_ally"
    SECRET_ENEMY = "secret_enemy"


class FactionRelationship(BaseModel):
    """Directional relationship between two factions."""

    target_faction_id: str
    relationship: RelationshipType
    reason: str = Field(..., description="Why this relationship exists")
    is_public: bool = Field(True, description="Whether players can learn this easily")


class FactionResource(BaseModel):
    category: str = Field(..., description="military / economic / arcane / political / information")
    description: str
    strength: str = Field(..., description="weak / moderate / strong / overwhelming")


class Faction(BaseModel):
    """
    A political, religious, criminal, or other organizational actor.
    Deeply structured to support dependency-aware quest generation.
    """

    faction_id: str = Field(..., description="Unique slug, e.g. 'iron_covenant'")
    name: str
    alignment: FactionAlignment
    archetype: str = Field(
        ...,
        description="E.g. 'merchant guild', 'undead cult', 'city watch', 'dragon cult'",
    )
    goals: list[str] = Field(..., min_length=1, description="What the faction wants")
    methods: list[str] = Field(..., description="How they pursue their goals")
    resources: list[FactionResource] = Field(default_factory=list)
    territory: str = Field(..., description="Where they operate")
    key_npc_ids: list[str] = Field(
        default_factory=list, description="IDs of NPCs who lead or represent this faction"
    )
    relationships: list[FactionRelationship] = Field(default_factory=list)
    hidden_agenda: str = Field(
        ...,
        description="True goal not revealed to players at campaign start",
    )
    public_persona: str = Field(
        ...,
        description="How the faction presents itself to the world",
    )
    player_entry_points: list[str] = Field(
        default_factory=list,
        description="How players naturally encounter / join this faction",
    )
    quest_hooks: list[str] = Field(
        default_factory=list,
        description="Quest seeds this faction provides",
    )
    standing_scale: dict[str, str] = Field(
        default_factory=dict,
        description="standing_level -> description, e.g. {'hostile': 'They will attack on sight'}",
    )

    @field_validator("faction_id")
    @classmethod
    def normalise_id(cls, v: str) -> str:
        return v.strip().lower().replace(" ", "_")

    def relationship_with(self, other_id: str) -> RelationshipType | None:
        for rel in self.relationships:
            if rel.target_faction_id == other_id:
                return rel.relationship
        return None
