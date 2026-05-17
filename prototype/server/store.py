"""
Persistence for the prototype UI host.

Mirrors show_tracker_v2's two-file model:

  data/current_blueprint.json   — the latest CampaignBlueprint (immutable artifact)
  data/state.json               — mutable runtime state layered on top:
                                    quest_statuses: {quest_id -> 'locked|available|active|completed|failed'}
                                    faction_standings: {faction_id -> int}
                                    session_count: int
                                    session_log: [str, ...]

The blueprint is generated once by the build_campaign tool; state.json tracks
what the DM has done with it since.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent      # prototype/
DATA_DIR = ROOT / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

BLUEPRINT_PATH = DATA_DIR / "current_blueprint.json"
STATE_PATH = DATA_DIR / "state.json"


# ---------------------------------------------------------------------------
# Blueprint persistence
# ---------------------------------------------------------------------------

def load_blueprint() -> dict[str, Any] | None:
    if not BLUEPRINT_PATH.exists():
        return None
    try:
        return json.loads(BLUEPRINT_PATH.read_text(encoding="utf-8") or "null")
    except json.JSONDecodeError:
        return None


def save_blueprint(blueprint: dict[str, Any]) -> None:
    BLUEPRINT_PATH.write_text(
        json.dumps(blueprint, indent=2, default=str),
        encoding="utf-8",
    )


def clear_blueprint() -> None:
    if BLUEPRINT_PATH.exists():
        BLUEPRINT_PATH.unlink()


# ---------------------------------------------------------------------------
# Runtime state
# ---------------------------------------------------------------------------

def _default_state() -> dict[str, Any]:
    return {
        "quest_statuses": {},
        "faction_standings": {},
        "session_count": 0,
        "session_log": [],
        "updated_at": int(time.time()),
    }


def load_state() -> dict[str, Any]:
    if not STATE_PATH.exists():
        return _default_state()
    try:
        state = json.loads(STATE_PATH.read_text(encoding="utf-8") or "{}")
    except json.JSONDecodeError:
        return _default_state()
    # Merge with defaults so older state files still work.
    base = _default_state()
    base.update(state)
    return base


def save_state(state: dict[str, Any]) -> None:
    state["updated_at"] = int(time.time())
    STATE_PATH.write_text(
        json.dumps(state, indent=2, default=str),
        encoding="utf-8",
    )


def clear_state() -> None:
    save_state(_default_state())


# ---------------------------------------------------------------------------
# Typed mutation helpers (used by both the FastMCP tools and the live API)
# ---------------------------------------------------------------------------

VALID_QUEST_STATUSES = {"locked", "available", "active", "completed", "failed", "abandoned"}


def set_quest_status(quest_id: str, status: str) -> dict[str, Any]:
    if status not in VALID_QUEST_STATUSES:
        raise ValueError(f"Invalid status {status!r}. Valid: {sorted(VALID_QUEST_STATUSES)}")
    state = load_state()
    state["quest_statuses"][quest_id] = status
    save_state(state)
    return {"quest_id": quest_id, "status": status}


def adjust_faction_standing(faction_id: str, delta: int) -> dict[str, Any]:
    state = load_state()
    current = int(state["faction_standings"].get(faction_id, 0))
    new = max(-100, min(100, current + int(delta)))
    state["faction_standings"][faction_id] = new
    save_state(state)
    return {"faction_id": faction_id, "standing": new}


def set_faction_standing(faction_id: str, value: int) -> dict[str, Any]:
    state = load_state()
    new = max(-100, min(100, int(value)))
    state["faction_standings"][faction_id] = new
    save_state(state)
    return {"faction_id": faction_id, "standing": new}


def increment_session(note: str = "") -> dict[str, Any]:
    state = load_state()
    state["session_count"] = int(state.get("session_count", 0)) + 1
    if note:
        state["session_log"].append({
            "session": state["session_count"],
            "note": note,
            "ts": int(time.time()),
        })
    save_state(state)
    return {"session_count": state["session_count"]}


# ---------------------------------------------------------------------------
# Convenience: hydrated views
# ---------------------------------------------------------------------------

def quest_status_for(quest_id: str, blueprint: dict[str, Any] | None = None) -> str:
    """Return the runtime status for a quest, falling back to 'locked' or whatever
    the blueprint declared as default."""
    state = load_state()
    override = state["quest_statuses"].get(quest_id)
    if override:
        return override
    if blueprint:
        for q in blueprint.get("quests", []):
            if q.get("quest_id") == quest_id:
                # Top-of-act quests are usually available; everything else locked.
                if not q.get("prerequisite_quest_ids"):
                    return "available"
    return "locked"


def faction_standing_for(faction_id: str) -> int:
    return int(load_state()["faction_standings"].get(faction_id, 0))


def faction_standing_label(value: int) -> str:
    if value <= -75:
        return "hostile"
    if value <= -25:
        return "unfriendly"
    if value <= 25:
        return "neutral"
    if value <= 60:
        return "friendly"
    if value <= 90:
        return "allied"
    return "exalted"
