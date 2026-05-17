"""
Agent trace schemas — structured observability for every reasoning step.
Inspired by Session 5 AgentTrace pattern.
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class ReasoningStage(str, Enum):
    """Named reasoning stages in the planning pipeline."""

    INPUT_ANALYSIS = "input_analysis"
    MISSING_INFO = "missing_info"
    CLARIFICATION = "clarification"
    CAMPAIGN_PLANNING = "campaign_planning"
    DEPENDENCY_PLANNING = "dependency_planning"
    WORLDBUILDING = "worldbuilding"
    NPC_GENERATION = "npc_generation"
    ENCOUNTER_DESIGN = "encounter_design"
    REWARD_PLANNING = "reward_planning"
    VALIDATION = "validation"
    CONSISTENCY_CHECK = "consistency_check"
    FINAL_ASSEMBLY = "final_assembly"


class ToolCallRecord(BaseModel):
    """Record of a single tool invocation within the ReACT loop."""

    call_id: str
    tool_name: str
    input_summary: str = Field(
        ..., description="Brief description of what was passed in"
    )
    raw_input: dict[str, Any] = Field(default_factory=dict)
    output_summary: str = Field(
        ..., description="Brief description of what came back"
    )
    success: bool = True
    error_message: str | None = None
    duration_ms: float = 0.0
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    tokens_used: int | None = None


class ReasoningStep(BaseModel):
    """
    One iteration of the ReACT loop:
    Thought → Action → Observation → Validation.
    """

    step_id: str
    step_number: int
    stage: ReasoningStage
    # ReACT components
    thought: str = Field(
        ...,
        description="The agent's explicit reasoning before acting",
    )
    action: str | None = Field(
        None, description="The tool name chosen, or None if emitting final output"
    )
    action_rationale: str | None = Field(
        None, description="Why this action was selected over alternatives"
    )
    observation: str | None = Field(
        None, description="Structured summary of the tool's output"
    )
    validation: str | None = Field(
        None, description="Agent's assessment of whether the observation is valid"
    )
    is_done: bool = False
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    duration_ms: float = 0.0


class PlanningDecision(BaseModel):
    """A significant architectural decision made during planning."""

    decision_id: str
    stage: ReasoningStage
    description: str
    options_considered: list[str] = Field(default_factory=list)
    choice_made: str
    rationale: str
    trade_offs: str | None = None


class AgentTrace(BaseModel):
    """
    Complete execution trace for a campaign generation run.
    Provides full transparency into the system's reasoning.
    """

    trace_id: str
    campaign_id: str
    model: str
    start_time: datetime = Field(default_factory=datetime.utcnow)
    end_time: datetime | None = None
    total_duration_ms: float = 0.0

    # Pipeline steps
    reasoning_steps: list[ReasoningStep] = Field(default_factory=list)
    tool_calls: list[ToolCallRecord] = Field(default_factory=list)
    planning_decisions: list[PlanningDecision] = Field(default_factory=list)

    # Outcome
    success: bool = False
    failure_reason: str | None = None
    total_tokens_used: int = 0

    def add_step(self, step: ReasoningStep) -> None:
        self.reasoning_steps.append(step)

    def add_tool_call(self, call: ToolCallRecord) -> None:
        self.tool_calls.append(call)
        if call.tokens_used:
            self.total_tokens_used += call.tokens_used

    def finalise(self, success: bool, failure_reason: str | None = None) -> None:
        self.end_time = datetime.utcnow()
        self.success = success
        self.failure_reason = failure_reason
        if self.start_time and self.end_time:
            delta = self.end_time - self.start_time
            self.total_duration_ms = delta.total_seconds() * 1000

    def step_summary(self) -> str:
        lines = []
        for step in self.reasoning_steps:
            lines.append(
                f"[{step.step_number}] {step.stage.value}: {step.thought[:80]}..."
                if len(step.thought) > 80
                else f"[{step.step_number}] {step.stage.value}: {step.thought}"
            )
        return "\n".join(lines)
