"""Ollama provider 어댑터 (OpenAI-compatible endpoint)."""

from __future__ import annotations

from typing import AsyncIterator

from openai import AsyncOpenAI

from app.providers.base import BaseLLMClient
from app.schemas.config import ProviderConfig

OLLAMA_DEFAULT_URL = "http://localhost:11434/v1"


class OllamaClient(BaseLLMClient):
    """Ollama 로컬 LLM 클라이언트."""

    def __init__(self, config: ProviderConfig, model: str) -> None:
        super().__init__(config, model)
        base = config.base_url or "http://localhost:11434"
        if not base.endswith("/v1"):
            base = f"{base}/v1"
        self.client = AsyncOpenAI(
            api_key="ollama",  # Ollama는 키 불필요, 더미값
            base_url=base,
            timeout=config.timeout,
        )

    async def generate(
        self,
        messages: list[dict[str, str]],
        temperature: float = 0.7,
        max_tokens: int = 4096,
    ) -> str:
        response = await self.client.chat.completions.create(
            model=self.model,
            messages=messages,  # type: ignore[arg-type]
            temperature=temperature,
            max_tokens=max_tokens,
        )
        return response.choices[0].message.content or ""

    async def stream(
        self,
        messages: list[dict[str, str]],
        temperature: float = 0.7,
        max_tokens: int = 4096,
    ) -> AsyncIterator[str]:
        response = await self.client.chat.completions.create(
            model=self.model,
            messages=messages,  # type: ignore[arg-type]
            temperature=temperature,
            max_tokens=max_tokens,
            stream=True,
        )
        async for chunk in response:
            if chunk.choices and chunk.choices[0].delta.content:
                yield chunk.choices[0].delta.content

    async def health_check(self) -> bool:
        try:
            await self.client.models.list()
            return True
        except Exception:
            return False
