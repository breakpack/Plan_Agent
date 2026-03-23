"""LLM Provider 공통 인터페이스."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import AsyncIterator

from app.schemas.config import ProviderConfig


class BaseLLMClient(ABC):
    """모든 LLM provider가 구현해야 하는 인터페이스."""

    def __init__(self, config: ProviderConfig, model: str) -> None:
        self.config = config
        self.model = model

    @abstractmethod
    async def generate(
        self,
        messages: list[dict[str, str]],
        temperature: float = 0.7,
        max_tokens: int = 4096,
    ) -> str:
        """동기 텍스트 생성."""
        ...

    @abstractmethod
    async def stream(
        self,
        messages: list[dict[str, str]],
        temperature: float = 0.7,
        max_tokens: int = 4096,
    ) -> AsyncIterator[str]:
        """스트리밍 텍스트 생성."""
        ...

    @abstractmethod
    async def health_check(self) -> bool:
        """연결 상태 확인."""
        ...

    def _build_messages(
        self, system_prompt: str, messages: list[dict[str, str]]
    ) -> list[dict[str, str]]:
        """시스템 프롬프트를 메시지 앞에 추가."""
        if system_prompt:
            return [{"role": "system", "content": system_prompt}, *messages]
        return messages
