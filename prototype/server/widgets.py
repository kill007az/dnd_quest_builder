"""
Prefab widget builders for the campaign-builder UI host.

Mirrors show_tracker_v2/app/widgets.py: every section is `section_fn(args, sid)`
called inside an open PrefabApp / Column context. Interactive sections that
need client state also expose a `state_fn(args, sid)` returning initial state.

Hero widgets (interactive, persisted via Fetch.post):
  - quest_board      : per-quest status buttons -> /api/quests/{id}/status
  - faction_panel    : faction standing ±10/±25 buttons -> /api/factions/{id}/standing
  - session_counter  : "+ New Session" button -> /api/session/increment

Static (analysis-only) widgets:
  - blueprint_overview : title / logline / tone / themes / session count
  - act_tree           : nested acts → arcs → quest_ids
  - npc_grid           : NPC dossier cards
  - reasoning_trace    : the labeled reasoning_steps from the blueprint
  - self_check_report  : CHECK-1/2/3 pass/fail
  - uncertainty_panel  : uncertainties + fallbacks_applied
  - message            : plain markdown panel
"""

from __future__ import annotations

from typing import Any, Callable

from prefab_ui import PrefabApp
from prefab_ui.actions.fetch import Fetch
from prefab_ui.actions.state import SetState
from prefab_ui.actions.ui import ShowToast
from prefab_ui.components import (
    Accordion,
    AccordionItem,
    Badge,
    Button,
    Card,
    CardContent,
    CardDescription,
    CardFooter,
    CardHeader,
    CardTitle,
    Column,
    DataTable,
    DataTableColumn,
    Grid,
    H1,
    H2,
    H3,
    Markdown,
    Metric,
    Progress,
    Row,
    Separator,
    Text,
)
from prefab_ui.rx import RESULT

from . import store


# ---------------------------------------------------------------------------
# Page wrapper
# ---------------------------------------------------------------------------

def _page(builder: Callable[[], None], title: str = "Campaign Architect", state: dict | None = None) -> str:
    with PrefabApp(title=title, css_class="p-6", state=state) as app:
        builder()
    return app.html()


# ---------------------------------------------------------------------------
# Status palette
# ---------------------------------------------------------------------------

STATUS_COLORS = {
    "locked":      "secondary",
    "available":   "default",
    "active":      "default",
    "completed":   "secondary",
    "failed":      "destructive",
    "abandoned":   "outline",
}

STATUS_ICON = {
    "locked":      "🔒",
    "available":   "🟢",
    "active":      "⚔️",
    "completed":   "✅",
    "failed":      "💀",
    "abandoned":   "⌀",
}


def _short(s: Any, n: int = 100) -> str:
    s = str(s or "")
    return s if len(s) <= n else s[: n - 1] + "…"


# ---------------------------------------------------------------------------
# Empty / fallback states
# ---------------------------------------------------------------------------

def empty_state(message_text: str | None = None) -> str:
    body = message_text or (
        "Ask me to build a campaign from a brief, then open any of the analysis "
        "widgets to inspect it. Try one of:"
    )

    def build():
        with Column(gap=4):
            H1("⚔️  Campaign Architect")
            Text(body)
            Markdown(
                "**Try one of these:**\n\n"
                "- *Build a campaign for four level-5 PCs — Ranger, Cleric, Wizard, Rogue — dark political tone, medium length, standard magic.*\n"
                "- *Show me the campaign overview.*\n"
                "- *Open the quest board.*\n"
                "- *Show the faction panel.*\n"
                "- *Show the reasoning trace.*\n"
                "- *What did the self-checks find?*\n"
                "- *Refine: make act 2 less combat-heavy.*\n"
            )

    return _page(build)


def message(title: str, body_markdown: str) -> str:
    def build():
        with Column(gap=3):
            H1(title)
            Markdown(body_markdown or "_(no body)_")
    return _page(build, title)


def _section_message(args, sid):
    with Column(gap=3):
        H1(args.get("title", "Note"))
        Markdown(args.get("body_markdown", ""))


# ---------------------------------------------------------------------------
# Blueprint overview
# ---------------------------------------------------------------------------

