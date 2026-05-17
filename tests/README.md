# Tests

Offline smoke tests — none of them call any LLM provider. They validate
imports, schema correctness, tool registries, widget rendering, and the
agent-loop wiring without needing the gateway service running.

## Running

All tests run from the project root using the project's `.venv`:

```powershell
# From dnd_quest_builder/
.venv\Scripts\python.exe tests\test_imports.py
.venv\Scripts\python.exe tests\test_pivot.py
.venv\Scripts\python.exe tests\test_final_touches.py
# ...etc.
```

## What each test covers

| File | Scope |
|---|---|
| `test_imports.py` | Every module imports cleanly; Pydantic schemas construct and round-trip; tool definitions generate correct JSON schemas; validators (BalanceValidator, CampaignState) work. |
| `test_v2_wiring.py` | The V2 SDK path injection works; `LLMGatewayV2` and `PrototypeGateway` instantiate; `ToolDefinition.from_pydantic` yields a valid V2 envelope. |
| `test_schema_flatten.py` | The `_flatten_schema()` function strips `$ref`/`$defs`/`additionalProperties`/`pattern` BUT preserves field names like `title` inside `properties`. Cross-checks that every `required[]` entry has a matching `properties[]` key. |
| `test_prototype.py` | The original rubric-compliant single prompt has all 9 sections; `BuildBrief` multi-turn formatting works; all three `CampaignBlueprint` cross-field validators reject bad data (cycles, dangling NPC refs, missing phases). |
| `test_ui_host.py` | Server modules import; store persistence round-trips; widget registry has all expected entries; FastAPI app exposes all expected routes; `propose_ui` declaration enumerates exactly the registered widgets. |
| `test_pivot.py` | Curated sample blueprint validates at import; `load_sample_campaign` writes to disk; state mutations (quest status, faction standing, session) persist; the new DATA_TOOLS set matches what FastMCP exposes; old `build_blueprint`/`refine_blueprint` are gone; render widgets hydrate from disk. |
| `test_final_touches.py` | Both system prompts have all 9 rubric sections; `render_quest_detail` widget renders + has all expected sections; agent's RENDER_TOOLS contains it; FastMCP exposes it; Gemini is pinned on both layers; backoff retries 429+5xx; the `thoughts` array is threaded through `Session.turn()`; frontend has thought-box CSS + JS. |
