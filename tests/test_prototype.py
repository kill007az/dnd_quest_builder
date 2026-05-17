"""Prototype validation test — no API key required."""

from prototype.schemas import (
    BuildBrief,
    CampaignBlueprint,
    ReasoningStep,
    SelfCheckResult,
    Uncertainty,
    Phase,
    ReasoningType,
    Confidence,
    Quest,
    NPC,
    Faction,
    Act,
)
from prototype.system_prompt import CAMPAIGN_BUILDER_SYSTEM_PROMPT
from prototype.build_campaign import build_campaign, _format_user_message
from prototype.gateway import PrototypeGateway

print("--- All imports OK ---")

# 1. System prompt covers all 9 rubric sections
required_sections = [
    "SECTION 1", "SECTION 2", "SECTION 3", "SECTION 4",
    "SECTION 5", "SECTION 6", "SECTION 7", "SECTION 8", "SECTION 9",
]
for s in required_sections:
    assert s in CAMPAIGN_BUILDER_SYSTEM_PROMPT, f"Prompt missing {s}"
print(f"--- System prompt: all 9 sections present ({len(CAMPAIGN_BUILDER_SYSTEM_PROMPT)} chars) ---")

# 2. BuildBrief multi-turn formatting puts the right markers in the user message
brief1 = BuildBrief(party_summary="Four level-5 PCs", preferences="Dark medium")
msg1 = _format_user_message(brief1)
assert "<PREVIOUS_OUTPUT>" not in msg1
assert "<DM_FEEDBACK>" not in msg1
print("--- _format_user_message: initial turn has no markers ---")

brief2 = BuildBrief(
    party_summary="Four level-5 PCs",
    preferences="Dark medium",
    previous_output_json='{"turn_number":1}',
    dm_feedback="Make act 2 less combat-heavy",
)
msg2 = _format_user_message(brief2)
assert "<PREVIOUS_OUTPUT>" in msg2
assert "</PREVIOUS_OUTPUT>" in msg2
assert "<DM_FEEDBACK>" in msg2
assert "Make act 2 less combat-heavy" in msg2
print("--- _format_user_message: refinement turn includes markers ---")

# 3. CampaignBlueprint validators reject incomplete reasoning traces
def make_min_steps():
    return [
        ReasoningStep(step_number=1, phase=Phase.REASON, reasoning_type=ReasoningType.NARRATIVE,
                      thought="Central conflict is succession.", conclusion="Use succession crisis.",
                      confidence=Confidence.HIGH),
        ReasoningStep(step_number=2, phase=Phase.LOOKUP, reasoning_type=ReasoningType.LOOKUP,
                      thought="L5 deadly XP = 1100/PC.", conclusion="Budget = 4400 for party of 4.",
                      confidence=Confidence.HIGH),
        ReasoningStep(step_number=3, phase=Phase.COMPUTE, reasoning_type=ReasoningType.ARITHMETIC,
                      thought="10 sessions / 3 acts.", conclusion="~3 sessions/act.",
                      confidence=Confidence.HIGH),
        ReasoningStep(step_number=4, phase=Phase.GENERATE, reasoning_type=ReasoningType.NARRATIVE,
                      thought="Title evokes succession + dark.", conclusion="Title 'The Sundering Crown'.",
                      confidence=Confidence.HIGH),
        ReasoningStep(step_number=5, phase=Phase.SELF_CHECK, reasoning_type=ReasoningType.VALIDATION,
                      thought="Trace q1->q2->q3, no cycle.", conclusion="PASS.",
                      confidence=Confidence.HIGH),
    ]

def make_min_checks():
    return [
        SelfCheckResult(check_id="CHECK-1", description="cycle check", status="PASS"),
        SelfCheckResult(check_id="CHECK-2", description="npc refs", status="PASS"),
        SelfCheckResult(check_id="CHECK-3", description="balance", status="PASS"),
    ]

factions = [
    Faction(faction_id="house_vance", name="House Vance", public_persona="loyal nobles", hidden_agenda="seize throne"),
    Faction(faction_id="iron_circle", name="Iron Circle", public_persona="city guard", hidden_agenda="coup"),
]
npcs = [
    NPC(npc_id="lord_halverson", name="Lord Halverson", role="villain", faction_id="house_vance",
        public_motivation="restore order", hidden_motivation="usurp throne"),
    NPC(npc_id="archon_mira", name="Archon Mira", role="patron", faction_id="iron_circle",
        public_motivation="protect the city", hidden_motivation="install puppet"),
    NPC(npc_id="seer_dane", name="Seer Dane", role="informant", faction_id=None,
        public_motivation="seek truth", hidden_motivation="vengeance"),
]
quests = [
    Quest(quest_id="prologue_audience", title="The Audience", act_number=1,
          summary="Players meet the patron.", hook="Summoned to court.",
          prerequisite_quest_ids=[], npc_ids_key=["archon_mira"],
          faction_ids_involved=["iron_circle"], encounter_difficulty="easy", estimated_sessions=1.0),
    Quest(quest_id="retrieve_the_seal", title="Retrieve the Seal", act_number=1,
          summary="Recover a royal seal.", hook="Theft reported.",
          prerequisite_quest_ids=["prologue_audience"], npc_ids_key=["lord_halverson"],
          faction_ids_involved=["house_vance"], encounter_difficulty="medium", estimated_sessions=2.0),
    Quest(quest_id="confront_halverson", title="Confront Halverson", act_number=2,
          summary="Climax encounter.", hook="Halverson revealed.",
          prerequisite_quest_ids=["retrieve_the_seal"], npc_ids_key=["lord_halverson", "seer_dane"],
          faction_ids_involved=["house_vance", "iron_circle"],
          encounter_difficulty="hard", estimated_sessions=2.0),
]
acts = [
    Act(act_number=1, title="The Theft", summary="A seal goes missing.",
        quest_ids=["prologue_audience", "retrieve_the_seal"]),
    Act(act_number=2, title="The Confrontation", summary="Truth is revealed.",
        quest_ids=["confront_halverson"]),
]

