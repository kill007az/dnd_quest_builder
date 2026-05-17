"""
Dependency validator — pure Python checks on quest/arc dependency graphs.
Runs before LLM-based validation to catch structural issues cheaply.
"""

from __future__ import annotations

from ..schemas.quests import Quest, QuestChain, DependencyGraph
from ..schemas.validation import ValidationIssue, ValidationSeverity, ValidationCategory
from ..utils.logging_utils import get_logger

logger = get_logger(__name__)


class DependencyValidator:
    """
    Pure Python dependency validation — no LLM calls.
    Fast, deterministic, runs first in the validation pipeline.
    """

    def validate_quest_chains(
        self, chains: list[QuestChain]
    ) -> list[ValidationIssue]:
        issues: list[ValidationIssue] = []
        all_quest_ids: set[str] = set()

        for chain in chains:
            for quest in chain.quests:
                all_quest_ids.add(quest.quest_id)

        for chain in chains:
            issues.extend(self._check_chain(chain, all_quest_ids))

        return issues

    def _check_chain(
        self, chain: QuestChain, all_quest_ids: set[str]
    ) -> list[ValidationIssue]:
        issues: list[ValidationIssue] = []

        # Check all prerequisites exist
        for quest in chain.quests:
            for prereq_id in quest.prerequisite_quest_ids:
                if prereq_id not in all_quest_ids:
                    issues.append(ValidationIssue(
                        issue_id=f"dep_missing_{quest.quest_id}_{prereq_id}",
                        severity=ValidationSeverity.CRITICAL,
                        category=ValidationCategory.DEPENDENCY,
                        title="Broken prerequisite reference",
                        description=(
                            f"Quest '{quest.quest_id}' requires '{prereq_id}' "
                            f"which does not exist in any quest chain."
                        ),
                        affected_element_ids=[quest.quest_id, prereq_id],
                        suggested_fix=(
                            f"Either remove '{prereq_id}' from prerequisites of "
                            f"'{quest.quest_id}', or create the missing quest."
                        ),
                    ))

        # Check dependency order is a valid topological sort
        chain_quest_ids = {q.quest_id for q in chain.quests}
        quest_prereqs = {q.quest_id: set(q.prerequisite_quest_ids) & chain_quest_ids
                        for q in chain.quests}

        try:
            self._topological_sort(chain.dependency_order, quest_prereqs)
        except ValueError as e:
            issues.append(ValidationIssue(
                issue_id=f"dep_cycle_{chain.chain_id}",
                severity=ValidationSeverity.CRITICAL,
                category=ValidationCategory.DEPENDENCY,
                title="Dependency cycle in quest chain",
                description=str(e),
                affected_element_ids=[chain.chain_id],
                suggested_fix="Reorder quests to eliminate the circular dependency.",
            ))

        return issues

    def _topological_sort(
        self,
        order: list[str],
        prereqs: dict[str, set[str]],
    ) -> list[str]:
        completed: set[str] = set()
        for quest_id in order:
            missing = prereqs.get(quest_id, set()) - completed
            if missing:
                raise ValueError(
                    f"Quest '{quest_id}' appears before its prerequisites: {missing}"
                )
            completed.add(quest_id)
        return order

    def validate_dependency_graph(
        self, graph: DependencyGraph
    ) -> list[ValidationIssue]:
        issues: list[ValidationIssue] = []

        if graph.has_cycle():
            issues.append(ValidationIssue(
                issue_id="dep_graph_cycle",
                severity=ValidationSeverity.CRITICAL,
                category=ValidationCategory.DEPENDENCY,
                title="Campaign dependency graph contains a cycle",
                description=(
                    "The campaign's top-level dependency graph has a circular dependency "
                    "that makes it impossible to determine execution order."
                ),
                affected_element_ids=list(graph.nodes.keys()),
                suggested_fix=(
                    "Review arc prerequisite_arc_ids and remove circular references."
                ),
            ))

        # Check for orphaned nodes
        referenced: set[str] = set()
        for deps in graph.edges.values():
            referenced.update(deps)
        for node_id in referenced:
            if node_id not in graph.nodes:
                issues.append(ValidationIssue(
                    issue_id=f"dep_orphan_{node_id}",
                    severity=ValidationSeverity.WARNING,
                    category=ValidationCategory.DEPENDENCY,
                    title="Dependency references non-existent node",
                    description=f"Node '{node_id}' is referenced as a dependency but not declared.",
                    affected_element_ids=[node_id],
                    suggested_fix=f"Add '{node_id}' to the dependency graph nodes, or remove references.",
                ))

        return issues
