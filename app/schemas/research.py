"""자동 리서치 스키마."""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.schemas.output import ReferenceSource


class ResearchBundle(BaseModel):
    market_summary: str = ""
    paper_summary: str = ""
    references: list[ReferenceSource] = Field(default_factory=list)

    def to_prompt_block(self) -> str:
        if not (self.market_summary or self.paper_summary or self.references):
            return ""
        lines = ["자동 수집 리서치:"]
        if self.market_summary:
            lines.extend(["[시장 조사]", self.market_summary, ""])
        if self.paper_summary:
            lines.extend(["[논문/문헌 조사]", self.paper_summary, ""])
        if self.references:
            lines.append("[참고 레퍼런스]")
            for ref in self.references:
                lines.append(
                    f"- {ref.title} | {ref.source_type} | {ref.publisher} | {ref.url}"
                )
        return "\n".join(lines).strip()
