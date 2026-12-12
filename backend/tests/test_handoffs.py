import io

import pytest

from app.models import Artifact


@pytest.fixture()
def brand(client):
    return client.post("/api/brands", json={"name": "Chhajed Silver Palace", "category": "Jewellery"}).json()


def _script(client, brand):
    # artifacts are created by workflows; insert directly through the app's own session override
    from app.database import get_session_factory
    from app.main import app
    Session = app.dependency_overrides[get_session_factory]()
    with Session() as db:
        a = Artifact(brand_id=brand["id"], kind="script", title="Ring reel", content={
            "hooks": ["Silver that speaks"], "voiceover": "Pure 925 silver, made to be loved.",
            "scenes": [{"n": 1, "shot": "macro ring", "camera": "slow zoom", "on_screen_text": "925", "voiceover": "Pure silver"}]})
        db.add(a); db.commit()
        return a.id


def test_tools_list(client):
    keys = {t["key"] for t in client.get("/api/handoff-tools").json()}
    assert {"veo", "elevenlabs", "capcut"} <= keys


def test_voiceover_brief_from_script_and_return_flow(client, brand):
    aid = _script(client, brand)
    r = client.post(f"/api/brands/{brand['id']}/handoffs", json={"tool_key": "elevenlabs", "purpose": "voiceover", "artifact_id": aid})
    assert r.status_code == 201
    h = r.json()
    assert "Pure 925 silver" in h["brief"] and h["status"] == "waiting" and h["artifact_id"] == aid
    bad = client.post(f"/api/handoffs/{h['id']}/return", files={"file": ("x.exe", io.BytesIO(b"zz"))})
    assert bad.status_code == 422
    ok = client.post(f"/api/handoffs/{h['id']}/return", files={"file": ("vo.mp3", io.BytesIO(b"ID3data"))}, data={"rights": "licensed"})
    assert ok.status_code == 201
    a = ok.json()
    assert a["rights"] == "licensed" and "ElevenLabs" in a["license_note"]
    got = client.get(f"/api/brands/{brand['id']}/handoffs").json()[0]
    assert got["status"] == "returned" and got["returned_asset_id"] == a["id"]
    again = client.post(f"/api/handoffs/{h['id']}/return", files={"file": ("vo.mp3", io.BytesIO(b"ID3data"))})
    assert again.status_code == 422


def test_video_brief_has_product_guardrail_and_validation(client, brand):
    aid = _script(client, brand)
    h = client.post(f"/api/brands/{brand['id']}/handoffs", json={"tool_key": "veo", "purpose": "video_clip", "artifact_id": aid, "scene": 1}).json()
    assert "source of truth" in h["brief"] and "macro ring" in h["brief"]
    assert client.post(f"/api/brands/{brand['id']}/handoffs", json={"tool_key": "veo", "purpose": "video_clip", "artifact_id": aid, "scene": 9}).status_code == 422
    assert client.post(f"/api/brands/{brand['id']}/handoffs", json={"tool_key": "nope", "purpose": "edit"}).status_code == 422
    assert client.post("/api/brands/missing/handoffs", json={"tool_key": "veo", "purpose": "edit"}).status_code == 404


def test_cancel_and_delete(client, brand):
    h = client.post(f"/api/brands/{brand['id']}/handoffs", json={"tool_key": "canva", "purpose": "design", "notes": "poster"}).json()
    assert client.post(f"/api/handoffs/{h['id']}/cancel").json()["status"] == "cancelled"
    assert client.delete(f"/api/handoffs/{h['id']}").status_code == 204
