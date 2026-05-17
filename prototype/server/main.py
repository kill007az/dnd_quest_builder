"""
FastAPI host — Campaign Architect UI.

  GET  /                              static shell (sidebar + iframe)
  GET  /static/*                      static assets
  POST /chat                          one agent turn → {reply, html, plan, transcript}
  POST /clear                         wipe session + blueprint + state
  GET  /current                       last-rendered Prefab HTML
  GET  /transcript                    replay current session

Live API (called from inside the Prefab iframe via Fetch.post):
  POST /api/quests/{quest_id}/status        body: {"status": "..."}
  POST /api/factions/{faction_id}/standing  body: {"delta": int}
  POST /api/session/increment               body: {}
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

from dotenv import load_dotenv

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s | %(message)s",
    datefmt="%H:%M:%S",
    stream=sys.stdout,
    force=True,
)
logging.getLogger("httpx").setLevel(logging.WARNING)

from fastapi import FastAPI, HTTPException  # noqa: E402
from fastapi.responses import HTMLResponse, JSONResponse  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402
from pydantic import BaseModel  # noqa: E402

load_dotenv()

from .agent import Session  # noqa: E402
from . import widgets, store  # noqa: E402
from .sample_blueprint import SAMPLE_BLUEPRINT_DICT  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent       # prototype/
STATIC_DIR = ROOT / "static"

app = FastAPI(title="Campaign Architect MCP Host")
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

# Boot-time autoload: if no blueprint on disk, seed the curated sample.
# Keeps the UI usable on first startup and means the agent never has to
# "build" anything from scratch — only refine/extend via build_quest.
if store.load_blueprint() is None:
    logging.getLogger("prototype.boot").info(
        "no blueprint on disk — loading curated sample (%s)",
        SAMPLE_BLUEPRINT_DICT.get("title"),
    )
    store.save_blueprint(SAMPLE_BLUEPRINT_DICT)

SESSION = Session(session_id="default")
SESSION.last_html = widgets.empty_state()


# ───────────────────────── shell + chat ─────────────────────────────


class ChatIn(BaseModel):
    message: str


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    return (STATIC_DIR / "index.html").read_text(encoding="utf-8")


@app.get("/current", response_class=HTMLResponse)
def current() -> str:
    return SESSION.last_html or widgets.empty_state()


@app.post("/chat")
async def chat(body: ChatIn):
    result = await SESSION.turn(body.message)
    return JSONResponse({
        "reply": result["reply"],
        "tool_calls": result["tool_calls"],
        "transcript": SESSION.transcript,
        "plan": result.get("plan"),
        "has_html": result["html"] is not None,
    })


@app.post("/clear")
def clear():
    """Wipe chat + runtime state, and reset the blueprint to the curated sample.

    (Rationale: leaving the user with no blueprint requires them to type
    'build a campaign' as the first message every time. Resetting to the
    sample keeps the UI immediately usable after a clear.)
    """
    SESSION.clear()
    store.clear_state()
    store.save_blueprint(SAMPLE_BLUEPRINT_DICT)
    SESSION.last_html = widgets.empty_state()
    return {"ok": True, "reloaded_sample": SAMPLE_BLUEPRINT_DICT["title"]}


@app.get("/transcript")
def transcript():
    return {"transcript": SESSION.transcript, "tool_log": SESSION.tool_log}


# ───────────────────────── live API endpoints ───────────────────────


class StatusBody(BaseModel):
    status: str


@app.post("/api/quests/{quest_id}/status")
def set_quest_status(quest_id: str, body: StatusBody):
    try:
        result = store.set_quest_status(quest_id, body.status)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    logging.getLogger("prototype.live").info(
        "quest %s → %s", quest_id, body.status,
    )
    return result


class DeltaBody(BaseModel):
    delta: int = 0


@app.post("/api/factions/{faction_id}/standing")
def adjust_faction(faction_id: str, body: DeltaBody):
    result = store.adjust_faction_standing(faction_id, body.delta)
    logging.getLogger("prototype.live").info(
        "faction %s: %+d → %d", faction_id, body.delta, result["standing"],
    )
    return result


class NoteBody(BaseModel):
    note: str = ""


@app.post("/api/session/increment")
def increment_session(body: NoteBody | None = None):
    note = (body.note if body else "") or ""
    result = store.increment_session(note)
    logging.getLogger("prototype.live").info(
        "session → %d", result["session_count"],
    )
    return result


# ───────────────────────── diagnostics ──────────────────────────────


@app.get("/api/state")
def get_state():
    """Inspect runtime state (debug)."""
    return store.load_state()


@app.get("/api/blueprint/summary")
def blueprint_summary():
    """Lightweight blueprint summary (debug)."""
    bp = store.load_blueprint()
    if not bp:
        return {"loaded": False}
    return {
        "loaded": True,
        "title": bp.get("title"),
        "turn_number": bp.get("turn_number"),
        "quest_count": len(bp.get("quests", [])),
        "npc_count": len(bp.get("npcs", [])),
        "faction_count": len(bp.get("factions", [])),
    }
