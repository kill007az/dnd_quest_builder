"""
Campaign execution state — typed container for all live pipeline state.

Separate from CampaignMemory (which is persisted between sessions).
CampaignState is the in-memory state during a single generation run.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from ..schemas.analysis import MissingInformation, PartyAnalysis
from ..schemas.campaign import CampaignPlan
from ..schemas.encounters import Encounter
from ..schemas.factions import Faction
from ..schemas.npcs import NPC
from ..schemas.quests import QuestChain
from ..schemas.rewards import RewardPackage
from ..schemas.validation import ValidationReport
from ..schemas.trace import AgentTrace


@dataclass
class CampaignState:
    """
    Live state during campaign generation.
    Threaded through all pipeline stages.
    Separate from persistent CampaignMemory.
    """

    # Identity
    campaign_id: str = field(default_factory=lambda: str(uuid.uuid4())[:8])
    started_at: datetime = field(default_factory=datetime.utcnow)

    # Stage completion flags (enables resume/checkpoint)
    stage_complete: dict[str, bool] = field(default_factory=lambda: {
        "party_analysis": False,
        "missing_info": False,
        "clarification": False,
        "campaign_planning": False,
        "dependency_validation": False,
        "faction_generation": False,
        "npc_generation": False,
        "quest_generation": False,
        "encounter_generation": False,
        "reward_generation": False,
        "balance_validation": False,
        "consistency_validation": False,
        "final_assembly": False,
    })

    # Generated content
    party_analysis: PartyAnalysis | None = None
    missing_info: MissingInformation | None = None
    clarification_answers: dict[str, str] = field(default_factory=dict)
    campaign_plan: CampaignPlan | None = None
    factions: list[Faction] = field(default_factory=list)
    npcs: list[NPC] = field(default_factory=list)
    quest_chains: list[QuestChain] = field(default_factory=list)
    encounters: list[Encounter] = field(default_factory=list)
    reward_packages: list[RewardPackage] = field(default_factory=list)

    # Validation
    balance_report: ValidationReport | None = None
    consistency_report: ValidationReport | None = None

    # Tracking
    all_quest_ids: list[str] = field(default_factory=list)
    all_npc_ids: list[str] = field(default_factory=list)
    all_faction_ids: list[str] = field(default_factory=list)

    # Observability
    trace: AgentTrace | None = None
    generation_errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def mark_complete(self, stage: str) -> None:
        if stage in self.stage_complete:
            self.stage_complete[stage] = True

    def is_complete(self) -> bool:
        return all(self.stage_complete.values())

    def completed_stages(self) -> list[str]:
        return [s for s, done in self.stage_complete.items() if done]

    def pending_stages(self) -> list[str]:
        return [s for s, done in self.stage_complete.items() if not done]

    def add_error(self, error: str) -> None:
        self.generation_errors.append(error)

    def add_warning(self, warning: str) -> None:
        self.warnings.append(warning)

    @property
    def has_errors(self) -> bool:
        return len(self.generation_errors) > 0

    def summary(self) -> dict[str, Any]:
        return {
            "campaign_id": self.campaign_id,
            "stages_complete": len(self.completed_stages()),
            "stages_pending": len(self.pending_stages()),
            "factions": len(self.factions),
            "npcs": len(self.npcs),
            "quest_chains": len(self.quest_chains),
            "total_quests": sum(len(c.quests) for c in self.quest_chains),
            "encounters": len(self.encounters),
            "reward_packages": len(self.reward_packages),
            "errors": len(self.generation_errors),
            "warnings": len(self.warnings),
        }