def _section_blueprint_overview(args, sid):
    bp = args.get("blueprint") or {}
    if not bp:
        with Column(gap=3):
            H1("No campaign loaded")
            Text("Build one first with: *build a campaign for <party> <preferences>*")
        return

    state = store.load_state()
    completed = sum(
        1 for q in bp.get("quests", [])
        if state["quest_statuses"].get(q["quest_id"]) == "completed"
    )
    total_quests = len(bp.get("quests", []))

    with Column(gap=4):
        H1(bp.get("title", "Untitled Campaign"))
        Markdown(f"_{bp.get('logline', '')}_")

        with Row(gap=2):
            Badge(f"tone: {bp.get('tone', '?')}")
            Badge(f"sessions: ~{bp.get('estimated_sessions', '?')}")
            Badge(f"turn: {bp.get('turn_number', 1)}")
            Badge(f"session #{state.get('session_count', 0)}")

        with Grid(columns=4, gap=4):
            with Card(css_class="p-4"):
                Metric(label="Acts", value=len(bp.get("acts", [])))
            with Card(css_class="p-4"):
                Metric(label="Quests", value=total_quests,
                       description=f"{completed} completed")
            with Card(css_class="p-4"):
                Metric(label="Factions", value=len(bp.get("factions", [])))
            with Card(css_class="p-4"):
                Metric(label="NPCs", value=len(bp.get("npcs", [])))

        if total_quests > 0:
            H3("Campaign progress")
            Progress(value=completed, max=total_quests, css_class="h-3")
            Text(f"{completed}/{total_quests} quests completed")

        H2("Central conflict")
        Markdown(bp.get("central_conflict", "_(none)_"))

        H2("Themes")
        with Row(gap=2):
            for theme in bp.get("themes", []) or []:
                Badge(theme, variant="secondary")

        H2("Setting")
        Markdown(bp.get("setting_summary", "_(none)_"))


# ---------------------------------------------------------------------------
# Act tree
# ---------------------------------------------------------------------------

def _section_act_tree(args, sid):
    bp = args.get("blueprint") or {}
    if not bp.get("acts"):
        with Column(gap=3):
            H1("No campaign loaded")
            Text("Build a campaign first.")
        return

    state = store.load_state()
    quest_by_id = {q["quest_id"]: q for q in bp.get("quests", [])}

    with Column(gap=4):
        H1("Campaign Structure")
        Text(f"{len(bp['acts'])} act(s) · "
             f"{len(bp.get('quests', []))} quest(s) total")

        with Accordion():
            for act in bp.get("acts", []):
                act_num = act.get("act_number", "?")
                with AccordionItem(
                    value=f"act{act_num}",
                    title=f"Act {act_num}: {act.get('title', '')}",
                ):
                    with Column(gap=3):
                        Markdown(act.get("summary", ""))

                        for qid in act.get("quest_ids", []):
                            q = quest_by_id.get(qid)
                            if not q:
                                continue
                            status = state["quest_statuses"].get(qid) or (
                                "available" if not q.get("prerequisite_quest_ids") else "locked"
                            )
                            with Card():
                                with CardHeader():
                                    with Row(gap=3, align="center"):
                                        Text(STATUS_ICON.get(status, "?"),
                                             css_class="text-xl")
                                        with Column(gap=1):
                                            CardTitle(q.get("title", qid))
                                            CardDescription(
                                                f"{q.get('encounter_difficulty', '?')} · "
                                                f"{q.get('estimated_sessions', '?')}s · "
                                                f"status: {status}"
                                            )
                                with CardContent():
                                    Markdown(q.get("summary", ""))
                                    if q.get("hook"):
                                        Markdown(f"**Hook:** {q['hook']}")
                                    if q.get("prerequisite_quest_ids"):
                                        with Row(gap=2):
                                            Text("Requires:", css_class="text-sm")
                                            for prereq in q["prerequisite_quest_ids"]:
                                                Badge(prereq, variant="outline")


# ---------------------------------------------------------------------------
# Quest board — the HERO widget (interactive, persisted)
# ---------------------------------------------------------------------------

def _state_quest_board(args, sid):
    """No client state needed — the buttons fire Fetch.post and re-render
    next turn. Returning an empty dict keeps the API consistent."""
    return {}


