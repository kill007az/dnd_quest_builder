"""
Campaign-level schemas: CampaignInput → CampaignPlan → Acts → Arcs.
Hierarchical decomposition is encoded in the type structure itself.
"""

from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, Field, field_validator, model_validator


class CampaignTone(str, Enum):
    HEROIC = "heroic"
    DARK = "dark"
    POLITICAL = "political"
    MYSTERY = "mystery"
    ADVENTURE = "adventure"
    HORROR = "horror"
    COMEDY = "comedy"
    EPIC = "epic"


class CampaignLength(str, Enum):
    ONE_SHOT = "one_shot"           # 1 session
    SHORT = "short"                 # 2–5 sessions
    MEDIUM = "medium"               # 6–15 sessions
    LONG = "long"                   # 16–30 sessions
    MEGA = "mega"                   # 30+ sessions


class MagicLevel(str, Enum):
    LOW = "low"
    STANDARD = "standard"
    HIGH = "high"
    VERY_HIGH = "very_high"


class LegalityLevel(str, Enum):
    LAWFUL = "lawful"       # Clear laws, consequences for breaking them
    FRONTIER = "frontier"   # Loose / inconsistent law
    WILD = "wild"           # No law, might makes right


class CampaignInput(BaseModel):
    """
    Raw DM input — everything the system knows before analysis.
    Intentionally permissive; validation happens in analysis stage.
    """

    party_description: str = Field(
        ...,
        min_length=10,
        description="Free-text or structured party description",
    )
    setting_description: str | None = Field(
        None, description="World / region description if known"
    )
    tone: CampaignTone | None = Field(None)
    length: CampaignLength | None = Field(None)
    magic_level: MagicLevel | None = Field(None)
    lethality_level: str | None = Field(
        None, description="low / medium / high — how deadly the DM wants it"
    )
    political_focus: bool | None = Field(None)
    exploration_preference: str | None = Field(
        None, description="dungeon-crawl / wilderness / urban / mixed"
    )
    special_constraints: list[str] = Field(
        default_factory=list,
        description="Things to avoid or include by DM request",
    )
    additional_context: str | None = Field(None)


class Arc(BaseModel):
    """
    A narrative arc within an act.
    Tracks quest IDs and dependency relationships.
    """

    arc_id: str = Field(..., description="Unique ID, e.g. 'act1_arc2'")
    title: str
    summary: str
    themes: list[str] = Field(default_factory=list)
    quest_ids: list[str] = Field(
        default_factory=list, description="Ordered quest IDs in this arc"
    )
    prerequisite_arc_ids: list[str] = Field(
        default_factory=list,
        description="Arcs that must resolve before this one begins",
    )
    faction_ids_involved: list[str] = Field(default_factory=list)
    npc_ids_key: list[str] = Field(
        default_factory=list, description="NPCs that drive this arc"
    )
    lore_reveals: list[str] = Field(
        default_factory=list, description="World secrets revealed during this arc"
    )
    estimated_sessions: int = Field(..., ge=1)
    player_agency_moments: list[str] = Field(
        default_factory=list,
        description="Key decision points that shape outcomes",
    )

    @field_validator("arc_id")
    @classmethod
    def arc_id_format(cls, v: str) -> str:
        return v.strip().lower().replace(" ", "_")


class Act(BaseModel):
    """
    A major story act containing multiple arcs.
    Acts form the top level of the hierarchical plan.
    """

    act_number: int = Field(..., ge=1, le=10)
    title: str
    summary: str
    themes: list[str] = Field(default_factory=list)
    arcs: list[Arc] = Field(..., min_length=1)
    opening_hook: str = Field(..., description="How the act begins for the players")
    climax_event: str = Field(..., description="The act's peak dramatic moment")
    resolution: str = Field(..., description="How the act concludes")
    estimated_sessions: int = Field(..., ge=1)

    @property
    def all_quest_ids(self) -> list[str]:
        ids: list[str] = []
        for arc in self.arcs:
            ids.extend(arc.quest_ids)
        return ids

    @property
    def all_faction_ids(self) -> list[str]:
        ids: set[str] = set()
        for arc in self.arcs:
            ids.update(arc.faction_ids_involved)
        return list(ids)


