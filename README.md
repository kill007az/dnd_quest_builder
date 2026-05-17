# D&D Campaign Planning Agent
## AI Campaign Architect — Session 5 Reference Implementation

A production-quality agentic system that demonstrates every principle from Session 5:
*"Planning and Reasoning with Language Models."*

This is **not** a fantasy text generator. It is a structured reasoning and planning system
that happens to generate D&D campaigns.

> ## 🎯 Demo path (run this for the assignment)
>
> The most polished, interactive demo is the **MCP UI host** under
> [`prototype/server/`](prototype/server/README.md). It boots into a curated
> sample campaign, runs a two-phase agent loop pinned to Gemini, and exposes
> a live `build_quest` tool with eleven Prefab widgets including an interactive
> quest board, faction panel with persisted standings, and a single-quest
> deep-dive view.
>
> ```powershell
> # 1. Add GEMINI_API_KEY to material/.env
> # 2. Start the V2 gateway
> cd material/llm_gatewayV2 && python main.py
> # 3. Start the UI host (project root, separate shell)
> uvicorn prototype.server.main:app --reload --port 8000
> # 4. open http://localhost:8000
> ```
>
---

# Prompt Evaluation

Both system prompts in this project are designed to score **true** on every
criterion of the Prompt Evaluation Rubric. Each prompt is structured into
nine numbered sections (`§1` through `§9`) mapping 1:1 to the rubric.

## 1. Main Agent System Prompt

**Location:** [prototype/server/agent.py](prototype/server/agent.py) — `SYSTEM_PROMPT`
**Length:** ~8.8 KB
**Purpose:** Routes user intent → data tools + render widgets in a two-phase
ReACT-style loop (Plan → Render).

### Section map (rubric ↔ prompt)

| Rubric Criterion | Prompt Section |
|---|---|
| 1. Explicit Reasoning Instructions | §1 REASONING PROTOCOL — Intent / State / Plan / Self-check |
| 2. Structured Output Format | §2 — Native tool calls + propose_ui contract |
| 3. Separation of Reasoning and Tools | §3 — Explicit PHASE 1 / PHASE 2 split, render tools not in toolset |
| 4. Conversation Loop Support | §4 MULTI-TURN CONTEXT — resolve references from history |
| 5. Instructional Framing | §5 WORKED EXAMPLE — heist quest end-to-end |
| 6. Internal Self-Checks | §6 — Four silent CHECKs before propose_ui |
| 7. Reasoning Type Awareness | §7 — `[INTENT] [LOOKUP] [DEPENDENCY] [PLAN] [CHECK]` tags |
| 8. Error Handling / Fallbacks | §8 UNCERTAINTY & FALLBACKS — 3 cases (unsure / tool error / impossible) |
| 9. Overall Clarity & Robustness | §9 HARD RULES (9 numbered rules) |

### Evaluator verdict

```json
{
  "explicit_reasoning": true,
  "structured_output": true,
  "tool_separation": true,
  "conversation_loop": true,
  "instructional_framing": true,
  "internal_self_checks": true,
  "reasoning_type_awareness": true,
  "fallbacks": true,
  "overall_clarity": "Excellent prompt engineering structure. The prompt strongly enforces explicit reasoning, phased execution, strict tool boundaries, self-checks, reasoning taxonomy, and robust fallback behavior. It is highly suitable for agentic multi-turn workflows with controlled UI orchestration and low hallucination risk. Minor improvement opportunity: the reasoning visibility policy ('think out loud') could potentially expose unnecessary chain-of-thought in production systems, so a summarized reasoning mode may be safer."
}
```

## 2. build_quest System Prompt

**Location:** [prototype/server/mcp_server.py](prototype/server/mcp_server.py) — `_BUILD_QUEST_SYSTEM`
**Length:** ~7.2 KB
**Purpose:** Given a natural-language quest spec + the existing campaign's
NPCs / factions / acts, produce ONE Quest object (structured output via
`response_format=json_schema`).

