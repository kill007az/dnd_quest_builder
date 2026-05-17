"""
Structured logging with Rich console output.
Provides stage-labeled, colour-coded tracing throughout the pipeline.
"""

from __future__ import annotations

import logging
import sys
from typing import Any

from rich.console import Console
from rich.logging import RichHandler
from rich.panel import Panel
from rich.table import Table
from rich.text import Text
from rich import box

_console = Console(stderr=False, highlight=True)
_err_console = Console(stderr=True)


def setup_logging(level: str = "INFO") -> None:
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(message)s",
        datefmt="[%X]",
        handlers=[RichHandler(console=_err_console, rich_tracebacks=True, markup=True)],
    )


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)


# ---------------------------------------------------------------------------
# Rich display helpers for the planning pipeline
# ---------------------------------------------------------------------------

class PipelineDisplay:
    """Rich-powered display for pipeline stages and outputs."""

    def __init__(self) -> None:
        self.console = _console

    def stage_header(self, stage_name: str, description: str = "") -> None:
        title = f"[bold cyan]▶ {stage_name}[/bold cyan]"
        if description:
            title += f"  [dim]{description}[/dim]"
        self.console.rule(title)

    def thought_block(self, step_num: int, thought: str) -> None:
        self.console.print(
            Panel(
                Text(thought, style="italic"),
                title=f"[yellow]💭 Thought #{step_num}[/yellow]",
                border_style="yellow",
                expand=False,
            )
        )

    def action_block(self, tool_name: str, rationale: str = "") -> None:
        content = f"[bold]{tool_name}[/bold]"
        if rationale:
            content += f"\n[dim]{rationale}[/dim]"
        self.console.print(
            Panel(
                content,
                title="[blue]⚡ Action[/blue]",
                border_style="blue",
                expand=False,
            )
        )

    def observation_block(self, summary: str, success: bool = True) -> None:
        colour = "green" if success else "red"
        icon = "✓" if success else "✗"
        self.console.print(
            Panel(
                Text(summary),
                title=f"[{colour}]{icon} Observation[/{colour}]",
                border_style=colour,
                expand=False,
            )
        )

    def validation_block(self, is_valid: bool, summary: str) -> None:
        colour = "green" if is_valid else "red"
        label = "VALID" if is_valid else "ISSUES FOUND"
        self.console.print(
            Panel(
                Text(summary),
                title=f"[{colour}]🔍 Validation: {label}[/{colour}]",
                border_style=colour,
                expand=False,
            )
        )

    def section(self, title: str, content: str, colour: str = "white") -> None:
        self.console.print(
            Panel(
                Text(content, style=colour),
                title=f"[bold]{title}[/bold]",
                border_style="dim",
            )
        )

    def table(self, title: str, columns: list[str], rows: list[list[Any]]) -> None:
        tbl = Table(title=title, box=box.ROUNDED, show_header=True, header_style="bold magenta")
        for col in columns:
            tbl.add_column(col)
        for row in rows:
            tbl.add_row(*[str(c) for c in row])
        self.console.print(tbl)

    def success(self, message: str) -> None:
        self.console.print(f"[bold green]✓ {message}[/bold green]")

    def warning(self, message: str) -> None:
        self.console.print(f"[bold yellow]⚠ {message}[/bold yellow]")

    def error(self, message: str) -> None:
        self.console.print(f"[bold red]✗ {message}[/bold red]")

    def info(self, message: str) -> None:
        self.console.print(f"[dim]ℹ {message}[/dim]")

    def clarification_prompt(self, questions: list[dict[str, Any]]) -> None:
        self.console.print(
            Panel(
                "\n\n".join(
                    f"[bold]{i+1}. {q['question']}[/bold]\n"
                    f"   [dim]Why: {q['why_needed']}[/dim]"
                    + (
                        f"\n   Options: {', '.join(q['options'])}"
                        if q.get("options")
                        else ""
                    )
                    for i, q in enumerate(questions)
                ),
                title="[bold magenta]❓ Clarification Needed[/bold magenta]",
                border_style="magenta",
            )
        )


display = PipelineDisplay()