def _section_quest_board(args, sid):
    bp = args.get("blueprint") or {}
    if not bp.get("quests"):
        with Column(gap=3):
            H1("Quest Board")
            Text("No campaign loaded.")
        return

    state = store.load_state()

    def status_action(quest_id: str, new_status: str):
        """Button click → POST status to server → toast on success."""
        return [
            Fetch.post(
                f"/api/quests/{quest_id}/status",
                body={"status": new_status},
                on_success=ShowToast(
                    f"{quest_id} → {new_status}",
                    variant="success",
                ),
                on_error=ShowToast("Save failed", variant="error"),
            ),
        ]

    with Column(gap=4):
        H1("🎯 Quest Board")
        Text("Click a status to update the quest in real time. "
             "Changes persist to data/state.json.")

        # Group by act
        quests_by_act: dict[int, list[dict]] = {}
        for q in bp.get("quests", []):
            quests_by_act.setdefault(q.get("act_number", 1), []).append(q)

        for act_num in sorted(quests_by_act.keys()):
            H2(f"Act {act_num}")
            with Grid(columns=2, gap=3):
                for q in quests_by_act[act_num]:
                    qid = q["quest_id"]
                    status = state["quest_statuses"].get(qid) or (
                        "available" if not q.get("prerequisite_quest_ids") else "locked"
                    )

                    with Card():
                        with CardHeader():
                            with Row(gap=2, align="center"):
                                Text(STATUS_ICON.get(status, "?"),
                                     css_class="text-2xl")
                                with Column(gap=1):
                                    CardTitle(q.get("title", qid))
                                    CardDescription(
                                        f"#{qid} · {q.get('encounter_difficulty', '?')} · "
                                        f"~{q.get('estimated_sessions', '?')} sessions"
                                    )
                                Badge(status,
                                      variant=STATUS_COLORS.get(status, "secondary"))

                        with CardContent():
                            Markdown(_short(q.get("summary", ""), 200))

                            if q.get("prerequisite_quest_ids"):
                                with Row(gap=1):
                                    Text("Requires:", css_class="text-xs")
                                    for prereq in q["prerequisite_quest_ids"]:
                                        Badge(prereq, variant="outline")

                        with CardFooter():
                            with Row(gap=1):
                                Button(
                                    label="🟢 Available",
                                    variant="outline",
                                    on_click=status_action(qid, "available"),
                                )
                                Button(
                                    label="⚔️ Active",
                                    variant="outline",
                                    on_click=status_action(qid, "active"),
                                )
                                Button(
                                    label="✅ Complete",
                                    variant="default",
                                    on_click=status_action(qid, "completed"),
                                )
                                Button(
                                    label="💀 Fail",
                                    variant="destructive",
                                    on_click=status_action(qid, "failed"),
                                )


# ---------------------------------------------------------------------------
# Quest detail — single-quest deep dive
# ---------------------------------------------------------------------------

