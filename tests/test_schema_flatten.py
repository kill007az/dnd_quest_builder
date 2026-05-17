"""Check pattern is stripped and required[] entries all exist in properties."""

import json

from prototype.schemas import CampaignBlueprint
from prototype.gateway import _flatten_schema


def find_pattern_anywhere(node, path="$"):
    """Yield paths where 'pattern' or other stripped metadata still appears."""
    found = []
    if isinstance(node, dict):
        if "pattern" in node:
            found.append(path)
        for k, v in node.items():
            found.extend(find_pattern_anywhere(v, f"{path}.{k}"))
    elif isinstance(node, list):
        for i, x in enumerate(node):
            found.extend(find_pattern_anywhere(x, f"{path}[{i}]"))
    return found


def check_required_consistency(node, path="$"):
    """Yield any (path, missing_keys) where required has names not in properties."""
    issues = []
    if isinstance(node, dict):
        if "required" in node and "properties" in node:
            req = set(node["required"])
            props = set(node["properties"].keys())
            missing = req - props
            if missing:
                issues.append((path, missing))
        for k, v in node.items():
            issues.extend(check_required_consistency(v, f"{path}.{k}"))
    elif isinstance(node, list):
        for i, x in enumerate(node):
            issues.extend(check_required_consistency(x, f"{path}[{i}]"))
    return issues


flat = _flatten_schema(CampaignBlueprint.model_json_schema())

print(f"Flattened schema size: {len(json.dumps(flat))} bytes")
print()

print("=== Pattern stripping ===")
pattern_paths = find_pattern_anywhere(flat)
if pattern_paths:
    print(f"FAIL: 'pattern' still present at: {pattern_paths}")
else:
    print("OK: no 'pattern' anywhere in flat schema")

print()
print("=== required/properties consistency ===")
issues = check_required_consistency(flat)
if issues:
    print(f"FAIL: {len(issues)} schemas have required keys not in properties:")
    for path, missing in issues:
        print(f"  {path} -> missing in properties: {missing}")
else:
    print("OK: every required[] entry is a key in its properties")

print()
print("=== CampaignBlueprint.title field preserved ===")
print(f"  root.properties has 'title': {'title' in flat.get('properties', {})}")
print(f"  root.required has 'title':   {'title' in flat.get('required', [])}")

print()
print("=== Quest.title field preserved ===")
quest_items = flat["properties"]["quests"]["items"]
print(f"  quest.properties has 'title': {'title' in quest_items.get('properties', {})}")
print(f"  quest.required has 'title':   {'title' in quest_items.get('required', [])}")
