"""
ReACT-style orchestration loop.

Each iteration: Thought → Action → Observation → Validation → (repeat or done).

This is the Session 5 planning architecture in action:
- Explicit reasoning before each action
- Tool-mediated world interaction
- Structured observation parsing
- Validation gate before proceeding
"""

from __future__ import annotations

import time
import uuid
from typing import Any

from pydantic import BaseModel, Field

from ..schemas.trace import AgentTrace, ReasoningStage, ReasoningStep, ToolCallRecord
from ..utils.llm_gateway import LLMGatewayV2
from ..utils.logging_utils import display, get_logger

logger = get_logger(__name__)


class ThoughtAction(BaseModel):
    """
    The agent's next step in structured form.
    The model fills this via forced tool_use — never freeform text.
    """

    thought: str = Field(
        ...,
        description=(
            "Explicit step-by-step reasoning about the current state and what to do next. "
            "Must include: what has been done, what is still needed, and why this action."
        ),
    )
    action: str | None = Field(
        None,
        description=(
            "Name of the tool to call, or null if done. "
            "Must match a registered tool name exactly."
        ),
    )
    action_rationale: str | None = Field(
        None,
        description="Why this specific tool was chosen over alternatives.",
    )
    is_done: bool = Field(
        False,
        description="Set to true when all required planning steps are complete.",
    )
    done_reason: str | None = Field(
        None,
        description="If is_done=true, explain what was accomplished and why planning is complete.",
    )


REACT_SYSTEM_PROMPT = """You are a D&D Campaign Planning Agent operating a structured ReACT loop.

At each step you must:

1. THINK — Reason explicitly about:
   - What has already been completed (from the conversation history)
   - What is still required
   - What the next single action should be

2. ACT — Choose ONE tool to call, or set is_done=true if all steps are complete.

3. After each tool call, the observation will be provided to you.

4. VALIDATE — Assess whether the observation was successful and whether to continue.

## Planning Pipeline (in order)
You must complete these steps in sequence:
1. analyze_party → understand the party
2. detect_missing_info → identify gaps
3. plan_campaign_structure → hierarchical plan
4. generate_factions → political landscape
5. generate_npcs → key characters
6. generate_quest_chain → per-arc quests (repeat for each arc)
7. generate_encounters → per-quest encounters (repeat for key quests)
8. generate_rewards → per-quest rewards (repeat for key quests)
9. validate_balance → check encounter/reward balance
10. validate_consistency → check narrative consistency

Only set is_done=true when all 10 steps are complete and both validations pass.

## Critical Rules
- Never skip steps to save time — each step informs the next.
- If a validation returns critical issues, plan additional correction steps.
- Reason in your thought field before choosing the action.
- Be explicit about what completed steps produced.
"""


class ReACTLoop:
    """
    Orchestrates the campaign planning pipeline via ReACT reasoning.

    The LLM decides what to do at each step, constrained by:
    - Available tools (registered with ToolExecutor)
    - Structured ThoughtAction schema (thought + action, never raw text)
    - Explicit pipeline ordering guidance in the system prompt
    """

    def __init__(
        self,
        gateway: LLMGatewayV2,
        tool_executor: Any,
        max_steps: int = 20,
        campaign_id: str | None = None,
    ) -> None:
        self.gateway = gateway
        self.executor = tool_executor
        self.max_steps = max_steps
        self.campaign_id = campaign_id or str(uuid.uuid4())[:8]
        self.trace = AgentTrace(
            trace_id=str(uuid.uuid4()),
            campaign_id=self.campaign_id,
            model=gateway.model,
        )

    async def run(
        self,
        initial_context: str,
        stage: ReasoningStage = ReasoningStage.INPUT_ANALYSIS,
    ) -> AgentTrace:
        """
        Run the ReACT loop until the agent declares done or max_steps reached.
        Returns the complete AgentTrace for observability.
        """
        messages: list[dict[str, Any]] = [
            {"role": "user", "content": initial_context}
        ]

        display.stage_header("ReACT Loop", f"Campaign {self.campaign_id}")

        for step_num in range(1, self.max_steps + 1):
            step_start = time.monotonic()

            # --- THOUGHT + ACTION DECISION ---
            thought_action = await self._get_thought_action(messages, step_num)

            step = ReasoningStep(
                step_id=str(uuid.uuid4())[:8],
                step_number=step_num,
                stage=stage,
                thought=thought_action.thought,
                action=thought_action.action,
                action_rationale=thought_action.action_rationale,
                is_done=thought_action.is_done,
            )

            display.thought_block(step_num, thought_action.thought)

            if thought_action.is_done:
                logger.info("ReACT loop done at step %d: %s", step_num, thought_action.done_reason)
                step.validation = thought_action.done_reason
                self.trace.add_step(step)
                break

            if not thought_action.action:
                logger.warning("Step %d: no action and not done — forcing done", step_num)
                self.trace.add_step(step)
                break

            display.action_block(thought_action.action, thought_action.action_rationale or "")

            # --- EXECUTE TOOL ---
            tool_start = time.monotonic()
            call_id = str(uuid.uuid4())[:8]
            try:
                observation = await self.executor.execute(
                    thought_action.action, {}
                )
                observation_str = str(observation)[:2000]
                success = True
                error_msg = None
            except Exception as exc:
                observation_str = f"Tool error: {exc}"
                success = False
                error_msg = str(exc)
                logger.error("Tool %s failed at step %d: %s", thought_action.action, step_num, exc)

            tool_duration = (time.monotonic() - tool_start) * 1000

            record = ToolCallRecord(
                call_id=call_id,
                tool_name=thought_action.action,
                input_summary="(driven by ReACT thought)",
                output_summary=observation_str[:200],
                success=success,
                error_message=error_msg,
                duration_ms=tool_duration,
            )
            self.trace.add_tool_call(record)

            display.observation_block(observation_str[:300], success)

            # Update conversation
            step.observation = observation_str
            step.duration_ms = (time.monotonic() - step_start) * 1000
            self.trace.add_step(step)

            messages.append(
                {"role": "assistant", "content": thought_action.thought}
            )
            messages.append(
                {
                    "role": "user",
                    "content": (
                        f"Tool '{thought_action.action}' result:\n{observation_str}\n\n"
                        f"Continue to the next step."
                    ),
                }
            )

        self.trace.finalise(success=True)
        return self.trace

    async def _get_thought_action(
        self,
        messages: list[dict[str, Any]],
        step_num: int,
    ) -> ThoughtAction:
        """Get the agent's next thought+action via structured output."""
        context_messages = messages + [
            {
                "role": "user",
                "content": (
                    f"Step {step_num}: Reason about the current state and decide your next action. "
                    f"Return a ThoughtAction with your explicit reasoning and chosen tool."
                ),
            }
        ]

        return await self.gateway.structured_output(
            messages=context_messages,
            system=REACT_SYSTEM_PROMPT,
            output_schema=ThoughtAction,
            tool_name="return_thought_action",
            tool_description="Return your next thought and action decision.",
            max_tokens=2048,
        )
