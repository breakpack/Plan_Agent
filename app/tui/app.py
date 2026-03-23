"""Textual 기반 TUI 메인 앱."""

from __future__ import annotations

import asyncio
from datetime import datetime
from pathlib import Path
from typing import Optional

from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import (
    Button,
    Footer,
    Header,
    Input,
    Label,
    Static,
    TextArea,
)

from app.agents.factory import create_all_agents
from app.config.loader import apply_overrides, apply_runtime_config_text, load_config
from app.orchestration.engine import OrchestrationEngine
from app.projects.store import ProjectStore
from app.schemas.config import AppConfig
from app.tui.widgets import (
    AGENT_STYLES,
    AgentCard,
    RoundBanner,
    SpeechBubble,
    StreamingBubble,
)
from app.utils.file_saver import save_outputs
from app.utils.logger import setup_logger


class SettingsModal(ModalScreen[Optional[str]]):
    """런타임 설정 YAML 편집 모달."""

    CSS_CLASSES = {"-hidden"}

    def __init__(self, initial_text: str) -> None:
        super().__init__()
        self.initial_text = initial_text

    def compose(self) -> ComposeResult:
        with Vertical(id="config-modal"):
            with Vertical(id="config-container"):
                yield Label("런타임 설정 YAML", id="config-title")
                yield Static(
                    "agents 모델, provider api_key, base_url을 실행 전에 수정합니다.",
                    id="config-help",
                )
                yield TextArea(self.initial_text, id="config-editor")
                with Horizontal(id="config-actions"):
                    yield Button("저장", id="config-save", variant="success")
                    yield Button("취소", id="config-cancel", variant="default")

    async def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "config-save":
            text = self.query_one("#config-editor", TextArea).text
            self.dismiss(text)
        elif event.button.id == "config-cancel":
            self.dismiss(None)


