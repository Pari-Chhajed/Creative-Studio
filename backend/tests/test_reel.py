import subprocess
import sys
from pathlib import Path

import pytest

from app.main import app
from app.media import ffmpeg as ff
from app.services import render
from app.storage import LocalStorage, get_storage


@pytest.fixture()
def storage(tmp_path):
    st = LocalStorage(tmp_path / "store")
    app.dependency_overrides[get_storage] = lambda: st
    yield st
    app.dependency_overrides.pop(get_storage, None)


@pytest.fixture()
def brand(client, storage):
    return client.post("/api/brands", json={"name": "Chhajed Silver Palace", "category": "Silver jewellery"}).json()


@pytest.fixture(scope="session")
def media(tmp_path_factory):
    d = tmp_path_factory.mktemp("media")
    exe = ff.find_ffmpeg()

    def make(name, *args):
        subprocess.run([exe, "-y", "-loglevel", "error", *args, str(d / name)], check=True)
        return d / name
    return {
        "red": make("red.png", "-f", "lavfi", "-i", "color=c=red:s=800x800", "-frames:v", "1"),
        "blue": make("blue.png", "-f", "lavfi", "-i", "color=c=blue:s=1200x600", "-frames:v", "1"),
        "tone": make("tone.wav", "-f", "lavfi", "-i", "sine=frequency=440:duration=8"),
        "voice": make("voice.wav", "-f", "lavfi", "-i", "sine=frequency=220:duration=2"),
        "clip": make("clip.mp4", "-f", "lavfi", "-i", "testsrc=duration=3:size=640x360:rate=25", "-f", "lavfi", "-i", "sine=duration=3",
                     "-shortest", "-c:v", "libx264", "-c:a", "aac", "-pix_fmt", "yuv420p"),
        "silent": make("silent.mp4", "-f", "lavfi", "-i", "testsrc=duration=2:size=320x240:rate=25", "-c:v", "libx264", "-pix_fmt", "yuv420p"),
        "junk": d / "junk.png",
    }


def upload(client, brand, path: Path, name=None, rights="owned", content=None, **form):
    data = content if content is not None else path.read_bytes()
    r = client.post(f"/api/brands/{brand['id']}/assets", files={"file": (name or path.name, data)}, data={"rights": rights, **form})
    assert r.status_code == 201, r.text
    return r.json()


def start(client, brand, kind, params, expect=201):
    r = client.post(f"/api/brands/{brand['id']}/renders", json={"kind": kind, "params": params, "title": "Test reel"})
    assert r.status_code == expect, r.text
    return r.json()


def job(client, j):
    return client.get(f"/api/renders/{j['id']}").json()


def probe_asset(client, storage, asset_id):
    a = next(x for x in client.get(f"/api/brands/{BRAND}/assets").json() if x["id"] == asset_id)
    return a, ff.probe(storage.root / client_key(asset_id))


BRAND = None


def client_key(asset_id):  # storage key lookup through the DB override
    from app.models import Asset
    from app.main import app as a
    from app.database import get_db
    db = next(a.dependency_overrides[get_db]())
    return db.get(Asset, asset_id).storage_key


def out_info(client, storage, brand, j):
    global BRAND
    BRAND = brand["id"]
    j = job(client, j)
    assert j["status"] == "done", j
    asset, info = probe_asset(client, storage, j["output_asset_id"])
    return j, asset, info


def test_status(client):
    s = client.get("/api/reel/status").json()
    assert s["ffmpeg"] is True and "photos_to_reel" in s["kinds"]


def test_photos_to_reel_real_render(client, brand, storage, media):
    a, b = upload(client, brand, media["red"]), upload(client, brand, media["blue"])
    j = start(client, brand, "photos_to_reel", {"image_asset_ids": [a["id"], b["id"]], "seconds_per_image": 1.5,
                                                "captions": ["Handmade anklet", ""]})
    j, asset, info = out_info(client, storage, brand, j)
    assert (info.width, info.height) == (1080, 1920) and abs(info.duration - 3.0) < 0.3 and not info.has_audio
    assert asset["kind"] == "video" and asset["mime_type"] == "video/mp4" and asset["rights"] == "owned" and j["warnings"] == []


def test_no_motion_and_hindi_caption(client, brand, storage, media):
    a = upload(client, brand, media["red"])
    j = start(client, brand, "photos_to_reel", {"image_asset_ids": [a["id"]], "seconds_per_image": 2, "motion": "none", "captions": ["चांदी की पायल"]})
    _, _, info = out_info(client, storage, brand, j)
    assert (info.width, info.height) == (1080, 1920) and abs(info.duration - 2.0) < 0.3


