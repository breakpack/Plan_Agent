"""Anthropic provider 어댑터."""

from __future__ import annotations

from typing import AsyncIterator

import anthropic

from app.providers.base import BaseLLMClient
from app.schemas.config import ProviderConfig


class AnthropicClient(BaseLLMClient):
    """Anthropic Claude API 클라이언트."""

    def __init__(self, config: ProviderConfig, model: str) -> None:
        super().__init__(config, model)
        self.client = anthropic.AsyncAnthropic(
            api_key=config.api_key,
            timeout=config.timeout,
        )

    def _extract_system(
        self, messages: list[dict[str, str]]
    ) -> tuple[str, list[dict[str, str]]]:
        """Anthropic은 system을 별도 파라미터로 전달해야 함."""
        system = ""
        user_messages = []
        for msg in messages:
            if msg["role"] == "system":
                system = msg["content"]
            else:
                user_messages.append(msg)
        return system, user_messages

    async def generate(
        self,
        messages: list[dict[str, str]],
        temperature: float = 0.7,
        max_tokens: int = 4096,
    ) -> str:
        system, user_messages = self._extract_system(messages)
        response = await self.client.messages.create(
            model=self.model,
            system=system,
            messages=user_messages,  # type: ignore[arg-type]
            temperature=temperature,
            max_tokens=max_tokens,
        )
        return response.content[0].text if response.content else ""

    async def stream(
        self,
        messages: list[dict[str, str]],
        temperature: float = 0.7,
        max_tokens: int = 4096,
    ) -> AsyncIterator[str]:
        system, user_messages = self._extract_system(messages)
        async with self.client.messages.stream(
            model=self.model,
            system=system,
            messages=user_messages,  # type: ignore[arg-type]
            temperature=temperature,
            max_tokens=max_tokens,
        ) as stream:
            async for text in stream.text_stream:
                yield text

    async def health_check(self) -> bool:
        try:
            await self.client.messages.create(
                model=self.model,
                messages=[{"role": "user", "content": "ping"}],
                max_tokens=5,
            )
            return True
        except Exception:
            return False
