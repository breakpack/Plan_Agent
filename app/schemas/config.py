"""설정 관련 Pydantic 모델."""

from __future__ import annotations

from enum import Enum
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field
from app.utils.file_saver import default_output_dir


class ProviderType(str, Enum):
    OPENAI = "openai"
    ANTHROPIC = "anthropic"
    GEMINI = "gemini"
    OPENROUTER = "openrouter"
    OLLAMA = "ollama"
    LMSTUDIO = "lmstudio"
    VLLM = "vllm"


class ProviderConfig(BaseModel):
    """개별 provider 연결 설정."""

    api_key: str = ""
    base_url: str = ""
    timeout: int = 120
    max_retries: int = 3


class AgentConfig(BaseModel):
    """개별 에이전트 설정."""

    provider: ProviderType = ProviderType.OPENAI
    model: str = "gpt-4o"
    temperature: float = 0.7
    max_tokens: int = 4096
    system_prompt_file: str = ""
    enabled: bool = True


class OrchestratorConfig(BaseModel):
    """오케스트레이션 설정."""

    discussion_rounds: int = Field(default=1, ge=1, le=5)
    critic_rounds: int = Field(default=1, ge=1, le=5)
    enable_streaming: bool = True
    save_logs: bool = True
    output_dir: str = Field(default_factory=default_output_dir)
    log_dir: str = "logs"


class ResearchConfig(BaseModel):
    enable_market_search: bool = True
    enable_paper_search: bool = True
    max_web_results: int = 5
    max_paper_results: int = 5


class AppConfig(BaseModel):
    """전체 애플리케이션 설정."""

    providers: dict[ProviderType, ProviderConfig] = Field(default_factory=dict)
    agents: dict[str, AgentConfig] = Field(default_factory=dict)
    orchestrator: OrchestratorConfig = Field(default_factory=OrchestratorConfig)
    research: ResearchConfig = Field(default_factory=ResearchConfig)

    @classmethod
    def default(cls) -> AppConfig:
        """기본 설정 생성."""
        return cls(
            providers={
                ProviderType.OPENAI: ProviderConfig(),
                ProviderType.ANTHROPIC: ProviderConfig(),
                ProviderType.OLLAMA: ProviderConfig(base_url="http://localhost:11434"),
                ProviderType.LMSTUDIO: ProviderConfig(base_url="http://localhost:1234"),
            },
            agents={
                "manager": AgentConfig(
                    provider=ProviderType.OPENAI,
                    model="gpt-4o",
                    system_prompt_file="prompts/manager.txt",
                ),
                "researcher": AgentConfig(
                    provider=ProviderType.OPENAI,
                    model="gpt-4o",
                    system_prompt_file="prompts/researcher.txt",
                ),
                "strategist": AgentConfig(
                    provider=ProviderType.OPENAI,
                    model="gpt-4o",
                    system_prompt_file="prompts/strategist.txt",
                ),
                "critic": AgentConfig(
                    provider=ProviderType.OPENAI,
                    model="gpt-4o",
                    system_prompt_file="prompts/critic.txt",
                ),
                "synthesizer": AgentConfig(
                    provider=ProviderType.OPENAI,
                    model="gpt-4o",
                    system_prompt_file="prompts/synthesizer.txt",
                ),
            },
        )
