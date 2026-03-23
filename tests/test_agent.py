"""Agent 관련 테스트."""

import pytest
from unittest.mock import AsyncMock

from app.agents.base_agent import Agent
from app.schemas.config import AgentConfig, ProviderType


@pytest.fixture
def mock_client():
    client = AsyncMock()
    client.generate = AsyncMock(return_value="테스트 응답입니다.")
    return client


@pytest.fixture
def agent(mock_client):
    config = AgentConfig(
        provider=ProviderType.OPENAI,
        model="gpt-4o",
    )
    return Agent(
        name="test_agent",
        role="테스터",
        config=config,
        client=mock_client,
    )


@pytest.mark.asyncio
async def test_agent_respond(agent, mock_client):
    response = await agent.respond("안녕하세요")
    assert response == "테스트 응답입니다."
    mock_client.generate.assert_called_once()


@pytest.mark.asyncio
async def test_agent_conversation_history(agent):
    await agent.respond("첫 번째 메시지")
    assert len(agent.conversation_history) == 2  # user + assistant

    await agent.respond("두 번째 메시지")
    assert len(agent.conversation_history) == 4


@pytest.mark.asyncio
async def test_agent_reset_history(agent):
    await agent.respond("메시지")
    assert len(agent.conversation_history) == 2

    agent.reset_history()
    assert len(agent.conversation_history) == 0
