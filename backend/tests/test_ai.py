import json

import httpx
import pytest

from app.ai import providers
from app.ai.mock import MockProvider
from app.ai.providers import AIResult, GeminiProvider, ProviderError, parse_json
from app.config import get_settings
from app.main import app
from app.routers.ai import provider_dep


@pytest.fixture()
def brand(client):
    b = client.post("/api/brands", json={"name": "Chhajed Silver Palace", "category": "Silver jewellery"}).json()
    client.put(f"/api/brands/{b['id']}/profile", json={"claims_restricted": "Never say pure 999 silver"})
    return b


def start(client, brand, notes="", wf="reel_script", **inp):
    body = {"goal": "Diwali anklet reel", "notes": notes, **inp} if wf == "reel_script" else inp
    r = client.post(f"/api/brands/{brand['id']}/runs", json={"workflow_key": wf, "input": body})
    assert r.status_code == 201, r.text
    return r.json()


def detail(client, rid):
    return client.get(f"/api/runs/{rid}").json()


def pending(run):
    return next(s for s in run["steps"] if s["status"] == "waiting_approval")


def decide(client, run, **d):
    st = pending(run)
    r = client.post(f"/api/runs/{run['id']}/steps/{st['id']}/decision", json=d)
    return r


def test_reel_flow_with_critic_revision(client, brand):
    run = detail(client, start(client, brand, notes="[[force-revise]]")["id"])
    assert run["status"] == "waiting_approval" and [s["key"] for s in run["steps"]] == ["concepts", "pick"]
    assert len(pending(run)["output"]["options"]) == 3
    assert decide(client, run, action="approve").status_code == 422        # must choose a concept
    assert decide(client, run, action="approve", choice=1).status_code == 200
    run = detail(client, run["id"])
    assert [s["key"] for s in run["steps"]] == ["concepts", "pick", "script", "review-1", "revise-1", "review-2", "final"]
    assert run["status"] == "waiting_approval"
    assert decide(client, run, action="approve").status_code == 200
    assert decide(client, run, action="approve").status_code == 409          # already answered
    run = detail(client, run["id"])
    assert run["status"] == "completed" and run["outcome"] == "script approved"
    arts = client.get(f"/api/brands/{brand['id']}/artifacts").json()
    assert len(arts) == 1 and arts[0]["kind"] == "script" and arts[0]["content"]["concept"]["name"] == "[MOCK] Concept 2"
    # the Brand Brain restriction reached the prompt
    assert "Never say pure 999 silver" in client.get(f"/api/brands/{brand['id']}/context").json()["text"]
    assert client.post(f"/api/brands/{brand['id']}/artifacts/{arts[0]['id']}/to-calendar").status_code == 201
    cal = client.get(f"/api/brands/{brand['id']}/calendar").json()
    assert len(cal) == 1 and cal[0]["status"] == "draft"


def test_reject_ends_run_without_artifact(client, brand):
    run = detail(client, start(client, brand)["id"])
    assert decide(client, run, action="reject").status_code == 200
    run = detail(client, run["id"])
    assert run["status"] == "completed" and run["outcome"] == "rejected by you"
    assert client.get(f"/api/brands/{brand['id']}/artifacts").json() == []


def test_input_validation(client, brand):
    r = client.post(f"/api/brands/{brand['id']}/runs", json={"workflow_key": "reel_script", "input": {}})
    assert r.status_code == 422
    assert client.post(f"/api/brands/{brand['id']}/runs", json={"workflow_key": "nope", "input": {}}).status_code == 404
    assert client.post("/api/brands/x/runs", json={"workflow_key": "reel_script", "input": {"goal": "g"}}).status_code == 404
    other = client.post("/api/brands/", json={"name": "Planner"}).json() if False else client.post("/api/brands", json={"name": "Planner"}).json()
    pid = client.post(f"/api/brands/{other['id']}/products", json={"name": "Pro"}).json()["id"]
    r = client.post(f"/api/brands/{brand['id']}/runs", json={"workflow_key": "reel_script", "input": {"goal": "g", "product_id": pid}})
    assert r.status_code == 422  # another brand's product is refused
    bad = client.post(f"/api/brands/{brand['id']}/runs", json={"workflow_key": "content_plan",
                      "input": {"start_date": "2026-12-20", "days": "500", "posts_per_week": "3"}})
    assert bad.status_code == 422


