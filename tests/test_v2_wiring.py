"""Smoke test: V2 SDK wiring — does NOT require the gateway service to be running."""

print("--- Importing V2 SDK via path injection ---")
from app.utils.v2_client import LLM, get_llm
print(f"  V2 client class: {LLM}")

print("--- Constructing get_llm() singleton ---")
llm = get_llm()
print(f"  base_url = {llm.base_url}")
print(f"  timeout  = {llm.timeout}")

print("--- Constructing app LLMGatewayV2 (no auth needed) ---")
from app.utils.llm_gateway import LLMGatewayV2, ToolDefinition, ToolExecutor
gw = LLMGatewayV2(default_provider="gr", default_reasoning="medium")
print(f"  cache_system = {gw.cache_system}")
print(f"  default_provider = {gw.default_provider}")
print(f"  default_reasoning = {gw.default_reasoning}")

print("--- Constructing prototype PrototypeGateway ---")
from prototype.gateway import PrototypeGateway
pg = PrototypeGateway(provider="g", reasoning="high")
print(f"  provider = {pg.provider}")
print(f"  reasoning = {pg.reasoning}")
print(f"  cache_system = {pg.cache_system}")

print("--- ToolDefinition.from_pydantic -> V2 envelope shape ---")
from prototype.schemas import BuildBrief
td = ToolDefinition.from_pydantic(
    name="build_brief_input",
    description="Test envelope",
    schema=BuildBrief,
)
v2_dict = td.to_v2_dict()
assert set(v2_dict.keys()) == {"name", "description", "input_schema"}, v2_dict.keys()
assert v2_dict["input_schema"]["type"] == "object"
print(f"  envelope keys: {sorted(v2_dict.keys())}")
print(f"  input_schema.type: {v2_dict['input_schema']['type']}")
print(f"  input_schema.properties: {len(v2_dict['input_schema'].get('properties', {}))} fields")

print("--- App agent constructs without keys ---")
from app.agents.campaign_agent import CampaignAgent
agent = CampaignAgent(provider="gr", reasoning="medium")
print(f"  agent.gateway.cache_system = {agent.gateway.cache_system}")

print()
print("=" * 50)
print("V2 WIRING: ALL CHECKS PASS")
print("(Gateway service must be running at port 8100 for real LLM calls)")
print("=" * 50)
