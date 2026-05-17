"""
Schemas for party analysis and missing-information detection.
These are the first outputs of the reasoning pipeline.
"""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field, field_validator, model_validator


class CapabilityRating(str, Enum):
    NONE = "none"
    WEAK = "weak"
    MODERATE = "moderate"
    STRONG = "strong"
    EXCEPTIONAL = "exceptional"


class RoleCoverage(BaseModel):
    """Boolean+strength map of party role coverage."""

    frontline_tank: bool = Field(False, description="Can absorb sustained melee damage")
    melee_striker: bool = Field(False, description="High melee damage output")
    ranged_striker: bool = Field(False, description="High ranged damage output")
    healer: bool = Field(False, description="Reliable HP restoration")
    arcane_caster: bool = Field(False, description="Arcane magic access")
    divine_caster: bool = Field(False, description="Divine magic access")
    skill_monkey: bool = Field(False, description="Broad skill proficiencies")
    face: bool = Field(False, description="Social/persuasion capability")
    scout: bool = Field(False, description="Stealth and reconnaissance")
    controller: bool = Field(False, description="Crowd control and battlefield shaping")

    @property
    def coverage_score(self) -> float:
        """Fraction of the 10 core roles covered (0.0 – 1.0)."""
        roles = [
            self.frontline_tank, self.melee_striker, self.ranged_striker,
            self.healer, self.arcane_caster, self.divine_caster,
            self.skill_monkey, self.face, self.scout, self.controller,
        ]
        return sum(roles) / len(roles)

    @property
    def missing_roles(self) -> list[str]:
        missing = []
        if not self.frontline_tank:
            missing.append("frontline_tank")
        if not self.healer:
            missing.append("healer")
        if not (self.arcane_caster or self.divine_caster):
            missing.append("spellcaster")
        if not self.scout:
            missing.append("scout")
        if not self.face:
            missing.append("face/social")
        return missing


class PartyStrength(BaseModel):
    """Holistic strength ratings across dimensions relevant to campaign design."""

    combat: CapabilityRating = CapabilityRating.MODERATE
    social: CapabilityRating = CapabilityRating.MODERATE
    exploration: CapabilityRating = CapabilityRating.MODERATE
    stealth: CapabilityRating = CapabilityRating.WEAK
    survivability: CapabilityRating = CapabilityRating.MODERATE
    arcane_utility: CapabilityRating = CapabilityRating.MODERATE


class PartyAnalysis(BaseModel):
    """
    Fully structured output of the analyze_party tool.
    Contains CoT reasoning trace so downstream tools can read intent.
    """

    party_size: int = Field(..., ge=1, le=8)
    average_level: float = Field(..., ge=1.0, le=20.0)
    effective_cr_range: tuple[float, float] = Field(
        ..., description="(min_cr, max_cr) the party can handle"
    )
    role_coverage: RoleCoverage
    strength: PartyStrength
    imbalance_risks: list[str] = Field(
        default_factory=list,
        description="Identified weaknesses that could cause TPKs or frustration",
    )
    optimization_opportunities: list[str] = Field(
        default_factory=list,
        description="Campaign hooks that play to party strengths",
    )
    recommended_encounter_difficulty: str = Field(
        ..., description="trivial / easy / medium / hard / deadly"
    )
    backstory_threads: list[str] = Field(
        default_factory=list,
        description="Character backstory hooks worth weaving into the campaign",
    )
    # Chain-of-Thought trace for transparency
    reasoning_trace: str = Field(
        ...,
        description=(
            "Step-by-step reasoning that produced this analysis. "
            "Includes: role mapping, gap detection, encounter math, "
            "and narrative hook identification."
        ),
    )

    @field_validator("recommended_encounter_difficulty")
    @classmethod
    def valid_difficulty(cls, v: str) -> str:
        allowed = {"trivial", "easy", "medium", "hard", "deadly"}
        if v.lower() not in allowed:
            raise ValueError(f"Difficulty must be one of {allowed}")
        return v.lower()

    @model_validator(mode="after")
    def cr_range_sane(self) -> "PartyAnalysis":
        mn, mx = self.effective_cr_range
        if mn < 0 or mx < mn:
            raise ValueError("effective_cr_range must be (non-negative, >= min)")
        return self


class ClarificationQuestion(BaseModel):
    """A targeted question the system needs answered before planning can proceed."""

    field_key: str = Field(..., description="Internal key, e.g. 'campaign_tone'")
    question: str = Field(..., description="Human-readable question for the DM")
    why_needed: str = Field(
        ..., description="Why this affects campaign generation — prevents silent assumptions"
    )
    options: list[str] | None = Field(
        None, description="Suggested answers if discrete choices apply"
    )
    is_blocking: bool = Field(
        True,
        description="True if campaign generation must wait for this answer",
    )


class MissingInformation(BaseModel):
    """
    Output of the detect_missing_info tool.
    Drives the clarification loop — never silently hallucinate critical assumptions.
    """

    has_sufficient_info: bool = Field(
        ...,
        description="True only when all blocking questions are answered",
    )
    missing_fields: list[str] = Field(
        default_factory=list,
        description="Internal keys for missing required fields",
    )
    clarification_questions: list[ClarificationQuestion] = Field(
        default_factory=list,
    )
    safe_defaults_applied: list[str] = Field(
        default_factory=list,
        description="Non-blocking assumptions made with stated rationale",
    )
    reasoning_trace: str = Field(
        ...,
        description="Reasoning over what is known vs. what is required to plan safely",
    )

    @model_validator(mode="after")
    def consistency_check(self) -> "MissingInformation":
        if self.has_sufficient_info and self.missing_fields:
            raise ValueError(
                "has_sufficient_info=True but missing_fields is non-empty — inconsistent state"
            )
        return self