def test_content_plan_creates_calendar_drafts(client, brand):
    run = detail(client, start(client, brand, wf="content_plan", start_date="2026-12-20", days="30", posts_per_week="3")["id"])
    assert run["status"] == "waiting_approval"
    assert client.get(f"/api/brands/{brand['id']}/calendar").json() == []     # nothing lands before approval
    decide(client, run, action="approve")
    items = client.get(f"/api/brands/{brand['id']}/calendar").json()
    assert len(items) == 4 and all(i["status"] == "draft" and i["scheduled_for"] for i in items)
    assert detail(client, run["id"])["outcome"] == "4 calendar drafts created"


class Flaky:
    name, is_mock = "flaky", False

    def __init__(self):
        self.fail = True
        self.calls = 0

    def generate(self, task, system, prompt, **kw):
        self.calls += 1
        if self.fail:
            raise ProviderError("Gemini request failed: HTTP 429 quota")
        return MockProvider().generate(task, system, prompt)


def test_provider_failure_then_resume(client, brand):
    flaky = Flaky()
    app.dependency_overrides[provider_dep] = lambda: flaky
    run = detail(client, start(client, brand)["id"])
    assert run["status"] == "failed" and "429" in run["error"] and run["steps"][0]["status"] == "failed"
    assert client.post(f"/api/runs/{run['id']}/resume").status_code == 200  # still failing -> fails again
    assert detail(client, run["id"])["status"] == "failed"
    flaky.fail = False
    client.post(f"/api/runs/{run['id']}/resume")
    run = detail(client, run["id"])
    assert run["status"] == "waiting_approval" and [s["key"] for s in run["steps"]] == ["concepts", "pick"]
    assert client.post(f"/api/runs/{run['id']}/resume").status_code == 409  # only failed runs


class Garbage:
    name, is_mock = "garbage", False

    def generate(self, task, system, prompt, **kw):
        return AIResult("sorry, I cannot do JSON", 5, 5)


def test_invalid_json_fails_cleanly(client, brand):
    app.dependency_overrides[provider_dep] = lambda: Garbage()
    run = detail(client, start(client, brand)["id"])
    assert run["status"] == "failed" and "valid JSON" in run["error"]


def test_budget_caps(client, brand, monkeypatch):
    # monthly budget: the first step is allowed (0 used), the next is blocked once tokens are recorded
    monkeypatch.setattr(get_settings(), "ai_monthly_token_budget", 1)
    run = detail(client, start(client, brand)["id"])
    assert run["status"] == "waiting_approval"
    decide(client, run, action="approve", choice=0)
    run = detail(client, run["id"])
    assert run["status"] == "failed" and "Monthly token budget" in run["error"]
    # per-run cap
    monkeypatch.setattr(get_settings(), "ai_monthly_token_budget", 10**9)
    monkeypatch.setattr(get_settings(), "ai_run_token_cap", 10)
    run = detail(client, start(client, brand)["id"])
    decide(client, run, action="approve", choice=0)
    run = detail(client, run["id"])
    assert run["status"] == "failed" and "token cap" in run["error"]
    status = client.get("/api/ai/status").json()
    assert status["mock"] is True and status["tokens_used_this_month"] > 0
    # raising the budget lets the same run resume
    monkeypatch.setattr(get_settings(), "ai_run_token_cap", 10**9)
    client.post(f"/api/runs/{run['id']}/resume")
    assert detail(client, run["id"])["status"] == "waiting_approval"


def test_cancel_and_delete(client, brand):
    run = detail(client, start(client, brand)["id"])
    assert client.post(f"/api/runs/{run['id']}/cancel").json()["status"] == "cancelled"
    assert client.post(f"/api/runs/{run['id']}/cancel").status_code == 200   # cancelling twice is harmless
    assert client.delete(f"/api/runs/{run['id']}").status_code == 204
    assert client.get(f"/api/runs/{run['id']}").status_code == 404


