"""Rich 기반 토론 UI - 테이블 + 말풍선 스타일 출력."""

from __future__ import annotations

import asyncio
from datetime import datetime

from rich.console import Console
from rich.layout import Layout
from rich.live import Live
from rich.markdown import Markdown
from rich.panel import Panel
from rich.table import Table
from rich.text import Text
from rich.columns import Columns
from rich import box


console = Console()

# 에이전트 표시 정보
AGENT_DISPLAY = {
    "manager": {"emoji": "👔", "name": "팀장", "color": "blue", "title": "Manager"},
    "researcher": {"emoji": "🔍", "name": "리서처", "color": "green", "title": "Researcher"},
    "strategist": {"emoji": "🎯", "name": "전략가", "color": "yellow", "title": "Strategist"},
    "critic": {"emoji": "⚡", "name": "비평가", "color": "red", "title": "Critic"},
    "synthesizer": {"emoji": "📝", "name": "정리자", "color": "magenta", "title": "Synthesizer"},
}


def print_header(topic: str) -> None:
    """토론 시작 헤더 출력."""
    console.print()
    console.print(
        Panel(
            f"[bold white]{topic}[/bold white]",
            title="[bold cyan]🏢 기획팀 회의실[/bold cyan]",
            subtitle="[dim]Planning Discussion Agent[/dim]",
            border_style="cyan",
            padding=(1, 2),
        )
    )
    console.print()


def print_team_table() -> None:
    """팀원 배치 테이블 출력."""
    table = Table(
        title="📋 오늘의 참석자",
        box=box.ROUNDED,
        border_style="dim cyan",
        show_header=True,
        header_style="bold cyan",
    )
    table.add_column("좌석", justify="center", width=6)
    table.add_column("역할", justify="center", width=12)
    table.add_column("담당", justify="left", width=30)
    table.add_column("모델", justify="left", width=25)

    return table


def build_team_table(agents_info: list[dict]) -> Table:
    """에이전트 정보로 팀 테이블 생성."""
    table = Table(
        title="📋 오늘의 참석자",
        box=box.ROUNDED,
        border_style="dim cyan",
        show_header=True,
        header_style="bold cyan",
    )
    table.add_column("좌석", justify="center", width=6)
    table.add_column("역할", justify="center", width=14)
    table.add_column("담당", justify="left", width=30)
    table.add_column("모델", justify="left", width=30)

    for info in agents_info:
        d = AGENT_DISPLAY.get(info["name"], {"emoji": "🤖", "name": info["name"], "color": "white", "title": info["name"]})
        table.add_row(
            d["emoji"],
            f"[bold {d['color']}]{d['name']}[/bold {d['color']}]",
            info.get("role", ""),
            f"[dim]{info.get('provider', '')} / {info.get('model', '')}[/dim]",
        )
    return table


def print_round_banner(round_name: str) -> None:
    """라운드 구분 배너."""
    console.print()
    console.rule(f"[bold yellow]📌 {round_name}[/bold yellow]", style="yellow")
    console.print()


def print_speech_bubble(
    agent_name: str,
    content: str,
    is_streaming: bool = False,
) -> None:
    """말풍선 스타일로 에이전트 발언 출력."""
    d = AGENT_DISPLAY.get(agent_name, {"emoji": "🤖", "name": agent_name, "color": "white", "title": agent_name})

    # 내용이 너무 길면 앞부분만 표시
    display_content = content
    if len(content) > 2000:
        display_content = content[:2000] + "\n\n[dim]... (이하 생략, 전체 내용은 로그 참조)[/dim]"

    suffix = " [dim italic]typing...[/dim italic]" if is_streaming else ""

    panel = Panel(
        Markdown(display_content) if not is_streaming else Text(display_content),
        title=f"{d['emoji']} [{d['color']}]{d['name']} ({d['title']})[/{d['color']}]{suffix}",
        border_style=d["color"],
        padding=(0, 1),
        expand=True,
    )
    console.print(panel)


def print_streaming_start(agent_name: str, round_name: str) -> None:
    """스트리밍 시작 안내."""
    d = AGENT_DISPLAY.get(agent_name, {"emoji": "🤖", "name": agent_name, "color": "white"})
    console.print(
        f"  {d['emoji']} [{d['color']}]{d['name']}[/{d['color']}] [dim]발언 중...[/dim]"
    )


def print_thinking(agent_name: str) -> None:
    """에이전트가 생각 중임을 표시."""
    d = AGENT_DISPLAY.get(agent_name, {"emoji": "🤖", "name": agent_name, "color": "white"})
    console.print(
        f"  {d['emoji']} [{d['color']}]{d['name']}[/{d['color']}] [dim italic]생각하는 중...[/dim italic]"
    )


def print_completion_summary(topic: str, output_dir: str, elapsed: float) -> None:
    """완료 요약."""
    console.print()
    console.print(
        Panel(
            f"[bold green]✅ 기획 토론 완료![/bold green]\n\n"
            f"[white]주제:[/white] {topic}\n"
            f"[white]소요 시간:[/white] {elapsed:.1f}초\n"
            f"[white]결과물 저장 위치:[/white] {output_dir}/",
            title="[bold green]🎉 회의 종료[/bold green]",
            border_style="green",
            padding=(1, 2),
        )
    )


def print_error(message: str) -> None:
    """에러 메시지 출력."""
    console.print(f"[bold red]❌ 오류:[/bold red] {message}")


def print_health_result(provider: str, model: str, healthy: bool) -> None:
    """헬스체크 결과 출력."""
    status = "[bold green]✅ OK[/bold green]" if healthy else "[bold red]❌ FAIL[/bold red]"
    console.print(f"  {provider:15s} | {model:30s} | {status}")
