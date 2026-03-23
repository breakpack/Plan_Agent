"""Provider Registry - provider 타입에 따라 클라이언트를 생성."""

from __future__ import annotations

from typing import Type

from app.providers.base import BaseLLMClient
from app.providers.openai_provider import OpenAIClient
from app.providers.anthropic_provider import AnthropicClient
from app.providers.gemini_provider import GeminiClient
from app.providers.openrouter_provider import OpenRouterClient
from app.providers.ollama_provider import OllamaClient
from app.providers.lmstudio_provider import LMStudioClient
from app.providers.vllm_provider import VLLMClient
from app.schemas.config import ProviderConfig, ProviderType


_REGISTRY: dict[ProviderType, Type[BaseLLMClient]] = {
    ProviderType.OPENAI: OpenAIClient,
    ProviderType.ANTHROPIC: AnthropicClient,
    ProviderType.GEMINI: GeminiClient,
    ProviderType.OPENROUTER: OpenRouterClient,
    ProviderType.OLLAMA: OllamaClient,
    ProviderType.LMSTUDIO: LMStudioClient,
    ProviderType.VLLM: VLLMClient,
}


def create_client(
    provider_type: ProviderType,
    provider_config: ProviderConfig,
    model: str,
) -> BaseLLMClient:
    """Provider 타입에 맞는 LLM 클라이언트를 생성."""
    cls = _REGISTRY.get(provider_type)
    if cls is None:
        raise ValueError(f"지원하지 않는 provider: {provider_type}")
    return cls(provider_config, model)


def get_supported_providers() -> list[str]:
    """지원하는 provider 목록 반환."""
    return [p.value for p in _REGISTRY]
