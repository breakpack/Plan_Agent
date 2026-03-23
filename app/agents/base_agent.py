"""에이전트 기본 클래스."""

from __future__ import annotations

from pathlib import Path
from typing import AsyncIterator

from app.providers.base import BaseLLMClient
from app.schemas.config import AgentConfig


class Agent:
    """단일 AI 에이전트. 역할, 모델, 프롬프트를 캡슐화."""

    def __init__(
        self,
        name: str,
        role: str,
        config: AgentConfig,
        client: BaseLLMClient,
        emoji: str = "🤖",
        color: str = "white",
    ) -> None:
        self.name = name
        self.role = role
        self.config = config
        self.client = client
        self.emoji = emoji
        self.color = color
        self.system_prompt = self._load_system_prompt()
        self.conversation_history: list[dict[str, str]] = []

    def _load_system_prompt(self) -> str:
        """시스템 프롬프트 파일 로드."""
        if not self.config.system_prompt_file:
            return ""
        path = Path(self.config.system_prompt_file)
        if path.exists():
            return path.read_text(encoding="utf-8").strip()
        # app 디렉토리 기준으로도 탐색
        alt = Path("app") / self.config.system_prompt_file
        if alt.exists():
            return alt.read_text(encoding="utf-8").strip()
        return ""

    def _build_messages(self, user_message: str) -> list[dict[str, str]]:
        """시스템 프롬프트 + 대화 이력 + 새 메시지 조합."""
        messages: list[dict[str, str]] = []
        if self.system_prompt:
            messages.append({"role": "system", "content": self.system_prompt})
        messages.extend(self.conversation_history)
        messages.append({"role": "user", "content": user_message})
        return messages

    async def respond(self, user_message: str) -> str:
        """메시지에 대해 응답 생성."""
        messages = self._build_messages(user_message)
        response = await self.client.generate(
            messages=messages,
            temperature=self.config.temperature,
            max_tokens=self.config.max_tokens,
        )
        # 대화 이력 저장
        self.conversation_history.append({"role": "user", "content": user_message})
        self.conversation_history.append({"role": "assistant", "content": response})
        return response

    async def respond_stream(self, user_message: str) -> AsyncIterator[str]:
        """스트리밍으로 응답 생성."""
        messages = self._build_messages(user_message)
        full_response = ""
        async for chunk in self.client.stream(
            messages=messages,
            temperature=self.config.temperature,
            max_tokens=self.config.max_tokens,
        ):
            full_response += chunk
            yield chunk
        self.conversation_history.append({"role": "user", "content": user_message})
        self.conversation_history.append({"role": "assistant", "content": full_response})

    def reset_history(self) -> None:
        """대화 이력 초기화."""
        self.conversation_history.clear()