def _section_quest_detail(args, sid):
    bp = args.get("blueprint") or {}
    quest_id = args.get("quest_id") or ""

    quests = bp.get("quests", [])
    quest = next((q for q in quests if q.get("quest_id") == quest_id), None)

    if not quest:
        with Column(gap=3):
            H1("Quest not found")
            Text(f"No quest with id={quest_id!r}.")
            if quests:
                Text("Existing quest ids:")
                Markdown("\n".join(f"- `{q['quest_id']}`" for q in quests))
        return

    # Resolve cross-references
    npcs_by_id = {n["npc_id"]: n for n in bp.get("npcs", [])}
    factions_by_id = {f["faction_id"]: f for f in bp.get("factions", [])}
    quests_by_id = {q["quest_id"]: q for q in quests}

    state = store.load_state()
    status = state["quest_statuses"].get(quest_id) or (
        "available" if not quest.get("prerequisite_quest_ids") else "locked"
    )

    # Downstream consequences: which quests depend on this one?
    unlocks = [
        q for q in quests
        if quest_id in (q.get("prerequisite_quest_ids") or [])
    ]

    # Pull any reasoning steps that mention this quest_id
    relevant_reasoning = [
        s for s in bp.get("reasoning_steps", [])
        if quest_id in (s.get("thought", "") + " " + s.get("conclusion", ""))
    ]

    # Status mutation buttons (same pattern as quest board, scoped to one quest)
    def status_action(new_status: str):
        return [
            Fetch.post(
                f"/api/quests/{quest_id}/status",
                body={"status": new_status},
                on_success=ShowToast(
                    f"{quest_id} → {new_status}",
                    variant="success",
                ),
                on_error=ShowToast("Save failed", variant="error"),
            ),
        ]

    with Column(gap=4):
        # Header
        with Row(gap=3, align="center"):
            Text(STATUS_ICON.get(status, "?"), css_class="text-4xl")
            with Column(gap=1):
                H1(quest.get("title", quest_id))
                Text(f"#{quest_id}", css_class="text-sm text-muted-foreground font-mono")

        with Row(gap=2):
            Badge(f"Act {quest.get('act_number', '?')}")
            Badge(f"{quest.get('encounter_difficulty', '?')}", variant="secondary")
            Badge(f"~{quest.get('estimated_sessions', '?')} sessions")
            Badge(f"status: {status}", variant=STATUS_COLORS.get(status, "secondary"))

        # Status mutation row
        with Card(css_class="p-4"):
            with Column(gap=2):
                Text("Update status:", css_class="text-sm font-semibold")
                with Row(gap=2):
                    Button(label="🔒 Locked", variant="outline",
                           on_click=status_action("locked"))
                    Button(label="🟢 Available", variant="outline",
                           on_click=status_action("available"))
                    Button(label="⚔️ Active", variant="default",
                           on_click=status_action("active"))
                    Button(label="✅ Complete", variant="default",
                           on_click=status_action("completed"))
                    Button(label="💀 Fail", variant="destructive",
                           on_click=status_action("failed"))

        # Summary + Hook
        H2("Premise")
        Markdown(quest.get("summary", "_(no summary)_"))

        H3("DM Hook")
        Markdown(quest.get("hook", "_(no hook)_"))

        # Prerequisites
        prereqs = quest.get("prerequisite_quest_ids") or []
        H2("Prerequisites")
        if not prereqs:
            Markdown("_None — this quest can be picked up at any time._")
        else:
            with Grid(columns=2, gap=3):
                for prereq_id in prereqs:
                    prereq = quests_by_id.get(prereq_id)
                    if not prereq:
                        with Card():
                            with CardHeader():
                                CardTitle(f"⚠ Unknown: {prereq_id}")
                            with CardContent():
                                Text("This prereq is not in the blueprint.")
                        continue
                    prereq_status = state["quest_statuses"].get(prereq_id) or (
                        "available" if not prereq.get("prerequisite_quest_ids") else "locked"
                    )
                    with Card():
                        with CardHeader():
                            with Row(gap=2, align="center"):
                                Text(STATUS_ICON.get(prereq_status, "?"))
                                with Column(gap=1):
                                    CardTitle(prereq.get("title", prereq_id))
                                    CardDescription(
                                        f"act {prereq.get('act_number')} · "
                                        f"{prereq_status}"
                                    )
                        with CardContent():
                            Markdown(_short(prereq.get("summary", ""), 160))

        # Downstream — what this quest unlocks
        H2("Unlocks")
        if not unlocks:
            Markdown("_No downstream quests depend on this one._")
        else:
            with Grid(columns=2, gap=3):
                for unlock in unlocks:
                    uid = unlock["quest_id"]
                    ustatus = state["quest_statuses"].get(uid) or (
                        "available" if not unlock.get("prerequisite_quest_ids") else "locked"
                    )
                    with Card(css_class="border-green-600"):
                        with CardHeader():
                            with Row(gap=2, align="center"):
                                Text(STATUS_ICON.get(ustatus, "?"))
                                with Column(gap=1):
                                    CardTitle(unlock.get("title", uid))
                                    CardDescription(
                                        f"act {unlock.get('act_number')} · "
                                        f"requires this quest + "
                                        f"{len(unlock.get('prerequisite_quest_ids', [])) - 1} other(s)"
                                    )

        # Key NPCs
        npc_ids = quest.get("npc_ids_key") or []
        H2("Key NPCs")
        if not npc_ids:
            Markdown("_No specific NPCs tied to this quest._")
        else:
            with Grid(columns=2, gap=3):
                for nid in npc_ids:
                    npc = npcs_by_id.get(nid)
                    if not npc:
                        with Card():
                            with CardHeader():
                                CardTitle(f"⚠ Unknown NPC: {nid}")
                        continue
                    role = (npc.get("role") or "neutral").lower()
                    with Card():
                        with CardHeader():
                            with Row(gap=2, align="center"):
                                with Column(gap=1):
                                    CardTitle(npc.get("name", nid))
                                    CardDescription(
                                        f"#{nid} · {role} · "
                                        f"faction: {npc.get('faction_id') or '—'}"
                                    )
                                Badge(role.upper(),
                                      variant="destructive" if role in {"villain", "antagonist"} else "secondary")
                        with CardContent():
                            Markdown(f"**Public:** {npc.get('public_motivation', '—')}")
                            with Accordion():
                                with AccordionItem(
                                    value=f"hidden_{nid}_{sid}",
                                    title="🕯  True motivation (DM eyes only)",
                                ):
                                    Markdown(f"**True:** {npc.get('hidden_motivation', '—')}")
                                    secrets = npc.get("secrets") or []
                                    if secrets:
                                        Markdown("**Secrets:**")
                                        for s in secrets:
                                            Markdown(f"- {s}")

        # Factions involved + current standings
        faction_ids = quest.get("faction_ids_involved") or []
        H2("Factions Involved")
        if not faction_ids:
            Markdown("_No factions are directly engaged._")
        else:
            with Grid(columns=2, gap=3):
                for fid in faction_ids:
                    f = factions_by_id.get(fid)
                    if not f:
                        with Card():
                            with CardHeader():
                                CardTitle(f"⚠ Unknown faction: {fid}")
                        continue
                    standing = int(state["faction_standings"].get(fid, 0))
                    label = store.faction_standing_label(standing)
                    with Card():
                        with CardHeader():
                            with Row(gap=2, align="center"):
                                with Column(gap=1):
                                    CardTitle(f.get("name", fid))
                                    CardDescription(f"#{fid}")
                                Badge(f"{standing:+d} ({label})",
                                      variant="secondary")
                        with CardContent():
                            Markdown(f"**Public:** {f.get('public_persona', '—')}")
                            with Accordion():
                                with AccordionItem(
                                    value=f"agenda_{fid}_{sid}",
                                    title="🕯  Hidden agenda",
                                ):
                                    Markdown(f.get("hidden_agenda", "—"))

        # Relevant reasoning steps (if the blueprint author's CoT mentioned this quest)
        if relevant_reasoning:
            H2("🧠 Author's Reasoning About This Quest")
            for s in relevant_reasoning:
                with Card():
                    with CardHeader():
                        with Row(gap=2, align="center"):
                            Badge(f"#{s.get('step_number')}")
                            Badge(s.get("phase", "?"),
                                  variant=PHASE_COLORS.get(s.get("phase", ""), "secondary"))
                            Badge(s.get("reasoning_type", "?"), variant="outline")
                            Text(CONFIDENCE_ICON.get(s.get("confidence", ""), "") +
                                 " " + s.get("confidence", ""),
                                 css_class="text-xs")
                    with CardContent():
                        Markdown(f"**Thought:** {s.get('thought', '')}")
                        Markdown(f"**Conclusion:** {s.get('conclusion', '')}")

        # Effects panel — narrative consequences
        H2("Effects")
        with Card(css_class="p-4"):
            with Column(gap=2):
                Text("✅ If completed:", css_class="text-sm font-semibold")
                if unlocks:
                    Markdown(
                        "Unlocks: "
                        + ", ".join(f"`{u['quest_id']}`" for u in unlocks)
                    )
                else:
                    Markdown("_No downstream quests gated on this one._")

                Separator()

                Text("💀 If failed:", css_class="text-sm font-semibold")
                if unlocks:
                    Markdown(
                        "Downstream quests "
                        + ", ".join(f"`{u['quest_id']}`" for u in unlocks)
                        + " remain inaccessible without DM intervention."
                    )
                else:
                    Markdown(
                        "_No mechanical consequences — purely narrative. DM should "
                        "decide how the failed attempt reshapes faction relations._"
                    )

                if faction_ids:
                    Separator()
                    Text("⚖️ Faction impact (suggested):", css_class="text-sm font-semibold")
                    Markdown(
                        "Adjust standing for: "
                        + ", ".join(f"`{fid}`" for fid in faction_ids)
                    )


