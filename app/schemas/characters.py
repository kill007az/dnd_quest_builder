"""
Pydantic v2 schemas for player characters and party composition.
Every field has a clear validator; nothing is a raw dict.
"""

from __future__ import annotations

from typing import Annotated

from pydantic import BaseModel, Field, field_validator, model_validator


class PlayerCharacter(BaseModel):
    """A single player character, fully typed."""

    name: str = Field(..., min_length=1, max_length=100, description="Character name")
    player_name: str = Field(..., min_length=1, description="Real player name")
    class_name: str = Field(..., description="D&D class, e.g. Fighter, Wizard")
    subclass: str | None = Field(None, description="Subclass if available")
    level: Annotated[int, Field(ge=1, le=20)] = Field(..., description="Character level")
    race: str = Field(..., description="Character race, e.g. Human, Elf")
    background: str = Field(..., description="Background, e.g. Soldier, Sage")
    key_abilities: list[str] = Field(
        default_factory=list,
        description="Notable abilities, spells, or features",
    )
    special_features: list[str] = Field(
        default_factory=list,
        description="Unique traits relevant to campaign design",
    )
    backstory_hooks: list[str] = Field(
        default_factory=list,
        description="Story hooks the DM can pull on",
    )
    hit_points_approx: int | None = Field(
        None, ge=1, description="Approximate HP for encounter scaling"
    )

    @field_validator("level")
    @classmethod
    def level_in_range(cls, v: int) -> int:
        if not 1 <= v <= 20:
            raise ValueError(f"Level must be 1-20, got {v}")
        return v

    @field_validator("class_name")
    @classmethod
    def normalise_class(cls, v: str) -> str:
        return v.strip().title()

    model_config = {"json_schema_extra": {"examples": [
        {
            "name": "Aeron Ashveil",
            "player_name": "Alice",
            "class_name": "Ranger",
            "subclass": "Gloom Stalker",
            "level": 5,
            "race": "Half-Elf",
            "background": "Outlander",
            "key_abilities": ["Ambush", "Misty Step", "Pass Without Trace"],
            "special_features": ["Favored enemy: Undead"],
            "backstory_hooks": ["Lost family to a necromancer"],
        }
    ]}}


class PartyComposition(BaseModel):
    """Typed representation of the full adventuring party."""

    characters: list[PlayerCharacter] = Field(
        ..., min_length=1, max_length=8, description="All player characters"
    )
    session_zero_notes: str | None = Field(
        None, description="Any agreed campaign boundaries from session 0"
    )

    @property
    def average_level(self) -> float:
        return sum(c.level for c in self.characters) / len(self.characters)

    @property
    def party_size(self) -> int:
        return len(self.characters)

    @property
    def min_level(self) -> int:
        return min(c.level for c in self.characters)

    @property
    def max_level(self) -> int:
        return max(c.level for c in self.characters)

    @model_validator(mode="after")
    def check_level_spread(self) -> "PartyComposition":
        if self.max_level - self.min_level > 4:
            raise ValueError(
                "Level spread > 4 is very unusual — verify character levels are correct"
            )
        return self

    def class_list(self) -> list[str]:
        return [c.class_name for c in self.characters]

    def backstory_hooks_all(self) -> list[str]:
        hooks: list[str] = []
        for c in self.characters:
            for hook in c.backstory_hooks:
                hooks.append(f"{c.name}: {hook}")
        return hooks
