"""Provider Registry 테스트."""

import pytest
from app.providers.registry import create_client, get_supported_providers
from app.providers.base import BaseLLMClient
from app.schemas.config import ProviderConfig, ProviderType


def test_get_supported_providers():
    providers = get_supported_providers()
    assert "openai" in providers
    assert "anthropic" in providers
    assert "ollama" in providers
    assert len(providers) == 7


def test_create_openai_client():
    config = ProviderConfig(api_key="test-key")
    client = create_client(ProviderType.OPENAI, config, "gpt-4o")
    assert isinstance(client, BaseLLMClient)
    assert client.model == "gpt-4o"


def test_create_ollama_client():
    config = ProviderConfig(base_url="http://localhost:11434")
    client = create_client(ProviderType.OLLAMA, config, "qwen2.5:14b")
    assert isinstance(client, BaseLLMClient)
    assert client.model == "qwen2.5:14b"


def test_create_invalid_provider():
    with pytest.raises(ValueError, match="지원하지 않는 provider"):
        create_client("invalid", ProviderConfig(), "model")  # type: ignore
