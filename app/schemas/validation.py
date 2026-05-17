"""
Validation schemas — explicit, structured validation reports.
No silent failures. Every issue is named, categorised, and actionable.
"""

from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, Field, model_validator


class ValidationSeverity(str, Enum):
    CRITICAL = "critical"       # Must fix before campaign runs
    WARNING = "warning"         # Should fix; may cause problems
    INFO = "info"               # Observation; DM's discretion


class ValidationCategory(str, Enum):
    LORE = "lore"               # World/lore contradiction
    BALANCE = "balance"         # Encounter / reward imbalance
    DEPENDENCY = "dependency"   # Quest / arc dependency issue
    CONSISTENCY = "consistency" # NPC / faction consistency
    PACING = "pacing"           # Session pacing problem
    PROGRESSION = "progression" # Level / reward progression
    CONTINUITY = "continuity"   # Multi-session continuity


class ValidationIssue(BaseModel):
    """A single identified problem, fully described and actionable."""

    issue_id: str
    severity: ValidationSeverity
    category: ValidationCategory
    title: str = Field(..., description="Short human-readable summary")
    description: str = Field(..., description="Full description of the problem")
    affected_element_ids: list[str] = Field(
        default_factory=list,
        description="IDs of quests, NPCs, factions, etc. involved",
    )
    suggested_fix: str = Field(
        ..., description="Concrete recommended resolution"
    )
    auto_fixable: bool = Field(
        False, description="True if the system can auto-resolve this"
    )

    @model_validator(mode="after")
    def critical_needs_fix(self) -> "ValidationIssue":
        if self.severity == ValidationSeverity.CRITICAL and not self.suggested_fix:
            raise ValueError("Critical issues must include a suggested_fix")
        return self


class BalanceMetrics(BaseModel):
    """Numerical balance snapshot for a campaign or encounter set."""

    avg_xp_per_session: float
    magic_item_count_early: int
    magic_item_count_mid: int
    magic_item_count_late: int
    legendary_item_count: int
    estimated_gold_total: int
    encounter_difficulty_distribution: dict[str, int] = Field(
        default_factory=dict,
        description="difficulty -> count",
    )
    deadliest_single_encounter_xp: int
    heal_access_per_day: str


class ValidationReport(BaseModel):
    """
    Full structured output of a validation pass.
    Consumed by the orchestration layer to decide whether to retry or emit final output.
    """

    report_id: str
    campaign_id: str
    is_valid: bool = Field(
        ...,
        description="True only if zero CRITICAL issues remain",
    )
    total_issues: int
    critical_count: int
    warning_count: int
    info_count: int
    issues: list[ValidationIssue] = Field(default_factory=list)
    balance_metrics: BalanceMetrics | None = None
    overall_assessment: str = Field(
        ...,
        description="One-paragraph narrative summary of campaign health",
    )
    recommendations: list[str] = Field(
        default_factory=list,
        description="Prioritised list of improvement suggestions",
    )
    # CoT trace
    validation_reasoning: str = Field(
        ...,
        description=(
            "Step-by-step reasoning trace over each validation category: "
            "lore → balance → dependency → consistency → pacing"
        ),
    )
    auto_fixed_issues: list[str] = Field(
        default_factory=list,
        description="Issue IDs that were auto-resolved before this report was finalised",
    )

    @model_validator(mode="after")
    def counts_match(self) -> "ValidationReport":
        self.total_issues = len(self.issues)
        self.critical_count = sum(
            1 for i in self.issues if i.severity == ValidationSeverity.CRITICAL
        )
        self.warning_count = sum(
            1 for i in self.issues if i.severity == ValidationSeverity.WARNING
        )
        self.info_count = sum(
            1 for i in self.issues if i.severity == ValidationSeverity.INFO
        )
        self.is_valid = self.critical_count == 0
        return self

    def critical_issues(self) -> list[ValidationIssue]:
        return [i for i in self.issues if i.severity == ValidationSeverity.CRITICAL]

    def by_category(self, category: ValidationCategory) -> list[ValidationIssue]:
        return [i for i in self.issues if i.category == category]
