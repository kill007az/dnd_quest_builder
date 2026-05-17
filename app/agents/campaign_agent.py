"""
Campaign Agent — top-level entry point for campaign generation.

Orchestrates:
1. Input parsing
2. Clarification loop (if needed)
3. Pipeline execution
4. Memory initialisation
5. Output export

This is the agent the Discord bot or CLI calls.
"""

from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Callable

from ..agents.clarification_agent import ClarificationAgent
from ..memory.campaign_memory import CampaignMemoryManager
from ..orchestration.pipeline import CampaignPipeline, FinalCampaign
from ..schemas.campaign import CampaignInput, CampaignTone, CampaignLength, MagicLevel
from ..schemas.characters import PartyComposition, PlayerCharacter
from ..utils.llm_gateway import LLMGatewayV2
from ..utils.logging_utils import display, get_logger, setup_logging

logger = get_logger(__name__)


class CampaignAgent:
    """
    Top-level campaign generation agent.

    Auth lives inside the llm_gatewayV2 service — this agent just needs to
    know where the gateway listens (default http://localhost:8100). Pass
    provider/reasoning if you want to pin them; otherwise the gateway runs
    capability-aware failover across all 7 providers.

    Usage:
        agent = CampaignAgent()                            # full auto
        agent = CampaignAgent(provider="gr", reasoning="medium")
    """

    def __init__(
        self,
        base_url: str | None = None,
        provider: str | None = None,
        model: str | None = None,
        reasoning: str | None = "medium",
        max_tokens: int = 8192,
        memory_dir: str = "./campaigns",
        log_level: str = "INFO",
        answer_fn: Callable | None = None,
    ) -> None:
        setup_logging(log_level)

        self.gateway = LLMGatewayV2(
            base_url=base_url,
            model=model,
            max_tokens=max_tokens,
            default_provider=provider,
            default_reasoning=reasoning,
        )
        self.pipeline = CampaignPipeline(self.gateway)
        self.memory_manager = CampaignMemoryManager(memory_dir)
        self.clarification_agent = ClarificationAgent(answer_fn=answer_fn)

    async def generate(
        self,
        party: PartyComposition,
        campaign_input: CampaignInput,
        campaign_id: str | None = None,
        export_path: str | None = None,
    ) -> FinalCampaign:
        """
        Full campaign generation flow.

        1. Detect missing information
        2. Run clarification loop if needed
        3. Execute 12-stage pipeline
        4. Initialise campaign memory
        5. Export to JSON if path provided
        """
        from ..tools.party_tools import detect_missing_info

        cid = campaign_id or str(uuid.uuid4())[:8]
        display.stage_header("Campaign Agent", f"Campaign ID: {cid}")

        # Step 1: Detect missing info early
        display.info("Pre-checking campaign input for missing information...")
        missing = await detect_missing_info(self.gateway, party, campaign_input)

        # Step 2: Clarification loop
        clarification_answers: dict[str, str] = {}
        if not missing.has_sufficient_info:
            clarification_answers = await self.clarification_agent.run(
                missing, campaign_input
            )

        # Step 3: Pipeline execution
        campaign = await self.pipeline.run(
            party=party,
            campaign_input=campaign_input,
            clarification_answers=clarification_answers,
        )
        campaign.campaign_id = cid

        # Step 4: Initialise memory
        self.memory_manager.new(
            campaign_id=cid,
            campaign_title=campaign.campaign_plan.title,
            party=party,
        )
        memory_path = self.memory_manager.save()
        display.success(f"Campaign memory initialised: {memory_path}")

        # Step 5: Export
        if export_path:
            self._export(campaign, export_path)

        return campaign

    async def continue_session(
        self,
        campaign_id: str,
        session_events: list[dict] | None = None,
    ) -> None:
        """
        Continue an existing campaign — load memory, apply session events, save.
        """
        memory = self.memory_manager.load(campaign_id)
        session = self.memory_manager.start_session()
        display.stage_header("Session Continuation", f"Session {session}")

        if session_events:
            for event in session_events:
                event_type = event.get("type")
                if event_type == "complete_quest":
                    self.memory_manager.complete_quest(event["quest_id"])
                elif event_type == "faction_delta":
                    self.memory_manager.apply_faction_delta(
                        event["faction_id"], event["delta"], event.get("reason", "")
                    )
                elif event_type == "discover_lore":
                    self.memory_manager.discover_lore(**event["data"])
                elif event_type == "world_flag":
                    self.memory_manager.set_world_flag(event["key"], event["value"])

        self.memory_manager.save()
        display.success(f"Session {session} saved for campaign {campaign_id}")

    def _export(self, campaign: FinalCampaign, path: str) -> None:
        out = Path(path)
        out.parent.mkdir(parents=True, exist_ok=True)
        export_data = campaign.to_export_dict()
        out.write_text(json.dumps(export_data, indent=2, default=str), encoding="utf-8")
        display.success(f"Campaign exported to: {out}")
