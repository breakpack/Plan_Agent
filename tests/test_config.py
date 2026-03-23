"""설정 관련 테스트."""

import pytest
from app.config.loader import load_config
from app.schemas.config import AgentConfig, AppConfig, ProviderConfig, ProviderType
from app.utils.file_saver import default_output_dir


def test_default_config():
    config = AppConfig.default()
    assert "manager" in config.agents
    assert "researcher" in config.agents
    assert "strategist" in config.agents
    assert "critic" in config.agents
    assert "synthesizer" in config.agents
    assert len(config.agents) == 5
    assert config.orchestrator.critic_rounds == 1
    assert config.orchestrator.output_dir == default_output_dir()


def test_agent_config_defaults():
    cfg = AgentConfig()
    assert cfg.provider == ProviderType.OPENAI
    assert cfg.temperature == 0.7
    assert cfg.enabled is True


def test_provider_config_defaults():
    cfg = ProviderConfig()
    assert cfg.api_key == ""
    assert cfg.timeout == 120
    assert cfg.max_retries == 3


def test_provider_type_values():
    assert ProviderType.OPENAI.value == "openai"
    assert ProviderType.OLLAMA.value == "ollama"
    assert ProviderType.VLLM.value == "vllm"


def test_load_config_ignores_placeholder_env_api_keys(monkeypatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "sk-your-openai-key")
    monkeypatch.delenv("OPENAI_BASE_URL", raising=False)

    config = load_config("config/settings.yaml")

    assert config.providers[ProviderType.OPENAI].api_key == ""
