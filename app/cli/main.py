"""CLI 엔트리포인트 - Typer 기반."""

from __future__ import annotations

import asyncio
import time
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console

from app.agents.factory import AGENT_META, create_all_agents
from app.config.loader import apply_overrides, load_config
from app.orchestration.engine import OrchestrationEngine
from app.projects.store import ProjectStore
from app.utils.display import (
    build_team_table,
    console,
    print_completion_summary,
    print_error,
    print_header,
    print_health_result,
    print_round_banner,
    print_speech_bubble,
    print_streaming_start,
    print_thinking,
)
from app.utils.file_saver import default_output_dir, save_outputs
from app.utils.logger import setup_logger

app = typer.Typer(
    name="plan-team",
    help="🏢 기획팀 멀티 에이전트 시스템 - AI가 팀처럼 기획합니다",
    add_completion=False,
)


@app.command()
def run(
    topic: str = typer.Option(..., "--topic", "-t", help="기획 주제"),
    project: str = typer.Option("default", "--project", "-p", help="프로젝트 이름"),
    config: Optional[str] = typer.Option(None, "--config", "-c", help="설정 파일 경로"),
    set_override: Optional[list[str]] = typer.Option(
        None, "--set", "-s", help="설정 오버라이드 (예: agents.critic.provider=ollama)"
    ),
    output_dir: Optional[str] = typer.Option(None, "--output", "-o", help="출력 디렉토리"),
    rounds: Optional[int] = typer.Option(None, "--rounds", "-r", help="토론 라운드 수"),
    critic_rounds: Optional[int] = typer.Option(None, "--critic-rounds", help="비판 반복 횟수"),
    no_stream: bool = typer.Option(False, "--no-stream", help="스트리밍 비활성화"),
) -> None:
    """기획 토론을 실행합니다."""
    asyncio.run(
        _run_async(
            topic,
            project,
            config,
            set_override or [],
            output_dir,
            rounds,
            critic_rounds,
            no_stream,
        )
    )


async def _run_async(
    topic: str,
    project_name: str,
    config_path: str | None,
    overrides: list[str],
    output_dir: str | None,
    rounds: int | None,
    critic_rounds: int | None,
    no_stream: bool,
) -> None:
    """비동기 실행 메인."""
    logger = setup_logger()
    logger.info(f"세션 시작: {topic}")

    try:
        # 설정 로드
        app_config = load_config(config_path)
        if overrides:
            app_config = apply_overrides(app_config, overrides)
        if output_dir:
            app_config.orchestrator.output_dir = output_dir
        else:
            app_config.orchestrator.output_dir = default_output_dir()
        if rounds:
            app_config.orchestrator.discussion_rounds = rounds
        if critic_rounds:
            app_config.orchestrator.critic_rounds = critic_rounds
        if no_stream:
            app_config.orchestrator.enable_streaming = False

        # 헤더 출력
        print_header(topic)

        # 에이전트 생성
        agents = create_all_agents(app_config)

        # 팀 테이블 출력
        agents_info = []
        for name, agent in agents.items():
            agents_info.append({
                "name": name,
                "role": agent.role,
                "provider": agent.config.provider.value,
                "model": agent.config.model,
            })
        console.print(build_team_table(agents_info))
        console.print()

        # 현재 라운드 추적
        current_round = {"name": ""}
        streaming_buffer: dict[str, list[str]] = {}

        async def on_message(
            agent_name: str, role: str, round_name: str, content: str, is_done: bool
        ) -> None:
            """메시지 콜백 - 말풍선 UI."""
            nonlocal current_round, streaming_buffer

            # 라운드 변경 감지
            if round_name != current_round["name"]:
                current_round["name"] = round_name
                print_round_banner(round_name)
                print_thinking(agent_name)

            if not is_done:
                # 스트리밍 중 - 버퍼에 축적
                if agent_name not in streaming_buffer:
                    streaming_buffer[agent_name] = []
                streaming_buffer[agent_name].append(content)
            else:
                # 완료 - 말풍선 출력
                if agent_name in streaming_buffer and streaming_buffer[agent_name]:
                    # 스트리밍 버퍼가 있으면 그걸 출력 (이미 _emit에서 full content 전달)
                    streaming_buffer.pop(agent_name, None)
                if content:
                    print_speech_bubble(agent_name, content)
                logger.info(f"[{round_name}] {agent_name}: {content[:200]}...")

        # 오케스트레이션 실행
        start_time = time.time()
        engine = OrchestrationEngine(agents, app_config, on_message=on_message)
        result = await engine.run(topic, project_name=project_name)
        elapsed = time.time() - start_time

        # 결과 저장
        md_content = engine.get_full_markdown()
        json_content = engine.get_json_result()
        md_path, json_path = save_outputs(
            topic, md_content, json_content, app_config.orchestrator.output_dir
        )
        ProjectStore().register_run(
            project_name=project_name,
            topic=topic,
            markdown_path=md_path,
            json_path=json_path,
            summary=result.executive_summary[:160],
        )

        logger.info(f"결과 저장: {md_path}, {json_path}")
        print_completion_summary(topic, app_config.orchestrator.output_dir, elapsed)

        console.print(f"\n  📄 Markdown: [link=file://{md_path}]{md_path}[/link]")
        console.print(f"  📊 JSON:     [link=file://{json_path}]{json_path}[/link]\n")

    except Exception as e:
        logger.exception("실행 중 오류 발생")
        print_error(str(e))
        raise typer.Exit(1)


