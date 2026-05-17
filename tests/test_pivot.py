"""Smoke test for the curated-sample + build_quest pivot. No LLM calls needed."""

import asyncio
import sys

# Force stdout to UTF-8 on Windows so emoji/arrow chars in tool messages don't blow up.
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

print("--- 1. Sample blueprint validates at import time ---")
from prototype.server.sample_blueprint import SAMPLE_BLUEPRINT_MODEL, SAMPLE_BLUEPRINT_DICT
print(f"   '{SAMPLE_BLUEPRINT_MODEL.title}'")
print(f"   {len(SAMPLE_BLUEPRINT_MODEL.reasoning_steps)} reasoning, "
      f"{len(SAMPLE_BLUEPRINT_MODEL.self_check_results)} checks, "
      f"{len(SAMPLE_BLUEPRINT_MODEL.factions)} factions, "
      f"{len(SAMPLE_BLUEPRINT_MODEL.npcs)} NPCs, "
      f"{len(SAMPLE_BLUEPRINT_MODEL.quests)} quests, "
      f"{len(SAMPLE_BLUEPRINT_MODEL.acts)} acts")

# Verify uncertainties + fallbacks panel will have content
print(f"   uncertainties:        {len(SAMPLE_BLUEPRINT_MODEL.uncertainties)}")
print(f"   fallbacks_applied:    {len(SAMPLE_BLUEPRINT_MODEL.fallbacks_applied)}")

print()
print("--- 2. load_sample_campaign writes blueprint to disk ---")
from prototype.server import store, mcp_server

# Clear and reload
store.clear_blueprint()
store.clear_state()
assert store.load_blueprint() is None, "blueprint should be cleared"

# Run the FastMCP tool directly via mcp.list_tools() / call
async def _go():
    tools = await mcp_server.mcp.list_tools()
    by_name = {t.name: t for t in tools}

    # 2a: load_sample_campaign
    result = await by_name["load_sample_campaign"].run({})
    sc = result.structured_content
    assert sc["ok"], sc
    print(f"   load -> {sc['message']}")

    loaded = store.load_blueprint()
    assert loaded is not None and loaded["title"] == SAMPLE_BLUEPRINT_DICT["title"]

    # 2b: get_current_blueprint
    result = await by_name["get_current_blueprint"].run({})
    sc = result.structured_content
    assert sc["ok"], sc
    print(f"   get -> '{sc['title']}', {sc['quest_count']}q, {sc['npc_count']}n, "
          f"{sc['faction_count']}f")

    # 2c: set_quest_status on an existing quest
    result = await by_name["set_quest_status"].run({
        "quest_id": "q1_bandits_in_red_pines",
        "status": "completed",
    })
    sc = result.structured_content
    assert sc["ok"], sc
    print(f"   set_quest_status -> {sc['message']}")

    # 2d: adjust_faction_standing
    result = await by_name["adjust_faction_standing"].run({
        "faction_id": "azure_dragon_banner",
        "delta": 25,
    })
    sc = result.structured_content
    assert sc["ok"], sc
    print(f"   faction -> {sc['message']}")

    # 2e: record_session
    result = await by_name["record_session"].run({"note": "session zero"})
    sc = result.structured_content
    assert sc["ok"], sc
    print(f"   session -> {sc['message']}")

    # Verify state file reflects the mutations
    state = store.load_state()
    assert state["quest_statuses"].get("q1_bandits_in_red_pines") == "completed"
    assert state["faction_standings"].get("azure_dragon_banner") == 25
    assert state["session_count"] == 1
    print(f"   state OK: quest_statuses={len(state['quest_statuses'])}, "
          f"standings={len(state['faction_standings'])}, "
          f"sessions={state['session_count']}")

asyncio.run(_go())

print()
print("--- 3. Tool registry matches agent expectations ---")
from prototype.server import agent

expected_data = {
    "load_sample_campaign", "build_quest", "get_current_blueprint",
    "set_quest_status", "adjust_faction_standing", "record_session",
    "clear_state", "clear_all",
}
assert agent.DATA_TOOLS == expected_data, \
    f"Mismatch: extra={agent.DATA_TOOLS - expected_data}, " \
    f"missing={expected_data - agent.DATA_TOOLS}"
print(f"   DATA_TOOLS: {len(agent.DATA_TOOLS)} = {sorted(agent.DATA_TOOLS)}")

# Sanity check the FastMCP server exposes them all
async def _check_mcp_tools():
    tools = await mcp_server.mcp.list_tools()
    return {t.name for t in tools}

mcp_tools = asyncio.run(_check_mcp_tools())
missing = expected_data - mcp_tools
assert not missing, f"FastMCP server is missing tools: {missing}"
print(f"   FastMCP exposes all {len(expected_data)} data tools")

# Old tools should be GONE
removed = {"build_blueprint", "refine_blueprint"}
present = removed & mcp_tools
assert not present, f"old tools still present: {present}"
print(f"   removed tools confirmed gone: {sorted(removed)}")

print()
print("--- 4. Render widgets hydrate from disk ---")
from prototype.server import widgets

# Overview shows our sample
html = widgets.compose([{"widget": "render_blueprint_overview", "args": {}}])
assert "Five Banners" in html, "blueprint overview should mention sample title"
print(f"   render_blueprint_overview: '{SAMPLE_BLUEPRINT_DICT['title']}' visible in HTML")

# Quest board shows our completed quest
html = widgets.compose([{"widget": "render_quest_board", "args": {}}])
assert "q1_bandits_in_red_pines" in html, "quest board should show our quest"
print(f"   render_quest_board: q1 visible in HTML")

# NPC grid shows our NPCs
html = widgets.compose([{"widget": "render_npc_grid", "args": {}}])
assert "Chancellor Liu Wen" in html, "NPC grid should show villain"
print(f"   render_npc_grid: villain visible")

# Faction panel
html = widgets.compose([{"widget": "render_faction_panel", "args": {}}])
assert "Iron Phoenix" in html, "faction panel should show factions"
print(f"   render_faction_panel: factions visible")

# Reasoning trace
html = widgets.compose([{"widget": "render_reasoning_trace", "args": {}}])
assert "REASON" in html or "SELF_CHECK" in html
print(f"   render_reasoning_trace: phases visible")

print()
print("=" * 50)
print("PIVOT SMOKE TEST: ALL CHECKS PASS")
print("Restart uvicorn and try:")
print("  1. (refresh page)  -> sample loaded, click around")
print("  2. 'add a quest about infiltrating the Chancellor's villa'")
print("  3. 'show me the quest board'")
print("=" * 50)
