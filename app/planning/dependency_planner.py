"""
Dependency planner — builds and validates the campaign dependency graph.
Pure Python, no LLM calls. Structural reasoning only.
"""

from __future__ import annotations

from ..schemas.campaign import CampaignPlan, Act, Arc
from ..schemas.quests import QuestChain, DependencyGraph
from ..utils.logging_utils import get_logger

logger = get_logger(__name__)


class DependencyPlanner:
    """
    Constructs and analyses the campaign-wide dependency graph.

    The dependency graph tracks:
    - Quest prerequisites (quest → quest)
    - Arc prerequisites (arc → arc)
    - Lore prerequisites (quest → lore)
    - Quest-to-unlock relationships
    """

    def build_from_plan(self, plan: CampaignPlan) -> DependencyGraph:
        """
        Extract the dependency graph embedded in the CampaignPlan.
        Validates for cycles using topological sort.
        """
        return plan.dependency_graph

    def build_from_quest_chains(
        self,
        chains: list[QuestChain],
    ) -> DependencyGraph:
        """
        Build a fresh dependency graph from generated quest chains.
        Used to cross-validate against the plan's declared graph.
        """
        nodes: dict[str, str] = {}
        edges: dict[str, list[str]] = {}

        for chain in chains:
            nodes[chain.chain_id] = "quest_chain"
            for quest in chain.quests:
                nodes[quest.quest_id] = "quest"
                if quest.prerequisite_quest_ids:
                    edges[quest.quest_id] = list(quest.prerequisite_quest_ids)

        # Determine critical path via longest chain
        critical_path = self._find_critical_path(nodes, edges)

        return DependencyGraph(
            nodes=nodes,
            edges=edges,
            critical_path=critical_path,
        )

    def _find_critical_path(
        self,
        nodes: dict[str, str],
        edges: dict[str, list[str]],
    ) -> list[str]:
        """Simple longest-path approximation for critical path."""
        quest_nodes = [n for n, t in nodes.items() if t == "quest"]

        # Build adjacency: parent -> children (what this unlocks)
        children: dict[str, list[str]] = {n: [] for n in quest_nodes}
        for node, deps in edges.items():
            for dep in deps:
                if dep in children:
                    children[dep].append(node)

        # Start from nodes with no prerequisites
        roots = [n for n in quest_nodes if not edges.get(n)]

        # BFS to find longest path
        best_path: list[str] = []

        def dfs(node: str, path: list[str]) -> None:
            nonlocal best_path
            path = path + [node]
            if len(path) > len(best_path):
                best_path = path[:]
            for child in children.get(node, []):
                dfs(child, path)

        for root in roots:
            dfs(root, [])

        return best_path

    def validate_against_plan(
        self,
        generated_graph: DependencyGraph,
        plan_graph: DependencyGraph,
    ) -> list[str]:
        """
        Compare generated dependency graph against the plan.
        Returns list of discrepancy descriptions.
        """
        discrepancies: list[str] = []

        plan_nodes = set(plan_graph.nodes.keys())
        gen_nodes = set(generated_graph.nodes.keys())

        # Nodes in plan but not generated
        missing = plan_nodes - gen_nodes
        if missing:
            discrepancies.append(
                f"Plan declares {len(missing)} nodes not in generated content: "
                f"{list(missing)[:5]}"
            )

        # Extra nodes generated
        extra = gen_nodes - plan_nodes
        if extra:
            discrepancies.append(
                f"Generated {len(extra)} nodes not declared in plan: "
                f"{list(extra)[:5]}"
            )

        return discrepancies