def test_calendar_crud_and_rules(client, brand):
    bid = brand["id"]
    r = client.post(f"/api/brands/{bid}/calendar", json={"title": " Diwali teaser ", "content_type": "reel"})
    assert r.status_code == 201 and r.json()["title"] == "Diwali teaser"
    iid = r.json()["id"]
    bad = client.put(f"/api/brands/{bid}/calendar/{iid}", json={"title": "x", "status": "scheduled"})
    assert bad.status_code == 422                                              # scheduled needs a date
    ok = client.put(f"/api/brands/{bid}/calendar/{iid}", json={"title": "x", "status": "scheduled",
                    "scheduled_for": "2026-12-25T10:00:00+05:30", "hashtags": ["#a", " "]})
    assert ok.status_code == 200 and ok.json()["hashtags"] == ["#a"]
    assert len(client.get(f"/api/brands/{bid}/calendar?start=2026-12-01T00:00:00Z&end=2027-01-01T00:00:00Z").json()) == 1
    assert client.get(f"/api/brands/{bid}/calendar?start=2027-02-01T00:00:00Z").json() == []
    assert client.delete(f"/api/brands/{bid}/calendar/{iid}").status_code == 204


def test_agents_and_workflows_listing(client):
    agents = client.get("/api/agents").json()
    assert {a["key"] for a in agents if a["active"]} >= {"creative_director", "scriptwriter", "brand_guardian"}
    assert any(not a["active"] for a in agents)                                 # planned agents are labelled
    assert {w["key"] for w in client.get("/api/workflows").json()} == {"reel_script", "brand_strategy", "content_plan", "trend_scan", "market_entry", "reach_kit", "comment_replies", "growth_review"}


def test_backup_includes_runs_and_restores(client, brand):
    run = detail(client, start(client, brand)["id"])
    decide(client, run, action="approve", choice=0); run = detail(client, run["id"]); decide(client, run, action="approve")
    exported = client.get("/api/backup/export").json()
    assert len(exported["workflow_runs"]) == 1 and len(exported["artifacts"]) == 1 and exported["run_steps"]
    client.delete(f"/api/brands/{brand['id']}")
    r = client.post("/api/backup/import", content=json.dumps(exported)).json()
    assert r["by_table"]["workflow_runs"] == 1 and r["by_table"]["artifacts"] == 1


# ---------- providers ----------
def test_parse_json_variants():
    assert parse_json('```json\n{"a": 1}\n```') == {"a": 1}
    assert parse_json('Sure! {"a": {"b": 2}} hope that helps') == {"a": {"b": 2}}
    for bad in ("nothing", "[1,2]", ""):
        with pytest.raises(ValueError):
            parse_json(bad)


def _gemini(handler):
    return GeminiProvider("SECRET-KEY-123", "gemini-test", httpx.Client(transport=httpx.MockTransport(handler)))


def test_gemini_success_and_key_in_header_only():
    seen = {}

    def handler(req):
        seen["url"], seen["key"], seen["body"] = str(req.url), req.headers.get("x-goog-api-key"), json.loads(req.content)
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": '{"ok":true}'}]}}],
                                         "usageMetadata": {"promptTokenCount": 11, "candidatesTokenCount": 7}})
    res = _gemini(handler).generate("t", "sys", "hello")
    assert (res.text, res.tokens_in, res.tokens_out) == ('{"ok":true}', 11, 7)
    assert "SECRET-KEY-123" not in seen["url"] and seen["key"] == "SECRET-KEY-123"
    assert seen["body"]["generationConfig"]["responseMimeType"] == "application/json"
    assert seen["body"]["systemInstruction"]["parts"][0]["text"] == "sys"


