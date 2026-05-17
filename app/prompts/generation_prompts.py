"""
Generation prompts for worldbuilding, NPCs, factions, and quests.
"""

from __future__ import annotations


def faction_generation_prompt(
    campaign_summary: str,
    central_conflict: str,
    tone: str,
    existing_faction_names: list[str],
) -> str:
    existing = ", ".join(existing_faction_names) if existing_faction_names else "none yet"
    return f"""Generate the factions for this campaign.

## Campaign Summary
{campaign_summary}

## Central Conflict
{central_conflict}

## Tone
{tone}

## Already Existing Factions
{existing}

## Reasoning Process

[WORLDBUILDING]
Step 1: What factions does this central conflict REQUIRE to exist?
  - Who benefits from the status quo?
  - Who wants change?
  - Who operates in the shadows?
  - Who is caught in the middle?

Step 2: Assign each faction a unique political niche — no two factions should want the same thing.

Step 3: Design the web of relationships:
  - Which factions are openly allied?
  - Which are secretly allied?
  - Which are in cold war? Hot war?
  - Who would both ally with the players?

[NARRATIVE]
Step 4: What is each faction's HIDDEN agenda (not what they say, what they actually want)?
Step 5: How do players naturally encounter each faction?
Step 6: What quests does each faction provide?

## Output Requirements
- Generate 3-5 factions minimum
- Each must have a unique faction_id slug
- hidden_agenda must differ meaningfully from public_persona
- Relationships must be bidirectional and consistent
- No two factions should be identical in their methods or goals
"""


def npc_generation_prompt(
    campaign_summary: str,
    factions_summary: str,
    party_backstory_hooks: list[str],
    npcs_needed: list[str],
) -> str:
    hooks_str = "\n".join(f"  - {h}" for h in party_backstory_hooks)
    needed_str = "\n".join(f"  - {n}" for n in npcs_needed)
    return f"""Generate important NPCs for this campaign.

## Campaign Summary
{campaign_summary}

## Factions
{factions_summary}

## Party Backstory Hooks to Address
{hooks_str if hooks_str else "  (none specified)"}

## NPCs Needed
{needed_str}

## Reasoning Process

[NARRATIVE]
Step 1: For each required NPC role, design their surface persona (what players first see).
Step 2: Design their TRUE motivation — must be more complex than surface suggests.
Step 3: Give them a hidden agenda actively working against/with the players.

[DEPENDENCY]
Step 4: Which quests does each NPC unlock, advance, or block?
Step 5: Which other NPCs do they know? Map the relationship web.

[WORLDBUILDING]
Step 6: Plant 2-3 seeds of secrets that reward player investigation.
Step 7: Design their evolution path — how do they change if players help/hinder them?

## Output Requirements
- At minimum: 1 main villain, 1 patron/quest-giver, 2-3 supporting NPCs
- Each NPC must have npc_id as a unique slug
- true_motivation must differ from public_motivation
- At least one NPC should connect to a party backstory hook
- possible_evolutions must reference actual in-campaign triggers
- Villain must have combat_stats if they might fight the party
"""


def quest_generation_prompt(
    arc_summary: str,
    act_context: str,
    party_analysis_summary: str,
    npcs_available: list[str],
    factions_available: list[str],
    campaign_stage: str,
    existing_quest_ids: list[str],
) -> str:
    return f"""Generate a complete quest chain for this arc.

## Arc Context
{arc_summary}

## Act Context
{act_context}

## Party Capabilities
{party_analysis_summary}

## Available NPCs
{', '.join(npcs_available) if npcs_available else 'to be determined'}

## Available Factions
{', '.join(factions_available) if factions_available else 'to be determined'}

## Campaign Stage
{campaign_stage}

## Existing Quest IDs (must not reuse)
{', '.join(existing_quest_ids) if existing_quest_ids else 'none yet'}

## Reasoning Process

[NARRATIVE]
Step 1: What is the dramatic question this arc answers?
Step 2: How does this arc begin — what is the hook that pulls players in?
Step 3: What is the arc's emotional climax?
Step 4: How does it resolve — and what changes permanently?

[DEPENDENCY]
Step 5: In what order must these quests be completed?
  - What must be learned/done first for later quests to make sense?
  - What lore is revealed by each quest?
  - Mark prerequisites explicitly.

[BALANCE]
Step 6: Spread quest types: not all combat.
  Include at minimum: 1 social quest, 1 exploration/discovery quest, 1 combat quest.

[ENCOUNTER DESIGN]
Step 7: For each quest, name the key encounter(s).
Step 8: Ensure encounter types match the arc's themes.

## Output Requirements
- 3-6 quests in the chain
- All quest_ids must be unique slugs not in the existing list
- dependency_order must be a valid topological order
- Each quest must reference existing NPC and faction IDs
- Each quest must have at least 1 objective
- design_notes must explain the narrative role of the quest
"""
