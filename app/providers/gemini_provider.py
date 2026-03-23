"""Google Gemini provider 어댑터."""

from __future__ import annotations

from typing import AsyncIterator

import google.generativeai as genai

from app.providers.base import BaseLLMClient
from app.schemas.config import ProviderConfig


class GeminiClient(BaseLLMClient):
    """Google Gemini API 클라이언트."""

    def __init__(self, config: ProviderConfig, model: str) -> None:
        super().__init__(config, model)
        genai.configure(api_key=config.api_key)
        self.gen_model = genai.GenerativeModel(model)

    def _to_gemini_messages(
        self, messages: list[dict[str, str]]
    ) -> tuple[str | None, list[dict]]:
        """OpenAI 형식 메시지를 Gemini 형식으로 변환."""
        system_instruction = None
        history = []
        for msg in messages:
            if msg["role"] == "system":
                system_instruction = msg["content"]
            elif msg["role"] == "user":
                history.append({"role": "user", "parts": [msg["content"]]})
            elif msg["role"] == "assistant":
                history.append({"role": "model", "parts": [msg["content"]]})
        return system_instruction, history

    async def generate(
        self,
        messages: list[dict[str, str]],
        temperature: float = 0.7,
        max_tokens: int = 4096,
    ) -> str:
        system_instruction, history = self._to_gemini_messages(messages)
        if system_instruction:
            self.gen_model = genai.GenerativeModel(
                self.model, system_instruction=system_instruction
            )
        # 마지막 user 메시지를 추출
        last_msg = history[-1]["parts"][0] if history else ""
        chat_history = history[:-1] if len(history) > 1 else []
        chat = self.gen_model.start_chat(history=chat_history)
        response = await chat.send_message_async(
            last_msg,
            generation_config=genai.types.GenerationConfig(
                temperature=temperature,
                max_output_tokens=max_tokens,
            ),
        )
        return response.text or ""

    async def stream(
        self,
        messages: list[dict[str, str]],
        temperature: float = 0.7,
        max_tokens: int = 4096,
    ) -> AsyncIterator[str]:
        system_instruction, history = self._to_gemini_messages(messages)
        if system_instruction:
            self.gen_model = genai.GenerativeModel(
                self.model, system_instruction=system_instruction
            )
        last_msg = history[-1]["parts"][0] if history else ""
        chat_history = history[:-1] if len(history) > 1 else []
        chat = self.gen_model.start_chat(history=chat_history)
        response = await chat.send_message_async(
            last_msg,
            generation_config=genai.types.GenerationConfig(
                temperature=temperature,
                max_output_tokens=max_tokens,
            ),
            stream=True,
        )
        async for chunk in response:
            if chunk.text:
                yield chunk.text

    async def health_check(self) -> bool:
        try:
            model = genai.GenerativeModel(self.model)
            response = await model.generate_content_async("ping")
            return bool(response.text)
        except Exception:
            return False
