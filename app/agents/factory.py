"""Agent Factory - 설정에서 에이전트 인스턴스를 생성."""

from __future__ import annotations

from app.agents.base_agent import Agent
from app.providers.registry import create_client
from app.schemas.config import AppConfig, ProviderConfig, ProviderType

# 에이전트별 메타데이터
AGENT_META: dict[str, dict[str, str]] = {
    "manager": {
        "role": "팀장 (Manager)",
        "emoji": "👔",
        "color": "bold blue",
    },
    "researcher": {
        "role": "리서처 (Researcher)",
        "emoji": "🔍",
        "color": "green",
    },
    "strategist": {
        "role": "전략가 (Strategist)",
        "emoji": "🎯",
        "color": "yellow",
    },
    "critic": {
        "role": "비평가 (Critic)",
        "emoji": "⚡",
        "color": "red",
    },
    "synthesizer": {
        "role": "정리자 (Synthesizer)",
        "emoji": "📝",
        "color": "magenta",
    },
}


def create_agent(name: str, app_config: AppConfig) -> Agent:
    """설정 기반으로 에이전트 인스턴스 생성."""
    agent_cfg = app_config.agents.get(name)
    if agent_cfg is None:
        raise ValueError(f"에이전트 '{name}' 설정을 찾을 수 없습니다.")
    if not agent_cfg.enabled:
        raise ValueError(f"에이전트 '{name}'이 비활성화되어 있습니다.")

    # Provider 설정 가져오기
    provider_cfg = app_config.providers.get(
        agent_cfg.provider, ProviderConfig()
    )

    client = create_client(agent_cfg.provider, provider_cfg, agent_cfg.model)
    meta = AGENT_META.get(name, {"role": name, "emoji": "🤖", "color": "white"})

    return Agent(
        name=name,
        role=meta["role"],
        config=agent_cfg,
        client=client,
        emoji=meta["emoji"],
        color=meta["color"],
    )


def create_all_agents(app_config: AppConfig) -> dict[str, Agent]:
    """모든 활성 에이전트를 생성."""
    agents: dict[str, Agent] = {}
    for name, cfg in app_config.agents.items():
        if cfg.enabled:
            agents[name] = create_agent(name, app_config)
    return agents