# ---------------------------------------------------------------------------
# NPC grid
# ---------------------------------------------------------------------------

def _section_npc_grid(args, sid):
    bp = args.get("blueprint") or {}
    npcs = bp.get("npcs", [])
    if not npcs:
        with Column(gap=3):
            H1("No NPCs")
            Text("Build a campaign first.")
        return

    role_colors = {
        "villain": "destructive",
        "ally": "default",
        "patron": "default",
        "antagonist": "destructive",
        "informant": "secondary",
        "neutral": "outline",
        "wildcard": "secondary",
    }

    with Column(gap=4):
        H1("Important NPCs")
        Text(f"{len(npcs)} NPC dossier(s).")

        with Grid(columns=2, gap=4):
            for npc in npcs:
                role = (npc.get("role") or "neutral").lower()
                with Card():
                    with CardHeader():
                        with Row(gap=2, align="center"):
                            with Column(gap=1):
                                CardTitle(npc.get("name", "?"))
                                CardDescription(
                                    f"#{npc.get('npc_id', '?')} · "
                                    f"faction: {npc.get('faction_id') or '—'}"
                                )
                            Badge(role.upper(),
                                  variant=role_colors.get(role, "secondary"))
                    with CardContent():
                        with Column(gap=2):
                            Markdown(f"**Public:** {npc.get('public_motivation', '—')}")
                            with Accordion():
                                with AccordionItem(
                                    value=f"hidden_{npc.get('npc_id', sid)}",
                                    title="🕯  True motivation (DM eyes only)",
                                ):
                                    Markdown(
                                        f"**True:** {npc.get('hidden_motivation', '—')}"
                                    )
                                    secrets = npc.get("secrets") or []
                                    if secrets:
                                        Markdown("**Secrets (reveal order):**")
                                        for s in secrets:
                                            Markdown(f"- {s}")