@app.command("list-models")
def list_models(
    config: Optional[str] = typer.Option(None, "--config", "-c", help="설정 파일 경로"),
) -> None:
    """설정된 에이전트별 모델 정보를 표시합니다."""
    app_config = load_config(config)

    from rich.table import Table
    from rich import box

    table = Table(
        title="🤖 에이전트별 모델 설정",
        box=box.ROUNDED,
        border_style="cyan",
    )
    table.add_column("에이전트", style="bold")
    table.add_column("Provider", style="cyan")
    table.add_column("모델", style="green")
    table.add_column("활성", justify="center")

    for name, cfg in app_config.agents.items():
        meta = AGENT_META.get(name, {"emoji": "🤖"})
        status = "✅" if cfg.enabled else "❌"
        table.add_row(
            f"{meta.get('emoji', '🤖')} {name}",
            cfg.provider.value,
            cfg.model,
            status,
        )

    console.print(table)


@app.command("health-check")
def health_check(
    config: Optional[str] = typer.Option(None, "--config", "-c", help="설정 파일 경로"),
) -> None:
    """모든 provider의 연결 상태를 확인합니다."""
    asyncio.run(_health_check_async(config))


async def _health_check_async(config_path: str | None) -> None:
    app_config = load_config(config_path)

    from rich.table import Table
    from rich import box

    console.print("\n[bold cyan]🏥 Provider 헬스체크[/bold cyan]\n")

    table = Table(box=box.SIMPLE)
    table.add_column("에이전트", style="bold", width=12)
    table.add_column("Provider", width=12)
    table.add_column("모델", width=30)
    table.add_column("상태", justify="center", width=8)

    agents = create_all_agents(app_config)
    for name, agent in agents.items():
        try:
            healthy = await agent.client.health_check()
        except Exception:
            healthy = False

        meta = AGENT_META.get(name, {"emoji": "🤖"})
        status = "[green]✅ OK[/green]" if healthy else "[red]❌ FAIL[/red]"
        table.add_row(
            f"{meta.get('emoji', '🤖')} {name}",
            agent.config.provider.value,
            agent.config.model,
            status,
        )

    console.print(table)
    console.print()


@app.command()
def tui(
    topic: Optional[str] = typer.Option(None, "--topic", "-t", help="기획 주제 (TUI에서도 입력 가능)"),
    config: Optional[str] = typer.Option(None, "--config", "-c", help="설정 파일 경로"),
    set_override: Optional[list[str]] = typer.Option(
        None, "--set", "-s", help="설정 오버라이드"
    ),
) -> None:
    """TUI 모드로 실행합니다 (터미널 풀스크린 UI)."""
    from app.tui.app import run_tui
    run_tui(config_path=config, overrides=set_override, topic=topic)


@app.command()
def gui(
    topic: Optional[str] = typer.Option(None, "--topic", "-t", help="기획 주제 (GUI에서도 수정 가능)"),
    config: Optional[str] = typer.Option(None, "--config", "-c", help="설정 파일 경로"),
    set_override: Optional[list[str]] = typer.Option(
        None, "--set", "-s", help="설정 오버라이드"
    ),
) -> None:
    """GUI 모드로 실행합니다 (데스크톱 창)."""
    from app.gui.app import run_gui
    run_gui(config_path=config, overrides=set_override, topic=topic)


@app.command("print-prompts")
def print_prompts() -> None:
    """각 에이전트의 시스템 프롬프트를 출력합니다."""
    from rich.panel import Panel
    from rich.markdown import Markdown

    prompt_dir = Path("app/prompts")
    if not prompt_dir.exists():
        print_error("프롬프트 디렉토리를 찾을 수 없습니다.")
        raise typer.Exit(1)

    for prompt_file in sorted(prompt_dir.glob("*.txt")):
        agent_name = prompt_file.stem
        content = prompt_file.read_text(encoding="utf-8")
        meta = AGENT_META.get(agent_name, {"emoji": "🤖"})
        d = {
            "manager": {"color": "blue"},
            "researcher": {"color": "green"},
            "strategist": {"color": "yellow"},
            "critic": {"color": "red"},
            "synthesizer": {"color": "magenta"},
        }.get(agent_name, {"color": "white"})

        console.print(Panel(
            content,
            title=f"{meta.get('emoji', '🤖')} {agent_name}",
            border_style=d["color"],
        ))
        console.print()


if __name__ == "__main__":
    app()
