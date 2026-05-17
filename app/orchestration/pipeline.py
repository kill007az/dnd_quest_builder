"""
Main campaign generation pipeline.

Execution order (Session 5 agent execution model):
  1.  Input Analysis        — parse and structure raw input
  2.  Party Analysis        — understand party capabilities
  3.  Missing Info Check    — detect gaps, trigger clarification if needed
  4.  Campaign Planning     — hierarchical plan: acts → arcs → quest IDs
  5.  Dependency Planning   — validate dependency graph
  6.  Worldbuilding         — factions generation
  7.  NPC Generation        — key characters
  8.  Quest Generation      — per-arc quest chains (parallel across arcs)
  9.  Encounter Planning    — per-quest encounters (parallel)
  10. Reward Planning       — per-quest rewards (parallel)
  11. Balance Validation    — XP and reward balance check
  12. Consistency Check     — narrative contradiction detection
  13. Final Assembly        — combine all validated elements

Independent stages (factions, NPCs, quests-per-arc) run in parallel via asyncio.TaskGroup.
"""

from __future__ import annotations

import asyncio
import json
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from ..schemas.analysis import MissingInformation, PartyAnalysis
from ..schemas.campaign import CampaignInput, CampaignPlan
from ..schemas.encounters import Encounter
from ..schemas.factions import Faction
from ..schemas.memory import CampaignMemory
from ..schemas.npcs import NPC
from ..schemas.quests import QuestChain, DependencyGraph
from ..schemas.rewards import RewardPackage
from ..schemas.trace import AgentTrace, ReasoningStage, ReasoningStep
from ..schemas.validation import ValidationReport
from ..schemas.characters import PartyComposition
from ..tools.party_tools import analyze_party, detect_missing_info
from ..tools.planning_tools import plan_campaign_structure
from ..tools.generation_tools import (
    generate_factions,
    generate_npcs,
    generate_quest_chain,
    generate_encounters,
    generate_rewards,
)
from ..tools.validation_tools import validate_balance, validate_consistency
from ..utils.llm_gateway import LLMGatewayV2
from ..utils.logging_utils import display, get_logger

logger = get_logger(__name__)


# ---------------------------------------------------------------------------
# Final campaign output — the complete structured artifact
# ---------------------------------------------------------------------------

class FinalCampaign(BaseModel):
    """
    The fully assembled, validated campaign.
    Everything downstream of this is DM-facing output.
    """

    campaign_id: str
    generated_at: datetime = Field(default_factory=datetime.utcnow)

    # Analysis
    party_analysis: PartyAnalysis
    missing_information: MissingInformation

    # Plan
    campaign_plan: CampaignPlan

    # World
    factions: list[Faction]
    important_npcs: list[NPC]

    # Quests
    quest_chains: list[QuestChain]

    # Encounters & Rewards
    encounters: list[Encounter]
    reward_packages: list[RewardPackage]

    # Validation
    balance_report: ValidationReport
    consistency_report: ValidationReport

    # Observability
    trace: AgentTrace | None = None

    # Final summary
    final_summary: str = Field(
        ..., description="DM-facing one-page campaign summary"
    )

    @property
    def is_campaign_valid(self) -> bool:
        return self.balance_report.is_valid and self.consistency_report.is_valid

    def to_export_dict(self) -> dict[str, Any]:
        return {
            "campaign_id": self.campaign_id,
            "title": self.campaign_plan.title,
            "is_valid": self.is_campaign_valid,
            "party_analysis": self.party_analysis.model_dump(),
            "missing_information": self.missing_information.model_dump(),
            "campaign_plan": self.campaign_plan.model_dump(),
            "factions": [f.model_dump() for f in self.factions],
            "important_npcs": [n.model_dump() for n in self.important_npcs],
            "quest_flow": [chain.model_dump() for chain in self.quest_chains],
            "encounters": [e.model_dump() for e in self.encounters],
            "rewards": [r.model_dump() for r in self.reward_packages],
            "dependency_graph": self.campaign_plan.dependency_graph.model_dump(),
            "balance_report": self.balance_report.model_dump(),
            "consistency_report": self.consistency_report.model_dump(),
            "final_summary": self.final_summary,
        }