# ---------------------------------------------------------------------------
# Faction panel (interactive — standing buttons)
# ---------------------------------------------------------------------------

def _section_faction_panel(args, sid):
    bp = args.get("blueprint") or {}
    factions = bp.get("factions", [])
    if not factions:
        with Column(gap=3):
            H1("No factions")
            Text("Build a campaign first.")
        return

    state = store.load_state()

    def standing_action(faction_id: str, delta: int):
        return [
            Fetch.post(
                f"/api/factions/{faction_id}/standing",
                body={"delta": delta},
                on_success=ShowToast(
                    f"{faction_id}: {'+' if delta >= 0 else ''}{delta}",
                    variant="success",
                ),
                on_error=ShowToast("Save failed", variant="error"),
            ),
        ]

    with Column(gap=4):
        H1("⚖️  Faction Panel")
        Text("Adjust standings in real time. Persists to data/state.json.")

        with Grid(columns=2, gap=4):
            for f in factions:
                fid = f["faction_id"]
                standing = int(state["faction_standings"].get(fid, 0))
                label = store.faction_standing_label(standing)

                with Card():
                    with CardHeader():
                        with Row(gap=2, align="center"):
                            with Column(gap=1):
                                CardTitle(f.get("name", fid))
                                CardDescription(f"#{fid}")
                            Badge(label, variant="secondary")
                    with CardContent():
                        with Column(gap=2):
                            Markdown(f"**Public:** {f.get('public_persona', '—')}")
                            with Accordion():
                                with AccordionItem(
                                    value=f"hidden_{fid}",
                                    title="🕯  Hidden agenda",
                                ):
                                    Markdown(f.get("hidden_agenda", "—"))

                            H3(f"Standing: {standing:+d} ({label})")
                            Progress(
                                value=standing + 100,  # shift -100..100 to 0..200
                                max=200,
                                css_class="h-3",
                            )
                            with Row(gap=1):
                                Button(label="−25", variant="destructive",
                                       on_click=standing_action(fid, -25))
                                Button(label="−10", variant="outline",
                                       on_click=standing_action(fid, -10))
                                Button(label="+10", variant="outline",
                                       on_click=standing_action(fid, 10))
                                Button(label="+25", variant="default",
                                       on_click=standing_action(fid, 25))

                            # Relationship summary
                            rels = f.get("relationships") or {}
                            if rels:
                                Separator()
                                Text("Relationships:", css_class="text-sm")
                                with Row(gap=1):
                                    for other_id, kind in rels.items():
                                        Badge(f"{other_id}: {kind}",
                                              variant="outline")


# ---------------------------------------------------------------------------
# Reasoning trace
# ---------------------------------------------------------------------------

PHASE_COLORS = {
    "REASON":     "default",
    "LOOKUP":     "secondary",
    "COMPUTE":    "secondary",
    "GENERATE":   "default",
    "SELF_CHECK": "outline",
}

CONFIDENCE_ICON = {
    "high":   "🟢",
    "medium": "🟡",
    "low":    "🔴",
}


