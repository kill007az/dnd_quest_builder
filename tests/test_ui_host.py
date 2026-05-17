"""Smoke test: prototype/server/ UI host wiring (no V2 gateway needed)."""

print("--- Importing UI host modules ---")
from prototype.server import store
from prototype.server import widgets
from prototype.server import mcp_server
from prototype.server import agent
from prototype.server import main as host_main
print("  OK")

print("--- Persistence round-trip ---")
store.save_blueprint({"title": "Test", "turn_number": 1, "quests": [], "npcs": [], "factions": []})
loaded = store.load_blueprint()
assert loaded["title"] == "Test", loaded
print(f"  blueprint save/load: title={loaded['title']!r}")

store.clear_state()
result = store.set_quest_status("test_quest_1", "active")
assert result["status"] == "active"
state = store.load_state()
assert state["quest_statuses"]["test_quest_1"] == "active"
print(f"  quest status: {result}")

result = store.adjust_faction_standing("test_faction", 30)
assert result["standing"] == 30
result2 = store.adjust_faction_standing("test_faction", -10)
assert result2["standing"] == 20
print(f"  faction delta: {result2}")
assert store.faction_standing_label(20) == "neutral"
assert store.faction_standing_label(-80) == "hostile"
assert store.faction_standing_label(95) == "exalted"
print(f"  standing labels OK")

result = store.increment_session("Session zero — character creation")
assert result["session_count"] == 1
print(f"  session counter: {result}")

# Cleanup
store.clear_blueprint()
store.clear_state()
print("  cleanup OK")

print("--- Widget registry coverage ---")
expected_widgets = {
    "render_blueprint_overview", "render_act_tree", "render_quest_board",
    "render_npc_grid", "render_faction_panel", "render_reasoning_trace",
    "render_self_check_report", "render_uncertainty_panel",
    "render_session_counter", "render_message",
}
registered = set(widgets.SECTION_REGISTRY.keys())
missing = expected_widgets - registered
assert not missing, f"Missing widgets: {missing}"
print(f"  {len(registered)} widgets registered: {sorted(registered)}")

print("--- empty_state renders ---")
html = widgets.empty_state()
assert "<html" in html.lower() or "<!doctype" in html.lower() or len(html) > 100
print(f"  {len(html)} bytes")

print("--- message widget renders ---")
html = widgets.message("Test title", "Test **body** with markdown.")
assert len(html) > 100
print(f"  {len(html)} bytes")

print("--- compose() smoke (no blueprint) ---")
html = widgets.compose([
    {"widget": "render_message", "args": {"title": "Smoke test", "body_markdown": "Hello."}},
])
assert len(html) > 200
print(f"  compose([message]) -> {len(html)} bytes")

print("--- Agent tool partitioning ---")
expected_data = {
    "build_blueprint", "refine_blueprint", "get_current_blueprint",
    "set_quest_status", "adjust_faction_standing", "record_session",
    "clear_state", "clear_all",
}
assert agent.DATA_TOOLS == expected_data, f"Got: {agent.DATA_TOOLS}"
assert agent.RENDER_TOOLS == expected_widgets, f"Got: {agent.RENDER_TOOLS}"
print(f"  DATA_TOOLS: {len(agent.DATA_TOOLS)}")
print(f"  RENDER_TOOLS: {len(agent.RENDER_TOOLS)}")

print("--- FastAPI app instantiation ---")
app = host_main.app
routes = sorted(r.path for r in app.routes if hasattr(r, "path"))
expected_routes = {
    "/", "/current", "/chat", "/clear", "/transcript",
    "/api/quests/{quest_id}/status",
    "/api/factions/{faction_id}/standing",
    "/api/session/increment",
    "/api/state", "/api/blueprint/summary",
}
missing_routes = expected_routes - set(routes)
assert not missing_routes, f"Missing routes: {missing_routes}"
print(f"  app has {len(routes)} routes, all expected present")

print("--- Static files present ---")
import pathlib
static = pathlib.Path("prototype/static")
for f in ("index.html", "app.js", "style.css"):
    p = static / f
    assert p.exists() and p.stat().st_size > 100, f"{p} missing or empty"
    print(f"  {p} ({p.stat().st_size} bytes)")

print("--- propose_ui declaration ---")
decl = agent._propose_ui_decl()
assert decl["name"] == "propose_ui"
enum = decl["input_schema"]["properties"]["widgets"]["items"]["properties"]["widget"]["enum"]
assert set(enum) == agent.RENDER_TOOLS
print(f"  propose_ui exposes {len(enum)} widget choices")

print()
print("=" * 50)
print("UI HOST: ALL SMOKE TESTS PASS")
print("Start the V2 gateway, then:")
print("  uvicorn prototype.server.main:app --reload --port 8000")
print("=" * 50)
