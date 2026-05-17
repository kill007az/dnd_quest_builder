"""
Pure-Python consistency checks — cheap structural validation before LLM pass.
"""

from __future__ import annotations

from ..schemas.factions import Faction, RelationshipType
from ..schemas.npcs import NPC
from ..schemas.quests import QuestChain
from ..schemas.validation import ValidationIssue, ValidationSeverity, ValidationCategory
from ..utils.logging_utils import get_logger

logger = get_logger(__name__)


class ConsistencyValidator:
    """Pure Python consistency checks — no LLM calls."""

    def validate_factions(self, factions: list[Faction]) -> list[ValidationIssue]:
        issues: list[ValidationIssue] = []
        faction_ids = {f.faction_id for f in factions}
        faction_map = {f.faction_id: f for f in factions}

        for faction in factions:
            # Check referenced factions exist
            for rel in faction.relationships:
                if rel.target_faction_id not in faction_ids:
                    issues.append(ValidationIssue(
                        issue_id=f"consistency_faction_ref_{faction.faction_id}_{rel.target_faction_id}",
                        severity=ValidationSeverity.WARNING,
                        category=ValidationCategory.CONSISTENCY,
                        title="Faction references non-existent faction",
                        description=(
                            f"Faction '{faction.name}' has a relationship with "
                            f"'{rel.target_faction_id}' which doesn't exist."
                        ),
                        affected_element_ids=[faction.faction_id, rel.target_faction_id],
                        suggested_fix=f"Add faction '{rel.target_faction_id}' or remove the relationship.",
                    ))

            # Check NPC IDs if we have them
            # (NPC consistency checked separately)

        # Check for duplicate IDs
        ids_seen: set[str] = set()
        for faction in factions:
            if faction.faction_id in ids_seen:
                issues.append(ValidationIssue(
                    issue_id=f"consistency_dup_faction_{faction.faction_id}",
                    severity=ValidationSeverity.CRITICAL,
                    category=ValidationCategory.CONSISTENCY,
                    title="Duplicate faction ID",
                    description=f"Faction ID '{faction.faction_id}' appears more than once.",
                    affected_element_ids=[faction.faction_id],
                    suggested_fix="Assign unique IDs to all factions.",
                ))
            ids_seen.add(faction.faction_id)

        return issues

    def validate_npcs(
        self,
        npcs: list[NPC],
        faction_ids: set[str],
    ) -> list[ValidationIssue]:
        issues: list[ValidationIssue] = []
        npc_ids = {n.npc_id for n in npcs}

        for npc in npcs:
            # Check faction reference
            if npc.faction_id and npc.faction_id not in faction_ids:
                issues.append(ValidationIssue(
                    issue_id=f"consistency_npc_faction_{npc.npc_id}",
                    severity=ValidationSeverity.WARNING,
                    category=ValidationCategory.CONSISTENCY,
                    title="NPC references non-existent faction",
                    description=(
                        f"NPC '{npc.name}' references faction '{npc.faction_id}' "
                        f"which doesn't exist."
                    ),
                    affected_element_ids=[npc.npc_id, npc.faction_id or ""],
                    suggested_fix=f"Add faction '{npc.faction_id}' or clear NPC's faction.",
                ))

            # Check NPC relationship references
            for rel in npc.relationships:
                if rel.target_npc_id not in npc_ids:
                    issues.append(ValidationIssue(
                        issue_id=f"consistency_npc_rel_{npc.npc_id}_{rel.target_npc_id}",
                        severity=ValidationSeverity.INFO,
                        category=ValidationCategory.CONSISTENCY,
                        title="NPC relationship target not in NPC list",
                        description=(
                            f"NPC '{npc.name}' has relationship with '{rel.target_npc_id}' "
                            f"who is not in the generated NPC list."
                        ),
                        affected_element_ids=[npc.npc_id, rel.target_npc_id],
                        suggested_fix=f"Add '{rel.target_npc_id}' as a minor NPC or remove the relationship.",
                    ))

        return issues

    def validate_quest_npc_faction_refs(
        self,
        chains: list[QuestChain],
        npc_ids: set[str],
        faction_ids: set[str],
    ) -> list[ValidationIssue]:
        issues: list[ValidationIssue] = []

        for chain in chains:
            for quest in chain.quests:
                for npc_id in quest.npc_ids_key:
                    if npc_id not in npc_ids:
                        issues.append(ValidationIssue(
                            issue_id=f"consistency_quest_npc_{quest.quest_id}_{npc_id}",
                            severity=ValidationSeverity.WARNING,
                            category=ValidationCategory.CONSISTENCY,
                            title="Quest references undefined NPC",
                            description=(
                                f"Quest '{quest.title}' references NPC '{npc_id}' "
                                f"who is not in the NPC list."
                            ),
                            affected_element_ids=[quest.quest_id, npc_id],
                            suggested_fix=f"Add '{npc_id}' to the NPC list or update the quest reference.",
                        ))

                for impact in quest.faction_impacts:
                    if impact.faction_id not in faction_ids:
                        issues.append(ValidationIssue(
                            issue_id=f"consistency_quest_faction_{quest.quest_id}_{impact.faction_id}",
                            severity=ValidationSeverity.WARNING,
                            category=ValidationCategory.CONSISTENCY,
                            title="Quest references undefined faction",
                            description=(
                                f"Quest '{quest.title}' has faction impact on '{impact.faction_id}' "
                                f"which is not in the faction list."
                            ),
                            affected_element_ids=[quest.quest_id, impact.faction_id],
                            suggested_fix=f"Add '{impact.faction_id}' as a faction or remove the impact.",
                        ))

        return issues
