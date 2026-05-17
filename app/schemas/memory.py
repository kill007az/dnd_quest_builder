"""
Campaign memory schemas — multi-turn state persistence.
Every mutation is typed; nothing leaks as a raw dict.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, model_validator

from .characters import PartyComposition
from .factions import Faction
from .npcs import NPC, NPCDisposition
from .quests import QuestStatus


class PlayerDecision(BaseModel):
    """A significant choice made by the players, with downstream effects recorded."""

    decision_id: str
    session_number: int
    description: str
    options_considered: list[str] = Field(default_factory=list)
    choice_made: str
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    faction_impacts: dict[str, int] = Field(
        default_factory=dict,
        description="faction_id -> standing delta",
    )
    npc_impacts: dict[str, str] = Field(
        default_factory=dict,
        description="npc_id -> disposition change description",
    )
    world_state_changes: dict[str, Any] = Field(default_factory=dict)


class FactionStanding(BaseModel):
    """Current standing with a faction, tracked across sessions."""

    faction_id: str
    current_standing: int = Field(0, ge=-100, le=100)
    label: str = Field(
        "neutral",
        description="Human label: hostile / unfriendly / neutral / friendly / allied / exalted",
    )
    history: list[str] = Field(
        default_factory=list,
        description="Log of events that changed this standing",
    )

    @model_validator(mode="after")
    def compute_label(self) -> "FactionStanding":
        s = self.current_standing
        if s <= -75:
            self.label = "hostile"
        elif s <= -25:
            self.label = "unfriendly"
        elif s <= 25:
            self.label = "neutral"
        elif s <= 60:
            self.label = "friendly"
        elif s <= 90:
            self.label = "allied"
        else:
            self.label = "exalted"
        return self

    def apply_delta(self, delta: int, reason: str) -> None:
        self.current_standing = max(-100, min(100, self.current_standing + delta))
        self.history.append(f"[{reason}] {delta:+d} → {self.current_standing}")
        # Recompute label
        self.model_validate(self.model_dump())


class LoreEntry(BaseModel):
    """A piece of world lore discovered by the party."""

    lore_id: str
    title: str
    content: str
    discovered_in_quest: str | None = None
    discovery_session: int | None = None
    revealed_by_npc_id: str | None = None
    unlocks_quest_ids: list[str] = Field(default_factory=list)


class WorldEvent(BaseModel):
    """
    A significant world-level event that changes the campaign state.
    Used to maintain continuity across multi-turn sessions.
    """

    event_id: str
    session_number: int
    title: str
    description: str
    triggered_by: str = Field(
        ..., description="player_decision_id or quest_id that caused this"
    )
    affected_faction_ids: list[str] = Field(default_factory=list)
    affected_npc_ids: list[str] = Field(default_factory=list)
    world_state_mutations: dict[str, Any] = Field(default_factory=dict)
    timestamp: datetime = Field(default_factory=datetime.utcnow)


class NPCState(BaseModel):
    """Mutable NPC state tracked across sessions."""

    npc_id: str
    current_disposition: NPCDisposition
    current_location: str
    alive: bool = True
    revealed_secrets: list[str] = Field(default_factory=list)
    completed_evolution_triggers: list[str] = Field(default_factory=list)
    session_notes: list[str] = Field(default_factory=list)


class CampaignMemory(BaseModel):
    """
    The full persistent memory of a running campaign.
    Loaded at session start; saved at session end.
    Enables true multi-turn continuity.
    """

    campaign_id: str
    campaign_title: str
    session_count: int = Field(0, ge=0)
    party: PartyComposition

    # Quest tracking
    quest_statuses: dict[str, QuestStatus] = Field(
        default_factory=dict,
        description="quest_id -> status",
    )
    active_quest_ids: list[str] = Field(default_factory=list)
    completed_quest_ids: list[str] = Field(default_factory=list)
    failed_quest_ids: list[str] = Field(default_factory=list)

    # NPC state
    npc_states: dict[str, NPCState] = Field(
        default_factory=dict,
        description="npc_id -> current state",
    )

    # Faction relations
    faction_standings: dict[str, FactionStanding] = Field(
        default_factory=dict,
        description="faction_id -> standing",
    )

    # World state
    discovered_lore: list[LoreEntry] = Field(default_factory=list)
    world_events: list[WorldEvent] = Field(default_factory=list)
    world_state: dict[str, Any] = Field(
        default_factory=dict,
        description="Arbitrary key-value world flags, e.g. 'capital_city_sieged': True",
    )

    # Player agency record
    player_decisions: list[PlayerDecision] = Field(default_factory=list)
    unresolved_hooks: list[str] = Field(
        default_factory=list,
        description="Story hooks introduced but not yet resolved",
    )

    # Timestamps
    created_at: datetime = Field(default_factory=datetime.utcnow)
    last_updated: datetime = Field(default_factory=datetime.utcnow)

    def record_quest_completion(self, quest_id: str) -> None:
        self.quest_statuses[quest_id] = QuestStatus.COMPLETED
        if quest_id in self.active_quest_ids:
            self.active_quest_ids.remove(quest_id)
        if quest_id not in self.completed_quest_ids:
            self.completed_quest_ids.append(quest_id)
        self.last_updated = datetime.utcnow()

    def record_player_decision(self, decision: PlayerDecision) -> None:
        self.player_decisions.append(decision)
        for faction_id, delta in decision.faction_impacts.items():
            if faction_id not in self.faction_standings:
                self.faction_standings[faction_id] = FactionStanding(
                    faction_id=faction_id, current_standing=0
                )
            self.faction_standings[faction_id].apply_delta(
                delta, f"decision:{decision.decision_id}"
            )
        self.last_updated = datetime.utcnow()

    def known_lore_ids(self) -> set[str]:
        return {e.lore_id for e in self.discovered_lore}

    def completed_quest_id_set(self) -> set[str]:
        return set(self.completed_quest_ids)
