"""CLI 오버라이드 테스트."""

from app.config.loader import apply_overrides, apply_runtime_config_text
from app.schemas.config import AppConfig, ProviderType


def test_apply_provider_override():
    config = AppConfig.default()
    config = apply_overrides(config, ["agents.critic.provider=ollama"])
    assert config.agents["critic"].provider == ProviderType.OLLAMA


def test_apply_model_override():
    config = AppConfig.default()
    config = apply_overrides(config, ["agents.critic.model=qwen2.5:14b"])
    assert config.agents["critic"].model == "qwen2.5:14b"


def test_apply_multiple_overrides():
    config = AppConfig.default()
    config = apply_overrides(config, [
        "agents.critic.provider=ollama",
        "agents.critic.model=qwen2.5:14b",
        "orchestrator.discussion_rounds=3",
        "orchestrator.critic_rounds=2",
    ])
    assert config.agents["critic"].provider == ProviderType.OLLAMA
    assert config.agents["critic"].model == "qwen2.5:14b"
    assert config.orchestrator.discussion_rounds == 3
    assert config.orchestrator.critic_rounds == 2


def test_apply_invalid_override():
    config = AppConfig.default()
    # 잘못된 형식은 무시됨
    config = apply_overrides(config, ["invalid_key"])
    assert config.agents["manager"].provider == ProviderType.OPENAI


def test_apply_runtime_config_text():
    config = AppConfig.default()
    config = apply_runtime_config_text(
        config,
        """
agents:
  manager:
    model: gpt-4.1
providers:
  openai:
    api_key: test-openai-key
        """,
    )
    assert config.agents["manager"].model == "gpt-4.1"
    assert config.providers[ProviderType.OPENAI].api_key == "test-openai-key"


def test_apply_runtime_config_text_allows_blank_provider_fields():
    config = AppConfig.default()
    config = apply_runtime_config_text(
        config,
        """
providers:
  openai:
    api_key:
    base_url:
        """,
    )
    assert config.providers[ProviderType.OPENAI].api_key == ""
    assert config.providers[ProviderType.OPENAI].base_url == ""
