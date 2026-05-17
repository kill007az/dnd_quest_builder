"""
D&D Campaign Planning Agent — CLI Entry Point

Usage:
    # Generate a new campaign interactively
    uv run python main.py generate

    # Generate from a JSON input file
    uv run python main.py generate --input party.json

    # Continue an existing campaign session
    uv run python main.py session --campaign-id abc123

    # List saved campaigns
    uv run python main.py list

    # Show example party/input JSON
    uv run python main.py example
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.json import JSON
from rich.panel import Panel

from config import settings
from app.agents.campaign_agent import CampaignAgent
from app.schemas.campaign import (
    CampaignInput,
    CampaignTone,
    CampaignLength,
    MagicLevel,
)
from app.schemas.characters import PartyComposition, PlayerCharacter
from app.memory.campaign_memory import CampaignMemoryManager
from app.utils.logging_utils import setup_logging

app = typer.Typer(
    name="dnd-quest-builder",
    help="AI-powered D&D Campaign Planning Agent",
    pretty_exceptions_show_locals=False,
)
console = Console()


# ---------------------------------------------------------------------------
# Example data
# ---------------------------------------------------------------------------

EXAMPLE_PARTY = {
    "characters": [
        {
            "name": "Aeron Ashveil",
            "player_name": "Alice",
            "class_name": "Ranger",
            "subclass": "Gloom Stalker",
            "level": 5,
            "race": "Half-Elf",
            "background": "Outlander",
            "key_abilities": ["Ambush", "Misty Step", "Pass Without Trace"],
            "special_features": ["Favored Enemy: Undead"],
            "backstory_hooks": ["Lost family to a necromancer", "Seeking a druidic mentor"],
        },
        {
            "name": "Brother Caldric",
            "player_name": "Bob",
            "class_name": "Cleric",
            "subclass": "Death Domain",
            "level": 5,
            "race": "Human",
            "background": "Acolyte",
            "key_abilities": ["Channel Divinity", "Spirit Guardians", "Revivify"],
            "special_features": ["Controversial deity — causes faction friction"],
            "backstory_hooks": ["Excommunicated from the main temple", "Owes a debt to a lich"],
        },
        {
            "name": "Mira Thornweald",
            "player_name": "Carol",
            "class_name": "Wizard",
            "subclass": "School of Divination",
            "level": 5,
            "race": "Gnome",
            "background": "Sage",
            "key_abilities": ["Portent", "Counterspell", "Fireball"],
            "special_features": ["Prophetic dreams — potential campaign oracle"],
            "backstory_hooks": ["Researching a forbidden arcane text", "Former apprentice of the villain"],
        },
        {
            "name": "Gavrin Copperlock",
            "player_name": "Dave",
            "class_name": "Rogue",
            "subclass": "Arcane Trickster",
            "level": 5,
            "race": "Halfling",
            "background": "Criminal",
            "key_abilities": ["Sneak Attack", "Uncanny Dodge", "Mage Hand Legerdemain"],
            "special_features": ["Has a stolen noble signet ring — political hook"],
            "backstory_hooks": ["Owes money to a thieves' guild", "Secretly from a noble family"],
        },
    ],
    "session_zero_notes": "No sexual content. Undead themes are ok. Political intrigue welcome.",
}

EXAMPLE_INPUT = {
    "party_description": "Four level-5 adventurers: Gloom Stalker Ranger, Death Cleric, Divination Wizard, Arcane Trickster Rogue. Mix of combat and social characters.",
    "setting_description": "A crumbling empire on the edge of civil war, with a growing undead threat from the eastern provinces.",
    "tone": "dark",
    "length": "medium",
    "magic_level": "standard",
    "lethality_level": "medium",
    "political_focus": True,
    "exploration_preference": "mixed",
    "special_constraints": ["No sexual content", "At least one moral dilemma per arc"],
}


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------

@app.command()
def generate(
    input_file: Optional[Path] = typer.Option(None, "--input", "-i", help="JSON file with party and campaign input"),
    output_file: Optional[Path] = typer.Option(None, "--output", "-o", help="Export campaign to JSON file"),
    non_interactive: bool = typer.Option(False, "--non-interactive", "-n", help="Skip clarification prompts, use defaults"),
    campaign_id: Optional[str] = typer.Option(None, "--id", help="Custom campaign ID"),
) -> None:
    """Generate a complete D&D campaign."""

    setup_logging(settings.log_level)

    # Load inputs
    if input_file and input_file.exists():
        raw = json.loads(input_file.read_text(encoding="utf-8"))
        party_data = raw.get("party", EXAMPLE_PARTY)
        input_data = raw.get("campaign_input", EXAMPLE_INPUT)
    else:
        console.print(
            Panel(
                "No input file provided — using built-in example party.\n"
                "Pass --input party.json for custom input.",
                title="[yellow]Using Example Data[/yellow]",
                border_style="yellow",
            )
        )
        party_data = EXAMPLE_PARTY
        input_data = EXAMPLE_INPUT

    # Parse inputs with Pydantic validation
    try:
        party = PartyComposition.model_validate(party_data)
        campaign_input = CampaignInput.model_validate(input_data)
    except Exception as exc:
        console.print(f"[bold red]Input validation failed:[/bold red] {exc}")
        raise typer.Exit(1)

    console.print(
        Panel(
            f"Party: {party.party_size} characters (avg level {party.average_level:.1f})\n"
            f"Campaign: {campaign_input.tone} | {campaign_input.length} | "
            f"{campaign_input.magic_level} magic",
            title="[bold cyan]Campaign Agent Starting[/bold cyan]",
            border_style="cyan",
        )
    )

    # Build answer function for non-interactive mode
    answer_fn = None
    if non_interactive:
        def answer_fn(question):  # type: ignore
            default_map = {
                "campaign_tone": "adventure",
                "campaign_length": "medium",
                "magic_level": "standard",
                "lethality_level": "medium",
            }
            ans = default_map.get(question.field_key, question.options[0] if question.options else "medium")
            console.print(f"[dim]Auto-answering '{question.field_key}': {ans}[/dim]")
            return ans

    # Create agent and run — auth lives inside llm_gatewayV2.
    agent = CampaignAgent(
        base_url=settings.llm_gateway_v2_url,
        provider=settings.default_provider,
        model=settings.default_model,
        reasoning=settings.default_reasoning,
        max_tokens=settings.max_tokens,
        memory_dir=settings.memory_dir,
        log_level=settings.log_level,
        answer_fn=answer_fn,
    )

    async def _run():
        return await agent.generate(
            party=party,
            campaign_input=campaign_input,
            campaign_id=campaign_id,
            export_path=str(output_file) if output_file else None,
        )

    try:
        campaign = asyncio.run(_run())
    except KeyboardInterrupt:
        console.print("\n[yellow]Generation interrupted.[/yellow]")
        raise typer.Exit(0)
    except Exception as exc:
        console.print(f"\n[bold red]Generation failed:[/bold red] {exc}")
        import traceback
        traceback.print_exc()
        raise typer.Exit(1)

    # Display final summary
    console.print(
        Panel(
            campaign.final_summary,
            title=f"[bold green]✓ Campaign Generated: {campaign.campaign_plan.title}[/bold green]",
            border_style="green",
        )
    )

    console.print(f"\nCampaign ID: [bold]{campaign.campaign_id}[/bold]")
    console.print(f"Valid: [bold]{'✓' if campaign.is_campaign_valid else '✗'}[/bold]")
    if not campaign.is_campaign_valid:
        console.print("[yellow]Review balance and consistency reports for issues.[/yellow]")

    if not output_file:
        default_out = Path(settings.memory_dir) / f"{campaign.campaign_id}_campaign.json"
        export_data = campaign.to_export_dict()
        default_out.parent.mkdir(parents=True, exist_ok=True)
        default_out.write_text(json.dumps(export_data, indent=2, default=str), encoding="utf-8")
        console.print(f"Campaign exported to: [bold]{default_out}[/bold]")


@app.command()
def session(
    campaign_id: str = typer.Argument(..., help="Campaign ID to continue"),
    events_file: Optional[Path] = typer.Option(None, "--events", "-e", help="JSON file with session events"),
) -> None:
    """Continue an existing campaign session."""
    setup_logging(settings.log_level)

    events = []
    if events_file and events_file.exists():
        events = json.loads(events_file.read_text(encoding="utf-8"))

    agent = CampaignAgent(
        base_url=settings.llm_gateway_v2_url,
        provider=settings.default_provider,
        model=settings.default_model,
        memory_dir=settings.memory_dir,
    )

    asyncio.run(agent.continue_session(campaign_id, events))


@app.command(name="list")
def list_campaigns() -> None:
    """List all saved campaigns."""
    setup_logging(settings.log_level)
    manager = CampaignMemoryManager(settings.memory_dir)
    campaigns = manager.list_campaigns()

    if not campaigns:
        console.print("[dim]No campaigns found. Run 'generate' to create one.[/dim]")
        return

    from rich.table import Table
    from rich import box

    tbl = Table(title="Saved Campaigns", box=box.ROUNDED)
    tbl.add_column("Campaign ID", style="cyan bold")
    tbl.add_column("Title")
    tbl.add_column("Sessions", justify="right")
    tbl.add_column("Last Updated")

    for c in campaigns:
        tbl.add_row(
            c["campaign_id"],
            c["title"],
            c["session_count"],
            c["last_updated"][:19] if c["last_updated"] else "",
        )

    console.print(tbl)


@app.command()
def example() -> None:
    """Print example party and campaign input JSON."""
    console.print(Panel(
        JSON(json.dumps({"party": EXAMPLE_PARTY, "campaign_input": EXAMPLE_INPUT}, indent=2)),
        title="[bold]Example Input (save as party.json and pass to --input)[/bold]",
        border_style="dim",
    ))


@app.command()
def schema() -> None:
    """Print JSON schemas for key Pydantic models."""
    from app.schemas.characters import PartyComposition
    from app.schemas.campaign import CampaignInput, CampaignPlan
    from app.schemas.analysis import PartyAnalysis

    schemas = {
        "PartyComposition": PartyComposition.model_json_schema(),
        "CampaignInput": CampaignInput.model_json_schema(),
        "CampaignPlan": CampaignPlan.model_json_schema(),
        "PartyAnalysis": PartyAnalysis.model_json_schema(),
    }

    for name, s in schemas.items():
        console.print(Panel(
            JSON(json.dumps(s, indent=2)),
            title=f"[bold cyan]{name}[/bold cyan]",
            border_style="dim",
        ))


if __name__ == "__main__":
    app()