def test_music_and_voice_are_mixed(client, brand, storage, media):
    a = upload(client, brand, media["red"])
    m = upload(client, brand, media["tone"], rights="licensed", license_source="Royalty-free library", permitted_use="commercial, 12 months")
    v = upload(client, brand, media["voice"])
    assert m["license_source"] == "Royalty-free library" and m["permitted_use"].startswith("commercial")
    j = start(client, brand, "photos_to_reel", {"image_asset_ids": [a["id"]], "seconds_per_image": 3,
                                                "music_asset_id": m["id"], "voice_asset_id": v["id"]})
    j, asset, info = out_info(client, storage, brand, j)
    assert info.has_audio and abs(info.duration - 3.0) < 0.3
    assert asset["rights"] == "licensed"                      # most restrictive of owned image / licensed music / owned voice


def test_unknown_audio_rights_are_refused_unless_confirmed(client, brand, storage, media):
    a = upload(client, brand, media["red"])
    m = upload(client, brand, media["tone"], rights="unknown")
    p = {"image_asset_ids": [a["id"]], "seconds_per_image": 2, "music_asset_id": m["id"]}
    r = client.post(f"/api/brands/{brand['id']}/renders", json={"kind": "photos_to_reel", "params": p})
    assert r.status_code == 422 and "unknown usage rights" in r.json()["detail"]
    j = start(client, brand, "photos_to_reel", {**p, "confirm_audio_rights": True})
    j, asset, _ = out_info(client, storage, brand, j)
    assert asset["rights"] == "unknown" and any("on your confirmation" in w for w in j["warnings"])


def test_validation_errors(client, brand, storage, media):
    img = upload(client, brand, media["red"])
    vid = upload(client, brand, media["clip"])
    other = client.post("/api/brands", json={"name": "Planner"}).json()
    foreign = upload(client, other, media["red"])
    bad = [("photos_to_reel", {"image_asset_ids": []}), ("photos_to_reel", {"image_asset_ids": [vid["id"]]}),
           ("photos_to_reel", {"image_asset_ids": [foreign["id"]]}), ("photos_to_reel", {"image_asset_ids": ["nope"]}),
           ("photos_to_reel", {"image_asset_ids": [img["id"]] * 12, "seconds_per_image": 8}),   # > 90 s
           ("photos_to_reel", {"image_asset_ids": [img["id"]], "seconds_per_image": 0.1}),
           ("photos_to_reel", {"image_asset_ids": [img["id"]], "music_asset_id": img["id"]}),   # image used as audio
           ("video_to_vertical", {"video_asset_id": img["id"]}), ("video_to_vertical", {"video_asset_id": vid["id"], "start_s": 99}),
           ("nonsense", {})]
    for kind, params in bad:
        r = client.post(f"/api/brands/{brand['id']}/renders", json={"kind": kind, "params": params})
        assert r.status_code == 422, (kind, params, r.text)
    assert client.get(f"/api/brands/{brand['id']}/renders").json() == []              # nothing queued for bad requests


def test_corrupt_image_fails_cleanly(client, brand, storage, media):
    bad = upload(client, brand, media["junk"], content=b"this is not an image at all")
    j = start(client, brand, "photos_to_reel", {"image_asset_ids": [bad["id"]]})
    j = job(client, j)
    assert j["status"] == "failed" and "FFmpeg could not render" in j["error"] and j["output_asset_id"] is None
    assert len(client.get(f"/api/brands/{brand['id']}/assets").json()) == 1          # no half-made output asset
    assert not [p for p in storage.root.rglob("*.mp4")]


@pytest.mark.parametrize("fit", ["blur_pad", "crop"])
def test_video_to_vertical_keeps_audio(client, brand, storage, media, fit):
    v = upload(client, brand, media["clip"], rights="influencer_permitted")
    j = start(client, brand, "video_to_vertical", {"video_asset_id": v["id"], "start_s": 0.5, "duration_s": 2, "fit": fit, "caption": "New drop"})
    j, asset, info = out_info(client, storage, brand, j)
    assert (info.width, info.height) == (1080, 1920) and info.has_audio and abs(info.duration - 2.0) < 0.3
    assert asset["rights"] == "influencer_permitted" and any("consent" in w for w in j["warnings"])


def test_video_without_audio_track(client, brand, storage, media):
    v = upload(client, brand, media["silent"])
    j = start(client, brand, "video_to_vertical", {"video_asset_id": v["id"]})
    _, _, info = out_info(client, storage, brand, j)
    assert (info.width, info.height) == (1080, 1920) and not info.has_audio


def test_job_delete_keeps_the_video(client, brand, storage, media):
    a = upload(client, brand, media["red"])
    j = start(client, brand, "photos_to_reel", {"image_asset_ids": [a["id"]], "seconds_per_image": 1})
    n = len(client.get(f"/api/brands/{brand['id']}/assets").json())
    assert client.delete(f"/api/renders/{j['id']}").status_code == 204
    assert len(client.get(f"/api/brands/{brand['id']}/assets").json()) == n and client.get(f"/api/renders/{j['id']}").status_code == 404