def _section_reasoning_trace(args, sid):
    bp = args.get("blueprint") or {}
    steps = bp.get("reasoning_steps", [])
    if not steps:
        with Column(gap=3):
            H1("No reasoning trace")
            Text("Build a campaign first.")
        return

    with Column(gap=4):
        H1("🧠 Reasoning Trace")
        Text(f"{len(steps)} step(s) — labeled by phase and reasoning type. "
             "This is the structured CoT that produced the blueprint.")

        rows = []
        for s in steps:
            rows.append({
                "step": s.get("step_number"),
                "phase": s.get("phase"),
                "type": s.get("reasoning_type"),
                "thought": _short(s.get("thought", ""), 80),
                "conclusion": _short(s.get("conclusion", ""), 80),
                "confidence": (
                    CONFIDENCE_ICON.get(s.get("confidence", ""), "")
                    + " " + str(s.get("confidence", ""))
                ),
            })

        DataTable(
            columns=[
                DataTableColumn(key="step", header="#", sortable=True),
                DataTableColumn(key="phase", header="Phase", sortable=True),
                DataTableColumn(key="type", header="Type", sortable=True),
                DataTableColumn(key="thought", header="Thought"),
                DataTableColumn(key="conclusion", header="Conclusion"),
                DataTableColumn(key="confidence", header="Conf.", sortable=True),
            ],
            rows=rows,
            search=True,
        )

        # Phase distribution
        phase_counts: dict[str, int] = {}
        for s in steps:
            phase_counts[s.get("phase", "?")] = phase_counts.get(s.get("phase", "?"), 0) + 1

        H3("Phase distribution")
        with Row(gap=2):
            for phase, count in phase_counts.items():
                Badge(f"{phase}: {count}",
                      variant=PHASE_COLORS.get(phase, "secondary"))


# ---------------------------------------------------------------------------
# Self-check report
# ---------------------------------------------------------------------------

def _section_self_check_report(args, sid):
    bp = args.get("blueprint") or {}
    checks = bp.get("self_check_results", [])
    if not checks:
        with Column(gap=3):
            H1("No self-checks")
            Text("Build a campaign first.")
        return

    with Column(gap=4):
        H1("🔍 Self-Check Report")
        Text(f"{len(checks)} check(s) the agent ran on its own output.")

        for c in checks:
            status = c.get("status", "?")
            colour = "border-green-500" if status == "PASS" else "border-red-500"
            with Card(css_class=colour):
                with CardHeader():
                    with Row(gap=2, align="center"):
                        Text("✅" if status == "PASS" else "❌",
                             css_class="text-2xl")
                        with Column(gap=1):
                            CardTitle(f"{c.get('check_id', '?')}: "
                                      f"{c.get('description', '')}")
                            CardDescription(f"status: {status}")
                with CardContent():
                    if c.get("failure_reason"):
                        Markdown(f"**Failure reason:** {c['failure_reason']}")
                    if c.get("revision_made"):
                        Markdown(f"**Revision applied:** {c['revision_made']}")


# ---------------------------------------------------------------------------
# Uncertainty panel
# ---------------------------------------------------------------------------

def _section_uncertainty_panel(args, sid):
    bp = args.get("blueprint") or {}
    uncertainties = bp.get("uncertainties", []) or []
    fallbacks = bp.get("fallbacks_applied", []) or []

    if not uncertainties and not fallbacks:
        with Column(gap=3):
            H1("Uncertainty Panel")
            Text("✅ No uncertainties or fallbacks declared — the agent reports "
                 "full confidence in the blueprint.")
        return

    with Column(gap=4):
        H1("⚠️  Uncertainty Panel")
        Text("Items the agent flagged for DM review.")

        if uncertainties:
            H2("Declared uncertainties")
            for u in uncertainties:
                with Card(css_class="border-yellow-500"):
                    with CardHeader():
                        CardTitle(u.get("topic", "?"))
                    with CardContent():
                        Markdown(f"**Why uncertain:** {u.get('reason', '')}")
                        Markdown(f"**Fallback chosen:** {u.get('fallback_chosen', '')}")
                        Markdown(f"**DM should verify:** {u.get('dm_should_verify', '')}")

        if fallbacks:
            H2("Fallbacks applied")
            for f in fallbacks:
                Markdown(f"- {f}")


# ---------------------------------------------------------------------------
# Session counter (interactive)
# ---------------------------------------------------------------------------

def _section_session_counter(args, sid):
    state = store.load_state()
    bp = args.get("blueprint") or {}

    with Column(gap=4):
        H1("📅 Session Tracker")
        with Card(css_class="p-6"):
            with Column(gap=3, align="center"):
                Text("Sessions completed",
                     css_class="text-sm text-muted-foreground")
                H1(str(state.get("session_count", 0)),
                   css_class="text-7xl font-mono")
                if bp.get("estimated_sessions"):
                    Text(f"of ~{bp['estimated_sessions']} planned")
                    Progress(
                        value=min(state.get("session_count", 0),
                                  bp["estimated_sessions"]),
                        max=bp["estimated_sessions"],
                        css_class="h-3",
                    )
                Button(
                    label="+ Mark session complete",
                    variant="default",
                    on_click=Fetch.post(
                        "/api/session/increment",
                        body={},
                        on_success=ShowToast("Session recorded", variant="success"),
                        on_error=ShowToast("Save failed", variant="error"),
                    ),
                )

        log = state.get("session_log") or []
        if log:
            H2("Session log")
            with Accordion():
                for entry in reversed(log[-10:]):
                    with AccordionItem(
                        value=f"session_{entry.get('session', '?')}",
                        title=f"Session {entry.get('session', '?')}",
                    ):
                        Markdown(entry.get("note", "_(no note)_"))


