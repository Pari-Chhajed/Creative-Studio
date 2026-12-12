def test_health(client):
    assert client.get("/health").json()["status"] in {"ok", "degraded"}


def test_create_list_update_delete(client):
    r = client.post("/api/brands", json={"name": "  Chhajed Silver Palace ", "category": "Silver jewellery"})
    assert r.status_code == 201
    brand = r.json()
    assert brand["name"] == "Chhajed Silver Palace" and len(brand["id"]) == 36

    assert [b["id"] for b in client.get("/api/brands").json()] == [brand["id"]]

    r = client.patch(f"/api/brands/{brand['id']}", json={"website": "https://example.com", "description": " Fine silver "})
    assert r.status_code == 200
    assert r.json()["website"] == "https://example.com"
    assert r.json()["description"] == "Fine silver"
    assert r.json()["name"] == "Chhajed Silver Palace"

    assert client.delete(f"/api/brands/{brand['id']}").status_code == 204
    assert client.get("/api/brands").json() == []
    assert client.delete(f"/api/brands/{brand['id']}").status_code == 404


def test_validation_and_duplicates(client):
    assert client.post("/api/brands", json={"name": "   "}).status_code == 422
    assert client.post("/api/brands", json={"name": "Planner"}).status_code == 201
    assert client.post("/api/brands", json={"name": "planner"}).status_code == 409
    other = client.post("/api/brands", json={"name": "Other"}).json()
    assert client.patch(f"/api/brands/{other['id']}", json={"name": "PLANNER"}).status_code == 409
    assert client.patch(f"/api/brands/{other['id']}", json={"name": None}).status_code == 200
    assert client.get("/api/brands/nope").status_code == 404
