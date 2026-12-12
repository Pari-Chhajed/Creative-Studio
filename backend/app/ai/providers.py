"""Provider-independent AI interface. Business logic only ever sees AIProvider."""
import json
import re
import time
from dataclasses import dataclass
from typing import Protocol

import httpx

from ..config import get_settings


class ProviderError(Exception):
    """Safe-to-display failure (never contains keys)."""


@dataclass
class AIResult:
    text: str
    tokens_in: int = 0
    tokens_out: int = 0
    sources: list[dict] | None = None   # grounded web sources [{title, uri}] when live search was used


class AIProvider(Protocol):
    name: str
    is_mock: bool

    def generate(self, task: str, system: str, prompt: str, *, json_mode: bool = True, max_tokens: int = 4096,
                 search: bool = False) -> AIResult: ...


class GeminiProvider:
    name = "gemini"
    is_mock = False
    BASE = "https://generativelanguage.googleapis.com/v1beta/models"

    def __init__(self, api_key: str, model: str, client: httpx.Client | None = None):
        self._key, self.model = api_key, model
        self._client = client or httpx.Client(timeout=120)

    def generate(self, task, system, prompt, *, json_mode=True, max_tokens=4096, search=False) -> AIResult:
        # Gemini cannot combine JSON mode with the search tool; the prompt still demands JSON and parse_json is tolerant.
        json_mode = json_mode and not search
        body = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"maxOutputTokens": max_tokens, "temperature": 0.8,
                                 **({"responseMimeType": "application/json"} if json_mode else {})},
            **({"tools": [{"google_search": {}}]} if search else {}),
        }
        last = "unknown error"
        for attempt in range(3):
            try:
                r = self._client.post(f"{self.BASE}/{self.model}:generateContent", json=body,
                                      headers={"x-goog-api-key": self._key})  # key in header, never in URLs/logs
            except httpx.HTTPError as e:
                last = f"network error ({type(e).__name__})"
            else:
                if r.status_code == 200:
                    return self._parse(r.json())
                last = self._explain(r)
                if r.status_code not in (429, 500, 503):
                    break
            time.sleep(2 * (attempt + 1))
        raise ProviderError(f"Gemini request failed: {last}")

    @staticmethod
    def _explain(r: httpx.Response) -> str:
        try:
            msg = r.json().get("error", {}).get("message", "")
        except ValueError:
            msg = ""
        hint = {400: "check the model name / request", 401: "API key rejected", 403: "API key not allowed for this model",
                404: "model not found (check GEMINI_MODEL)", 429: "rate limit or free-tier quota reached"}.get(r.status_code, "")
        return f"HTTP {r.status_code} {hint} {msg[:200]}".strip()

    @staticmethod
    def _parse(data: dict) -> AIResult:
        cands = data.get("candidates") or []
        if not cands:
            reason = (data.get("promptFeedback") or {}).get("blockReason", "no candidates returned")
            raise ProviderError(f"Gemini returned no answer ({reason}).")
        parts = (cands[0].get("content") or {}).get("parts") or []
        text = "".join(p.get("text", "") for p in parts)
        if not text.strip():
            raise ProviderError(f"Gemini returned an empty answer (finishReason={cands[0].get('finishReason')}).")
        u = data.get("usageMetadata") or {}
        chunks = ((cands[0].get("groundingMetadata") or {}).get("groundingChunks")) or []
        sources, seen = [], set()
        for c in chunks:
            w = c.get("web") or {}
            if w.get("uri") and w["uri"] not in seen:
                seen.add(w["uri"]); sources.append({"title": str(w.get("title", ""))[:200], "uri": str(w["uri"])[:1000]})
        return AIResult(text, int(u.get("promptTokenCount", 0)), int(u.get("candidatesTokenCount", 0)), sources or None)


def get_provider() -> AIProvider:
    s = get_settings()
    choice = s.ai_provider.lower()
    if choice == "gemini" or (choice == "auto" and s.gemini_api_key):
        if not s.gemini_api_key:
            raise ProviderError("AI_PROVIDER=gemini but GEMINI_API_KEY is not set in backend/.env.")
        return GeminiProvider(s.gemini_api_key, s.gemini_model)
    from .mock import MockProvider
    return MockProvider()


def parse_json(text: str) -> dict:
    """Tolerates ```json fences and surrounding chatter; raises ValueError if no JSON object."""
    t = text.strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t, flags=re.I)
    try:
        v = json.loads(t)
    except ValueError:
        i, j = t.find("{"), t.rfind("}")
        if i < 0 or j <= i:
            raise ValueError("model did not return JSON")
        v = json.loads(t[i:j + 1])
    if not isinstance(v, dict):
        raise ValueError("model returned JSON that is not an object")
    return v
