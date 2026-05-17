"""
Clarification agent — multi-turn dialogue to fill missing information.

When detect_missing_info returns has_sufficient_info=False, this agent
runs an interactive loop asking the DM targeted questions.

Session 5 principle: Never silently hallucinate missing required values.
Ask; record; proceed only when sufficient.
"""

from __future__ import annotations

from typing import Callable

from ..schemas.analysis import MissingInformation, ClarificationQuestion
from ..schemas.campaign import CampaignInput
from ..utils.logging_utils import display, get_logger

logger = get_logger(__name__)


class ClarificationAgent:
    """
    Multi-turn clarification agent.

    Modes:
    - interactive: asks questions via console, reads answers from stdin
    - callback: uses a provided answer_fn(question) -> str for testing or Discord bot
    """

    def __init__(
        self,
        answer_fn: Callable[[ClarificationQuestion], str] | None = None,
    ) -> None:
        self.answer_fn = answer_fn or self._console_ask

    async def run(
        self,
        missing_info: MissingInformation,
        campaign_input: CampaignInput,
    ) -> dict[str, str]:
        """
        Run the clarification loop.

        Returns: dict of field_key -> answer for all clarification questions.
        Only blocking questions gate progress; non-blocking defaults are noted.
        """
        if missing_info.has_sufficient_info:
            display.success("No clarification needed — proceeding to planning")
            return {}

        answers: dict[str, str] = {}

        blocking = [q for q in missing_info.clarification_questions if q.is_blocking]
        non_blocking = [q for q in missing_info.clarification_questions if not q.is_blocking]

        if non_blocking:
            display.info(
                f"Applying {len(non_blocking)} non-blocking defaults: "
                + ", ".join(q.field_key for q in non_blocking)
            )

        if missing_info.safe_defaults_applied:
            display.info(
                "Safe defaults applied:\n  "
                + "\n  ".join(missing_info.safe_defaults_applied)
            )

        if not blocking:
            display.success("Only non-blocking gaps — defaults applied, proceeding")
            return {}

        display.clarification_prompt([
            {
                "question": q.question,
                "why_needed": q.why_needed,
                "options": q.options,
            }
            for q in blocking
        ])

        for question in blocking:
            answer = self.answer_fn(question)
            answers[question.field_key] = answer
            logger.info("Clarification: %s = %s", question.field_key, answer)

        return answers

    def _console_ask(self, question: ClarificationQuestion) -> str:
        """Interactive console clarification."""
        print(f"\n{question.question}")
        if question.options:
            for i, opt in enumerate(question.options, 1):
                print(f"  {i}. {opt}")
            print("  Enter option number or custom answer: ", end="")
            raw = input().strip()
            try:
                idx = int(raw) - 1
                if 0 <= idx < len(question.options):
                    return question.options[idx]
            except ValueError:
                pass
            return raw
        else:
            print("  Your answer: ", end="")
            return input().strip()
