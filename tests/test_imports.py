"""Validation test — run with: uv run python test_imports.py"""
import sys

print("--- Importing all schemas ---")
from app.schemas.characters import PlayerCharacter, PartyComposition
from app.schemas.analysis import PartyAnalysis, MissingInformation, RoleCoverage, PartyStrength, CapabilityRating
from app.schemas.campaign import CampaignPlan, CampaignInput, CampaignTone, CampaignLength, MagicLevel, Act, Arc
from app.schemas.factions import Faction, FactionRelationship, FactionAlignment
from app.schemas.npcs import NPC, NPCRole, NPCDisposition
from app.schemas.quests import Quest, QuestChain, QuestType, DependencyGraph
from app.schemas.encounters import Encounter, Enemy, EncounterType, EncounterDifficulty
from app.schemas.rewards import Reward, RewardPackage, RewardType, MagicItemRarity, CampaignStage
from app.schemas.validation import ValidationReport, ValidationIssue, ValidationSeverity, ValidationCategory
from app.schemas.memory import CampaignMemory, FactionStanding, WorldEvent, LoreEntry, NPCState
from app.schemas.trace import AgentTrace, ReasoningStep, ToolCallRecord, ReasoningStage
print("  OK")

print("--- Importing utils ---")
from app.utils.llm_gateway import LLMGatewayV2, ToolDefinition, ToolExecutor, CompletionResult
from app.utils.logging_utils import display, PipelineDisplay, setup_logging
print("  OK")

print("--- Importing prompts ---")
from app.prompts.system_prompts import CAMPAIGN_ARCHITECT_SYSTEM, PARTY_ANALYST_SYSTEM
from app.prompts.planning_prompts import campaign_planning_prompt, encounter_planning_prompt
from app.prompts.generation_prompts import faction_generation_prompt, npc_generation_prompt
from app.prompts.validation_prompts import balance_validation_prompt, consistency_validation_prompt
print("  OK")

print("--- Importing tools ---")
from app.tools.registry import build_tool_definitions, AnalyzePartyInput, GenerateFactionsInput
from app.tools.party_tools import analyze_party, detect_missing_info
from app.tools.planning_tools import plan_campaign_structure
from app.tools.generation_tools import generate_factions, generate_npcs, generate_quest_chain, generate_encounters, generate_rewards, FactionList, NPCList
from app.tools.validation_tools import validate_balance, validate_consistency
print("  OK")

print("--- Importing orchestration ---")
from app.orchestration.react_loop import ReACTLoop, ThoughtAction, REACT_SYSTEM_PROMPT
from app.orchestration.pipeline import CampaignPipeline, FinalCampaign, PipelineState
print("  OK")

print("--- Importing agents ---")
from app.agents.campaign_agent import CampaignAgent
from app.agents.clarification_agent import ClarificationAgent
print("  OK")

print("--- Importing memory ---")
from app.memory.campaign_memory import CampaignMemoryManager
print("  OK")

print("--- Importing validators ---")
from app.validators.dependency_validator import DependencyValidator
from app.validators.balance_validator import BalanceValidator, XP_THRESHOLDS
from app.validators.consistency_validator import ConsistencyValidator
print("  OK")

print("--- Importing planning ---")
from app.planning.dependency_planner import DependencyPlanner
print("  OK")

print("--- Importing state ---")
from app.state.campaign_state import CampaignState
print("  OK")

print()
print("=== PYDANTIC SCHEMA CONSTRUCTION TESTS ===")

# PlayerCharacter
pc1 = PlayerCharacter(
    name="Aeron Ashveil", player_name="Alice", class_name="Ranger",
    subclass="Gloom Stalker", level=5, race="Half-Elf", background="Outlander",
    key_abilities=["Ambush", "Pass Without Trace"],
    backstory_hooks=["Lost family to a necromancer"],
)
pc2 = PlayerCharacter(
    name="Brother Caldric", player_name="Bob", class_name="Cleric",
    subclass="Death Domain", level=5, race="Human", background="Acolyte",
)
print(f"  PlayerCharacter: {pc1.name} L{pc1.level} {pc1.class_name} OK")

