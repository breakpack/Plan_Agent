"""오케스트레이션 엔진 - 기획 토론 워크플로 관리."""

from __future__ import annotations

import json
import re
from typing import Callable, Awaitable, Optional

from app.agents.base_agent import Agent
from app.research.service import ResearchCollector
from app.schemas.config import AppConfig
from app.schemas.output import (
    Critique,
    DiscussionMessage,
    PlanningResult,
    ResearchFinding,
    RevisedPlan,
    Strategy,
)
from app.schemas.research import ResearchBundle


# 콜백 타입: (agent_name, role, round_name, content_chunk, is_done)
StreamCallback = Callable[[str, str, str, str, bool], Awaitable[None]]


class OrchestrationEngine:
    """기획 토론 워크플로를 순차 실행."""

    def __init__(
        self,
        agents: dict[str, Agent],
        config: AppConfig,
        on_message: StreamCallback | None = None,
        research_collector: Optional[ResearchCollector] = None,
    ) -> None:
        self.agents = agents
        self.config = config
        self.on_message = on_message
        self.research_collector = research_collector
        self.discussion_log: list[DiscussionMessage] = []
        self.result = PlanningResult()

    @staticmethod
    def _clean_lines(text: str) -> list[str]:
        return [line.strip() for line in text.splitlines() if line.strip()]

    @classmethod
    def _collect_bullets(cls, text: str) -> list[str]:
        items: list[str] = []
        for line in cls._clean_lines(text):
            normalized = re.sub(r"^\s*(?:[-*•]|(?:\d+)[.)])\s*", "", line).strip()
            if normalized != line or line.startswith(("•", "- ", "* ")):
                items.append(normalized)
        return items

    @staticmethod
    def _find_first(text: str, patterns: list[str]) -> str:
        for pattern in patterns:
            match = re.search(pattern, text, flags=re.IGNORECASE | re.MULTILINE)
            if match:
                return match.group(1).strip()
        return ""

    def _parse_research_findings(self, text: str) -> list[ResearchFinding]:
        findings: list[ResearchFinding] = []
        chunks = [
            chunk.strip()
            for chunk in re.split(r"\n\s*(?:---+|\d+[.)]\s+)", text)
            if chunk.strip()
        ]
        for chunk in chunks:
            claim = self._find_first(
                chunk,
                [
                    r"(?:claim|주장)\s*:\s*(.+)",
                    r"^(.+)",
                ],
            )
            evidence_text = self._find_first(
                chunk,
                [r"(?:evidence|근거)\s*:\s*(.+)"],
            )
            source = self._find_first(
                chunk,
                [r"(?:source|출처)\s*:\s*(.+)"],
            )
            confidence_text = self._find_first(
                chunk,
                [r"(?:confidence|신뢰도)\s*:\s*([0-9.]+)"],
            )
            evidence = self._collect_bullets(evidence_text or chunk)
            if not evidence and evidence_text:
                evidence = [evidence_text]
            if claim:
                findings.append(
                    ResearchFinding(
                        claim=claim,
                        evidence=evidence[:5],
                        source=source,
                        confidence=float(confidence_text) if confidence_text else 0.0,
                    )
                )
            if len(findings) >= 5:
                break
        return findings

    def _parse_strategy(self, text: str) -> Strategy:
        summary = self._find_first(
            text,
            [
                r"(?:summary|요약)\s*:\s*(.+)",
                r"^(.+)",
            ],
        )
        initiatives = self._collect_bullets(
            self._find_first(text, [r"(?:initiatives|핵심 과제|실행 과제)\s*:\s*([\s\S]+?)(?:\n(?:risks|리스크)\s*:|\Z)"])
        )
        risks = self._collect_bullets(
            self._find_first(text, [r"(?:risks|리스크)\s*:\s*([\s\S]+)$"])
        )
        if not initiatives:
            initiatives = self._collect_bullets(text)[:5]
        return Strategy(summary=summary, initiatives=initiatives[:5], risks=risks[:5])

    def _parse_critique(self, text: str) -> Critique:
        bullets = self._collect_bullets(text)
        weaknesses = bullets[:3]
        missing_assumptions = bullets[3:6]
        counterpoints = bullets[6:9]
        return Critique(
            weaknesses=weaknesses,
            missing_assumptions=missing_assumptions,
            counterpoints=counterpoints,
        )

    def _parse_revised_plan(self, text: str) -> RevisedPlan:
        summary = self._find_first(
            text,
            [
                r"(?:summary|요약|변경점)\s*:\s*(.+)",
                r"^(.+)",
            ],
        )
        next_actions = self._collect_bullets(text)[:5]
        return RevisedPlan(summary=summary, next_actions=next_actions)

    async def _emit(
        self, agent_name: str, role: str, round_name: str, content: str
    ) -> None:
        """메시지 이벤트 발생."""
        msg = DiscussionMessage(
            agent_name=agent_name,
            role=role,
            round_name=round_name,
            content=content,
        )
        self.discussion_log.append(msg)
        if self.on_message:
            await self.on_message(agent_name, role, round_name, content, True)

    async def _agent_respond(
        self, name: str, round_name: str, prompt: str
    ) -> str:
        """에이전트에게 응답 요청 + 이벤트 발생."""
        agent = self.agents[name]

        if self.config.orchestrator.enable_streaming and self.on_message:
            # 스트리밍 모드
            chunks: list[str] = []
            async for chunk in agent.respond_stream(prompt):
                chunks.append(chunk)
                await self.on_message(
                    agent.name, agent.role, round_name, chunk, False
                )
            full = "".join(chunks)
            # 완료 신호
            await self.on_message(agent.name, agent.role, round_name, "", True)
        else:
            full = await agent.respond(prompt)

        await self._emit(name, agent.role, round_name, full)
        return full

    async def _collect_research(
        self,
        topic: str,
        planning_brief: str,
    ) -> ResearchBundle:
        collector = self.research_collector or ResearchCollector(self.config)
        try:
            return await collector.collect(topic, planning_brief)
        except Exception:
            return ResearchBundle()

    async def run(
        self,
        topic: str,
        planning_brief: str = "",
        project_name: str = "",
    ) -> PlanningResult:
        """전체 기획 워크플로 실행."""
        self.result.project_name = project_name
        self.result.topic = topic
        self.result.planning_brief = planning_brief
        discussion_rounds = self.config.orchestrator.discussion_rounds
        critic_rounds = self.config.orchestrator.critic_rounds
        latest_research = ""
        latest_strategy = ""
        current_strategy = ""
        latest_critique = ""
        latest_revision = ""
        auto_research = await self._collect_research(topic, planning_brief)
        self.result.references = auto_research.references
        brief_block = ""
        if planning_brief.strip():
            brief_block = (
                "추가 기획 브리프:\n"
                f"{planning_brief.strip()}\n\n"
                "위 브리프의 제약조건, 목표, 우선순위를 반드시 반영하세요.\n\n"
            )
        research_block = auto_research.to_prompt_block()
        if research_block:
            await self._emit(
                "researcher",
                self.agents["researcher"].role,
                "Pre-Research - 자동 조사",
                research_block,
            )
            research_block = f"{research_block}\n\n"

        for round_num in range(1, discussion_rounds + 1):
            round_label = f"Round {round_num}/{discussion_rounds}"

            # 1. Manager: 주제 해석 및 세부 질문 생성
            manager_prompt = (
                f"주제: {topic}\n\n"
                f"{brief_block}"
                f"{research_block}"
                f"[{round_label}] 이 주제에 대해 팀이 조사하고 논의해야 할 "
                f"핵심 질문 3~5개를 생성해주세요. "
                f"각 질문은 구체적이고 실행 가능해야 합니다."
            )
            if round_num > 1:
                manager_prompt += (
                    "\n\n이전 라운드의 논의를 바탕으로 "
                    "더 깊이 파고들 질문을 생성해주세요."
                )
            manager_questions = await self._agent_respond(
                "manager", f"{round_label} - 질문 생성", manager_prompt
            )

            # 2. Researcher: 자료 조사
            research_prompt = (
                f"주제: {topic}\n\n"
                f"{brief_block}"
                f"{research_block}"
                f"팀장이 제시한 질문들:\n{manager_questions}\n\n"
                f"위 질문들에 대해 심층 조사를 수행하세요. "
                f"각 발견사항에 claim, evidence, source, confidence를 포함하세요."
            )
            latest_research = await self._agent_respond(
                "researcher", f"{round_label} - 자료 조사", research_prompt
            )

            # 3. Strategist: 초안 제안
            strategy_prompt = (
                f"주제: {topic}\n\n"
                f"{brief_block}"
                f"{research_block}"
                f"리서처의 조사 결과:\n{latest_research}\n\n"
                f"위 조사 결과를 바탕으로 전략적 기획안을 작성하세요. "
                f"summary, initiatives, risks를 포함하세요."
            )
            latest_strategy = await self._agent_respond(
                "strategist", f"{round_label} - 전략 수립", strategy_prompt
            )
            current_strategy = latest_strategy

            for critic_round_num in range(1, critic_rounds + 1):
                critique_label = f"{round_label} - 비평 {critic_round_num}/{critic_rounds}"
                revision_label = f"{round_label} - 수정안 {critic_round_num}/{critic_rounds}"

                critic_prompt = (
                    f"주제: {topic}\n\n"
                    f"{brief_block}"
                    f"{research_block}"
                    f"조사 결과:\n{latest_research}\n\n"
                    f"현재 전략안:\n{current_strategy}\n\n"
                )
                if latest_revision:
                    critic_prompt += f"직전 수정안:\n{latest_revision}\n\n"
                critic_prompt += (
                    "위 전략안의 약점, 누락된 가정, 반론을 제시하세요. "
                    "건설적인 비판과 구체적 근거를 포함하세요."
                )
                if critic_round_num > 1:
                    critic_prompt += (
                        "\n이전 비평에서 이미 지적한 내용을 반복하지 말고, "
                        "수정 후에도 남아 있는 문제나 새롭게 드러난 리스크에 집중하세요."
                    )
                latest_critique = await self._agent_respond(
                    "critic", critique_label, critic_prompt
                )

                revision_prompt = (
                    f"주제: {topic}\n\n"
                    f"{brief_block}"
                    f"{research_block}"
                    f"비평가의 피드백:\n{latest_critique}\n\n"
                    f"현재 전략안:\n{current_strategy}\n\n"
                )
                if latest_revision:
                    revision_prompt += f"직전 수정안:\n{latest_revision}\n\n"
                revision_prompt += (
                    "피드백을 반영하여 수정된 전략안을 제시하세요. "
                    "변경점을 명확히 표시하세요."
                )
                latest_revision = await self._agent_respond(
                    "strategist", revision_label, revision_prompt
                )
                current_strategy = latest_revision

        # 6. Synthesizer: 최종 결과물 작성
        all_discussion = "\n\n---\n\n".join(
            f"[{m.round_name}] {m.agent_name} ({m.role}):\n{m.content}"
            for m in self.discussion_log
        )
        synthesis_prompt = (
            f"주제: {topic}\n\n"
            f"{brief_block}"
            f"{research_block}"
            f"전체 토론 내용:\n{all_discussion}\n\n"
            f"위 토론을 종합하여 최종 기획 보고서를 Markdown 형식으로 작성하세요.\n"
            f"구조: 1) 요약 2) 조사 결과 3) 전략 4) 리스크 분석 5) 실행 계획"
        )
        synthesis_result = await self._agent_respond(
            "synthesizer", "최종 정리", synthesis_prompt
        )

        # 7. Manager: Executive Summary
        exec_prompt = (
            f"주제: {topic}\n\n"
            f"{brief_block}"
            f"{research_block}"
            f"최종 보고서:\n{synthesis_result}\n\n"
            f"위 보고서를 바탕으로 경영진을 위한 Executive Summary를 작성하세요.\n"
            f"핵심 결론, 추천 액션 3~5개, 예상 리스크를 간결하게 포함하세요."
        )
        exec_summary = await self._agent_respond(
            "manager", "Executive Summary", exec_prompt
        )

        # 결과 조합
        self.result.research_findings = self._parse_research_findings(latest_research)
        self.result.strategy = self._parse_strategy(latest_strategy)
        self.result.critique = self._parse_critique(latest_critique)
        self.result.revised_plan = self._parse_revised_plan(latest_revision)
        self.result.final_report = synthesis_result
        self.result.executive_summary = exec_summary
        self.result.discussion_log = self.discussion_log

        return self.result

    def get_full_markdown(self) -> str:
        """전체 토론 내용을 마크다운으로 반환."""
        lines = [f"# 기획 보고서: {self.result.topic}\n"]

        if self.result.executive_summary:
            lines.append("## Executive Summary\n")
            lines.append(self.result.executive_summary)
            lines.append("")

        if self.result.final_report:
            lines.append("## Final Report\n")
            lines.append(self.result.final_report)
            lines.append("")

        if self.result.research_findings:
            lines.append("## Structured Snapshot\n")
            lines.append("### Research Findings")
            for finding in self.result.research_findings:
                lines.append(f"- {finding.claim}")
            if self.result.strategy.summary:
                lines.append("\n### Strategy Summary")
                lines.append(self.result.strategy.summary)
            if self.result.revised_plan.next_actions:
                lines.append("\n### Next Actions")
                for action in self.result.revised_plan.next_actions:
                    lines.append(f"- {action}")
            lines.append("")

        if self.result.references:
            lines.append("## References\n")
            for ref in self.result.references:
                lines.append(
                    f"- {ref.title} | {ref.source_type} | {ref.publisher} | {ref.url}"
                )
            lines.append("")

        lines.append("## Discussion Log\n")

        for msg in self.discussion_log:
            lines.append(f"### [{msg.round_name}] {msg.agent_name} ({msg.role})\n")
            lines.append(msg.content)
            lines.append("\n---\n")
        return "\n".join(lines)

    def get_json_result(self) -> str:
        """결과를 JSON 문자열로 반환."""
        return self.result.model_dump_json(indent=2, ensure_ascii=False)