bp = CampaignBlueprint(
    turn_number=1, turn_summary="initial build",
    reasoning_steps=make_min_steps(),
    self_check_results=make_min_checks(),
    uncertainties=[],
    fallbacks_applied=[],
    title="The Sundering Crown",
    logline="A stolen seal threatens to crown a tyrant.",
    tone="dark",
    central_conflict="Contested succession of the Iron Throne.",
    themes=["loyalty", "power", "truth"],
    setting_summary="A crumbling empire on the edge of civil war.",
    estimated_sessions=10,
    acts=acts, factions=factions, npcs=npcs, quests=quests,
)
print(f"--- Valid blueprint constructed: '{bp.title}' ({len(bp.quests)} quests) ---")

# 4. Cycle validator catches a cyclic dependency
cyclic_quests = list(quests)
cyclic_quests[0] = Quest(
    quest_id="prologue_audience", title="The Audience", act_number=1,
    summary="...", hook="...",
    prerequisite_quest_ids=["confront_halverson"],  # creates cycle
    npc_ids_key=["archon_mira"],
    faction_ids_involved=["iron_circle"],
    encounter_difficulty="easy", estimated_sessions=1.0,
)
try:
    CampaignBlueprint(
        turn_number=1, turn_summary="cyclic test",
        reasoning_steps=make_min_steps(),
        self_check_results=make_min_checks(),
        title="x" * 5, logline="x", tone="dark", central_conflict="x",
        themes=["a"], setting_summary="x", estimated_sessions=5,
        acts=acts, factions=factions, npcs=npcs, quests=cyclic_quests,
    )
    raise AssertionError("Cyclic dependency should have been rejected")
except Exception as e:
    assert "cycle" in str(e).lower()
    print("--- Cycle validator: cyclic graph correctly rejected ---")

# 5. NPC ref validator catches unknown NPC reference
bad_quests = [
    Quest(quest_id="ghost_quest", title="x", act_number=1, summary="x", hook="x",
          prerequisite_quest_ids=[], npc_ids_key=["does_not_exist"],
          faction_ids_involved=[], encounter_difficulty="easy", estimated_sessions=1.0),
    quests[1], quests[2],
]
try:
    CampaignBlueprint(
        turn_number=1, turn_summary="bad ref test",
        reasoning_steps=make_min_steps(),
        self_check_results=make_min_checks(),
        title="x" * 5, logline="x", tone="dark", central_conflict="x",
        themes=["a"], setting_summary="x", estimated_sessions=5,
        acts=acts, factions=factions, npcs=npcs, quests=bad_quests,
    )
    raise AssertionError("Unknown NPC ref should have been rejected")
except Exception as e:
    assert "does_not_exist" in str(e) or "unknown" in str(e).lower()
    print("--- NPC reference validator: unknown NPC correctly rejected ---")

# 6. Missing-phase validator catches incomplete reasoning trace
incomplete_steps = [
    ReasoningStep(step_number=1, phase=Phase.REASON, reasoning_type=ReasoningType.NARRATIVE,
                  thought="x", conclusion="x", confidence=Confidence.HIGH),
    ReasoningStep(step_number=2, phase=Phase.GENERATE, reasoning_type=ReasoningType.NARRATIVE,
                  thought="x", conclusion="x", confidence=Confidence.HIGH),
    ReasoningStep(step_number=3, phase=Phase.GENERATE, reasoning_type=ReasoningType.NARRATIVE,
                  thought="x", conclusion="x", confidence=Confidence.HIGH),
    ReasoningStep(step_number=4, phase=Phase.GENERATE, reasoning_type=ReasoningType.NARRATIVE,
                  thought="x", conclusion="x", confidence=Confidence.HIGH),
    ReasoningStep(step_number=5, phase=Phase.GENERATE, reasoning_type=ReasoningType.NARRATIVE,
                  thought="x", conclusion="x", confidence=Confidence.HIGH),
]
try:
    CampaignBlueprint(
        turn_number=1, turn_summary="missing phases",
        reasoning_steps=incomplete_steps,
        self_check_results=make_min_checks(),
        title="x" * 5, logline="x", tone="dark", central_conflict="x",
        themes=["a"], setting_summary="x", estimated_sessions=5,
        acts=acts, factions=factions, npcs=npcs, quests=quests,
    )
    raise AssertionError("Missing phases should have been rejected")
except Exception as e:
    assert "phase" in str(e).lower()
    print("--- Phase-coverage validator: missing phases correctly rejected ---")

# 7. JSON round-trip
js = bp.model_dump_json()
bp2 = CampaignBlueprint.model_validate_json(js)
assert bp2.title == bp.title
print(f"--- JSON round-trip: '{bp2.title}' OK ---")

print()
print("=" * 50)
print("PROTOTYPE: ALL CHECKS PASS")
print("=" * 50)