# ---------------------------------------------------------------------------
# Public single-widget render API
# ---------------------------------------------------------------------------

def _wrap(section_fn, state_fn=None):
    def render(**args):
        sid = "s0"
        state = state_fn(args, sid) if state_fn else None
        title = args.get("title") or "Campaign Architect"
        return _page(lambda: section_fn(args, sid), title=title, state=state)
    return render


blueprint_overview  = _wrap(_section_blueprint_overview)
act_tree            = _wrap(_section_act_tree)
quest_board         = _wrap(_section_quest_board, _state_quest_board)
quest_detail        = _wrap(_section_quest_detail)
npc_grid            = _wrap(_section_npc_grid)
faction_panel       = _wrap(_section_faction_panel)
reasoning_trace     = _wrap(_section_reasoning_trace)
self_check_report   = _wrap(_section_self_check_report)
uncertainty_panel   = _wrap(_section_uncertainty_panel)
session_counter     = _wrap(_section_session_counter)


# ---------------------------------------------------------------------------
# Compose multiple widgets into one page
# ---------------------------------------------------------------------------

SECTION_REGISTRY: dict[str, tuple[Callable, Callable | None]] = {
    "render_blueprint_overview": (_section_blueprint_overview, None),
    "render_act_tree":           (_section_act_tree, None),
    "render_quest_board":        (_section_quest_board, _state_quest_board),
    "render_quest_detail":       (_section_quest_detail, None),
    "render_npc_grid":           (_section_npc_grid, None),
    "render_faction_panel":      (_section_faction_panel, None),
    "render_reasoning_trace":    (_section_reasoning_trace, None),
    "render_self_check_report":  (_section_self_check_report, None),
    "render_uncertainty_panel":  (_section_uncertainty_panel, None),
    "render_session_counter":    (_section_session_counter, None),
    "render_message":            (_section_message, None),
}


def _augment(wname: str, wargs: dict) -> dict:
    """
    Server-side data hydration: for every campaign widget, inject the current
    blueprint from disk if not already present. The agent's plan only needs to
    name the widget — no need to embed the whole blueprint in each tool call.
    """
    if "blueprint" in wargs:
        return wargs
    if wname in {
        "render_blueprint_overview", "render_act_tree", "render_quest_board",
        "render_quest_detail",
        "render_npc_grid", "render_faction_panel", "render_reasoning_trace",
        "render_self_check_report", "render_uncertainty_panel",
        "render_session_counter",
    }:
        bp = store.load_blueprint()
        return {**wargs, "blueprint": bp}
    return wargs


def compose(items: list[dict[str, Any]]) -> str:
    if not items:
        return empty_state("(No widgets in plan.)")

    state: dict[str, Any] = {}
    section_plan: list[tuple[str, dict, str]] = []
    for i, it in enumerate(items):
        wname = it.get("widget", "")
        wargs = it.get("args") or {}
        sid = f"s{i}"
        section_plan.append((wname, wargs, sid))
        entry = SECTION_REGISTRY.get(wname)
        if entry and entry[1]:
            hydrated = _augment(wname, wargs)
            state.update(entry[1](hydrated, sid))

    def build_all():
        with Column(gap=10):
            for i, (wname, wargs, sid) in enumerate(section_plan):
                entry = SECTION_REGISTRY.get(wname)
                wargs = _augment(wname, wargs)
                if entry is None:
                    _section_message(
                        {
                            "title": f"Unknown widget: {wname}",
                            "body_markdown": f"No section registered for `{wname}`.",
                        },
                        sid,
                    )
                else:
                    fn, _ = entry
                    try:
                        fn(wargs, sid)
                    except Exception as e:
                        _section_message(
                            {
                                "title": f"Widget {wname} failed",
                                "body_markdown": (
                                    f"```\n{type(e).__name__}: {e}\n```\n\n"
                                    f"args keys: `{list(wargs.keys())}`"
                                ),
                            },
                            sid,
                        )
                if i < len(section_plan) - 1:
                    Separator()

    return _page(build_all, state=state if state else None)
