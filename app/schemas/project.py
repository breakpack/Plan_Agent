"""프로젝트 저장소 관련 스키마."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class ProjectRunRecord(BaseModel):
    topic: str
    started_at: str
    markdown_path: str = ""
    json_path: str = ""
    summary: str = ""


class ProjectRecord(BaseModel):
    name: str
    slug: str
    created_at: str
    updated_at: str
    notes: str = ""
    runs: list[ProjectRunRecord] = Field(default_factory=list)

    @classmethod
    def create(cls, name: str, slug: str, notes: str = "") -> "ProjectRecord":
        now = datetime.utcnow().isoformat()
        return cls(name=name, slug=slug, created_at=now, updated_at=now, notes=notes)
