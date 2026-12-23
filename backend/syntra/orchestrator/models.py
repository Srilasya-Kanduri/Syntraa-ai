"""Structured outputs of the Orchestrator, validated before anything is executed."""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..agents.registry import AGENTS

MAX_TASKS = 8


class PlannedTask(BaseModel):
    model_config = ConfigDict(extra="ignore")
    key: str = Field(min_length=1, max_length=40, description="Short unique label such as t1")
    agent: str = Field(description="One of: " + ", ".join(AGENTS))
    instruction: str = Field(min_length=5, description="Self-contained instruction for that agent")
    depends_on: list[str] = Field(default_factory=list, description="Keys of tasks whose output is needed first")


class AgentChoice(BaseModel):
    model_config = ConfigDict(extra="ignore")
    agent: str
    reason: str


class Plan(BaseModel):
    model_config = ConfigDict(extra="ignore")
    objective: str = Field(description="One sentence restating the organiser's goal")
    reasoning_summary: str = Field(description="Brief explanation of the plan for the organiser")
    selected_agents: list[AgentChoice] = Field(default_factory=list)
    tasks: list[PlannedTask] = Field(default_factory=list, max_length=MAX_TASKS)
    clarification_question: str | None = Field(None, description="Only if the request cannot be acted on")
    direct_answer: str | None = Field(None, description="Only for greetings or questions about SYNTRA itself; "
                                                        "never for questions about event data")

    @model_validator(mode="after")
    def check_graph(self):
        keys = [t.key for t in self.tasks]
        if len(keys) != len(set(keys)):
            raise ValueError("task keys must be unique")
        for task in self.tasks:
            if task.agent not in AGENTS:
                raise ValueError(f"unknown agent '{task.agent}'")
            unknown = set(task.depends_on) - set(keys)
            if unknown:
                raise ValueError(f"task {task.key} depends on unknown task(s) {sorted(unknown)}")
        done: set[str] = set()
        while len(done) < len(keys):
            ready = [t.key for t in self.tasks if t.key not in done and set(t.depends_on) <= done]
            if not ready:
                raise ValueError("task dependencies contain a cycle")
            done.update(ready)
        if not (self.tasks or self.clarification_question or self.direct_answer):
            raise ValueError("provide tasks, a clarification_question or a direct_answer")
        return self


class Synthesis(BaseModel):
    model_config = ConfigDict(extra="ignore")
    summary: str = Field(description="Consolidated answer for the organiser")
    highlights: list[str] = Field(default_factory=list)
    conflicts: list[str] = Field(default_factory=list)
    unresolved: list[str] = Field(default_factory=list, description="Open questions, failures, next decisions")
    follow_up_tasks: list[PlannedTask] = Field(default_factory=list, max_length=3, description=
        "Only if an important gap or contradiction can be resolved by one more agent task")