# PartyComposition
party = PartyComposition(characters=[pc1, pc2])
assert party.party_size == 2
assert party.average_level == 5.0
print(f"  PartyComposition: {party.party_size} chars, avg {party.average_level} OK")

# CampaignInput
ci = CampaignInput(
    party_description="A ranger and a cleric",
    tone=CampaignTone.DARK,
    length=CampaignLength.MEDIUM,
    magic_level=MagicLevel.STANDARD,
)
print(f"  CampaignInput: {ci.tone} {ci.length} {ci.magic_level} OK")

# DependencyGraph cycle detection
g_acyclic = DependencyGraph(
    nodes={"q1": "quest", "q2": "quest", "q3": "quest"},
    edges={"q2": ["q1"], "q3": ["q2"]},
)
assert not g_acyclic.has_cycle(), "Acyclic graph should not have cycle"
topo = g_acyclic.topological_sort()
assert len(topo) == 3, f"Expected 3 nodes in topo order, got {len(topo)}"
print(f"  DependencyGraph acyclic: has_cycle=False, topo={topo} OK")

g_cyclic = DependencyGraph(
    nodes={"q1": "quest", "q2": "quest"},
    edges={"q1": ["q2"], "q2": ["q1"]},
)
assert g_cyclic.has_cycle(), "Cyclic graph should have cycle"
print(f"  DependencyGraph cyclic: has_cycle=True OK")

# ValidationReport model_validator auto-computes counts
report = ValidationReport(
    report_id="test-1", campaign_id="camp-1",
    is_valid=True, total_issues=0, critical_count=0, warning_count=0, info_count=0,
    overall_assessment="Campaign looks solid.",
    validation_reasoning="[BALANCE] No XP overruns. [CONSISTENCY] All refs valid.",
)
assert report.is_valid
assert report.total_issues == 0
print(f"  ValidationReport: valid={report.is_valid} issues={report.total_issues} OK")

# FactionStanding label computation
fs = FactionStanding(faction_id="iron_covenant", current_standing=0)
assert fs.label == "neutral"
fs2 = FactionStanding(faction_id="shadow_guild", current_standing=-80)
assert fs2.label == "hostile"
print(f"  FactionStanding: neutral={fs.label} hostile={fs2.label} OK")

# Tool definitions from Pydantic
print()
print("=== TOOL DEFINITION GENERATION ===")
tools = build_tool_definitions()
assert len(tools) == 10, f"Expected 10 tools, got {len(tools)}"
for t in tools:
    schema = t.input_schema
    assert "type" in schema or "properties" in schema, f"Tool {t.name} missing schema"
    print(f"  {t.name}: {len(schema.get('properties', {}))} input fields OK")

# Pure Python validators
print()
print("=== VALIDATOR TESTS ===")
dep_validator = DependencyValidator()
balance_validator = BalanceValidator()
consistency_validator = ConsistencyValidator()

# XP threshold check
assert 5 in XP_THRESHOLDS, "Level 5 must be in XP thresholds"
assert XP_THRESHOLDS[5]["deadly"] == 1100
print(f"  BalanceValidator: L5 deadly threshold = {XP_THRESHOLDS[5]['deadly']} XP OK")

# CampaignState
state = CampaignState()
state.mark_complete("party_analysis")
state.mark_complete("missing_info")
assert len(state.completed_stages()) == 2
assert "campaign_planning" in state.pending_stages()
print(f"  CampaignState: {len(state.completed_stages())} complete, {len(state.pending_stages())} pending OK")

# JSON serialisation round-trip
print()
print("=== JSON ROUND-TRIP TEST ===")
party_json = party.model_dump_json()
party2 = PartyComposition.model_validate_json(party_json)
assert party2.party_size == party.party_size
print(f"  PartyComposition round-trip: {party2.party_size} chars OK")

report_json = report.model_dump_json()
report2 = ValidationReport.model_validate_json(report_json)
assert report2.is_valid == report.is_valid
print(f"  ValidationReport round-trip: valid={report2.is_valid} OK")

print()
print("=" * 50)
print("ALL TESTS PASSED — system is ready")
print("=" * 50)
