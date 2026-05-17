"""
Planning stage prompts — activate hierarchical decomposition reasoning.
"""

from __future__ import annotations


def campaign_planning_prompt(
    party_analysis_json: str,
    campaign_input_json: str,
    session_count: int,
) -> str:
    return f"""You must create a complete hierarchical campaign plan.

## Inputs
Party Analysis:
{party_analysis_json}

Campaign Requirements:
{campaign_input_json}

Estimated Session Count: {session_count}

## Reasoning Process (MANDATORY — label each step)

[NARRATIVE] Begin by establishing the campaign's central conflict and themes.
  - What is the core dramatic question?
  - What are the 2-3 major themes?
  - What does success look like for the players?

[DEPENDENCY] Plan the act structure considering narrative gates:
  - What must happen in Act 1 to make Act 2 possible?
  - What information/allies/items must exist before the climax?
  - Map these as explicit prerequisites.

[BALANCE] Distribute story density across acts:
  - Early acts: world-building, hook-setting, low stakes
  - Middle acts: escalation, faction conflict, personal stories
  - Late acts: convergence, high stakes, resolution

[PROGRESSION] Ensure the party has the right power level at each act:
  - What level should the party be at each act transition?
  - What capabilities do they need for each act's challenges?

[WORLDBUILDING] Ground the campaign in a coherent setting:
  - What factions must exist to serve the conflict?
  - What locations serve as memorable setpieces?
  - What world history is necessary to understand the conflict?

## Output Contract
Generate a complete CampaignPlan conforming to the schema.
- All arc_ids must be unique slugs
- All quest_ids in arcs must be referenced consistently
- dependency_graph must be cycle-free
- estimated_total_sessions must match sum of act sessions (within ±5)
- planning_reasoning must include all five labelled reasoning stages above
"""


def dependency_planning_prompt(
    campaign_plan_summary: str,
    quests_json: str,
) -> str:
    return f"""Analyse the quest chain for dependency issues.

## Campaign Structure
{campaign_plan_summary}

## Generated Quests
{quests_json}

## Reasoning Process

[DEPENDENCY] For each quest:
  1. What quests must be complete before this can begin?
  2. What lore must be known?
  3. What NPC states must be in place?
  4. Does completing this quest break any other quest's feasibility?

[VALIDATION] Check for:
  - Circular dependencies (A requires B requires A)
  - Unreachable quests (prerequisites can never be satisfied)
  - Dead-end quests (completing this doesn't unlock anything meaningful)
  - Orphaned quests (no quest leads to this, no hook exists)

Return a dependency_graph with:
- nodes: all quest/arc/lore IDs
- edges: prerequisite relationships
- critical_path: the main story spine in order
"""


def encounter_planning_prompt(
    quest_context: str,
    party_analysis_json: str,
    encounter_type: str,
) -> str:
    return f"""Design a {encounter_type} encounter for the following quest.

## Quest Context
{quest_context}

## Party
{party_analysis_json}

## Reasoning Process

[ENCOUNTER DESIGN]
Step 1: Define the narrative purpose — why does this encounter EXIST?
Step 2: Determine the challenge type — pure combat, social, stealth, puzzle, mixed?
Step 3: Design the terrain — what environment makes this memorable?

[BALANCE]
Step 4: Calculate XP budget using party level and desired difficulty
Step 5: Select enemies by role: boss/bruiser/controller/ranged/minion
Step 6: Add tactical wrinkles: 2-3 elements that reward clever play
Step 7: Design alternate approaches for non-combat resolution

[VALIDATION]
Step 8: Is the XP within the correct difficulty band?
Step 9: Can a party with {party_analysis_json[:100]}... handle this encounter?
Step 10: Does this encounter advance the narrative?

## Output
Return a complete Encounter object conforming to the schema.
Include tactical advice for the DM in design_reasoning.
Include scaling notes for if the party is +/-2 levels off expected.
"""


def reward_planning_prompt(
    quest_title: str,
    party_analysis_json: str,
    campaign_stage: str,
    arc_themes: list[str],
) -> str:
    themes_str = ", ".join(arc_themes)
    return f"""Design a reward package for: {quest_title}

## Context
Campaign Stage: {campaign_stage}
Arc Themes: {themes_str}
Party: {party_analysis_json}

## Reasoning Process

[PROGRESSION]
Step 1: What is the party's current power level?
Step 2: What capability gaps should this reward address?
Step 3: What rarity is appropriate for {campaign_stage} stage?
  - early: common / uncommon items, 50-500 gp
  - mid: rare items, 500-5000 gp
  - late: very rare / legendary items, 5000+ gp

[BALANCE]
Step 4: Will this reward break any existing game balance?
Step 5: Does any party member over-benefit at others' expense?

[NARRATIVE]
Step 6: What reward best REINFORCES the quest's themes ({themes_str})?
Step 7: Does the reward create new story hooks or obligations?

## Output
Return a RewardPackage conforming to the schema.
Include design_reasoning with the full balance and narrative rationale.
"""
