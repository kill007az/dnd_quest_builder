# Campaign Architect — MCP UI Host

A FastMCP + Prefab-UI host that lets a Dungeon Master inspect, mutate, and
*extend* a pre-loaded D&D campaign blueprint through a chat-driven dynamic
UI. Modelled on `show_tracker_v2/` (the Shiny-Dex MCP host), but driven by
the **llm_gatewayV2** service and pinned to **Gemini** with exponential
backoff for free-tier resilience.

## What this app does (and explicitly does NOT do)

✅ **In scope**
- Auto-loads a hand-authored **sample campaign** at startup
  ("The Five Banners of Chang'an" — Ancient-China political fantasy, 6 PCs
  level 2 → 10, 4 acts, 5 factions, 8 NPCs, 6 starter quests)
- **Generates ONE new quest at a time** that fits the existing campaign
  (`build_quest` tool — small output, fast on free tier)
- Persists quest statuses, faction standings, session counter to disk
- Renders ten different Prefab widgets including a hero **quest detail**
  deep-dive
- Surfaces the agent's per-step thoughts in the chat sidebar

🚫 **Out of scope**
- Building a full `CampaignBlueprint` from scratch — that's the curated
  sample's job. Authoring a fresh blueprint requires hitting ~20 cross-field
  validators in a single LLM call, which free-tier providers can't reliably
  do.

## Architecture

```
┌──────────────────────── Browser ───────────────────────────────┐
│  Sidebar (24%, resizable)    │  Dynamic side (Prefab only)     │
│  • chat transcript           │  <iframe src="/current">        │
│  • 🧠 per-step agent thoughts│     ↑ swapped each turn         │
│  • ↳ tool log                │     (one composed PrefabApp     │
│  • ▸ render plan + reasoning │      page per turn)             │
│  • Clear All                 │                                 │
└────────────┬─────────────────┴─────────────────────────────────┘
             │  POST /chat                  │  POST /api/quests/{id}/status
             ▼                              │  POST /api/factions/{id}/standing
   ┌──────────────────────────────┐         │  POST /api/session/increment
   │ FastAPI host (server/main.py)│◀────────┘
   │   Session(agent loop)        │
   │   live-state routes          │
   │   startup: load sample if    │
   │            blueprint missing │
   └──────┬───────────────────────┘
          │ tool.run(args) in-process
          ▼
   ┌────────────────────────────────────────────────────┐
   │ FastMCP server (mcp_server.py)                     │
   │   ── data tools (LLM-routed) ──                    │
   │   load_sample_campaign()      no LLM call          │
   │   build_quest(spec, ...)   ──┐                     │
   │   get_current_blueprint()    │   ┌──────────────┐  │
   │   set_quest_status           ├──▶│ V2 gateway   │  │
   │   adjust_faction_standing    │   │ (Gemini pin) │  │
   │   record_session             │   └──────┬───────┘  │
   │   clear_state / clear_all    │          │ httpx    │
   │                              │          ▼          │
   │   ── render tools (Prefab) ──│   ┌──────────────┐  │
   │   render_* (11 widgets)      │   │ Gemini API   │  │
   └──────────────────────────────┘   └──────────────┘  │
                                                        │
   ┌─ data/current_blueprint.json (curated sample)──────┘
   └─ data/state.json (quest statuses + standings + sessions)
```

## Two-phase agent loop

Same plan/render split as `show_tracker_v2/app/agent.py`:

**Phase 1 — PLAN.** Agent sees data tools + ONE terminal tool
`propose_ui(widgets=[…], reasoning="…")`. Render tools are NOT in the
toolset. Direct `render_*` calls are rejected with a tool-result error.

**Phase 2 — RENDER.** Server validates the plan and composes every widget
into ONE `PrefabApp` page at `/current`. The iframe cache-busts each turn.

## Tools

### Data tools (LLM-routed)

