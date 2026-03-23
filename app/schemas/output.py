"""출력 관련 Pydantic 모델."""

from __future__ import annotations

from pydantic import BaseModel, Field


class ResearchFinding(BaseModel):
    claim: str = ""
    evidence: list[str] = Field(default_factory=list)
    source: str = ""
    confidence: float = 0.0


class ReferenceSource(BaseModel):
    title: str = ""
    url: str = ""
    source_type: str = ""
    publisher: str = ""
    snippet: str = ""


class Strategy(BaseModel):
    summary: str = ""
    initiatives: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)


class Critique(BaseModel):
    weaknesses: list[str] = Field(default_factory=list)
    missing_assumptions: list[str] = Field(default_factory=list)
    counterpoints: list[str] = Field(default_factory=list)


class RevisedPlan(BaseModel):
    summary: str = ""
    next_actions: list[str] = Field(default_factory=list)


class DiscussionMessage(BaseModel):
    """토론 중 단일 메시지."""

    agent_name: str
    role: str
    round_name: str
    content: str


class PlanningResult(BaseModel):
    """최종 기획 결과물."""

    project_name: str = ""
    topic: str = ""
    planning_brief: str = ""
    references: list[ReferenceSource] = Field(default_factory=list)
    research_findings: list[ResearchFinding] = Field(default_factory=list)
    strategy: Strategy = Field(default_factory=Strategy)
    critique: Critique = Field(default_factory=Critique)
    revised_plan: RevisedPlan = Field(default_factory=RevisedPlan)
    final_report: str = ""
    executive_summary: str = ""
    discussion_log: list[DiscussionMessage] = Field(default_factory=list)
