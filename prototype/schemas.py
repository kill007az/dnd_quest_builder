"""
Pydantic v2 schemas for the prototype campaign builder.

The CampaignBlueprint is the *single* return type — it embeds:
  - structured reasoning trace (one ReasoningStep per labeled phase)
  - uncertainty list (fallback protocol output)
  - self-check results (pass/fail per check)
  - multi-turn metadata (turn_number, turn_summary)
  - actual campaign content

Every boundary is Pydantic-validated — no raw dicts.
"""

from __future__ import annotations

from enum import Enum
from typing import Annotated

from pydantic import BaseModel, Field, field_validator, model_validator


# ---------------------------------------------------------------------------
# Reasoning trace primitives
# ---------------------------------------------------------------------------

class Phase(str, Enum):
    REASON = "REASON"
    LOOKUP = "LOOKUP"
    COMPUTE = "COMPUTE"
    GENERATE = "GENERATE"
    SELF_CHECK = "SELF_CHECK"


class ReasoningType(str, Enum):
    NARRATIVE = "NARRATIVE"
    DEPENDENCY = "DEPENDENCY"
    ARITHMETIC = "ARITHMETIC"
    LOGIC = "LOGIC"
    LOOKUP = "LOOKUP"
    BALANCE = "BALANCE"
    VALIDATION = "VALIDATION"


