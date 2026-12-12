import json

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.schemas import BackupFile
from app.services import backup


def _seed(client):
    a = client.post("/api/brands", json={"name": "Chhajed Silver Palace", "category": "Silver jewellery",
                                         "website": "https://x.test", "description": "d"}).json()
    b = client.post("/api/brands", json={"name": "Planner App"}).json()
    return a, b


def test_export_has_version_and_no_secrets(client):
    _seed(client)
    data = client.get("/api/backup/export").json()
    assert data["schema_version"] == 6 and len(data["brands"]) == 2
    blob = json.dumps(data).lower()
    assert "password" not in blob and "token" not in blob and "api_key" not in blob


def test_round_trip_into_fresh_database(client):
    a, b = _seed(client)
    exported = client.get("/api/backup/export").json()

    fresh = create_engine("sqlite://")
    Base.metadata.create_all(fresh)
    with sessionmaker(bind=fresh)() as db:
        result = backup.import_data(db, BackupFile.model_validate(exported))
        assert result.imported == 2
        again = backup.import_data(db, BackupFile.model_validate(exported))
        assert again.imported == 0 and again.skipped_existing == 2
        restored = {x["id"]: x for x in backup.export_data(db)["brands"]}
        assert [t for t in backup.export_data(db) if t not in ("schema_version", "exported_at")] == [
            "brands", "brand_profiles", "products", "knowledge_items", "assets", "workflow_runs", "run_steps",
            "artifacts", "calendar_items", "post_metrics", "publish_attempts", "handoffs", "trend_observations", "render_jobs", "app_settings"]
    assert restored[a["id"]]["name"] == a["name"]
    original = {x["id"]: x for x in exported["brands"]}
    for key in ("name", "category", "website", "description", "created_at", "updated_at"):
        assert restored[a["id"]][key] == original[a["id"]][key]
    assert set(restored) == {a["id"], b["id"]}


def test_import_endpoint_never_overwrites(client):
    a, _ = _seed(client)
    exported = client.get("/api/backup/export").json()
    client.patch(f"/api/brands/{a['id']}", json={"name": "Renamed locally"})
    r = client.post("/api/backup/import", content=json.dumps(exported))
    assert r.status_code == 200 and r.json()["imported"] == 0 and r.json()["skipped_existing"] == 2
    names = {x["name"] for x in client.get("/api/brands").json()}
    assert "Renamed locally" in names


def test_import_rejects_bad_files(client):
    assert client.post("/api/backup/import", content="not json").status_code == 422
    assert client.post("/api/backup/import", content=json.dumps({"schema_version": 99, "brands": []})).status_code == 422
    # legacy v1 files still import
    old = {"schema_version": 1, "brands": [{"id": "0" * 36, "name": "Old", "category": "Other",
           "created_at": "2025-01-01T00:00:00+00:00", "updated_at": "2025-01-01T00:00:00+00:00"}]}
    assert client.post("/api/backup/import", content=json.dumps(old)).json()["imported"] == 1
    assert client.post("/api/backup/import", content=json.dumps({"brands": []})).status_code == 422