| Tool | What it does | LLM cost |
|---|---|---|
| `load_sample_campaign()` | Resets to the curated 'Five Banners of Chang'an' blueprint. | **none** |
| `build_quest(specification, act_number?, desired_difficulty?)` | Generates **one** new Quest that fits the existing campaign — small output schema, ~500 tokens, runs cleanly on Gemini free tier. Validates NPC/faction refs against existing entities (drops dangling refs). | small |
| `get_current_blueprint()` | Returns title + counts + quest statuses for cheap context. | none |
| `set_quest_status(quest_id, status)` | `locked / available / active / completed / failed / abandoned`. | none |
| `adjust_faction_standing(faction_id, delta)` | ±delta, clamped to `[-100, 100]`. | none |
| `record_session(note?)` | Bumps session counter, optional log line. | none |
| `clear_state()` | Wipes quest statuses / standings / sessions. Keeps blueprint. | none |
| `clear_all()` | Wipes everything. (Frontend Clear-All button is preferred — it auto-reloads the sample.) | none |

### Render tools (Prefab widgets — NEVER directly callable)

| Tool | What it shows |
|---|---|
| `render_blueprint_overview` | Title, logline, KPI tiles, campaign progress bar |
| `render_act_tree` | Acts → quests accordion with status icons + prereq badges |
| **`render_quest_board`** 🎯 | Hero widget — per-quest status buttons that POST to `/api/quests/{id}/status` |
| **`render_quest_detail`** 🔍 | Single-quest deep dive: prereqs/unlocks, NPC dossiers, faction standings, author's reasoning steps that mention this quest, narrative effects of success/failure, status mutation buttons |
| `render_npc_grid` | NPC cards with public/hidden motivation in an accordion |
| **`render_faction_panel`** ⚖️ | Faction cards with ±10/±25 standing buttons → `/api/factions/{id}/standing` |
| `render_reasoning_trace` | Sortable/searchable table of the structured CoT from the blueprint |
| `render_self_check_report` | PASS/FAIL cards per self-check |
| `render_uncertainty_panel` | Items flagged for DM review |
| `render_session_counter` | Big counter + "Mark session complete" button + recent session log |
| `render_message` | Plain markdown fallback |

### Live persistence

Every interactive button in a widget fires a Prefab `Fetch.post` →
FastAPI mutates `data/state.json` → returns authoritative state.
Same pattern as the Shiny-Dex hunt tracker's `+1 / +10 / +50` buttons.

## Provider configuration

| | Value | Why |
|---|---|---|
| **Pinned provider** | `gemini` | Free tier, generous context, accepts our flattened schema. Both the agent loop AND `build_quest` are pinned. |
| **Backoff statuses** | `429, 500, 502, 503, 504` | Gemini free tier hits 429s; backoff resolves them. |
| **Max attempts** | 5 | Exponential with 30% jitter, 1.5s base, 30s cap. |
| **`max_tokens`** | 6000 (build_quest), 2048 (agent loop) | Fits in Gemini's quota with headroom. |

Override via env vars: `PROTOTYPE_PROVIDER`, `DEFAULT_PROVIDER`,
`DEFAULT_MODEL`.

## Agent thoughts panel

Every assistant message in the sidebar now shows a **🧠 agent thoughts**
panel above the reply, listing each step of the loop:

- `step 1` — model's text reasoning
- `→ get_current_blueprint, build_quest, propose_ui` (tools planned)
- `step 2` — model's text reasoning after seeing tool results
- `→ propose_ui` (final terminal call)

Styled in cyan to distinguish from the purple `▸ render plan` box. Backed
by a `thoughts: list[{step, kind, text, tool_calls_planned}]` array
threaded through `Session.turn()` → transcript → frontend.

---

# Prompt Evaluation

Both system prompts are designed to score **true** on every criterion of
the Prompt Evaluation Rubric. Each prompt is structured into nine numbered
sections (`§1` through `§9`) mapping 1:1 to the rubric.

## Main Agent System Prompt

**Location:** [prototype/server/agent.py](agent.py) — `SYSTEM_PROMPT`
**Length:** ~8.8 KB
**Purpose:** Routes user intent → data tools + render widgets in a two-phase
ReACT-style loop.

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

## build_quest System Prompt