# ---------------------------------------------------------------------------
# Pipeline state
# ---------------------------------------------------------------------------

@dataclass
class PipelineState:
    """Mutable pipeline state threaded through all stages."""

    campaign_id: str = field(default_factory=lambda: str(uuid.uuid4())[:8])
    party: PartyComposition | None = None
    campaign_input: CampaignInput | None = None
    party_analysis: PartyAnalysis | None = None
    missing_info: MissingInformation | None = None
    campaign_plan: CampaignPlan | None = None
    factions: list[Faction] = field(default_factory=list)
    npcs: list[NPC] = field(default_factory=list)
    quest_chains: list[QuestChain] = field(default_factory=list)
    encounters: list[Encounter] = field(default_factory=list)
    reward_packages: list[RewardPackage] = field(default_factory=list)
    balance_report: ValidationReport | None = None
    consistency_report: ValidationReport | None = None
    all_quest_ids: list[str] = field(default_factory=list)
    trace_steps: list[ReasoningStep] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Pipeline
# ---------------------------------------------------------------------------

class CampaignPipeline:
    """
    Structured 12-stage campaign generation pipeline.

    Design: each stage is a separate method with explicit inputs/outputs.
    Stages are chained by PipelineState mutation.
    Independent stages (quest chains, encounters, rewards) use asyncio.TaskGroup.
    """

    def __init__(self, gateway: LLMGatewayV2) -> None:
        self.gateway = gateway

    async def run(
        self,
        party: PartyComposition,
        campaign_input: CampaignInput,
        clarification_answers: dict[str, str] | None = None,
    ) -> FinalCampaign:
        """
        Execute the full 12-stage pipeline.
        Returns a validated FinalCampaign or raises on critical failures.
        """
        state = PipelineState()
        state.party = party
        state.campaign_input = campaign_input

        # Apply clarification answers to campaign input
        if clarification_answers:
            self._apply_clarifications(state.campaign_input, clarification_answers)

        display.stage_header("Campaign Pipeline", "Starting 12-stage generation")

        # --- Stage 1: Party Analysis ---
        display.stage_header("Stage 1", "Party Analysis")
        state.party_analysis = await self._stage_analyze_party(state)

        # --- Stage 2: Missing Info Detection ---
        display.stage_header("Stage 2", "Missing Information Detection")
        state.missing_info = await self._stage_detect_missing_info(state)

        # --- Stage 3: Campaign Planning ---
        display.stage_header("Stage 3", "Hierarchical Campaign Planning")
        state.campaign_plan = await self._stage_plan_campaign(state)

        # --- Stage 4: Dependency Validation ---
        display.stage_header("Stage 4", "Dependency Graph Validation")
        self._stage_validate_dependencies(state)

        # --- Stage 5 & 6: Parallel Worldbuilding (Factions + NPC bootstrap) ---
        display.stage_header("Stage 5+6", "Parallel Worldbuilding — Factions & NPCs")
        await self._stage_worldbuilding_parallel(state)

        # --- Stage 7: Quest Chain Generation (parallel across arcs) ---
        display.stage_header("Stage 7", "Quest Chain Generation")
        await self._stage_generate_quests_parallel(state)

        # --- Stage 8 & 9: Parallel Encounter + Reward Generation ---
        display.stage_header("Stage 8+9", "Parallel Encounter & Reward Generation")
        await self._stage_encounters_rewards_parallel(state)

        # --- Stage 10: Balance Validation ---
        display.stage_header("Stage 10", "Balance Validation")
        state.balance_report = await self._stage_validate_balance(state)

        # --- Stage 11: Consistency Check ---
        display.stage_header("Stage 11", "Consistency Validation")
        state.consistency_report = await self._stage_validate_consistency(state)

        # --- Stage 12: Final Assembly ---
        display.stage_header("Stage 12", "Final Campaign Assembly")
        campaign = await self._stage_assemble(state)

        if campaign.is_campaign_valid:
            display.success(f"Campaign '{campaign.campaign_plan.title}' generated successfully!")
        else:
            display.warning("Campaign generated with validation issues — review reports")

        return campaign

    # ------------------------------------------------------------------
    # Stage implementations
    # ------------------------------------------------------------------

    async def _stage_analyze_party(self, state: PipelineState) -> PartyAnalysis:
        analysis = await analyze_party(self.gateway, state.party)  # type: ignore
        display.info(
            f"Party: {analysis.party_size} characters, avg level {analysis.average_level:.1f}, "
            f"coverage {analysis.role_coverage.coverage_score:.0%}"
        )
        if analysis.role_coverage.missing_roles:
            display.warning(f"Missing roles: {', '.join(analysis.role_coverage.missing_roles)}")
        return analysis

    async def _stage_detect_missing_info(self, state: PipelineState) -> MissingInformation:
        missing = await detect_missing_info(
            self.gateway, state.party, state.campaign_input  # type: ignore
        )
        if not missing.has_sufficient_info:
            display.warning(
                f"Campaign input is missing {len(missing.missing_fields)} required fields"
            )
        else:
            display.success("All required campaign information present")
        return missing

    async def _stage_plan_campaign(self, state: PipelineState) -> CampaignPlan:
        plan = await plan_campaign_structure(
            self.gateway,
            state.party_analysis,  # type: ignore
            state.campaign_input,  # type: ignore
        )
        display.info(
            f"Plan: '{plan.title}' | {len(plan.acts)} acts | "
            f"~{plan.estimated_total_sessions} sessions"
        )
        return plan

    def _stage_validate_dependencies(self, state: PipelineState) -> None:
        graph = state.campaign_plan.dependency_graph  # type: ignore
        if graph.has_cycle():
            display.error("CRITICAL: Dependency cycle detected in campaign plan!")
            raise ValueError("Campaign dependency graph has a cycle — cannot proceed")
        order = graph.topological_sort()
        display.success(
            f"Dependency graph valid: {len(order)} elements in acyclic order"
        )

    async def _stage_worldbuilding_parallel(self, state: PipelineState) -> None:
        """Factions and initial NPC generation run in parallel."""
        async with asyncio.TaskGroup() as tg:
            faction_task = tg.create_task(
                generate_factions(self.gateway, state.campaign_plan)  # type: ignore
            )
            # NPCs need factions first — but we can generate a stub here
            # and enrich post-faction. For simplicity we chain them.

        state.factions = faction_task.result()
        display.info(f"Generated {len(state.factions)} factions")

        state.npcs = await generate_npcs(
            self.gateway,
            state.campaign_plan,  # type: ignore
            state.factions,
            state.party_analysis,  # type: ignore
        )
        display.info(f"Generated {len(state.npcs)} NPCs")

    async def _stage_generate_quests_parallel(self, state: PipelineState) -> None:
        """Generate quest chains for all arcs in parallel."""
        plan = state.campaign_plan  # type: ignore
        all_arcs = [
            (act, arc)
            for act in plan.acts
            for arc in act.arcs
        ]

        if not all_arcs:
            display.warning("No arcs found in campaign plan — skipping quest generation")
            return

        # Determine campaign stage per act
        total_acts = len(plan.acts)

        async def gen_chain(act_idx: int, arc_idx: int, arc_id: str, arc_summary: str, act_context: str) -> QuestChain:
            # Determine stage based on act position
            act_fraction = act_idx / max(total_acts - 1, 1)
            if act_fraction < 0.35:
                stage = "early"
            elif act_fraction < 0.7:
                stage = "mid"
            else:
                stage = "late"

            return await generate_quest_chain(
                gateway=self.gateway,
                arc_id=arc_id,
                arc_summary=arc_summary,
                act_context=act_context,
                party_analysis=state.party_analysis,  # type: ignore
                npcs=state.npcs,
                factions=state.factions,
                campaign_stage=stage,
                existing_quest_ids=state.all_quest_ids,
            )

        tasks = []
        async with asyncio.TaskGroup() as tg:
            for act_idx, (act, arc) in enumerate(all_arcs):
                act_context = f"Act {act.act_number}: {act.title} — {act.summary}"
                t = tg.create_task(
                    gen_chain(
                        act_idx=act_idx,
                        arc_idx=0,
                        arc_id=arc.arc_id,
                        arc_summary=arc.summary,
                        act_context=act_context,
                    )
                )
                tasks.append(t)

        for t in tasks:
            chain = t.result()
            state.quest_chains.append(chain)
            for q in chain.quests:
                if q.quest_id not in state.all_quest_ids:
                    state.all_quest_ids.append(q.quest_id)

        total_quests = sum(len(c.quests) for c in state.quest_chains)
        display.info(
            f"Generated {len(state.quest_chains)} quest chains, {total_quests} total quests"
        )

    async def _stage_encounters_rewards_parallel(self, state: PipelineState) -> None:
        """Generate encounters and rewards for all quests in parallel."""
        # Limit to first quest per chain to manage token budget
        key_quests = [
            (chain, chain.quests[0])
            for chain in state.quest_chains
            if chain.quests
        ]

        async def gen_encounter_and_reward(chain: QuestChain, quest) -> tuple[list[Encounter], RewardPackage]:
            # Determine stage
            plan = state.campaign_plan  # type: ignore
            # Simple heuristic: find which act this arc belongs to
            act_fraction = 0.5
            for i, act in enumerate(plan.acts):
                for arc in act.arcs:
                    if arc.arc_id == quest.arc_id:
                        act_fraction = i / max(len(plan.acts) - 1, 1)
            stage = "early" if act_fraction < 0.35 else ("mid" if act_fraction < 0.7 else "late")

            quest_context = (
                f"Quest: {quest.title}\n"
                f"Summary: {quest.summary}\n"
                f"Hook: {quest.hook}\n"
                f"Location: {quest.location}"
            )

            async with asyncio.TaskGroup() as tg:
                enc_task = tg.create_task(
                    generate_encounters(
                        gateway=self.gateway,
                        quest_id=quest.quest_id,
                        quest_context=quest_context,
                        party_analysis=state.party_analysis,  # type: ignore
                    )
                )
                rew_task = tg.create_task(
                    generate_rewards(
                        gateway=self.gateway,
                        quest_id=quest.quest_id,
                        quest_title=quest.title,
                        party_analysis=state.party_analysis,  # type: ignore
                        campaign_stage=stage,
                        arc_themes=chain.quests[0].objectives[0].description.split()[:3] if chain.quests[0].objectives else [],
                    )
                )

            return enc_task.result(), rew_task.result()

        tasks = []
        async with asyncio.TaskGroup() as tg:
            for chain, quest in key_quests:
                t = tg.create_task(gen_encounter_and_reward(chain, quest))
                tasks.append(t)

        for t in tasks:
            encs, rew = t.result()
            state.encounters.extend(encs)
            state.reward_packages.append(rew)

        display.info(
            f"Generated {len(state.encounters)} encounters, {len(state.reward_packages)} reward packages"
        )

    async def _stage_validate_balance(self, state: PipelineState) -> ValidationReport:
        report = await validate_balance(
            self.gateway,
            state.encounters,
            state.reward_packages,
            state.party_analysis,  # type: ignore
        )
        display.validation_block(
            report.is_valid,
            f"{report.critical_count} critical, {report.warning_count} warnings",
        )
        return report

    async def _stage_validate_consistency(self, state: PipelineState) -> ValidationReport:
        report = await validate_consistency(
            self.gateway,
            state.npcs,
            state.factions,
            state.quest_chains,
        )
        display.validation_block(
            report.is_valid,
            f"{report.critical_count} critical, {report.warning_count} warnings",
        )
        return report

    async def _stage_assemble(self, state: PipelineState) -> FinalCampaign:
        plan = state.campaign_plan  # type: ignore
        summary = self._build_summary(state)

        return FinalCampaign(
            campaign_id=state.campaign_id,
            party_analysis=state.party_analysis,  # type: ignore
            missing_information=state.missing_info,  # type: ignore
            campaign_plan=plan,
            factions=state.factions,
            important_npcs=state.npcs,
            quest_chains=state.quest_chains,
            encounters=state.encounters,
            reward_packages=state.reward_packages,
            balance_report=state.balance_report,  # type: ignore
            consistency_report=state.consistency_report,  # type: ignore
            final_summary=summary,
        )

    def _build_summary(self, state: PipelineState) -> str:
        plan = state.campaign_plan  # type: ignore
        analysis = state.party_analysis  # type: ignore
        total_quests = sum(len(c.quests) for c in state.quest_chains)
        balance = state.balance_report  # type: ignore
        consistency = state.consistency_report  # type: ignore

        faction_names = ", ".join(f.name for f in state.factions)
        villain = next(
            (n for n in state.npcs if n.role.value == "villain"), None
        )
        villain_line = f"Main antagonist: {villain.name}" if villain else ""

        return (
            f"# {plan.title}\n\n"
            f"{plan.logline}\n\n"
            f"## Campaign Overview\n"
            f"- **Tone:** {plan.tone.value} | **Length:** {plan.length.value} "
            f"(~{plan.estimated_total_sessions} sessions)\n"
            f"- **Setting:** {plan.setting_summary}\n"
            f"- **Central conflict:** {plan.central_conflict}\n"
            f"- **Themes:** {', '.join(plan.themes)}\n\n"
            f"## Party\n"
            f"- {analysis.party_size} characters, average level {analysis.average_level:.1f}\n"
            f"- Recommended difficulty: {analysis.recommended_encounter_difficulty}\n"
            f"- Coverage: {analysis.role_coverage.coverage_score:.0%}\n\n"
            f"## Structure\n"
            f"- {len(plan.acts)} acts | {len(state.quest_chains)} arcs | {total_quests} quests\n"
            f"- {len(state.encounters)} encounters | {len(state.reward_packages)} reward packages\n\n"
            f"## Key Factions\n{faction_names}\n\n"
            f"## Key NPCs\n"
            + "\n".join(
                f"- **{n.name}** ({n.role.value}): {n.public_motivation}"
                for n in state.npcs[:5]
            )
            + f"\n\n{villain_line}\n\n"
            f"## Validation\n"
            f"- Balance: {'✓ Valid' if balance.is_valid else f'✗ {balance.critical_count} critical issues'}\n"
            f"- Consistency: {'✓ Valid' if consistency.is_valid else f'✗ {consistency.critical_count} critical issues'}\n"
        )

    def _apply_clarifications(
        self,
        campaign_input: CampaignInput,
        answers: dict[str, str],
    ) -> None:
        """Apply DM answers to clarification questions back into campaign_input."""
        from ..schemas.campaign import CampaignTone, CampaignLength, MagicLevel

        field_map = {
            "campaign_tone": ("tone", CampaignTone),
            "campaign_length": ("length", CampaignLength),
            "magic_level": ("magic_level", MagicLevel),
            "lethality_level": ("lethality_level", None),
            "political_focus": ("political_focus", None),
        }

        for field_key, answer in answers.items():
            if field_key in field_map:
                attr, enum_cls = field_map[field_key]
                try:
                    if enum_cls is not None:
                        setattr(campaign_input, attr, enum_cls(answer.lower()))
                    else:
                        setattr(campaign_input, attr, answer)
                except (ValueError, KeyError):
                    logger.warning(
                        "Could not apply clarification %s=%s", field_key, answer
                    )
