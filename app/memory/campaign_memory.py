"""
Campaign memory management — multi-turn persistence.

Saves and loads CampaignMemory to/from JSON files.
Handles state mutations (quest completions, faction standing changes, world events).
"""

from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any

from ..schemas.memory import (
    CampaignMemory,
    FactionStanding,
    LoreEntry,
    NPCState,
    PlayerDecision,
    WorldEvent,
)
from ..schemas.characters import PartyComposition
from ..schemas.npcs import NPCDisposition, NPC
from ..schemas.quests import QuestStatus
from ..utils.logging_utils import get_logger

logger = get_logger(__name__)


class CampaignMemoryManager:
    """
    Manages persistent campaign state across multiple sessions.

    State flow:
    - load() → previous session's CampaignMemory (or new if first session)
    - mutate state via apply_* methods (all typed, all validated)
    - save() → persist to JSON

    All mutations go through typed methods — no raw dict manipulation.
    """

    def __init__(self, memory_dir: str = "./campaigns") -> None:
        self.memory_dir = Path(memory_dir)
        self.memory_dir.mkdir(parents=True, exist_ok=True)
        self._current: CampaignMemory | None = None

    @property
    def current(self) -> CampaignMemory:
        if self._current is None:
            raise RuntimeError("No campaign loaded — call load() or new() first")
        return self._current

    def campaign_path(self, campaign_id: str) -> Path:
        return self.memory_dir / f"{campaign_id}.json"

    def new(
        self,
        campaign_id: str,
        campaign_title: str,
        party: PartyComposition,
    ) -> CampaignMemory:
        """Initialise a new campaign memory."""
        self._current = CampaignMemory(
            campaign_id=campaign_id,
            campaign_title=campaign_title,
            party=party,
        )
        logger.info("New campaign memory created: %s", campaign_id)
        return self._current

    def load(self, campaign_id: str) -> CampaignMemory:
        """Load an existing campaign memory from disk."""
        path = self.campaign_path(campaign_id)
        if not path.exists():
            raise FileNotFoundError(f"No campaign found: {campaign_id}")

        raw = path.read_text(encoding="utf-8")
        self._current = CampaignMemory.model_validate_json(raw)
        logger.info(
            "Loaded campaign '%s' (session %d)",
            self._current.campaign_title,
            self._current.session_count,
        )
        return self._current

    def save(self) -> Path:
        """Persist current campaign memory to disk."""
        self.current.last_updated = datetime.utcnow()
        path = self.campaign_path(self.current.campaign_id)
        path.write_text(self.current.model_dump_json(indent=2), encoding="utf-8")
        logger.info("Campaign memory saved: %s", path)
        return path

    def list_campaigns(self) -> list[dict[str, str]]:
        """List all saved campaigns."""
        campaigns = []
        for f in self.memory_dir.glob("*.json"):
            try:
                raw = json.loads(f.read_text(encoding="utf-8"))
                campaigns.append({
                    "campaign_id": raw.get("campaign_id", f.stem),
                    "title": raw.get("campaign_title", "Unknown"),
                    "session_count": str(raw.get("session_count", 0)),
                    "last_updated": raw.get("last_updated", ""),
                })
            except Exception:
                pass
        return campaigns

    # ------------------------------------------------------------------
    # Typed mutation methods
    # ------------------------------------------------------------------

    def start_session(self) -> int:
        """Increment session counter and return new session number."""
        self.current.session_count += 1
        logger.info("Session %d started", self.current.session_count)
        return self.current.session_count

    def complete_quest(self, quest_id: str) -> None:
        self.current.record_quest_completion(quest_id)
        logger.info("Quest completed: %s", quest_id)

    def fail_quest(self, quest_id: str) -> None:
        self.current.quest_statuses[quest_id] = QuestStatus.FAILED
        if quest_id in self.current.active_quest_ids:
            self.current.active_quest_ids.remove(quest_id)
        self.current.failed_quest_ids.append(quest_id)
        logger.info("Quest failed: %s", quest_id)

    def activate_quest(self, quest_id: str) -> None:
        self.current.quest_statuses[quest_id] = QuestStatus.ACTIVE
        if quest_id not in self.current.active_quest_ids:
            self.current.active_quest_ids.append(quest_id)

    def apply_faction_delta(self, faction_id: str, delta: int, reason: str) -> None:
        if faction_id not in self.current.faction_standings:
            self.current.faction_standings[faction_id] = FactionStanding(
                faction_id=faction_id, current_standing=0
            )
        self.current.faction_standings[faction_id].apply_delta(delta, reason)
        logger.info(
            "Faction %s: %+d (%s) → %d",
            faction_id,
            delta,
            reason,
            self.current.faction_standings[faction_id].current_standing,
        )

    def discover_lore(
        self,
        lore_id: str,
        title: str,
        content: str,
        quest_id: str | None = None,
        npc_id: str | None = None,
    ) -> None:
        entry = LoreEntry(
            lore_id=lore_id,
            title=title,
            content=content,
            discovered_in_quest=quest_id,
            discovery_session=self.current.session_count,
            revealed_by_npc_id=npc_id,
        )
        self.current.discovered_lore.append(entry)
        logger.info("Lore discovered: %s", title)

    def update_npc_state(
        self,
        npc_id: str,
        disposition: NPCDisposition | None = None,
        location: str | None = None,
        alive: bool | None = None,
        revealed_secret: str | None = None,
    ) -> None:
        if npc_id not in self.current.npc_states:
            self.current.npc_states[npc_id] = NPCState(
                npc_id=npc_id,
                current_disposition=disposition or NPCDisposition.INDIFFERENT,
                current_location=location or "unknown",
            )
        state = self.current.npc_states[npc_id]
        if disposition:
            state.current_disposition = disposition
        if location:
            state.current_location = location
        if alive is not None:
            state.alive = alive
        if revealed_secret:
            state.revealed_secrets.append(revealed_secret)

    def record_decision(self, decision: PlayerDecision) -> None:
        self.current.record_player_decision(decision)
        logger.info("Player decision recorded: %s", decision.description[:60])

    def record_world_event(self, event: WorldEvent) -> None:
        self.current.world_events.append(event)
        logger.info("World event: %s", event.title)

    def add_hook(self, hook: str) -> None:
        if hook not in self.current.unresolved_hooks:
            self.current.unresolved_hooks.append(hook)

    def resolve_hook(self, hook: str) -> None:
        if hook in self.current.unresolved_hooks:
            self.current.unresolved_hooks.remove(hook)

    def set_world_flag(self, key: str, value: Any) -> None:
        self.current.world_state[key] = value
        logger.debug("World flag set: %s = %s", key, value)

    def get_world_flag(self, key: str, default: Any = None) -> Any:
        return self.current.world_state.get(key, default)
