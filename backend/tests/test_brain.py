import io
import json

import pytest

import app.routers.brain as brain_router
import app.routers.brands as brands_router
from app.main import app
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


def test_profile_empty_then_saved(client, brand):
    bid = brand["id"]
    assert client.get(f"/api/brands/{bid}/profile").json()["story"] is None
    r = client.put(f"/api/brands/{bid}/profile", json={
        "tone_of_voice": " warm, premium ", "colors": ["#1b3a2f", " ", "#d4af37"], "socials": {"instagram": "@csp", "": "x"},
        "claims_restricted": "Never say 'pure 999 silver' without hallmark"})
    assert r.status_code == 200
    body = client.get(f"/api/brands/{bid}/profile").json()
    assert body["tone_of_voice"] == "warm, premium" and body["colors"] == ["#1b3a2f", "#d4af37"]
    assert body["socials"] == {"instagram": "@csp"}
    assert client.get("/api/brands/nope/profile").status_code == 404


def test_products_and_knowledge_scoped_to_brand(client, brand):
    bid = brand["id"]
    other = client.post("/api/brands", json={"name": "Planner"}).json()["id"]
    p = client.post(f"/api/brands/{bid}/products", json={"name": "Silver anklet", "features": ["925", " "],
                                                         "restrictions": "never change stone count"}).json()
    assert p["features"] == ["925"]
    assert client.put(f"/api/brands/{other}/products/{p['id']}", json={"name": "x"}).status_code == 404  # cross-brand blocked
    assert client.put(f"/api/brands/{bid}/products/{p['id']}", json={"name": "Anklet v2"}).json()["name"] == "Anklet v2"

    k = client.post(f"/api/brands/{bid}/knowledge", json={"kind": "influencer", "title": "Riya",
                    "meta": {"consent": "written, 6 months"}}).json()
    assert client.get(f"/api/brands/{bid}/knowledge?kind=competitor").json() == []
    assert len(client.get(f"/api/brands/{bid}/knowledge?kind=influencer").json()) == 1
    assert client.post(f"/api/brands/{bid}/knowledge", json={"kind": "bogus", "title": "x"}).status_code == 422
    assert client.delete(f"/api/brands/{bid}/knowledge/{k['id']}").status_code == 204
    assert client.delete(f"/api/brands/{bid}/products/{p['id']}").status_code == 204


def test_upload_download_delete(client, brand, storage):
    bid = brand["id"]
    r = client.post(f"/api/brands/{bid}/assets", files={"file": ("../../ring.JPG", b"\xff\xd8fakejpeg", "image/jpeg")},
                    data={"rights": "owned", "notes": "hero shot"})
    assert r.status_code == 201, r.text
    a = r.json()
    assert a["kind"] == "image" and a["original_name"] == "ring.JPG" and a["rights"] == "owned"
    got = client.get(f"/api/assets/{a['id']}/file")
    assert got.content == b"\xff\xd8fakejpeg" and got.headers["x-content-type-options"] == "nosniff"
    assert client.patch(f"/api/brands/{bid}/assets/{a['id']}", json={"rights": "licensed"}).json()["rights"] == "licensed"
    assert client.delete(f"/api/brands/{bid}/assets/{a['id']}").status_code == 204
    assert client.get(f"/api/assets/{a['id']}/file").status_code == 404
    assert not any((storage.root).rglob("*.JPG")) and not any(storage.root.rglob("*.jpg"))


@pytest.mark.parametrize("fname", ["evil.svg", "page.html", "run.exe", "noext"])
def test_upload_rejects_unsafe_types(client, brand, fname):
    r = client.post(f"/api/brands/{brand['id']}/assets", files={"file": (fname, b"data", "application/octet-stream")})
    assert r.status_code == 422


def test_upload_limits_and_empty(client, brand, monkeypatch, storage):
    from app.config import get_settings
    monkeypatch.setattr(get_settings(), "max_upload_bytes", 10)
    assert client.post(f"/api/brands/{brand['id']}/assets", files={"file": ("a.png", b"x" * 50)}).status_code == 422
    monkeypatch.setattr(get_settings(), "max_upload_bytes", 1000)
    assert client.post(f"/api/brands/{brand['id']}/assets", files={"file": ("a.png", b"")}).status_code == 422
    assert not [p for p in storage.root.rglob("*") if p.is_file()]  # failed uploads leave no files behind


def test_storage_blocks_traversal(storage):
    with pytest.raises(ValueError):
        storage.path("../../etc/passwd")


def test_search_and_context(client, brand):
    bid = brand["id"]
    client.put(f"/api/brands/{bid}/profile", json={"audience": "Women 22-40 who love gifting"})
    client.post(f"/api/brands/{bid}/products", json={"name": "Peacock pendant", "description": "oxidised silver"})
    hits = client.get(f"/api/brands/{bid}/search?q=silver").json()
    assert any(h["type"] == "product" for h in hits)
    assert any(h["type"] == "profile" for h in client.get(f"/api/brands/{bid}/search?q=gifting").json())
    assert client.get(f"/api/brands/{bid}/search?q=%25").json() == []  # wildcard is escaped
    text = client.get(f"/api/brands/{bid}/context").json()["text"]
    assert "Peacock pendant" in text and "Women 22-40" in text


def test_full_backup_round_trip_and_cascade(client, brand, storage):
    bid = brand["id"]
    client.put(f"/api/brands/{bid}/profile", json={"story": "Since 1990"})
    pid = client.post(f"/api/brands/{bid}/products", json={"name": "Ring"}).json()["id"]
    client.post(f"/api/brands/{bid}/knowledge", json={"kind": "competitor", "title": "Rival"})
    client.post(f"/api/brands/{bid}/assets", files={"file": ("a.png", b"png")}, data={"product_id": pid})
    exported = client.get("/api/backup/export").json()
    assert [len(exported[t]) for t in ("brands", "brand_profiles", "products", "knowledge_items", "assets")] == [1, 1, 1, 1, 1]
    assert exported["workflow_runs"] == [] and exported["calendar_items"] == []
    assert "storage_key" in exported["assets"][0] and "password" not in json.dumps(exported).lower()

    assert client.delete(f"/api/brands/{bid}").status_code == 204  # cascades + removes files
    assert client.get("/api/brands").json() == []
    assert not [p for p in storage.root.rglob("*") if p.is_file()]

    r = client.post("/api/backup/import", content=json.dumps(exported)).json()
    assert {k: v for k, v in r["by_table"].items() if v} == {"brands": 1, "brand_profiles": 1, "products": 1, "knowledge_items": 1, "assets": 1}
    assert client.get(f"/api/brands/{bid}/profile").json()["story"] == "Since 1990"
    again = client.post("/api/backup/import", content=json.dumps(exported)).json()
    assert again["imported"] == 0 and again["skipped_existing"] == 5


def test_import_is_atomic(client):
    bad = {"schema_version": 2, "brands": [
        {"id": "1" * 36, "name": "Good", "category": "x", "created_at": "2025-01-01T00:00:00+00:00", "updated_at": "2025-01-01T00:00:00+00:00"},
        {"id": "2" * 36, "name": None, "category": "x", "created_at": "2025-01-01T00:00:00+00:00", "updated_at": "2025-01-01T00:00:00+00:00"}]}
    assert client.post("/api/backup/import", content=json.dumps(bad)).status_code == 422
    assert client.get("/api/brands").json() == []  # nothing half-imported
