"""Validation stage prompts — activate systematic self-checking."""

from __future__ import annotations


def balance_validation_prompt(
    encounters_json: str,
    rewards_json: str,
    party_analysis_json: str,
) -> str:
    return f"""Perform a complete balance validation pass.

## Party
{party_analysis_json}

## Encounters
{encounters_json}

## Rewards
{rewards_json}

## Validation Checklist (work through EVERY item)

[BALANCE — Encounters]
1. Is any single encounter above "deadly" for this party level/size?
2. Is there a sequence of 3+ hard/deadly encounters with no rest opportunity?
3. Are there enough trivial/easy encounters for resource recovery pacing?
4. Does the encounter difficulty progression make sense (ramp up toward climax)?
5. Are all combat encounters beatable via non-combat approaches too?

[BALANCE — Rewards]
6. Do any rewards jump in rarity without campaign-stage justification?
7. Are legendary/artifact items appearing in early or mid stages?
8. Is the total gold economy reasonable for the party level?
9. Does any single character receive dramatically more reward than others?
10. Do any magic items make specific encounter types trivially easy?

## Output
Return a ValidationReport conforming to the schema.
- Do NOT return an empty issues list without genuinely verifying each point above.
- validation_reasoning must walk through each numbered check explicitly.
- Assign CRITICAL to anything that could cause a TPK or break the campaign.
- Assign WARNING to anything that creates frustration without being fatal.
"""


def consistency_validation_prompt(
    npcs_json: str,
    factions_json: str,
    quests_json: str,
    lore_elements: list[str],
) -> str:
    lore_str = "\n".join(f"  - {e}" for e in lore_elements)
    return f"""Perform a narrative consistency and continuity validation pass.

## NPCs
{npcs_json}

## Factions
{factions_json}

## Quests
{quests_json}

## Lore Elements
{lore_str if lore_str else "  (none specified)"}

## Validation Checklist (work through EVERY item)

[CONSISTENCY — NPCs]
1. Do any two NPCs have contradictory motivations that break the narrative?
2. Does any NPC's hidden_agenda contradict their public_motivation implausibly?
3. Are NPC relationships bidirectional (if A knows B, B should reference A)?
4. Do any NPCs reference quests or factions that don't exist?

[CONSISTENCY — Factions]
5. Are faction relationships consistent? (If A is allied with B, B should be allied with A)
6. Do any two factions have identical goals — removing narrative tension?
7. Does any faction's hidden_agenda make their public actions inexplicable?

[CONSISTENCY — Quests]
8. Do any quests contradict each other (e.g., saving and killing the same NPC)?
9. Are all NPC/faction IDs referenced in quests valid?
10. Do the faction_impacts make political sense?

[LORE]
11. Are there any internal world-lore contradictions?
12. Does the central conflict make sense given the established world history?

## Output
Return a ValidationReport conforming to the schema.
validation_reasoning must address every numbered check above explicitly.
"""
