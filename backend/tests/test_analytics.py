import io

import httpx
import pytest

from app.config import get_settings
from app.integrations import instagram as ig


@pytest.fixture()
def post(client, tmp_path):
    from app.main import app
    from app.storage import LocalStorage, get_storage
    app.dependency_overrides[get_storage] = lambda: LocalStorage(tmp_path)
    b = client.post("/api/brands", json={"name": "Chhajed Silver Palace"}).json()
    bid = b["id"]
    a = client.post(f"/api/brands/{bid}/assets", files={"file": ("r.mp4", io.BytesIO(b"\0" * 900))}, data={"rights": "owned"}).json()

    def make(title="Reel", ctype="reel"):
        it = client.post(f"/api/brands/{bid}/calendar", json={"title": title, "content_type": ctype, "caption": "c", "media_asset_id": a["id"]}).json()
        client.post(f"/api/brands/{bid}/calendar/{it['id']}/approve")
        client.post(f"/api/brands/{bid}/calendar/{it['id']}/mark-published", json={"post_url": "https://instagram.com/reel/x"})
        return it["id"]
    return {"bid": bid, "make": make}


def test_empty_summary_is_honest(client, post):
    s = client.get(f"/api/brands/{post['bid']}/analytics").json()
    assert s["posts"] == [] and any("No published posts" in n for n in s["notes"])


def test_metrics_need_published_post_and_valid_numbers(client, post):
    bid = post["bid"]
    draft = client.post(f"/api/brands/{bid}/calendar", json={"title": "d"}).json()
    assert client.post(f"/api/brands/{bid}/calendar/{draft['id']}/metrics", json={"reach": 5}).status_code == 422
    iid = post["make"]()
    url = f"/api/brands/{bid}/calendar/{iid}/metrics"
    assert client.post(url, json={}).status_code == 422                       # nothing entered
    assert client.post(url, json={"reach": -1}).status_code == 422
    assert client.post(url, json={"reach": 1000, "likes": 50, "saves": 30}).status_code == 201


def test_summary_rates_missing_vs_zero_and_small_samples(client, post):
    bid = post["bid"]
    a, b = post["make"]("A", "reel"), post["make"]("B", "post")
    client.post(f"/api/brands/{bid}/calendar/{a}/metrics", json={"reach": 1000, "likes": 80, "comments": 10, "saves": 10, "shares": 0})
    client.post(f"/api/brands/{bid}/calendar/{b}/metrics", json={"likes": 5})            # no reach -> no rate
    s = client.get(f"/api/brands/{bid}/analytics").json()
    pa = next(p for p in s["posts"] if p["title"] == "A"); pb = next(p for p in s["posts"] if p["title"] == "B")
    assert pa["engagement_rate"] == 10.0 and pb["engagement_rate"] is None and pb["metrics"]["reach"] is None
    assert s["totals"]["shares"]["sum"] == 0 and s["totals"]["views"]["sum"] is None   # 0 is real, missing stays missing
    assert all(g["enough_data"] is False for g in s["by_type"])
    assert any("hints" in n or "Only 2" in n for n in s["notes"])
    # a newer snapshot replaces the older one in the summary
    client.post(f"/api/brands/{bid}/calendar/{a}/metrics", json={"reach": 2000, "likes": 80})
    s = client.get(f"/api/brands/{bid}/analytics").json()
    assert next(p for p in s["posts"] if p["title"] == "A")["metrics"]["reach"] == 2000
    mid = client.get(f"/api/brands/{bid}/calendar/{a}/metrics").json()[0]["id"]
    assert client.delete(f"/api/brands/{bid}/metrics/{mid}").status_code == 204


def test_instagram_insights_parsing_and_unavailable(client, post, monkeypatch):
    s = get_settings(); monkeypatch.setattr(s, "ig_user_id", "1"); monkeypatch.setattr(s, "ig_access_token", "TOK")
    h = lambda r: httpx.Response(200, json={"data": [{"name": "reach", "values": [{"value": 900}]}, {"name": "saved", "values": [{"value": 12}]},
                                                      {"name": "likes", "total_value": {"value": 70}}]})
    got = ig.InstagramClient(httpx.Client(transport=httpx.MockTransport(h))).media_insights("M1")
    assert got == {"reach": 900, "saves": 12, "likes": 70}
    iid = post["make"]()
    r = client.post(f"/api/brands/{post['bid']}/calendar/{iid}/metrics/fetch")
    assert r.status_code == 422 and "by hand" in r.json()["detail"]            # published manually: no media id


def test_growth_review_needs_numbers_then_runs(client, post):
    bid = post["bid"]
    start = lambda: client.post(f"/api/brands/{bid}/runs", json={"workflow_key": "growth_review", "input": {}})
    assert start().status_code == 422
    iid = post["make"]()
    client.post(f"/api/brands/{bid}/calendar/{iid}/metrics", json={"reach": 1000, "likes": 40})
    r = start()
    assert r.status_code == 201
    run = client.get(f"/api/runs/{r.json()['id']}").json()
    assert run["status"] == "waiting_approval" and "reach=1000" in run["steps"][0]["prompt"]