class PlanTeamApp(App):
    """기획팀 멀티 에이전트 TUI."""

    TITLE = "🏢 기획팀 회의실"
    SUB_TITLE = "Planning Discussion Agent"
    CSS_PATH = "styles.tcss"

    BINDINGS = [
        Binding("ctrl+r", "run_discussion", "실행", show=True),
        Binding("ctrl+s", "stop_discussion", "중지", show=True),
        Binding("ctrl+g", "open_settings", "설정", show=True),
        Binding("ctrl+e", "export", "Export", show=True),
        Binding("ctrl+q", "quit", "종료", show=True),
    ]

    def __init__(
        self,
        config_path: Optional[str] = None,
        overrides: Optional[list[str]] = None,
        initial_topic: Optional[str] = None,
    ) -> None:
        super().__init__()
        self.config_path = config_path
        self.overrides = overrides or []
        self.initial_topic = initial_topic
        self.app_config: Optional[AppConfig] = None
        self.engine: Optional[OrchestrationEngine] = None
        self._discussion_active = False
        self._run_task: Optional[asyncio.Task] = None
        self.agent_cards: dict[str, AgentCard] = {}
        self._current_streaming_bubble: Optional[StreamingBubble] = None
        self._current_round = ""
        self._last_planning_brief = ""
        self._runtime_settings_text = ""
        self.project_store = ProjectStore()
        self.logger = setup_logger()

    def _build_runtime_settings_text(self) -> str:
        lines = [
            "agents:",
        ]
        if self.app_config:
            for name, cfg in self.app_config.agents.items():
                lines.extend([
                    f"  {name}:",
                    f"    provider: {cfg.provider.value}",
                    f"    model: {cfg.model}",
                ])
            lines.append("providers:")
            for provider, cfg in self.app_config.providers.items():
                lines.append(f"  {provider.value}:")
                lines.append(f"    api_key: {cfg.api_key or ''}")
                if cfg.base_url:
                    lines.append(f"    base_url: {cfg.base_url}")
        return "\n".join(lines)

    def compose(self) -> ComposeResult:
        yield Header()

        with Horizontal(id="main-container"):
            # 좌측 사이드바
            with Vertical(id="sidebar"):
                yield Label("📋 참석자", id="sidebar-title")
                # 에이전트 카드들은 on_mount에서 동적 추가
                yield Vertical(id="agent-cards-container")
                yield Static("", id="round-info")
                yield Static("⏸️ 대기 중", id="status-label")

            # 우측 메인 토론 영역
            with Vertical(id="content-area"):
                with Vertical(id="discussion-panel"):
                    with VerticalScroll(id="chat-scroll"):
                        yield Vertical(id="chat-container")

                # 하단 입력/버튼
                with Vertical(id="bottom-bar"):
                    yield Input(
                        placeholder="프로젝트 이름을 입력하세요... (예: saas-q3)",
                        id="project-input",
                    )
                    yield Input(
                        placeholder="토론 주제를 입력하세요... (예: 한국 SaaS 시장 진출 전략)",
                        id="topic-input",
                    )
                    yield TextArea(
                        "",
                        id="brief-input",
                    )
                    with Horizontal(id="button-bar"):
                        yield Button("⚙ 설정", id="btn-settings", variant="default")
                        yield Button("▶ 시작", id="btn-run", variant="success")
                        yield Button("⏹ 중지", id="btn-stop", variant="error", disabled=True)
                        yield Button("📄 MD", id="btn-export-md", variant="primary", disabled=True)
                        yield Button("📊 JSON", id="btn-export-json", variant="warning", disabled=True)

        yield Footer()

    def on_mount(self) -> None:
        """앱 마운트 시 초기화."""
        self._load_config()
        self._populate_agent_cards()
        project_input = self.query_one("#project-input", Input)
        project_input.value = "default"
        if self.initial_topic:
            topic_input = self.query_one("#topic-input", Input)
            topic_input.value = self.initial_topic
        brief_input = self.query_one("#brief-input", TextArea)
        brief_input.border_title = "기획 브리프 / 프롬프트"
        brief_input.tooltip = (
            "목표, 타깃 고객, 제약조건, 원하는 산출물 형식 등을 자유롭게 입력하세요."
        )
    def _load_config(self) -> None:
        """설정 로드."""
        try:
            self.app_config = load_config(self.config_path)
            if self.overrides:
                self.app_config = apply_overrides(self.app_config, self.overrides)
            self._runtime_settings_text = self._build_runtime_settings_text()
        except Exception as e:
            self.notify(f"설정 로드 실패: {e}", severity="error")
            self.app_config = AppConfig.default()
            self._runtime_settings_text = self._build_runtime_settings_text()

    def _populate_agent_cards(self) -> None:
        """에이전트 카드를 사이드바에 추가."""
        if not self.app_config:
            return

        container = self.query_one("#agent-cards-container", Vertical)
        for name, cfg in self.app_config.agents.items():
            if cfg.enabled:
                if name in self.agent_cards:
                    continue
                model_info = f"{cfg.provider.value}/{cfg.model}"
                card = AgentCard(name, model_info)
                self.agent_cards[name] = card
                container.mount(card)

    def _update_round_info(self, round_name: str) -> None:
        """라운드 정보 업데이트."""
        info = self.query_one("#round-info", Static)
        info.update(f"📌 {round_name}")

    def _update_status(self, text: str) -> None:
        """상태 레이블 업데이트."""
        label = self.query_one("#status-label", Static)
        label.update(text)

    def _set_agent_speaking(self, agent_name: str) -> None:
        """에이전트 발언 중 표시."""
        for name, card in self.agent_cards.items():
            if name == agent_name:
                card.is_speaking = True
                card.is_done = False
            elif card.is_speaking:
                card.is_speaking = False

    def _set_agent_done(self, agent_name: str) -> None:
        """에이전트 발언 완료 표시."""
        card = self.agent_cards.get(agent_name)
        if card:
            card.is_speaking = False
            card.is_done = True

    async def _add_speech_bubble(
        self, agent_name: str, round_name: str, content: str
    ) -> None:
        """완성된 말풍선을 채팅 영역에 추가."""
        container = self.query_one("#chat-container", Vertical)
        bubble = SpeechBubble(agent_name, round_name, content)
        await container.mount(bubble)
        # 스크롤 하단으로
        scroll = self.query_one("#chat-scroll", VerticalScroll)
        scroll.scroll_end(animate=False)

    async def _add_round_banner(self, round_name: str) -> None:
        """라운드 배너 추가."""
        container = self.query_one("#chat-container", Vertical)
        banner = RoundBanner(round_name)
        await container.mount(banner)
        scroll = self.query_one("#chat-scroll", VerticalScroll)
        scroll.scroll_end(animate=False)

    async def _start_streaming_bubble(self, agent_name: str, round_name: str) -> None:
        """스트리밍 말풍선 시작."""
        container = self.query_one("#chat-container", Vertical)
        bubble = StreamingBubble(agent_name, round_name)
        self._current_streaming_bubble = bubble
        await container.mount(bubble)
        scroll = self.query_one("#chat-scroll", VerticalScroll)
        scroll.scroll_end(animate=False)

    def _append_streaming_chunk(self, chunk: str) -> None:
        """스트리밍 청크 추가."""
        if self._current_streaming_bubble:
            self._current_streaming_bubble.append_chunk(chunk)
            try:
                scroll = self.query_one("#chat-scroll", VerticalScroll)
                scroll.scroll_end(animate=False)
            except Exception:
                pass

    def _finalize_streaming_bubble(self) -> None:
        """스트리밍 말풍선 완료."""
        if self._current_streaming_bubble:
            self._current_streaming_bubble.finalize()
            self._current_streaming_bubble = None

    async def on_message_callback(
        self,
        agent_name: str,
        role: str,
        round_name: str,
        content: str,
        is_done: bool,
    ) -> None:
        """오케스트레이션 엔진의 메시지 콜백."""
        # 라운드 변경 감지
        if round_name != self._current_round:
            self._current_round = round_name
            self._update_round_info(round_name)
            await self._add_round_banner(round_name)
            self._set_agent_speaking(agent_name)
            self._update_status(f"💬 {agent_name} 발언 중...")
            await self._start_streaming_bubble(agent_name, round_name)

        if not is_done:
            # 스트리밍 중
            self._append_streaming_chunk(content)
        else:
            # 완료
            self._finalize_streaming_bubble()
            self._set_agent_done(agent_name)

    def _build_runtime_config(self, runtime_settings_text: str) -> AppConfig:
        config = load_config(self.config_path)
        if self.overrides:
            config = apply_overrides(config, self.overrides)
        return apply_runtime_config_text(config, runtime_settings_text)

    async def _run_discussion(
        self,
        project_name: str,
        topic: str,
        planning_brief: str,
        runtime_settings_text: str,
    ) -> None:
        """토론 실행 (비동기)."""
        self._discussion_active = True
        self._current_round = ""
        self._last_planning_brief = planning_brief
        self._runtime_settings_text = runtime_settings_text

        # 버튼 상태 변경
        self.query_one("#btn-run", Button).disabled = True
        self.query_one("#btn-stop", Button).disabled = False
        self.query_one("#btn-export-md", Button).disabled = True
        self.query_one("#btn-export-json", Button).disabled = True
        self.query_one("#btn-settings", Button).disabled = True
        self.query_one("#project-input", Input).disabled = True
        self.query_one("#topic-input", Input).disabled = True
        self.query_one("#brief-input", TextArea).disabled = True

        # 채팅 초기화
        container = self.query_one("#chat-container", Vertical)
        await container.remove_children()

        # 시작 메시지
        welcome = Static(
            f"🏢 기획 토론을 시작합니다.\n🗂 프로젝트: {project_name}\n📋 주제: {topic}\n"
            f"👥 참석자: {len(self.agent_cards)}명\n"
            f"🔄 라운드: {self.app_config.orchestrator.discussion_rounds}회\n"
            f"🧭 브리프: {'입력됨' if planning_brief.strip() else '없음'}\n"
            f"⚙️ 런타임 설정: {'입력됨' if runtime_settings_text.strip() else '기본값'}"
        )
        await container.mount(welcome)

        self._update_status("🚀 토론 진행 중...")

        try:
            self.app_config = self._build_runtime_config(runtime_settings_text)
            self.app_config.orchestrator.output_dir = self.project_store.get_output_dir(project_name)
            agents = create_all_agents(self.app_config)
            self.engine = OrchestrationEngine(
                agents, self.app_config, on_message=self.on_message_callback
            )
            result = await self.engine.run(
                topic,
                planning_brief=planning_brief,
                project_name=project_name,
            )

            self._update_status("✅ 토론 완료!")
            self.notify("토론이 완료되었습니다!", title="완료", severity="information")

            # Export 버튼 활성화
            self.query_one("#btn-export-md", Button).disabled = False
            self.query_one("#btn-export-json", Button).disabled = False

        except asyncio.CancelledError:
            self._update_status("⏹ 토론이 중지되었습니다.")
            self.notify("토론이 중지되었습니다.", severity="warning")
        except Exception as e:
            self._update_status(f"❌ 오류: {str(e)[:50]}")
            self.notify(f"오류 발생: {e}", severity="error")
            self.logger.exception("토론 실행 오류")
        finally:
            self._discussion_active = False
            self.query_one("#btn-run", Button).disabled = False
            self.query_one("#btn-stop", Button).disabled = True
            self.query_one("#btn-settings", Button).disabled = False
            self.query_one("#project-input", Input).disabled = False
            self.query_one("#topic-input", Input).disabled = False
            self.query_one("#brief-input", TextArea).disabled = False

            # 모든 에이전트 카드 리셋
            for card in self.agent_cards.values():
                card.is_speaking = False

    # === 이벤트 핸들러 ===

    async def on_button_pressed(self, event: Button.Pressed) -> None:
        btn_id = event.button.id

        if btn_id == "btn-run":
            await self.action_run_discussion()
        elif btn_id == "btn-settings":
            await self.action_open_settings()
        elif btn_id == "btn-stop":
            await self.action_stop_discussion()
        elif btn_id == "btn-export-md":
            self._export_markdown()
        elif btn_id == "btn-export-json":
            self._export_json()

    async def on_input_submitted(self, event: Input.Submitted) -> None:
        """Enter 키로 토론 시작."""
        if event.input.id == "topic-input" and not self._discussion_active:
            await self.action_run_discussion()

    async def action_run_discussion(self) -> None:
        """토론 실행 액션."""
        project_input = self.query_one("#project-input", Input)
        topic_input = self.query_one("#topic-input", Input)
        brief_input = self.query_one("#brief-input", TextArea)
        project_name = project_input.value.strip() or "default"
        topic = topic_input.value.strip()
        planning_brief = brief_input.text.strip()
        runtime_settings_text = self._runtime_settings_text.strip()
        if not topic:
            self.notify("주제를 입력해주세요!", severity="warning")
            return
        if self._discussion_active:
            self.notify("이미 토론이 진행 중입니다.", severity="warning")
            return
        self._run_task = asyncio.create_task(
            self._run_discussion(project_name, topic, planning_brief, runtime_settings_text)
        )

    async def action_open_settings(self) -> None:
        """설정 모달 열기."""
        if self._discussion_active:
            self.notify("실행 중에는 설정을 수정할 수 없습니다.", severity="warning")
            return
        result = await self.push_screen_wait(SettingsModal(self._runtime_settings_text))
        if result is not None:
            self._runtime_settings_text = result
            self.notify("런타임 설정을 저장했습니다.", severity="information")

    async def action_stop_discussion(self) -> None:
        """토론 중지 액션."""
        if self._run_task and not self._run_task.done():
            self._run_task.cancel()
            self.notify("토론을 중지합니다...", severity="warning")

    async def action_export(self) -> None:
        """Export (MD + JSON)."""
        self._export_markdown()
        self._export_json()

    def _export_markdown(self) -> None:
        """Markdown 내보내기."""
        if not self.engine:
            self.notify("내보낼 데이터가 없습니다.", severity="warning")
            return
        topic = self.query_one("#topic-input", Input).value.strip()
        md = self.engine.get_full_markdown()
        json_str = self.engine.get_json_result()
        md_path, json_path = save_outputs(
            topic, md, json_str, self.app_config.orchestrator.output_dir
        )
        project_name = self.query_one("#project-input", Input).value.strip() or "default"
        self.project_store.register_run(
            project_name=project_name,
            topic=topic,
            markdown_path=md_path,
            json_path=json_path,
            summary=(self.engine.result.executive_summary or "")[:160],
        )
        self.notify(f"📄 저장: {md_path}", title="Markdown Export")

    def _export_json(self) -> None:
        """JSON 내보내기."""
        if not self.engine:
            self.notify("내보낼 데이터가 없습니다.", severity="warning")
            return
        topic = self.query_one("#topic-input", Input).value.strip()
        md = self.engine.get_full_markdown()
        json_str = self.engine.get_json_result()
        md_path, json_path = save_outputs(
            topic, md, json_str, self.app_config.orchestrator.output_dir
        )
        self.notify(f"📊 저장: {json_path}", title="JSON Export")


def run_tui(
    config_path: str | None = None,
    overrides: list[str] | None = None,
    topic: str | None = None,
) -> None:
    """TUI 앱 실행."""
    app = PlanTeamApp(
        config_path=config_path,
        overrides=overrides,
        initial_topic=topic,
    )
    app.run()
