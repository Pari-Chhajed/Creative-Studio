"""Web-search adapters (Tavily, Brave) so live trend research does not depend on Gemini's Google Search quota.

Flow when a step asks for live search and a search key exists: the model writes 1-3 search queries, this module fetches
results server-side, and the model answers using ONLY those dated, sourced results. Keys travel in headers only.
"""
import datetime as dt
from dataclasses import dataclass
from typing import Protocol

import httpx

from ..config import get_settings


class SearchError(Exception):
    """Safe-to-display failure (never contains keys)."""


@dataclass
class Hit:
    title: str
    url: str
    snippet: str
    date: str | None = None


class SearchClient(Protocol):
    name: str

    def search(self, query: str, n: int = 5) -> list[Hit]: ...


def _check(r: httpx.Response, who: str) -> None:
    if r.status_code == 200:
        return
    hint = {401: "key rejected", 403: "key not allowed", 429: "rate limit / monthly free quota reached",
            432: "plan limit reached", 433: "pay-as-you-go limit reached"}.get(r.status_code, "")
    raise SearchError(f"{who} search failed: HTTP {r.status_code} {hint}".strip())


class Tavily:
    name = "tavily"

    def __init__(self, key: str, client: httpx.Client | None = None):
        self._key, self._c = key, client or httpx.Client(timeout=30)

    def search(self, query, n=5):
        try:
            r = self._c.post("https://api.tavily.com/search", headers={"Authorization": f"Bearer {self._key}"},
                             json={"query": query[:400], "search_depth": "basic", "max_results": n, "topic": "general"})
        except httpx.HTTPError as e:
            raise SearchError(f"Tavily search failed: network error ({type(e).__name__})")
        _check(r, "Tavily")
        return [Hit(str(x.get("title", ""))[:200], str(x.get("url", ""))[:1000], str(x.get("content", ""))[:600],
                    x.get("published_date")) for x in r.json().get("results", []) if x.get("url")]


class Brave:
    name = "brave"

    def __init__(self, key: str, client: httpx.Client | None = None):
        self._key, self._c = key, client or httpx.Client(timeout=30)

    def search(self, query, n=5):
        try:
            r = self._c.get("https://api.search.brave.com/res/v1/web/search", params={"q": query[:400], "count": n},
                            headers={"X-Subscription-Token": self._key, "Accept": "application/json"})
        except httpx.HTTPError as e:
            raise SearchError(f"Brave search failed: network error ({type(e).__name__})")
        _check(r, "Brave")
        return [Hit(str(x.get("title", ""))[:200], str(x.get("url", ""))[:1000], str(x.get("description", ""))[:600],
                    x.get("age") or x.get("page_age")) for x in (r.json().get("web") or {}).get("results", []) if x.get("url")]


def get_search_client() -> SearchClient | None:
    s = get_settings()
    pick = s.search_provider.lower()
    if pick in ("auto", "tavily") and s.tavily_api_key:
        return Tavily(s.tavily_api_key)
    if pick in ("auto", "brave") and s.brave_api_key:
        return Brave(s.brave_api_key)
    return None


def format_results(blocks: list[tuple[str, list[Hit]]]) -> tuple[str, list[dict]]:
    today = dt.date.today().isoformat()
    out, sources, seen, i = [f"LIVE WEB RESULTS (retrieved {today}). Use ONLY these for factual claims about what is trending; "
                             "cite the URL and the result's date when given; if the results do not answer, say so."], [], set(), 0
    for q, hits in blocks:
        out.append(f"\nSearch: {q}")
        for h in hits:
            i += 1
            out.append(f"[{i}] {h.title} | {h.url} | {h.date or 'date not shown'}\n    {h.snippet}")
            if h.url not in seen:
                seen.add(h.url); sources.append({"title": h.title, "uri": h.url})
    return "\n".join(out), sources