class Confidence(str, Enum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class ReasoningStep(BaseModel):
    """One labeled step in the reasoning trace."""

    step_number: int = Field(..., ge=1)
    phase: Phase
    reasoning_type: ReasoningType
    thought: str = Field(..., min_length=1, max_length=600)
    conclusion: str = Field(..., min_length=1, max_length=600)
    confidence: Confidence


class SelfCheckResult(BaseModel):
    """The pass/fail record for a single mandatory self-check."""

    check_id: str = Field(..., description="e.g. 'CHECK-1', 'CHECK-2'")
    description: str
    status: str = Field(..., pattern="^(PASS|FAIL)$")
    failure_reason: str | None = None
    revision_made: str | None = Field(
        None, description="If status was originally FAIL, what was fixed"
    )

    @model_validator(mode="after")
    def fail_needs_reason(self) -> "SelfCheckResult":
        if self.status == "FAIL" and not self.failure_reason:
            raise ValueError("FAIL status requires failure_reason")
        return self


class Uncertainty(BaseModel):
    """An item the model is not confident about — fallback protocol output."""

    topic: str = Field(..., description="What is uncertain")
    reason: str = Field(..., description="Why it is uncertain")
    fallback_chosen: str = Field(..., description="What value was used instead")
    dm_should_verify: str = Field(..., description="What the DM should confirm")


# ---------------------------------------------------------------------------
# Campaign content primitives
# ---------------------------------------------------------------------------

class Faction(BaseModel):
    faction_id: str
    name: str
    public_persona: str
    hidden_agenda: str
    relationships: dict[str, str] = Field(
        default_factory=dict,
        description="Other faction_id -> relationship descriptor",
    )

    @field_validator("faction_id")
    @classmethod
    def slug(cls, v: str) -> str:
        return v.strip().lower().replace(" ", "_")


class NPC(BaseModel):
    npc_id: str
    name: str
    role: str = Field(..., description="villain / ally / patron / informant / wildcard")
    faction_id: str | None = None
    public_motivation: str
    hidden_motivation: str
    secrets: list[str] = Field(default_factory=list)

    @field_validator("npc_id")
    @classmethod
    def slug(cls, v: str) -> str:
        return v.strip().lower().replace(" ", "_")


class Quest(BaseModel):
    quest_id: str
    title: str
    act_number: int = Field(..., ge=1, le=5)
    summary: str
    hook: str
    prerequisite_quest_ids: list[str] = Field(default_factory=list)
    npc_ids_key: list[str] = Field(default_factory=list)
    faction_ids_involved: list[str] = Field(default_factory=list)
    encounter_difficulty: str = Field(
        ..., pattern="^(easy|medium|hard|deadly)$"
    )
    estimated_sessions: float = Field(..., ge=0.5, le=10.0)

    @field_validator("quest_id")
    @classmethod
    def slug(cls, v: str) -> str:
        return v.strip().lower().replace(" ", "_")


class Act(BaseModel):
    act_number: int = Field(..., ge=1, le=5)
    title: str
    summary: str
    quest_ids: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# The single output type
# ---------------------------------------------------------------------------

class CampaignBlueprint(BaseModel):
    """
    The single, complete output of the prototype campaign builder.

    Contains BOTH the campaign content AND the full reasoning trace
    that produced it — making the prompt's reasoning auditable and
    rubric-compliant.
    """

    # Multi-turn metadata
    turn_number: int = Field(1, ge=1, description="1 on initial build; incremented on refinement")
    turn_summary: str = Field(
        ..., description="What this turn did (e.g. 'initial build' or 'revised act 2 per DM feedback')"
    )

    # Structured reasoning trace (required)
    reasoning_steps: list[ReasoningStep] = Field(
        ..., min_length=5,
        description=(
            "Ordered reasoning trace. Must include at least one step per phase: "
            "REASON, LOOKUP, COMPUTE, GENERATE, SELF_CHECK."
        ),
    )

    # Self-check results (required)
    self_check_results: list[SelfCheckResult] = Field(
        ..., min_length=3,
        description="At minimum CHECK-1 (dependency cycles), CHECK-2 (NPC refs), CHECK-3 (encounter balance).",
    )

    # Fallback / uncertainty protocol output
    uncertainties: list[Uncertainty] = Field(
        default_factory=list,
        description="Items the model is not confident about. May be empty if all decisions were high-confidence.",
    )
    fallbacks_applied: list[str] = Field(
        default_factory=list,
        description="Defaults used because input was incomplete (e.g. 'length: assumed medium').",
    )

    # ----- Campaign content -----
    title: str = Field(..., min_length=3)
    logline: str = Field(..., description="One-sentence campaign premise")
    tone: str = Field(..., description="e.g. heroic, dark, political, mystery, adventure")
    central_conflict: str
    themes: list[str] = Field(..., min_length=1, max_length=6)
    setting_summary: str
    estimated_sessions: int = Field(..., ge=1, le=60)

    acts: list[Act] = Field(..., min_length=1, max_length=5)
    factions: list[Faction] = Field(..., min_length=2, max_length=8)
    npcs: list[NPC] = Field(..., min_length=3, max_length=15)
    quests: list[Quest] = Field(..., min_length=3, max_length=30)

    # ------------------------------------------------------------------
    # Cross-field model validators — these guarantee the prompt's
    # SELF_CHECK protocol was actually followed.
    # ------------------------------------------------------------------

    @model_validator(mode="after")
    def required_phases_present(self) -> "CampaignBlueprint":
        phases = {s.phase for s in self.reasoning_steps}
        required = {Phase.REASON, Phase.LOOKUP, Phase.COMPUTE, Phase.GENERATE, Phase.SELF_CHECK}
        missing = required - phases
        if missing:
            raise ValueError(
                f"Reasoning trace is missing required phases: {[p.value for p in missing]}"
            )
        return self

    @model_validator(mode="after")
    def all_checks_pass(self) -> "CampaignBlueprint":
        # The prompt forbids returning with any FAIL — enforce structurally.
        failing = [c for c in self.self_check_results if c.status == "FAIL" and not c.revision_made]
        if failing:
            raise ValueError(
                f"Self-checks failed without revision: {[c.check_id for c in failing]}"
            )
        return self

    @model_validator(mode="after")
    def no_dependency_cycles(self) -> "CampaignBlueprint":
        """Hard structural check: quest dependency graph must be acyclic."""
        quest_ids = {q.quest_id for q in self.quests}
        edges = {q.quest_id: [d for d in q.prerequisite_quest_ids if d in quest_ids]
                 for q in self.quests}

        # Kahn's algorithm
        in_degree = {qid: 0 for qid in quest_ids}
        for qid, deps in edges.items():
            in_degree[qid] = len(deps)

        queue = [qid for qid, d in in_degree.items() if d == 0]
        visited: list[str] = []
        while queue:
            node = queue.pop(0)
            visited.append(node)
            for other, deps in edges.items():
                if node in deps:
                    in_degree[other] -= 1
                    if in_degree[other] == 0:
                        queue.append(other)

        if len(visited) < len(quest_ids):
            unvisited = quest_ids - set(visited)
            raise ValueError(f"Quest dependency cycle detected involving: {unvisited}")
        return self

    @model_validator(mode="after")
    def npc_references_valid(self) -> "CampaignBlueprint":
        npc_ids = {n.npc_id for n in self.npcs}
        for q in self.quests:
            unknown = [nid for nid in q.npc_ids_key if nid not in npc_ids]
            if unknown:
                raise ValueError(
                    f"Quest '{q.quest_id}' references unknown NPC ids: {unknown}"
                )
        return self

    @model_validator(mode="after")
    def faction_references_valid(self) -> "CampaignBlueprint":
        faction_ids = {f.faction_id for f in self.factions}
        for q in self.quests:
            unknown = [fid for fid in q.faction_ids_involved if fid not in faction_ids]
            if unknown:
                raise ValueError(
                    f"Quest '{q.quest_id}' references unknown faction ids: {unknown}"
                )
        for n in self.npcs:
            if n.faction_id and n.faction_id not in faction_ids:
                raise ValueError(
                    f"NPC '{n.npc_id}' references unknown faction id: {n.faction_id}"
                )
        return self


# ---------------------------------------------------------------------------
# Builder input
# ---------------------------------------------------------------------------

class BuildBrief(BaseModel):
    """The brief input to the prototype builder."""

    party_summary: str = Field(
        ..., min_length=10,
        description="Free-text party description; e.g. 'four level-5 PCs: ranger, cleric, wizard, rogue'",
    )
    preferences: str = Field(
        ..., min_length=5,
        description="Tone, length, magic level, constraints — free text. Missing pieces trigger fallbacks.",
    )
    previous_output_json: str | None = Field(
        None, description="If refining a prior blueprint, pass the prior CampaignBlueprint JSON here"
    )
    dm_feedback: str | None = Field(
        None, description="Multi-turn refinement: specific corrections to apply"
    )