def test_gemini_retries_then_errors_without_leaking_key(monkeypatch):
    monkeypatch.setattr(providers.time, "sleep", lambda s: None)
    calls = []

    def handler(req):
        calls.append(1)
        return httpx.Response(429, json={"error": {"message": "quota exceeded"}})
    with pytest.raises(ProviderError) as e:
        _gemini(handler).generate("t", "s", "p")
    assert len(calls) == 2 and "429" in str(e.value) and "SECRET-KEY-123" not in str(e.value)

    calls.clear()
    with pytest.raises(ProviderError):
        _gemini(lambda r: (calls.append(1), httpx.Response(401, json={}))[1]).generate("t", "s", "p")
    assert len(calls) == 1                                                      # auth errors are not retried


def test_gemini_blocked_and_empty():
    with pytest.raises(ProviderError, match="SAFETY"):
        _gemini(lambda r: httpx.Response(200, json={"promptFeedback": {"blockReason": "SAFETY"}})).generate("t", "s", "p")
    with pytest.raises(ProviderError, match="empty"):
        _gemini(lambda r: httpx.Response(200, json={"candidates": [{"content": {"parts": []}, "finishReason": "MAX_TOKENS"}]})).generate("t", "s", "p")


def test_provider_selection(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "ai_provider", "auto"); monkeypatch.setattr(s, "gemini_api_key", None)
    assert providers.get_provider().is_mock
    monkeypatch.setattr(s, "gemini_api_key", "k")
    assert providers.get_provider().name == "gemini"
    monkeypatch.setattr(s, "ai_provider", "mock")
    assert providers.get_provider().is_mock
    monkeypatch.setattr(s, "ai_provider", "gemini"); monkeypatch.setattr(s, "gemini_api_key", None)
    with pytest.raises(ProviderError):
        providers.get_provider()


# ---------- external live search ----------
def test_external_search_feeds_gemini_and_returns_sources(monkeypatch):
    from app.ai import websearch
    s = get_settings()
    monkeypatch.setattr(s, "tavily_api_key", "TAV-SECRET")
    seen = {"gem": [], "tav": []}

    def tav(req):
        seen["tav"].append((req.headers.get("authorization"), json.loads(req.content)["query"]))
        return httpx.Response(200, json={"results": [{"title": "Silver reel trends", "url": "https://ex.com/a", "content": "slow zoom macro reels", "published_date": "2026-12-10"}]})
    monkeypatch.setattr(websearch, "get_search_client", lambda: websearch.Tavily("TAV-SECRET", httpx.Client(transport=httpx.MockTransport(tav))))
    monkeypatch.setattr(providers, "get_search_client", websearch.get_search_client)

    def gem(req):
        body = json.loads(req.content)
        seen["gem"].append(body)
        text = '{"queries":["silver jewellery reel trends india"]}' if "web-search queries" in body["systemInstruction"]["parts"][0]["text"] else '{"ok":true}'
        assert "tools" not in body                                  # native Google Search is NOT used
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": text}]}}], "usageMetadata": {"promptTokenCount": 5, "candidatesTokenCount": 3}})
    res = _gemini(gem).generate("trend_scan", "sys", "what is trending", search=True)
    assert res.sources == [{"title": "Silver reel trends", "uri": "https://ex.com/a"}]
    assert seen["tav"] == [("Bearer TAV-SECRET", "silver jewellery reel trends india")]
    assert "LIVE WEB RESULTS" in seen["gem"][1]["contents"][0]["parts"][0]["text"] and res.tokens_in == 10


def test_external_search_error_is_friendly(monkeypatch):
    from app.ai import websearch
    monkeypatch.setattr(providers, "get_search_client",
                        lambda: websearch.Tavily("k", httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(429)))))
    ok = lambda r: httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": '{"queries":["x"]}'}]}}]})
    with pytest.raises(ProviderError, match="Tavily search failed"):
        _gemini(ok).generate("t", "s", "p", search=True)


def test_brave_adapter_parses():
    from app.ai.websearch import Brave
    h = lambda r: httpx.Response(200, json={"web": {"results": [{"title": "T", "url": "https://b.com", "description": "d", "age": "2 days ago"}]}}) if r.headers.get("x-subscription-token") == "K" else httpx.Response(401)
    hits = Brave("K", httpx.Client(transport=httpx.MockTransport(h))).search("q")
    assert hits[0].url == "https://b.com" and hits[0].date == "2 days ago"
