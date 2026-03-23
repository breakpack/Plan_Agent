"""시장조사/논문 검색 자동 수집."""

from __future__ import annotations

import html
import re
from typing import Optional
from urllib.parse import quote

import httpx

from app.schemas.config import AppConfig
from app.schemas.output import ReferenceSource
from app.schemas.research import ResearchBundle


class ResearchCollector:
    def __init__(
        self,
        config: AppConfig,
        client: Optional[httpx.AsyncClient] = None,
    ) -> None:
        self.config = config
        self._client = client

    async def collect(self, topic: str, planning_brief: str = "") -> ResearchBundle:
        client = self._client or httpx.AsyncClient(timeout=15.0, follow_redirects=True)
        try:
            refs: list[ReferenceSource] = []
            market_refs: list[ReferenceSource] = []
            paper_refs: list[ReferenceSource] = []
            if self.config.research.enable_market_search:
                market_refs = await self._search_web(client, topic, planning_brief)
                refs.extend(market_refs)
            if self.config.research.enable_paper_search:
                paper_refs = await self._search_papers(client, topic, planning_brief)
                refs.extend(paper_refs)
            return ResearchBundle(
                market_summary=self._summarize_refs("시장", market_refs),
                paper_summary=self._summarize_refs("논문", paper_refs),
                references=refs,
            )
        finally:
            if self._client is None:
                await client.aclose()

    async def _search_web(
        self,
        client: httpx.AsyncClient,
        topic: str,
        planning_brief: str,
    ) -> list[ReferenceSource]:
        query = quote(f"{topic} {planning_brief} market size trends competitors")
        url = f"https://duckduckgo.com/html/?q={query}"
        try:
            response = await client.get(url, headers={"User-Agent": "Mozilla/5.0"})
            response.raise_for_status()
        except Exception:
            return []
        matches = re.findall(
            r'<a[^>]*class="result__a"[^>]*href="(?P<url>[^"]+)"[^>]*>(?P<title>.*?)</a>',
            response.text,
            flags=re.IGNORECASE,
        )
        refs: list[ReferenceSource] = []
        for raw_url, raw_title in matches[: self.config.research.max_web_results]:
            title = html.unescape(re.sub(r"<.*?>", "", raw_title)).strip()
            refs.append(
                ReferenceSource(
                    title=title,
                    url=html.unescape(raw_url),
                    source_type="market_web",
                    publisher=self._extract_domain(raw_url),
                )
            )
        return refs

    async def _search_papers(
        self,
        client: httpx.AsyncClient,
        topic: str,
        planning_brief: str,
    ) -> list[ReferenceSource]:
        query = quote(f"{topic} {planning_brief}".strip())
        url = (
            "https://api.crossref.org/works"
            f"?query.title={query}&rows={self.config.research.max_paper_results}"
        )
        try:
            response = await client.get(url, headers={"User-Agent": "plan-team/0.1"})
            response.raise_for_status()
            items = response.json().get("message", {}).get("items", [])
        except Exception:
            return []
        refs: list[ReferenceSource] = []
        for item in items[: self.config.research.max_paper_results]:
            title = " ".join(item.get("title", []))
            doi = item.get("DOI", "")
            refs.append(
                ReferenceSource(
                    title=title,
                    url=f"https://doi.org/{doi}" if doi else "",
                    source_type="paper",
                    publisher=item.get("publisher", ""),
                    snippet=", ".join(item.get("container-title", [])[:1]),
                )
            )
        return refs

    @staticmethod
    def _summarize_refs(label: str, refs: list[ReferenceSource]) -> str:
        if not refs:
            return ""
        lines = [f"{label} 조사 후보 {len(refs)}건:"]
        for ref in refs:
            detail = ref.publisher or ref.snippet
            if detail:
                lines.append(f"- {ref.title} ({detail})")
            else:
                lines.append(f"- {ref.title}")
        return "\n".join(lines)

    @staticmethod
    def _extract_domain(url: str) -> str:
        match = re.search(r"https?://([^/]+)", url)
        return match.group(1) if match else ""