class DependencyGraph(BaseModel):
    """
    Explicit dependency mapping for the whole campaign.
    Used by the dependency validator and planner.
    """

    nodes: dict[str, str] = Field(
        ..., description="id -> type ('quest'|'arc'|'npc'|'faction'|'lore')"
    )
    edges: dict[str, list[str]] = Field(
        ...,
        description="node_id -> list of node_ids that MUST exist before this one",
    )
    critical_path: list[str] = Field(
        default_factory=list,
        description="Ordered list of node IDs forming the main story spine",
    )

    def add_dependency(self, dependent: str, requires: str) -> None:
        self.edges.setdefault(dependent, []).append(requires)

    def has_cycle(self) -> bool:
        """Detect dependency cycles via DFS."""
        visited: set[str] = set()
        rec_stack: set[str] = set()

        def dfs(node: str) -> bool:
            visited.add(node)
            rec_stack.add(node)
            for neighbour in self.edges.get(node, []):
                if neighbour not in visited:
                    if dfs(neighbour):
                        return True
                elif neighbour in rec_stack:
                    return True
            rec_stack.discard(node)
            return False

        return any(dfs(n) for n in self.nodes if n not in visited)


class CampaignPlan(BaseModel):
    """
    The fully structured hierarchical campaign plan.
    Output of the plan_campaign_structure tool.
    Acts → Arcs → Quests.
    """

    campaign_id: str = Field(..., description="Unique campaign identifier")
    title: str
    logline: str = Field(..., description="One-sentence campaign premise")
    tone: CampaignTone
    length: CampaignLength
    magic_level: MagicLevel
    lethality_level: str
    setting_summary: str
    central_conflict: str = Field(
        ..., description="The core dramatic tension driving the entire campaign"
    )
    themes: list[str] = Field(min_length=1, max_length=8)
    acts: list[Act] = Field(..., min_length=1)
    dependency_graph: DependencyGraph
    estimated_total_sessions: int = Field(..., ge=1)
    political_landscape: str | None = None
    major_mysteries: list[str] = Field(
        default_factory=list,
        description="Long-form mysteries seeded early and resolved late",
    )
    campaign_end_conditions: list[str] = Field(
        default_factory=list, description="Win/lose/diverge endings"
    )
    # Chain-of-Thought reasoning trace
    planning_reasoning: str = Field(
        ...,
        description=(
            "Hierarchical reasoning trace: "
            "narrative → dependency → pacing → player-agency decomposition"
        ),
    )

    @model_validator(mode="after")
    def session_count_matches_acts(self) -> "CampaignPlan":
        act_total = sum(a.estimated_sessions for a in self.acts)
        if abs(act_total - self.estimated_total_sessions) > 5:
            raise ValueError(
                f"estimated_total_sessions ({self.estimated_total_sessions}) diverges "
                f"from act-level total ({act_total}) by more than 5 — check pacing"
            )
        return self

    @model_validator(mode="after")
    def dependency_graph_no_cycles(self) -> "CampaignPlan":
        if self.dependency_graph.has_cycle():
            raise ValueError("Campaign dependency graph contains a cycle — fix quest ordering")
        return self

    def quest_count(self) -> int:
        return sum(len(arc.quest_ids) for act in self.acts for arc in act.arcs)

    def all_arc_ids(self) -> list[str]:
        return [arc.arc_id for act in self.acts for arc in act.arcs]

    def extra_metadata(self) -> dict[str, Any]:
        return {
            "quest_count": self.quest_count(),
            "arc_count": len(self.all_arc_ids()),
            "act_count": len(self.acts),
        }