**Location:** [prototype/server/mcp_server.py](mcp_server.py) — `_BUILD_QUEST_SYSTEM`
**Length:** ~7.2 KB
**Purpose:** Given a natural-language quest spec + the existing campaign's
NPCs/factions/acts, produce ONE Quest object (structured output via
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

## Setup

```powershell
# 1. From the project root
cd dnd_quest_builder
python -m uv sync

# 2. Configure GEMINI_API_KEY in material/.env
#    (free key at https://aistudio.google.com/apikey)

# 3. Start the V2 gateway in one shell
cd material/llm_gatewayV2
python main.py                          # listens on http://localhost:8100

# 4. Start the UI host in another shell
cd ../..
uvicorn prototype.server.main:app --reload --port 8000
# open http://localhost:8000
```

The sample campaign auto-loads on first run. The Clear-All button wipes
everything and re-loads the sample.

## Try it

```
Show me the campaign overview.
Open the quest board.
Show me a deep dive on q4_the_missing_princess.
Add a heist quest in act 2 where the players steal the Chancellor's seal.
Mark q1 as completed.
Bump azure_dragon_banner standing by +25.
Why did the agent flag those uncertainties?
```

Click the live buttons inside any widget — every tap persists to
`data/state.json`.

## HTTP surface

| Route | Method | Purpose |
|---|---|---|
| `/` | GET | Static shell (sidebar + iframe) |
| `/current` | GET | Latest composed Prefab HTML |
| `/chat` | POST | One full agent turn — returns `{reply, thoughts, plan, transcript, ...}` |
| `/clear` | POST | Wipe session + state, **auto-reload curated sample** |
| `/transcript` | GET | Replay current session (used on page load) |
| `/api/quests/{quest_id}/status` | POST | `{status: "..."}` persists quest status |
| `/api/factions/{faction_id}/standing` | POST | `{delta: int}` adjusts standing |
| `/api/session/increment` | POST | `{note?: str}` increments session counter |
| `/api/state` | GET | Debug: current runtime state |
| `/api/blueprint/summary` | GET | Debug: blueprint summary |

## Layout

```
prototype/
├── server/                       MCP UI host
│   ├── main.py                   FastAPI app + chat + live API + startup autoload
│   ├── agent.py                  Two-phase agent loop, Gemini pin, backoff,
│   │                             rubric-compliant SYSTEM_PROMPT, thought log
│   ├── mcp_server.py             FastMCP tools: load_sample_campaign,
│   │                             build_quest (+ rubric-compliant _BUILD_QUEST_SYSTEM),
│   │                             state mutations, 11 render_* widgets
│   ├── widgets.py                Prefab builders incl. quest_detail + compose()
│   ├── store.py                  data/current_blueprint.json + data/state.json
│   └── sample_blueprint.py       Curated "Five Banners of Chang'an" — validated
│                                 by Pydantic at import time
├── static/                       Frontend
│   ├── index.html
│   ├── app.js                    incl. thought-box rendering
│   └── style.css                 incl. .thought-box / .thought-text / .thought-tag
├── data/                         (auto-created)
│   ├── current_blueprint.json
│   └── state.json
│
├── build_campaign.py             Legacy one-shot CLI (still works)
├── gateway.py                    V2-client adapter w/ schema flattener + backoff
├── schemas.py                    Pydantic models + cross-field validators
└── system_prompt.py              Original rubric-compliant single prompt
                                  (kept for reference / `prototype/main.py` CLI)
```

## What changed from the original prototype

| | Original single-task prototype | This UI host |
|---|---|---|
| Task | Build a full CampaignBlueprint in one shot | Inspect/mutate/extend a pre-loaded sample |
| Generation surface | Full blueprint (~20 cross-field validators) | One quest at a time (~10 simple fields) |
| Provider | Auto / `groq` / `ollama` | **Gemini pinned**, 429 backoff |
| UI | None (JSON CLI) | Sidebar chat + Prefab iframe with 11 widgets |
| Live state | None | quest statuses, faction standings, session log |
| Agent loop | None (single LLM call) | Two-phase plan/render, ReACT-style |
| Thought visibility | None | Per-step `🧠 thoughts` panel in sidebar |
| Provider pinning rationale | Try anything | **Gemini-only** + retries; works on free tier |
