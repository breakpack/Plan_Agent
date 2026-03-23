"""GUI 모듈 스모크 테스트."""

import app.gui.app as gui_module
from app.gui.app import PlanTeamGUI, run_gui
from app.projects.store import ProjectStore
from app.schemas.config import ProviderType
from app.utils.file_saver import default_output_dir


def test_gui_module_import() -> None:
    assert callable(run_gui)


def test_gui_can_create_new_project(tmp_path) -> None:
    gui = PlanTeamGUI(host="127.0.0.1", port=0)
    gui.project_store = ProjectStore(str(tmp_path))
    gui._select_project("default")

    ok, message = gui._create_project("Alpha Project")

    assert ok is True
    assert message == "Alpha Project"
    assert gui.state.project_name == "Alpha Project"
    assert gui.state.output_dir == default_output_dir()


def test_gui_allows_duplicate_project_name_as_select(tmp_path) -> None:
    gui = PlanTeamGUI(host="127.0.0.1", port=0)
    gui.project_store = ProjectStore(str(tmp_path))
    gui.project_store.get_or_create("Alpha Project")

    ok, message = gui._create_project("Alpha Project")

    assert ok is True
    assert message == "Alpha Project"
    assert gui.state.project_name == "Alpha Project"


def test_gui_allows_blank_project_name(tmp_path) -> None:
    gui = PlanTeamGUI(host="127.0.0.1", port=0)
    gui.project_store = ProjectStore(str(tmp_path))

    ok, message = gui._create_project("")

    assert ok is True
    assert message == "default"
    assert gui.state.project_name == "default"
    assert gui.state.output_dir == default_output_dir()


def test_gui_persists_provider_keys_to_config_file(tmp_path) -> None:
    config_path = tmp_path / "settings.yaml"
    gui = PlanTeamGUI(config_path=str(config_path), host="127.0.0.1", port=0)

    ok, message = gui._save_provider_settings("persisted-key", "claude-key")

    assert ok is True
    assert message == "저장되었습니다."
    saved = config_path.read_text(encoding="utf-8")
    assert "persisted-key" in saved
    assert "claude-key" in saved

    reloaded = PlanTeamGUI(config_path=str(config_path), host="127.0.0.1", port=0)
    state = reloaded._serialize_state()
    assert state["openai_api_key"] == "persisted-key"
    assert state["anthropic_api_key"] == "claude-key"


def test_gui_validates_missing_provider_key_before_run() -> None:
    gui = PlanTeamGUI(host="127.0.0.1", port=0)
    gui.app_config.providers[ProviderType.OPENAI].api_key = ""

    message = gui._validate_runtime_config(gui.app_config)

    assert message == "실행에 필요한 설정이 없습니다: openai API key"


def test_gui_start_run_uses_default_project_name_when_blank() -> None:
    gui = PlanTeamGUI(host="127.0.0.1", port=0)

    ok, message = gui._start_run("", "테스트 주제", "", "")
    gui._stop_run()

    assert ok is True
    assert "회의 시작됨" in message
    assert gui.state.project_name == "default"
    assert gui.state.output_dir == default_output_dir()


def test_gui_start_run_persists_entered_api_keys(tmp_path) -> None:
    config_path = tmp_path / "settings.yaml"
    gui = PlanTeamGUI(config_path=str(config_path), host="127.0.0.1", port=0)

    ok, message = gui._start_run(
        "",
        "테스트 주제",
        "",
        "",
        "",
        "",
        "persist-on-run",
        "",
    )
    gui._stop_run()

    assert ok is True
    assert "회의 시작됨" in message
    saved = config_path.read_text(encoding="utf-8")
    assert "persist-on-run" in saved


def test_gui_estimates_rounds_for_complex_prompt() -> None:
    gui = PlanTeamGUI(host="127.0.0.1", port=0)

    discussion_rounds, critic_rounds = gui._estimate_rounds(
        "쿠버네티스 보안 전략과 아키텍처 비교 발표자료 구성",
        "시장 비교\n리스크 분석\n실행계획\n트레이드오프 정리\n보안 제약 반영",
    )

    assert 1 <= discussion_rounds <= 5
    assert 1 <= critic_rounds <= 5
    assert discussion_rounds >= 2


def test_gui_start_run_uses_manual_round_inputs() -> None:
    gui = PlanTeamGUI(host="127.0.0.1", port=0)

    ok, message = gui._start_run("", "테스트 주제", "", "", "3", "2")
    gui._stop_run()

    assert ok is True
    assert message == "회의 시작됨 (토론 3회 / 비평 2회)"
    assert gui.state.discussion_rounds_input == "3"
    assert gui.state.critic_rounds_input == "2"
    assert gui.state.status == "회의 진행 중 (토론 3회 / 비평 2회)"


def test_gui_start_run_rejects_invalid_round_input() -> None:
    gui = PlanTeamGUI(host="127.0.0.1", port=0)

    ok, message = gui._start_run("", "테스트 주제", "", "", "0", "2")

    assert ok is False
    assert message == "라운드는 1에서 5 사이만 입력할 수 있습니다."


def test_gui_provider_health_requires_openai_key() -> None:
    gui = PlanTeamGUI(host="127.0.0.1", port=0)
    gui.app_config.providers[ProviderType.OPENAI].api_key = ""

    ok, message = gui._check_provider_health("openai", "", "")

    assert ok is False
    assert message == "openai API key를 먼저 입력하세요."


def test_gui_provider_health_uses_current_input_key(monkeypatch) -> None:
    captured = {}

    class FakeClient:
        async def health_check(self) -> bool:
            return True

    def fake_create_client(provider_type, provider_config, model):
        captured["provider_type"] = provider_type
        captured["api_key"] = provider_config.api_key
        captured["model"] = model
        return FakeClient()

    monkeypatch.setattr(gui_module, "create_client", fake_create_client)
    gui = PlanTeamGUI(host="127.0.0.1", port=0)

    ok, message = gui._check_provider_health("openai", "live-key", "")

    assert ok is True
    assert "openai 연결 확인 완료" in message
    assert captured["provider_type"] == ProviderType.OPENAI
    assert captured["api_key"] == "live-key"
    assert captured["model"] == "gpt-4o"


def test_gui_provider_health_formats_auth_error(monkeypatch) -> None:
    class FakeClient:
        async def health_check(self) -> bool:
            raise RuntimeError("Incorrect API key provided: sk-test")

    monkeypatch.setattr(
        gui_module,
        "create_client",
        lambda provider_type, provider_config, model: FakeClient(),
    )
    gui = PlanTeamGUI(host="127.0.0.1", port=0)

    ok, message = gui._check_provider_health("openai", "bad-key", "")

    assert ok is False
    assert message == "API 키가 잘못되었거나 만료되었습니다. 설정에서 키를 다시 저장하세요."


def test_gui_can_load_history_preview(tmp_path) -> None:
    markdown_path = tmp_path / "saved.md"
    markdown_path.write_text("# 이전 회의 결과", encoding="utf-8")
    gui = PlanTeamGUI(host="127.0.0.1", port=0)

    ok, message = gui._load_history_preview(str(markdown_path), "이전 주제")

    assert ok is True
    assert message == str(markdown_path)
    assert gui.state.markdown_preview == "# 이전 회의 결과"
    assert gui.state.last_export == str(markdown_path)
    assert gui.state.topic == "이전 주제"