def test_audio_graph_ducks_music_under_voice():
    assert render.audio_graph({}, 5) is None
    g = render.audio_graph({"music": (1, 0.25), "voice": (2, 1.0)}, 10)
    assert "sidechaincompress" in g and "loudnorm" in g and g.endswith("[aout]")
    assert "sidechaincompress" not in render.audio_graph({"music": (1, 0.25)}, 10)
    assert "[orig]" in render.audio_graph({"orig": (0, 1.0), "voice": (1, 1.0)}, 3)


def test_ffmpeg_args_never_go_through_a_shell(monkeypatch, tmp_path):
    seen = {}

    def fake(args, **kw):
        seen["args"], seen["shell"] = args, kw.get("shell", False)
        return subprocess.CompletedProcess(args, 0, "", "")
    monkeypatch.setattr(ff.subprocess, "run", fake)
    ff.run(["-i", "a; rm -rf /"], tmp_path, 5)
    assert isinstance(seen["args"], list) and seen["shell"] is False and "a; rm -rf /" in seen["args"]


def test_srt_export_from_script(client, brand):
    from app.models import Artifact
    from app.database import get_db
    db = next(app.dependency_overrides[get_db]())
    art = Artifact(brand_id=brand["id"], kind="script", title="Script: x", content={"script": {"subtitles": ["One", "Two"]}})
    bare = Artifact(brand_id=brand["id"], kind="script", title="Script: y", content={"script": {}})
    db.add_all([art, bare]); db.commit()
    r = client.get(f"/api/brands/{brand['id']}/artifacts/{art.id}/srt?seconds_each=2")
    assert r.status_code == 200 and "00:00:00,000 --> 00:00:01,900\nOne" in r.text and "00:00:02,000 --> 00:00:03,900\nTwo" in r.text
    assert client.get(f"/api/brands/{brand['id']}/artifacts/{bare.id}/srt").status_code == 422
    assert client.get(f"/api/brands/{brand['id']}/artifacts/{art.id}/srt?seconds_each=99").status_code == 422


@pytest.mark.skipif(sys.platform != "win32", reason="uses the Windows speech engine")
def test_draft_voiceover_is_marked_unverified(client, brand, storage):
    assert client.post(f"/api/brands/{brand['id']}/voiceover", json={"text": "  "}).status_code == 422
    r = client.post(f"/api/brands/{brand['id']}/voiceover", json={"text": "Hello from the studio.", "title": "Draft VO"})
    assert r.status_code == 201, r.text
    a = r.json()
    assert a["kind"] == "audio" and a["rights"] == "unknown" and a["size_bytes"] > 1000 and "Windows" in a["license_note"]
    assert (storage.root / client_key_for(a["id"])).exists()


def client_key_for(asset_id):
    return client_key(asset_id)


def test_audio_licence_fields_can_be_edited(client, brand, media):
    m = upload(client, brand, media["tone"], rights="unknown")
    p = client.patch(f"/api/brands/{brand['id']}/assets/{m['id']}", json={"rights": "licensed", "license_source": "Pixabay",
                                                                          "permitted_use": "commercial, no attribution"}).json()
    assert (p["rights"], p["license_source"], p["permitted_use"]) == ("licensed", "Pixabay", "commercial, no attribution")


def test_gemini_and_elevenlabs_voice_engines(client, brand, storage, monkeypatch):
    import base64
    import httpx
    from app.config import get_settings
    from app.services import voiceover
    s = get_settings()
    monkeypatch.setattr(s, "gemini_api_key", "G-SECRET"); monkeypatch.setattr(s, "elevenlabs_api_key", "E-SECRET")
    monkeypatch.setattr(s, "elevenlabs_voice_id", "voice123")
    seen = []

    def handler(req):
        seen.append((str(req.url), req.headers.get("x-goog-api-key"), req.headers.get("xi-api-key")))
        if "generativelanguage" in str(req.url):
            return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"inlineData": {"data": base64.b64encode(b"\0\1" * 500).decode()}}]}}]})
        return httpx.Response(200, content=b"ID3" + b"x" * 300)
    monkeypatch.setattr(voiceover, "_http", lambda: httpx.Client(transport=httpx.MockTransport(handler)))
    g = client.post(f"/api/brands/{brand['id']}/voiceover", json={"text": "Namaste", "engine": "gemini"})
    assert g.status_code == 201 and g.json()["mime_type"] == "audio/wav" and g.json()["rights"] == "unknown"
    e = client.post(f"/api/brands/{brand['id']}/voiceover", json={"text": "Namaste", "engine": "elevenlabs"})
    assert e.status_code == 201 and e.json()["mime_type"] == "audio/mpeg" and "free plan" in e.json()["license_note"]
    assert all("SECRET" not in u for u, _, _ in seen)
    assert (seen[0][1], seen[1][2]) == ("G-SECRET", "E-SECRET")
    assert client.post(f"/api/brands/{brand['id']}/voiceover", json={"text": "x", "engine": "bogus"}).status_code == 422
    monkeypatch.setattr(s, "elevenlabs_api_key", None)
    assert client.post(f"/api/brands/{brand['id']}/voiceover", json={"text": "x", "engine": "elevenlabs"}).status_code == 422
