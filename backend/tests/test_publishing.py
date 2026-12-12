import io
import json

import httpx
import pytest

from app.config import get_settings
from app.integrations import instagram as ig
from app.services import publishing


@pytest.fixture()
def brand(client):
    return client.post("/api/brands", json={"name": "Chhajed Silver Palace"}).json()


@pytest.fixture()
def item(client, brand, tmp_path, monkeypatch):
    from app.storage import LocalStorage, get_storage
    from app.main import app
    app.dependency_overrides[get_storage] = lambda: LocalStorage(tmp_path)
    bid = brand["id"]
    asset = client.post(f"/api/brands/{bid}/assets", files={"file": ("reel.mp4", io.BytesIO(b"\0" * 2000))}, data={"rights": "owned"}).json()
    it = client.post(f"/api/brands/{bid}/calendar", json={"title": "Reel", "content_type": "reel", "caption": "Pure silver",
                                                          "hashtags": ["#silver"], "media_asset_id": asset["id"]}).json()
    return {"bid": bid, "id": it["id"], "asset": asset["id"], "tmp": tmp_path}


def url(i, tail):
    return f"/api/brands/{i['bid']}/calendar/{i['id']}/{tail}"


def test_cannot_self_approve_through_edit(client, item):
    r = client.put(f"/api/brands/{item['bid']}/calendar/{item['id']}", json={"title": "Reel", "status": "approved"})
    assert r.status_code == 422
    assert client.post(f"/api/brands/{item['bid']}/calendar", json={"title": "x", "status": "published"}).status_code == 422


def test_preflight_blocks_bad_posts(client, brand):
    bid = brand["id"]
    it = client.post(f"/api/brands/{bid}/calendar", json={"title": "Empty", "content_type": "reel"}).json()
    pf = client.get(f"/api/brands/{bid}/calendar/{it['id']}/preflight").json()
    assert not pf["ok"] and any("caption" in p.lower() for p in pf["problems"]) and any("video" in p.lower() for p in pf["problems"])
    assert client.post(f"/api/brands/{bid}/calendar/{it['id']}/approve").status_code == 422
    too_many = client.post(f"/api/brands/{bid}/calendar", json={"title": "t", "caption": "c" * 2300}).json()
    assert any("2200" in p for p in client.get(f"/api/brands/{bid}/calendar/{too_many['id']}/preflight").json()["problems"])


def test_unknown_rights_block(client, brand, item):
    a = client.post(f"/api/brands/{item['bid']}/assets", files={"file": ("x.mp4", io.BytesIO(b"\0" * 500))}, data={"rights": "unknown"}).json()
    client.put(f"/api/brands/{item['bid']}/calendar/{item['id']}", json={"title": "Reel", "caption": "c", "media_asset_id": a["id"]})
    assert client.post(url(item, "approve")).status_code == 422


def test_approve_edit_withdraws_and_publish_needs_connection(client, item):
    assert client.post(url(item, "publish")).status_code == 422                 # not approved
    ok = client.post(url(item, "approve"))
    assert ok.status_code == 200 and ok.json()["status"] == "approved" and ok.json()["approved_at"]
    assert client.post(url(item, "publish")).status_code == 422                 # Instagram not connected
    edited = client.put(f"/api/brands/{item['bid']}/calendar/{item['id']}", json={"title": "Reel", "caption": "changed", "media_asset_id": item["asset"]}).json()
    assert edited["status"] == "draft" and edited["approved_at"] is None


def test_manual_publish_flow(client, item):
    assert client.post(url(item, "mark-published"), json={}).status_code == 422   # needs approval
    client.post(url(item, "approve"))
    assert client.post(url(item, "mark-published"), json={"post_url": "javascript:x"}).status_code == 422
    r = client.post(url(item, "mark-published"), json={"post_url": "https://instagram.com/reel/abc"})
    assert r.status_code == 200 and r.json()["status"] == "published" and r.json()["post_url"].endswith("abc")
    assert client.put(f"/api/brands/{item['bid']}/calendar/{item['id']}", json={"title": "n"}).status_code == 409
    assert client.get(url(item, "attempts")).json()[0]["method"] == "manual"


def test_instagram_api_publish_with_mock_transport(client, item, monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "ig_user_id", "17841"); monkeypatch.setattr(s, "ig_access_token", "IG-SECRET")
    calls = []

    def handler(req):
        calls.append((req.method, req.url.path, req.headers.get("authorization")))
        p = req.url.path
        if p.endswith("/17841/media"):
            assert b"REELS" in req.content and b"Pure+silver" in req.content or b"Pure%20silver" in req.content
            return httpx.Response(200, json={"id": "C1"})
        if "ig-api-upload" in p:
            assert req.headers["file_size"] == "2000" and req.headers["authorization"] == "OAuth IG-SECRET"
            return httpx.Response(200, json={"success": True})
        if p.endswith("/C1"):
            return httpx.Response(200, json={"status_code": "FINISHED"})
        if p.endswith("/media_publish"):
            return httpx.Response(200, json={"id": "M9"})
        if p.endswith("/M9"):
            return httpx.Response(200, json={"permalink": "https://www.instagram.com/reel/XYZ/"})
        return httpx.Response(404)
    real = ig.InstagramClient
    client.post(url(item, "approve"))
    # run synchronously through the service with the mocked client
    from app.database import get_session_factory
    from app.main import app
    from app.storage import get_storage
    sf = app.dependency_overrides[get_session_factory]()
    with sf() as db:
        from app.models import CalendarItem
        att = publishing.start_attempt(db, app.dependency_overrides[get_storage](), db.get(CalendarItem, item["id"]))
        with pytest.raises(publishing.PublishError, match="already running"):
            publishing.start_attempt(db, app.dependency_overrides[get_storage](), db.get(CalendarItem, item["id"]))
        aid = att.id
    monkeypatch.undo()
    monkeypatch.setattr(s, "ig_user_id", "17841"); monkeypatch.setattr(s, "ig_access_token", "IG-SECRET")
    publishing.run_attempt(sf, aid, app.dependency_overrides[get_storage](),
                           lambda: real(httpx.Client(transport=httpx.MockTransport(handler)), sleep=lambda x: None))
    got = client.get(f"/api/brands/{item['bid']}/calendar").json()[0]
    assert got["status"] == "published" and got["post_url"].endswith("XYZ/")
    assert [c[1].split("/")[-1] for c in calls][:2] == ["media", "C1"] and all("IG-SECRET" not in c[1] for c in calls)
    assert client.get(url(item, "attempts")).json()[0]["status"] == "success"


def test_instagram_failure_is_reported_without_token(client, item, monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "ig_user_id", "1"); monkeypatch.setattr(s, "ig_access_token", "IG-SECRET")
    c = ig.InstagramClient(httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(400, json={"error": {"code": 190, "message": "Invalid OAuth access token IG-SECRET"}}))))
    f = item["tmp"] / "v.mp4"; f.write_bytes(b"1234")
    with pytest.raises(ig.InstagramError) as e:
        c.publish_reel(f, "cap")
    assert "expired" in str(e.value) and "IG-SECRET" not in str(e.value)


def test_status_and_unconfigured(client):
    assert client.get("/api/instagram/status").json()["configured"] is False
    assert client.post("/api/instagram/test").status_code == 422
