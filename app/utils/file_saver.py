"""결과물 파일 저장 유틸리티."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
import re


def default_output_dir() -> str:
    return str(Path.home() / "Downloads")


def sanitize_name(value: str, limit: int = 50) -> str:
    return re.sub(r"[^0-9a-zA-Z가-힣 _-]+", "_", value).strip()[:limit] or "untitled"


def save_outputs(
    topic: str,
    markdown_content: str,
    json_content: str,
    output_dir: str = default_output_dir(),
) -> tuple[str, str]:
    """마크다운과 JSON 결과를 파일로 저장."""
    Path(output_dir).mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_topic = sanitize_name(topic)

    md_path = Path(output_dir) / f"{timestamp}_{safe_topic}.md"
    json_path = Path(output_dir) / f"{timestamp}_{safe_topic}.json"

    md_path.write_text(markdown_content, encoding="utf-8")
    json_path.write_text(json_content, encoding="utf-8")

    return str(md_path), str(json_path)
