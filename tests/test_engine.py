"""오케스트레이션 엔진 테스트."""

from __future__ import annotations

import pytest

from app.orchestration.engine import OrchestrationEngine
from app.schemas.config import AppConfig
from app.schemas.research import ResearchBundle
from app.schemas.output import ReferenceSource


class StubAgent:
    def __init__(self, name: str, role: str, replies: list[str]) -> None:
        self.name = name
        self.role = role
        self._replies = iter(replies)

    async def respond(self, prompt: str) -> str:
        return next(self._replies)


class StubResearchCollector:
    async def collect(self, topic: str, planning_brief: str = "") -> ResearchBundle:
        return ResearchBundle(
            market_summary="시장 조사 후보 1건:\n- 산업 보고서 A",
            paper_summary="논문 조사 후보 1건:\n- 학술 논문 B",
            references=[
                ReferenceSource(
                    title="산업 보고서 A",
                    url="https://example.com/report",
                    source_type="market_web",
                    publisher="example.com",
                ),
                ReferenceSource(
                    title="학술 논문 B",
                    url="https://doi.org/10.1000/test",
                    source_type="paper",
                    publisher="Test Publisher",
                ),
            ],
        )


@pytest.mark.asyncio
async def test_engine_populates_structured_result() -> None:
    config = AppConfig.default()
    config.orchestrator.enable_streaming = False
    config.orchestrator.discussion_rounds = 1
    config.orchestrator.critic_rounds = 2

    agents = {
        "manager": StubAgent("manager", "Manager", [
            "1. TAM은 얼마나 큰가?\n2. 핵심 고객 세그먼트는 누구인가?",
            "핵심 결론: B2B SaaS 파일럿부터 시작.\n- 3개월 내 인터뷰 20건\n- 유료 전환 실험 진행",
        ]),
        "researcher": StubAgent("researcher", "Researcher", [
            "Claim: 국내 SaaS 도입은 중견기업 중심으로 증가 중\n"
            "Evidence: - 업무 자동화 수요 증가\n- 클라우드 전환 예산 확대\n"
            "Source: 산업 보고서 A\n"
            "Confidence: 0.82"
        ]),
        "strategist": StubAgent("strategist", "Strategist", [
            "Summary: 중견기업 대상 워크플로 자동화 SaaS로 진입한다.\n"
            "Initiatives:\n- 파일럿 고객 5곳 확보\n- 파트너 채널 구축\n"
            "Risks:\n- 긴 의사결정 주기\n- 높은 전환 비용",
            "Summary: 파일럿 성공사례 확보를 최우선으로 수정한다.\n"
            "- 온보딩 패키지 제공\n- 6주 PoC 상품 출시\n- 업종별 사례집 제작",
            "Summary: SMB 검증까지 포함한 단계적 확장안으로 보완한다.\n"
            "- SMB 인터뷰 트랙 추가\n- 가격 실험 설계\n- 경쟁사 가격표 비교표 반영",
        ]),
        "critic": StubAgent("critic", "Critic", [
            "- SMB 세그먼트 검토가 부족함\n- CAC 가정이 낙관적임\n- 경쟁사 가격 정책 비교가 없음",
            "- 수정안에도 SMB 검증 일정이 없음\n- 가격 실험 설계가 아직 추상적임\n- 경쟁사 비교 기준이 불명확함",
        ]),
        "synthesizer": StubAgent("synthesizer", "Synthesizer", [
            "# 최종 보고서\n\n## 요약\n중견기업 파일럿 중심으로 진입한다."
        ]),
    }

    engine = OrchestrationEngine(agents, config, research_collector=StubResearchCollector())
    result = await engine.run("한국 SaaS 시장 진출 전략", project_name="saas-q3")

    assert result.research_findings
    assert result.project_name == "saas-q3"
    assert len(result.references) == 2
    assert result.research_findings[0].claim == "국내 SaaS 도입은 중견기업 중심으로 증가 중"
    assert result.research_findings[0].source == "산업 보고서 A"
    assert result.strategy.summary == "중견기업 대상 워크플로 자동화 SaaS로 진입한다."
    assert "파일럿 고객 5곳 확보" in result.strategy.initiatives
    assert "수정안에도 SMB 검증 일정이 없음" in result.critique.weaknesses
    assert result.revised_plan.summary == "SMB 검증까지 포함한 단계적 확장안으로 보완한다."
    assert result.final_report.startswith("# 최종 보고서")
    assert result.executive_summary.startswith("핵심 결론:")

    markdown = engine.get_full_markdown()
    assert "## Final Report" in markdown
    assert "## Structured Snapshot" in markdown
    assert "## References" in markdown
    assert "Round 1/1 - 비평 2/2" in markdown
