"""
Prototype CLI.

Single task. Single command:
    uv run python -m prototype.main "<party summary>" "<preferences>"

Optional multi-turn refinement:
    uv run python -m prototype.main "<party>" "<prefs>" \
        --previous output.json --feedback "Make act 2 less combat-heavy"

Prerequisites:
    The llm_gatewayV2 service must be running (default http://localhost:8100).
    Start it from material/llm_gatewayV2/ with `./run.sh` (or `python main.py`).

Output: writes the validated CampaignBlueprint as pretty JSON to stdout
(and optionally to --output FILE).
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path
from typing import Optional

import typer
from dotenv import load_dotenv
from rich.console import Console
from rich.json import JSON
from rich.panel import Panel

from .build_campaign import build_campaign
from .gateway import PrototypeGateway
from .schemas import BuildBrief

app = typer.Typer(add_completion=False, help="Prototype: build one D&D campaign from scratch.")
console = Console()

load_dotenv()


@app.command()
def build(
    party: str = typer.Argument(..., help="Free-text party summary"),
    preferences: str = typer.Argument(..., help="Free-text preferences (tone, length, magic, constraints)"),
    previous: Optional[Path] = typer.Option(None, "--previous", "-p", help="Prior CampaignBlueprint JSON for refinement"),
    feedback: Optional[str] = typer.Option(None, "--feedback", "-f", help="DM feedback for multi-turn refinement"),
    output: Optional[Path] = typer.Option(None, "--output", "-o", help="Write resulting JSON to this file"),
    provider: Optional[str] = typer.Option(None, "--provider", help="V2 provider shortcut: g | gr | n | c | o | gh | ol (None=capability-aware failover)"),
    model: Optional[str] = typer.Option(None, "--model", "-m", help="Override the provider's default model"),
    reasoning: str = typer.Option("medium", "--reasoning", "-r", help="Reasoning budget: off | low | medium | high"),
    gateway_url: Optional[str] = typer.Option(None, "--gateway-url", help="V2 gateway URL (default: http://localhost:8100 or $LLM_GATEWAY_V2_URL)"),
) -> None:
    """Build one campaign blueprint from a brief."""
    previous_json: str | None = None
    if previous:
        previous_json = previous.read_text(encoding="utf-8")

    brief = BuildBrief(
        party_summary=party,
        preferences=preferences,
        previous_output_json=previous_json,
        dm_feedback=feedback,
    )

    gateway = PrototypeGateway(
        base_url=gateway_url,
        provider=provider,
        model=model,
        reasoning=reasoning if reasoning != "off" else None,
    )

    console.print(
        Panel(
            f"Party: {brief.party_summary}\nPreferences: {brief.preferences}\n"
            f"Turn: {'refinement' if previous_json else 'initial'} | "
            f"Provider: {provider or 'auto-failover'} | Reasoning: {reasoning}",
            title="[bold cyan]Prototype Campaign Builder (V2 gateway)[/bold cyan]",
            border_style="cyan",
        )
    )

    async def _run():
        return await build_campaign(brief, gateway)

    try:
        blueprint = asyncio.run(_run())
    except Exception as exc:
        console.print(f"[bold red]Build failed:[/bold red] {exc}")
        raise typer.Exit(1)

    # Show a short summary in the console
    console.print(
        Panel(
            f"[bold]{blueprint.title}[/bold]\n{blueprint.logline}\n\n"
            f"Tone: {blueprint.tone} | Sessions: ~{blueprint.estimated_sessions} | "
            f"Acts: {len(blueprint.acts)} | Quests: {len(blueprint.quests)}\n"
            f"Reasoning steps: {len(blueprint.reasoning_steps)} | "
            f"Self-checks: {len(blueprint.self_check_results)} | "
            f"Uncertainties: {len(blueprint.uncertainties)}",
            title="[bold green]✓ Blueprint generated[/bold green]",
            border_style="green",
        )
    )

    payload = blueprint.model_dump_json(indent=2)
    if output:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(payload, encoding="utf-8")
        console.print(f"Saved: [bold]{output}[/bold]")
    else:
        console.print(JSON(payload))


if __name__ == "__main__":
    app()
