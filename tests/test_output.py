"""출력 스키마 테스트."""

import json
from app.schemas.output import PlanningResult, DiscussionMessage, ResearchFinding


def test_planning_result_json():
    result = PlanningResult(
        topic="테스트 주제",
        executive_summary="테스트 요약",
    )
    data = json.loads(result.model_dump_json())
    assert data["topic"] == "테스트 주제"
    assert data["executive_summary"] == "테스트 요약"
    assert isinstance(data["research_findings"], list)


def test_discussion_message():
    msg = DiscussionMessage(
        agent_name="researcher",
        role="리서처",
        round_name="Round 1",
        content="조사 결과입니다.",
    )
    assert msg.agent_name == "researcher"
    assert msg.content == "조사 결과입니다."
