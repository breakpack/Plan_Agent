"""커스텀 위젯 - 말풍선, 에이전트 카드 등."""

from __future__ import annotations

from textual.app import ComposeResult
from textual.containers import Vertical
from textual.reactive import reactive
from textual.widget import Widget
from textual.widgets import Static, Label


# 에이전트 표시 정보
AGENT_STYLES = {
    "manager": {"emoji": "👔", "label": "팀장 (Manager)", "color": "dodgerblue", "css_class": "manager"},
    "researcher": {"emoji": "🔍", "label": "리서처 (Researcher)", "color": "green", "css_class": "researcher"},
    "strategist": {"emoji": "🎯", "label": "전략가 (Strategist)", "color": "gold", "css_class": "strategist"},
    "critic": {"emoji": "⚡", "label": "비평가 (Critic)", "color": "red", "css_class": "critic"},
    "synthesizer": {"emoji": "📝", "label": "정리자 (Synthesizer)", "color": "magenta", "css_class": "synthesizer"},
}


class AgentCard(Static):
    """사이드바에 표시되는 에이전트 카드."""

    is_speaking = reactive(False)
    is_done = reactive(False)

    def __init__(self, agent_name: str, model_info: str = "", **kwargs) -> None:
        super().__init__(**kwargs)
        self.agent_name = agent_name
        self.model_info = model_info
        style = AGENT_STYLES.get(agent_name, {"emoji": "🤖", "label": agent_name, "css_class": "default"})
        self.agent_emoji = style["emoji"]
        self.agent_label = style["label"]
        self.add_class("agent-card")

    def compose(self) -> ComposeResult:
        yield Label(f"{self.agent_emoji} {self.agent_label}")

    def on_mount(self) -> None:
        self._refresh_display()

    def watch_is_speaking(self, value: bool) -> None:
        if value:
            self.add_class("speaking")
            self.remove_class("done")
        else:
            self.remove_class("speaking")
        self._refresh_display()

    def watch_is_done(self, value: bool) -> None:
        if value:
            self.add_class("done")
            self.remove_class("speaking")
        self._refresh_display()

    def _refresh_display(self) -> None:
        status = ""
        if self.is_speaking:
            status = " 💬"
        elif self.is_done:
            status = " ✅"
        try:
            label = self.query_one(Label)
            label.update(f"{self.agent_emoji} {self.agent_label}{status}")
        except Exception:
            pass


class SpeechBubble(Static):
    """토론 내 말풍선 위젯."""

    def __init__(
        self,
        agent_name: str,
        round_name: str,
        content: str,
        **kwargs,
    ) -> None:
        super().__init__(**kwargs)
        self.agent_name = agent_name
        self.round_name = round_name
        self.content_text = content
        style = AGENT_STYLES.get(agent_name, {"emoji": "🤖", "label": agent_name, "css_class": "default"})
        self.add_class("speech-bubble")
        self.add_class(style["css_class"])

    def compose(self) -> ComposeResult:
        style = AGENT_STYLES.get(self.agent_name, {"emoji": "🤖", "label": self.agent_name, "color": "white"})
        header_text = f"{style['emoji']} {style['label']}  [{self.round_name}]"
        yield Label(header_text, classes="bubble-header")

        # 긴 내용은 잘라서 표시
        display_text = self.content_text
        if len(display_text) > 1500:
            display_text = display_text[:1500] + "\n\n... (전체 내용은 Export 참조)"
        yield Label(display_text, classes="bubble-content")


class StreamingBubble(Static):
    """스트리밍 중인 말풍선 (실시간 업데이트)."""

    def __init__(self, agent_name: str, round_name: str, **kwargs) -> None:
        super().__init__(**kwargs)
        self.agent_name = agent_name
        self.round_name = round_name
        self._chunks: list[str] = []
        style = AGENT_STYLES.get(agent_name, {"emoji": "🤖", "label": agent_name, "css_class": "default"})
        self.add_class("speech-bubble")
        self.add_class(style["css_class"])

    def compose(self) -> ComposeResult:
        style = AGENT_STYLES.get(self.agent_name, {"emoji": "🤖", "label": self.agent_name})
        header_text = f"{style['emoji']} {style['label']}  [{self.round_name}]  ✍️ 작성 중..."
        yield Label(header_text, classes="bubble-header", id="stream-header")
        yield Label("", classes="bubble-content", id="stream-content")

    def append_chunk(self, chunk: str) -> None:
        """스트리밍 텍스트 추가."""
        self._chunks.append(chunk)
        try:
            content_label = self.query_one("#stream-content", Label)
            full = "".join(self._chunks)
            # 표시 길이 제한
            if len(full) > 1500:
                display = full[:1500] + "\n\n... (스트리밍 중...)"
            else:
                display = full
            content_label.update(display)
        except Exception:
            pass

    def finalize(self) -> None:
        """스트리밍 완료."""
        try:
            style = AGENT_STYLES.get(self.agent_name, {"emoji": "🤖", "label": self.agent_name})
            header = self.query_one("#stream-header", Label)
            header.update(f"{style['emoji']} {style['label']}  [{self.round_name}]")
        except Exception:
            pass

    def get_full_text(self) -> str:
        return "".join(self._chunks)


class RoundBanner(Static):
    """라운드 구분 배너."""

    def __init__(self, round_name: str, **kwargs) -> None:
        super().__init__(**kwargs)
        self.round_name = round_name

    def compose(self) -> ComposeResult:
        yield Label(
            f"━━━━━━━━━━━━ 📌 {self.round_name} ━━━━━━━━━━━━",
            id="round-banner-label",
        )