### Section map (rubric ↔ prompt)

| Rubric Criterion | Prompt Section |
|---|---|
| 1. Explicit Reasoning Instructions | §1 THINK BEFORE YOU WRITE — 5-stage internal reasoning |
| 2. Structured Output Format | §2 — `return_new_quest` tool only, fixed input schema |
| 3. Separation of Reasoning and Tools | §3 REFERENCES vs INVENTION — must use existing IDs |
| 4. Conversation Loop Support | §4 REFINING ACROSS TURNS — resolve prior quest IDs in spec |
| 5. Instructional Framing | §5 WORKED EXAMPLE — full Quest JSON with annotations |
| 6. Internal Self-Checks | §6 — Seven silent CHECKs before tool call |
| 7. Reasoning Type Awareness | §7 — `[DEPENDENCY] [BALANCE] [LOOKUP] [NARRATIVE] [LOGIC]` per field |
| 8. Error Handling / Fallbacks | §8 — 4 cases (ambiguous act / difficulty / tone / missing entity) |
| 9. Overall Clarity & Robustness | §9 STYLE rules — concrete, terse, tone-consistent |

### Evaluator verdict

```json
{
  "explicit_reasoning": true,
  "structured_output": true,
  "tool_separation": true,
  "conversation_loop": true,
  "instructional_framing": true,
  "internal_self_checks": true,
  "reasoning_type_awareness": true,
  "fallbacks": true,
  "overall_clarity": "Extremely robust and well-structured prompt. It strongly enforces schema-valid outputs, separates reasoning modes clearly, includes explicit self-checking and fallback handling, and provides concrete examples. The prompt is highly resistant to hallucination and drift, especially through strict ID validation rules and tool-only output constraints. Minor improvement opportunity: the prompt assumes the existence of a tool interface (`return_new_quest`) without defining recovery behavior if the tool itself fails or is unavailable."
}
```

---

## Table of Contents

