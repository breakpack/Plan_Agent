"""vLLM (OpenAI-compatible) provider 어댑터."""

from __future__ import annotations

from typing import AsyncIterator

from openai import AsyncOpenAI

from app.providers.base import BaseLLMClient
from app.schemas.config import ProviderConfig


class VLLMClient(BaseLLMClient):
    """vLLM OpenAI-compatible 클라이언트."""

    def __init__(self, config: ProviderConfig, model: str) -> None:
        super().__init__(config, model)
        base = config.base_url or "http://localhost:8000"
        if not base.endswith("/v1"):
            base = f"{base}/v1"
        self.client = AsyncOpenAI(
            api_key=config.api_key or "EMPTY",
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
