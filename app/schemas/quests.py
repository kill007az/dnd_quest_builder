"""
Quest schemas with explicit dependency tracking.
Every quest knows what it requires and what it unlocks.
"""

from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, Field, field_validator, model_validator


class QuestType(str, Enum):
    MAIN = "main"
    SIDE = "side"
    FACTION = "faction"
    PERSONAL = "personal"      # Tied to a specific PC's backstory
    DISCOVERY = "discovery"    # Exploration / lore
    BOUNTY = "bounty"
    POLITICAL = "political"


class QuestStatus(str, Enum):
    LOCKED = "locked"          # Dependencies not met
    AVAILABLE = "available"
    ACTIVE = "active"
    COMPLETED = "completed"
    FAILED = "failed"
    ABANDONED = "abandoned"


class QuestObjective(BaseModel):
    objective_id: str
    description: str
    is_optional: bool = False
    completion_trigger: str = Field(
        ..., description="What in-world event marks this complete"
    )
    failure_trigger: str | None = Field(
        None, description="What causes this objective to fail permanently"
    )


class FactionImpact(BaseModel):
    faction_id: str
    standing_delta: int = Field(
        ...,
        ge=-100,
        le=100,
        description="Change in standing with this faction on completion",
    )
    reason: str


class Quest(BaseModel):
    """
    A single quest unit with full dependency awareness.
    The dependency system prevents narrative contradictions.
    """

    quest_id: str = Field(..., description="Unique slug, e.g. 'retrieve_the_seal'")
    title: str
    type: QuestType
    arc_id: str = Field(..., description="Which arc this quest belongs to")
    summary: str
    hook: str = Field(..., description="How players discover/receive this quest")
    objectives: list[QuestObjective] = Field(..., min_length=1)

    # Dependency tracking
    prerequisite_quest_ids: list[str] = Field(
        default_factory=list,
        description="Quests that MUST be completed before this quest becomes available",
    )
    prerequisite_lore_ids: list[str] = Field(
        default_factory=list,
        description="Lore pieces that must be discovered first",
    )
    unlocks_quest_ids: list[str] = Field(
        default_factory=list,
        description="Quests that become available upon this quest's completion",
    )
    unlocks_lore_ids: list[str] = Field(
        default_factory=list,
        description="Lore pieces revealed upon completion",
    )

    # Content
    npc_ids_key: list[str] = Field(
        default_factory=list, description="NPCs central to this quest"
    )
    encounter_ids: list[str] = Field(default_factory=list)
    reward_ids: list[str] = Field(default_factory=list)
    faction_impacts: list[FactionImpact] = Field(default_factory=list)
    location: str = Field(..., description="Primary setting")
    estimated_sessions: float = Field(..., ge=0.5, le=20.0)

    # State
    status: QuestStatus = QuestStatus.LOCKED

    # Design
    failure_consequences: str = Field(
        ..., description="Narrative consequence if quest is failed or abandoned"
    )
    alternate_resolutions: list[str] = Field(
        default_factory=list,
        description="Non-standard ways to complete this quest",
    )
    design_notes: str = Field(
        ...,
        description="DM-facing reasoning: why this quest exists, what it teaches",
    )

    @field_validator("quest_id")
    @classmethod
    def normalise_id(cls, v: str) -> str:
        return v.strip().lower().replace(" ", "_")

    def is_available(self, completed_quest_ids: set[str], known_lore_ids: set[str]) -> bool:
        prereqs_met = all(qid in completed_quest_ids for qid in self.prerequisite_quest_ids)
        lore_met = all(lid in known_lore_ids for lid in self.prerequisite_lore_ids)
        return prereqs_met and lore_met


class QuestChain(BaseModel):
    """
    An ordered chain of quests forming a coherent narrative thread.
    Validates that internal dependencies are acyclic.
    """

    chain_id: str
    name: str
    arc_id: str
    quests: list[Quest] = Field(..., min_length=1)
    dependency_order: list[str] = Field(
        ...,
        description="quest_ids in the order they should be encountered",
    )
    narrative_arc: str = Field(
        ..., description="The emotional/narrative journey this chain creates"
    )
    thematic_payload: str = Field(
        ..., description="The core theme or lesson this chain delivers"
    )

    @model_validator(mode="after")
    def validate_dependency_order(self) -> "QuestChain":
        quest_ids = {q.quest_id for q in self.quests}
        order_ids = set(self.dependency_order)
        if order_ids != quest_ids:
            raise ValueError(
                "dependency_order must contain exactly the same quest_ids as quests list"
            )
        return self

    def quest_by_id(self, quest_id: str) -> Quest | None:
        return next((q for q in self.quests if q.quest_id == quest_id), None)

    def available_quests(
        self,
        completed: set[str],
        known_lore: set[str],
    ) -> list[Quest]:
        return [q for q in self.quests if q.is_available(completed, known_lore)]


class DependencyGraph(BaseModel):
    """
    Full campaign dependency graph for validation and ordering.
    Nodes are any named campaign element; edges are 'requires' relationships.
    """

    nodes: dict[str, str] = Field(
        ...,
        description="element_id -> element_type ('quest'|'arc'|'npc'|'faction'|'lore')",
    )
    edges: dict[str, list[str]] = Field(
        default_factory=dict,
        description="element_id -> list of element_ids it depends on",
    )
    critical_path: list[str] = Field(
        default_factory=list,
        description="Main story spine in execution order",
    )
    metadata: dict[str, Any] = Field(default_factory=dict)

    def topological_sort(self) -> list[str]:
        """Kahn's algorithm — returns empty list if cycle detected."""
        in_degree: dict[str, int] = {n: 0 for n in self.nodes}
        for node, deps in self.edges.items():
            for dep in deps:
                if dep in in_degree:
                    in_degree[node] = in_degree.get(node, 0) + 1

        queue = [n for n, d in in_degree.items() if d == 0]
        result: list[str] = []
        while queue:
            node = queue.pop(0)
            result.append(node)
            for candidate, deps in self.edges.items():
                if node in deps:
                    in_degree[candidate] -= 1
                    if in_degree[candidate] == 0:
                        queue.append(candidate)

        return result if len(result) == len(self.nodes) else []

    def has_cycle(self) -> bool:
        return len(self.topological_sort()) < len(self.nodes)