1. [Prompt Evaluation](#prompt-evaluation) — *both system prompts vs. the rubric*
2. [Project Overview](#project-overview)
3. [Architecture](#architecture)
4. [Session 5 Concepts Implemented](#session-5-concepts-implemented)
5. [Pydantic v2 Usage](#pydantic-v2-usage)
6. [LLM Gateway V2](#llm-gateway-v2)
7. [Tool Calling Architecture](#tool-calling-architecture)
8. [Planning Pipeline](#planning-pipeline)
9. [ReACT Loop](#react-loop)
10. [Memory System](#memory-system)
11. [Validation Pipeline](#validation-pipeline)
12. [Dependency Management](#dependency-management)
13. [Structured Outputs](#structured-outputs)
14. [Example Inputs / Outputs](#example-inputs--outputs)
15. [Setup Instructions (uv)](#setup-instructions-uv)
16. [Future Improvements](#future-improvements)

---

## Project Overview

The **D&D Campaign Planning Agent** operates as an AI Campaign Architect:

- Analyses party composition (role coverage, CR range, backstory hooks)
- Detects missing information and asks targeted clarification questions
- Plans campaign arcs hierarchically (Campaign → Acts → Arcs → Quests)
- Generates factions, NPCs, quest chains, encounters, and rewards
- Validates narrative consistency and encounter balance
- Tracks state across multiple sessions

The system is intentionally visible in its reasoning — every tool call, validation pass,
and dependency check is logged and traced.

---

## Architecture

> **LLM access** routes through the `llm_gatewayV2` FastAPI service in
> `material/llm_gatewayV2/` (port 8100). All provider keys live there, not
> in this codebase. Capability-aware routing across 7 providers, native
> tool-use, prompt caching, reasoning budgets, and schema-validated
> structured output are all features of that gateway — this project just
> consumes them via `app/utils/llm_gateway.py`.

```
/app
  /agents            # Top-level agent entry points
    campaign_agent.py       — Main orchestration agent
    clarification_agent.py  — Multi-turn clarification loop
  /orchestration     # Execution models
    react_loop.py           — ReACT: Thought → Action → Observation → Validation
    pipeline.py             — 12-stage campaign pipeline
  /tools             # Internal tools (callable, schema-validated)
    registry.py             — Tool definitions from Pydantic schemas
    party_tools.py          — analyze_party, detect_missing_info
    planning_tools.py       — plan_campaign_structure
    generation_tools.py     — generate_factions, generate_npcs, generate_quest_chain,
                              generate_encounters, generate_rewards
    validation_tools.py     — validate_balance, validate_consistency
  /schemas           # Pydantic v2 models — every data boundary
    characters.py           — PlayerCharacter, PartyComposition
    analysis.py             — PartyAnalysis, MissingInformation, RoleCoverage
    campaign.py             — CampaignPlan, Act, Arc, DependencyGraph
    factions.py             — Faction, FactionRelationship
    npcs.py                 — NPC, NPCEvolutionState
    quests.py               — Quest, QuestChain, DependencyGraph
    encounters.py           — Encounter, Enemy, TerrainFeature
    rewards.py              — Reward, RewardPackage
    validation.py           — ValidationReport, ValidationIssue
    memory.py               — CampaignMemory, FactionStanding, WorldEvent
    trace.py                — AgentTrace, ReasoningStep, ToolCallRecord
  /prompts           # Structured prompt templates
    system_prompts.py       — Agent system prompts with reasoning instructions
    planning_prompts.py     — Stage-specific planning prompts
    generation_prompts.py   — Worldbuilding generation prompts
    validation_prompts.py   — Validation checklist prompts
  /planning          # Pure-Python planning logic
    dependency_planner.py   — Dependency graph construction and analysis
  /validators        # Pure-Python validation (fast, no LLM)
    dependency_validator.py — Quest/arc dependency structural checks
    balance_validator.py    — DMG XP threshold checks
    consistency_validator.py — NPC/faction/quest reference checks
  /memory            # Persistence layer
    campaign_memory.py      — Multi-session memory manager
  /state             # In-memory execution state
    campaign_state.py       — Live pipeline state container
  /utils
    v2_client.py            — sys.path bootstrap for material/llm_gatewayV2/client.py
    llm_gateway.py          — Async adapter over the V2 client (structured output + tool loop)
    logging_utils.py        — Rich-powered structured logging
config.py            — pydantic-settings configuration
main.py              — CLI entry point (typer)
```

---

## Session 5 Concepts Implemented

### 1. Prompting is Activation
Prompts in `/app/prompts/` activate specific reasoning behaviours:
- `PARTY_ANALYST_SYSTEM` activates step-labelled role-mapping reasoning
- `CAMPAIGN_ARCHITECT_SYSTEM` activates hierarchical decomposition thinking
- `VALIDATION_SYSTEM` activates systematic checklist reasoning
- All prompts use explicit stage labels: `[NARRATIVE]`, `[DEPENDENCY]`, `[BALANCE]`

### 2. Structured Outputs Over Freeform Text
No important output is freeform text. Every tool returns a Pydantic model:
- `analyze_party` → `PartyAnalysis`
- `plan_campaign_structure` → `CampaignPlan`
- `validate_balance` → `ValidationReport`

### 3. Pydantic on Every Boundary
All data that crosses any system boundary is validated by Pydantic v2.
See [Pydantic v2 Usage](#pydantic-v2-usage) for the full list.

### 4. Reasoning + Planning > Direct Generation
The system **never** generates a campaign directly from raw input.
It plans hierarchically, validates dependencies, and assembles bottom-up.

### 5. Agents Operate Through Tools
All generation happens via named, schema-validated tools:
- Tools are registered in `registry.py`
- Tool schemas are derived from Pydantic models, not hand-written dicts
- The ReACT loop selects tools based on explicit reasoning

### 6. Validation is Mandatory
Two validation passes run before final assembly:
1. **Balance validation**: XP budgets, reward rarity vs campaign stage
2. **Consistency validation**: NPC/faction/quest cross-reference integrity

Both return `ValidationReport` with severity-categorised issues and fix suggestions.

### 7. Dependencies Must Be Tracked
Every quest declares `prerequisite_quest_ids` and `unlocks_quest_ids`.
`DependencyGraph.has_cycle()` uses Kahn's algorithm. Cyclic graphs block generation.

### 8. Memory + State Matter
`CampaignMemory` persists across sessions to JSON.
`CampaignMemoryManager` provides typed mutation methods — no raw dict manipulation.

### 9. Hallucination Reduction Through Structure
- Missing required fields → clarification questions, not silent assumptions
- All generation uses forced `tool_use` with schema → no "please return JSON" prompts
- Validation passes catch contradictions before output is emitted

---

## Pydantic v2 Usage

### Features used throughout

| Feature | Where |
|---|---|
| `BaseModel` | All 15+ schema files |
| `Field(...)` with constraints | Every model field |
| `field_validator` | Level validation, ID normalisation, difficulty checks |
| `model_validator` | Session count consistency, CR range sanity, dependency cycle detection |
| `model_json_schema()` | Tool definition generation in `registry.py` |
| `model_validate()` | All LLM outputs parsed through gateway |
| `model_validate_json()` | Memory loading from disk |
| `model_dump_json()` | Memory persistence, structured prompts |
| Strict enums via `str, Enum` | CampaignTone, QuestType, EncounterDifficulty, etc. |

### Key validators

```python
# campaign.py — cross-field consistency
@model_validator(mode="after")
def session_count_matches_acts(self) -> "CampaignPlan":
    act_total = sum(a.estimated_sessions for a in self.acts)
    if abs(act_total - self.estimated_total_sessions) > 5:
        raise ValueError("Session count diverges from act-level total")
    return self

@model_validator(mode="after")
def dependency_graph_no_cycles(self) -> "CampaignPlan":
    if self.dependency_graph.has_cycle():
        raise ValueError("Campaign dependency graph contains a cycle")
    return self

# analysis.py — logical consistency
@model_validator(mode="after")
def consistency_check(self) -> "MissingInformation":
    if self.has_sufficient_info and self.missing_fields:
        raise ValueError("has_sufficient_info=True but missing_fields is non-empty")
    return self
```

---

## LLM Gateway V2

All LLM access in this project routes through **`llm_gatewayV2`** — a separate
FastAPI service that lives in `material/llm_gatewayV2/` and listens on
`http://localhost:8100`. It fronts seven free providers behind one canonical
API: **Ollama, Gemini, NVIDIA NIM, Groq, Cerebras, OpenRouter, GitHub Models**.

`app/utils/llm_gateway.py` is a thin async adapter on top of the V2 client.
The V2 client is sync (`httpx`); the adapter wraps each call in
`asyncio.to_thread()` so the async pipeline keeps working unchanged.

### V2 features wired in (Session 5 essentials)

| Feature | How it shows up here |
|---|---|
| **Native tool-use** | `tools=[{name, description, input_schema}]` — canonical `tool_calls[]` returned. No prompted JSON, no regex. |
| **Structured output** | `response_format={"type":"json_schema","schema":...,"strict":True}` — gateway validates server-side + 1 corrective retry. Result in `result["parsed"]`. |
| **Prompt caching** | `cache_system=True` (on by default) — Gemini explicit cache, OpenAI-compat implicit prefix. Cache hits surface in `cache_read_input_tokens`. |
| **Reasoning budget** | `reasoning="off"\|"low"\|"medium"\|"high"` — mapped per provider (Gemini `thinking_level`, OpenAI-compat `reasoning_effort`). Default `"medium"`. |
| **Capability-aware routing** | `provider=None` (default) → gateway picks based on what the request needs and which provider has capacity. Pass `provider="g"` / `"gr"` / `"n"` / `"c"` / `"o"` / `"gh"` / `"ol"` to pin. |
| **Parallel tool dispatch** | `tool_call_loop` uses `asyncio.TaskGroup` when the model emits multiple `tool_calls` in one turn. |

### Structured Output (no prompt hacking)

```python
# Tool schema derived from a Pydantic model — not a hand-written dict.
analysis = await gateway.structured_output(
    messages=[{"role": "user", "content": "Analyse this party..."}],
    system=PARTY_ANALYST_SYSTEM,
    output_schema=PartyAnalysis,        # the Pydantic model IS the schema
    tool_name="return_party_analysis",  # used as response_format.name
    reasoning="medium",                  # opt-in thinking budget
)
# Returns a fully-validated PartyAnalysis. No regex. No json.loads. No retry logic.
```

Internally the adapter sends:

```jsonc
{
  "messages": [...],
  "system": "...",
  "response_format": {
    "type": "json_schema",
    "schema": PartyAnalysis.model_json_schema(),
    "name": "return_party_analysis",
    "strict": true
  },
  "cache_system": true,
  "reasoning": "medium"
}
```

and pulls `result["parsed"]` back through `PartyAnalysis.model_validate(...)`.

### Native Tool-Calling Loop

```python
# ReACT-style multi-turn loop using V2's canonical tool_calls[]
messages, records = await gateway.tool_call_loop(
    messages=initial_messages,
    system=SYSTEM_PROMPT,
    tools=tool_definitions,        # list[ToolDefinition]
    tool_executor=executor,         # name -> callable registry
    max_iterations=15,
    parallel_tools=True,            # dispatch concurrently inside TaskGroup
)
```

At each iteration the gateway returns `tool_calls=[{id, name, arguments, provider_meta}]`.
The adapter dispatches each call (in parallel by default) and echoes the
results back as `role: "tool"` messages — keeping `provider_meta` unchanged
since Gemini requires the `thoughtSignature` byte-identical on the next turn.

---

## Tool Calling Architecture

Tools are defined as Pydantic input schemas and registered in `registry.py`:

```python
class AnalyzePartyInput(BaseModel):
    party_json: str = Field(..., description="JSON-serialised PartyComposition")

ToolDefinition.from_pydantic(
    name="analyze_party",
    description="Analyse party composition...",
    schema=AnalyzePartyInput,  # ← schema drives tool definition
)
# .to_v2_dict() yields exactly the {name, description, input_schema} envelope
# that V2's /v1/chat expects on the wire.
```

Each tool:
1. Validates its input via Pydantic
2. Makes a V2 gateway call with `structured_output()` (forces `response_format=json_schema`)
3. Returns a validated Pydantic model
4. Logs a `ToolCallRecord` for the trace

Available tools:

| Tool | Output Schema |
|---|---|
| `analyze_party` | `PartyAnalysis` |
| `detect_missing_info` | `MissingInformation` |
| `plan_campaign_structure` | `CampaignPlan` |
| `generate_factions` | `list[Faction]` |
| `generate_npcs` | `list[NPC]` |
| `generate_quest_chain` | `QuestChain` |
| `generate_encounters` | `list[Encounter]` |
| `generate_rewards` | `RewardPackage` |
| `validate_balance` | `ValidationReport` |
| `validate_consistency` | `ValidationReport` |

---

## Planning Pipeline

The 12-stage pipeline in `app/orchestration/pipeline.py`:

```
Stage 1:  analyze_party          → PartyAnalysis
Stage 2:  detect_missing_info    → MissingInformation
Stage 3:  plan_campaign_structure → CampaignPlan (Acts → Arcs → Quest IDs)
Stage 4:  Dependency validation   → Pure Python, no LLM
Stage 5:  generate_factions      → list[Faction]         ┐ parallel
Stage 6:  generate_npcs          → list[NPC]             ┘
Stage 7:  generate_quest_chain   → QuestChain (per arc)  ← parallel across arcs
Stage 8:  generate_encounters    → list[Encounter]        ┐ parallel
Stage 9:  generate_rewards       → RewardPackage          ┘ per quest
Stage 10: validate_balance       → ValidationReport
Stage 11: validate_consistency   → ValidationReport
Stage 12: Final assembly         → FinalCampaign
```

Parallel execution uses `asyncio.TaskGroup` for independent stages (5+6, 7 per arc, 8+9 per quest).

---

## ReACT Loop

`app/orchestration/react_loop.py` implements explicit Thought → Action → Observation → Validation:

```python
class ThoughtAction(BaseModel):
    thought: str          # Explicit reasoning — why this action
    action: str | None    # Tool name to call
    action_rationale: str | None  # Why this tool, not another
    is_done: bool         # True when all pipeline steps complete
    done_reason: str | None
```

The agent receives a structured prompt listing the 10 required pipeline steps in order.
At each iteration, it:
1. Reasons about current state in `thought`
2. Selects a tool in `action`
3. Receives the tool output as `observation`
4. Validates and decides next step

The `ThoughtAction` schema is itself extracted via `structured_output()` — even the
reasoning step is schema-validated.

---

## Memory System

`app/memory/campaign_memory.py` provides multi-session persistence:

```python
manager = CampaignMemoryManager("./campaigns")

# New campaign
manager.new(campaign_id="abc123", campaign_title="...", party=party)

# Session mutations (all typed)
manager.complete_quest("retrieve_the_seal")
manager.apply_faction_delta("iron_covenant", -15, "players destroyed their shipment")
manager.discover_lore("ancient_curse", "The Binding Curse", "...")
manager.update_npc_state("lord_halverson", disposition=NPCDisposition.HOSTILE)
manager.record_world_event(WorldEvent(...))

# Persist
manager.save()  # → ./campaigns/abc123.json

# Next session
manager.load("abc123")  # → CampaignMemory with full state
```

All state is `CampaignMemory` — a Pydantic model. Loading uses `model_validate_json()`.
Saving uses `model_dump_json()`. No raw dict manipulation anywhere.

---

## Validation Pipeline

Two-layer validation:

### Layer 1: Pure Python (fast, deterministic)
- `DependencyValidator` — checks quest prerequisite references and cycles
- `BalanceValidator` — DMG XP threshold checks per level
- `ConsistencyValidator` — NPC/faction/quest cross-reference integrity

### Layer 2: LLM-based (semantic, contextual)
- `validate_balance` tool — holistic encounter pacing and reward progression
- `validate_consistency` tool — narrative logic and motivation consistency

Both return `ValidationReport` with:
- `is_valid: bool` (True only if zero CRITICAL issues)
- `ValidationIssue` per problem (severity, category, description, suggested_fix)
- `validation_reasoning` — the full CoT trace of what was checked

Critical issues block the final campaign from being emitted.

---

## Dependency Management

Quest dependencies are explicitly tracked in two places:

1. **`Quest.prerequisite_quest_ids`** — what must be done first
2. **`Quest.unlocks_quest_ids`** — what becomes available on completion
3. **`Arc.prerequisite_arc_ids`** — arc-level ordering
4. **`CampaignPlan.dependency_graph`** — campaign-wide `DependencyGraph`

`DependencyGraph` uses Kahn's algorithm for topological sort and cycle detection:

```python
def topological_sort(self) -> list[str]:
    """Returns empty list if cycle detected."""
    in_degree = {n: 0 for n in self.nodes}
    ...

def has_cycle(self) -> bool:
    return len(self.topological_sort()) < len(self.nodes)
```

A cyclic graph raises `ValueError` in `CampaignPlan.model_validator` — the model
cannot be constructed in an invalid state.

---

## Structured Outputs

The final `FinalCampaign` object serialises to:

```json
{
  "campaign_id": "a1b2c3d4",
  "title": "The Sundering Crown",
  "is_valid": true,
  "party_analysis": { "party_size": 4, "average_level": 5.0, ... },
  "missing_information": { "has_sufficient_info": true, ... },
  "campaign_plan": { "acts": [...], "dependency_graph": {...}, ... },
  "factions": [{ "faction_id": "iron_covenant", ... }],
  "important_npcs": [{ "npc_id": "lord_halverson", ... }],
  "quest_flow": [{ "chain_id": "act1_arc1", "quests": [...], ... }],
  "encounters": [{ "encounter_id": "...", "difficulty": "hard", ... }],
  "rewards": [{ "package_id": "...", "rewards": [...], ... }],
  "dependency_graph": { "nodes": {...}, "edges": {...}, "critical_path": [...] },
  "balance_report": { "is_valid": true, "critical_count": 0, ... },
  "consistency_report": { "is_valid": true, "issues": [...], ... },
  "final_summary": "# The Sundering Crown\n\n..."
}
```

---

## Example Inputs / Outputs

### Input: Party of 4 at level 5
```json
{
  "party": {
    "characters": [
      { "name": "Aeron", "class_name": "Ranger", "subclass": "Gloom Stalker", "level": 5 },
      { "name": "Brother Caldric", "class_name": "Cleric", "subclass": "Death Domain", "level": 5 },
      { "name": "Mira", "class_name": "Wizard", "subclass": "School of Divination", "level": 5 },
      { "name": "Gavrin", "class_name": "Rogue", "subclass": "Arcane Trickster", "level": 5 }
    ]
  },
  "campaign_input": {
    "tone": "dark",
    "length": "medium",
    "magic_level": "standard",
    "political_focus": true
  }
}
```

### Output: PartyAnalysis (first stage)
```json
{
  "party_size": 4,
  "average_level": 5.0,
  "effective_cr_range": [1.0, 8.0],
  "role_coverage": {
    "frontline_tank": false,
    "melee_striker": false,
    "ranged_striker": true,
    "healer": true,
    "arcane_caster": true,
    "skill_monkey": true,
    "scout": true
  },
  "strength": {
    "combat": "moderate",
    "social": "moderate",
    "stealth": "strong"
  },
  "imbalance_risks": ["No frontline tank — melee-heavy encounters punish hard"],
  "recommended_encounter_difficulty": "medium",
  "reasoning_trace": "[ROLE MAPPING] Ranger=scout+ranged striker..."
}
```

---

## Setup Instructions (uv)

### Prerequisites
- Python 3.11+
- [uv](https://docs.astral.sh/uv/) installed
- The **llm_gatewayV2** service from `material/llm_gatewayV2/` (ships with this repo)

### 1. Start the gateway (separate process)

The gateway is a FastAPI service that holds your provider keys and exposes
one canonical API. It must be running before you can call any LLM tool.

```bash
cd material/llm_gatewayV2

# Configure provider keys in material/llm_gatewayV2/.env
#   GEMINI_API_KEY=...
#   GROQ_API_KEY=...
#   NVIDIA_API_KEY=...
#   CEREBRAS_API_KEY=...
#   OPENROUTER_API_KEY=...
#   GITHUB_TOKEN=...
# You don't need ALL of them — capability-aware routing will use whichever you provide.

./run.sh                            # or: python main.py
# Service listens on http://localhost:8100
# Sanity check:
curl -s http://localhost:8100/v1/capabilities | python -m json.tool
```

### 2. Install and configure this project

```bash
# From repo root
cd dnd_quest_builder

uv sync

cp .env.example .env
# Edit .env if your gateway is on a non-default URL or you want to pin a provider:
#   LLM_GATEWAY_V2_URL=http://localhost:8100
#   DEFAULT_PROVIDER=gr        # optional: g / gr / n / c / o / gh / ol  (omit = failover)
#   DEFAULT_REASONING=medium
```

**No provider API keys live in this `.env`.** All auth is inside the gateway.

### 3. Run

```bash
# Show example input format
uv run python main.py example

# Generate campaign with built-in example data
uv run python main.py generate

# Generate from custom JSON file
uv run python main.py generate --input party.json --output campaign.json

# Non-interactive mode (auto-answer clarification questions)
uv run python main.py generate --non-interactive

# List saved campaigns
uv run python main.py list

# Continue a campaign session
uv run python main.py session abc123

# View Pydantic schemas for all key models
uv run python main.py schema
```

### Single-task prototype

A focused single-prompt variant lives in `prototype/`. It uses the same V2
gateway but exposes only `build_campaign(brief) -> CampaignBlueprint`. See
[prototype/README.md](prototype/README.md) for its rubric-compliance map.

```bash
uv run python -m prototype.main \
  "Four level-5 PCs: Ranger, Cleric, Wizard, Rogue" \
  "Dark political tone, medium length, standard magic" \
  --provider gr --reasoning medium --output blueprint.json
```

### Tests (no API calls / no running gateway needed)

```bash
uv run python test_imports.py          # all imports, schema constructors, validators, JSON round-trip
uv run python test_v2_wiring.py        # V2 SDK path injection + gateway construction
uv run python prototype/test_prototype.py  # rubric sections + every blueprint validator
```

### Example session events file (for `session` command)

```json
[
  { "type": "complete_quest", "quest_id": "retrieve_the_seal" },
  { "type": "faction_delta", "faction_id": "iron_covenant", "delta": -15, "reason": "players opposed them" },
  { "type": "discover_lore", "data": { "lore_id": "curse_origin", "title": "Origin of the Binding Curse", "content": "..." } },
  { "type": "world_flag", "key": "eastern_gate_destroyed", "value": true }
]
```

---

## Future Improvements

### Short Term
- **Discord bot integration** — wrap `CampaignAgent` in a Discord slash command handler
- **Checkpoint/resume** — save `PipelineState` mid-run and resume from any stage
- **Streaming output** — stream generation stages to the DM in real-time

### Medium Term
- **Interactive session assistant** — multi-turn agent for during-session help
- **Map generation hooks** — generate encounter maps using text-to-image APIs
- **Rule variant support** — Pathfinder 2e, OSR, and other system balance tables

### Long Term
- **Player-facing summaries** — auto-generated session recaps and quest journals
- **Multi-model routing** — fast model for validation, smart model for generation
- **Vector memory** — semantic search over campaign lore for contradiction detection
- **Campaign evolution** — ML model trained on campaign outcomes to improve balance recommendations

---

## How This Demonstrates Session 5

| Concept | Implementation |
|---|---|
| **Chain-of-Thought** | Every `reasoning_trace` field forces explicit step-labelled reasoning before output |
| **ReACT** | `react_loop.py` — Thought → Action → Observation → Validation at each step |
| **Hierarchical Planning** | Campaign → Acts → Arcs → Quests → Encounters; each level informed by the level above |
| **Structured Prompting** | Stage-labelled prompts with explicit output schemas; no "write me a campaign" blobs |
| **Validation Systems** | Two-layer: fast pure-Python + semantic LLM; `ValidationReport` blocks invalid output |
| **Dependency-Aware Reasoning** | `DependencyGraph` with Kahn's algorithm; `model_validator` blocks cyclic graphs |
| **Memory + State** | `CampaignMemory` persists across sessions; typed mutations prevent state corruption |
| **Tool Orchestration** | 10 tools, all schema-derived, all Pydantic-validated in and out; dispatched via V2's canonical `tool_calls[]` |
| **Capability-Aware Routing** | All LLM calls flow through llm_gatewayV2 — picks the right provider from 7 free options based on whether the request needs tools, json_schema, or reasoning |
| **Prompt Caching + Reasoning Knob** | `cache_system=True` (default) and `reasoning="medium"` (default) opt-in features passed straight through V2 |
| **Pydantic on Every Boundary** | 15+ schema files; `model_validate()` on all LLM outputs; no raw dicts |
| **Parallel Execution** | `asyncio.TaskGroup` for factions+NPCs, quest chains per arc, encounters+rewards per quest |
