import os

os.environ.setdefault("DATABASE_URL", "sqlite:///./test_tdm.db")
if os.path.exists("test_tdm.db"):
    os.remove("test_tdm.db")

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

c = TestClient(app, headers={"X-User": "pytest"})

CUSTOMER = {
    "name": "customer",
    "description": "Retail customer",
    "fields": {
        "customerId": {"type": "pattern", "pattern": "CUST-#####"},
        "firstName": {"type": "faker", "provider": "first_name"},
        "email": {"type": "faker", "provider": "email"},
        "tier": {"type": "enum", "values": ["GOLD", "SILVER", "BRONZE"]},
        "age": {"type": "int", "min": 18, "max": 90},
        "dob": {"type": "date", "start": "-80y", "end": "-18y"},
        "address": {"type": "object", "fields": {
            "city": {"type": "faker", "provider": "city"},
            "postcode": {"type": "faker", "provider": "postcode"}}},
        "accounts": {"type": "list", "min": 1, "max": 2,
                     "of": {"type": "pattern", "pattern": "ACC-########"}},
        "country": "GB",
    },
}


def test_template_versioning():
    r1 = c.post("/api/templates", json=CUSTOMER)
    assert r1.status_code == 201 and r1.json()["version"] == 1
    r2 = c.post("/api/templates", json={**CUSTOMER, "description": "v2"})
    assert r2.json()["version"] == 2
    assert c.get("/api/templates/customer").json()["version"] == 2
    assert c.get("/api/templates/customer?version=1").json()["description"] == "Retail customer"
    assert len(c.get("/api/templates/customer/versions").json()) == 2


def test_invalid_template_rejected():
    bad = {"name": "bad", "fields": {"x": {"type": "nope"}}}
    assert c.post("/api/templates", json=bad).status_code == 422


def test_preview_does_not_persist():
    r = c.post("/api/generate", json={"template_name": "customer", "count": 3, "persist": False, "seed": 42})
    assert r.status_code == 200 and r.json()["batch_id"] is None and len(r.json()["records"]) == 3
    again = c.post("/api/generate", json={"template_name": "customer", "count": 3, "persist": False, "seed": 42})
    assert again.json()["records"] == r.json()["records"]  # seed = reproducible data


def test_bulk_generate_with_labels_and_overrides():
    r = c.post("/api/generate", json={
        "template_name": "customer", "count": 20, "overrides": {"tier": "GOLD", "address": {"city": "Leeds"}},
        "labels": {"environment": "sit", "release": "R1", "app_version": "1.0.0", "feature": "login",
                   "tags": ["smoke"]}})
    body = r.json()
    assert body["count"] == 20 and all(x["tier"] == "GOLD" for x in body["records"])
    assert all(x["address"]["city"] == "Leeds" and "postcode" in x["address"] for x in body["records"])
    page = c.get("/api/records", params={"release": "R1", "tag": "smoke", "limit": 5}).json()
    assert page["total"] == 20 and len(page["items"]) == 5


def test_import_json():
    r = c.post("/api/records/import", json={"records": [{"sku": "A1"}, {"sku": "B2"}],
                                            "template_name": "product", "labels": {"release": "R1"}})
    assert r.json()["affected"] == 2


def test_checkout_release_and_history():
    leased = c.post("/api/records/checkout", json={
        "filter": {"template_name": "customer", "release": "R1"}, "count": 2, "leased_by": "build-123"}).json()
    assert len(leased) == 2 and all(x["status"] == "leased" for x in leased)
    ids = [x["id"] for x in leased]
    # the same records are never handed to a second test run
    other = c.post("/api/records/checkout", json={
        "filter": {"template_name": "customer", "release": "R1"}, "count": 2, "leased_by": "build-124"}).json()
    assert not set(ids) & {x["id"] for x in other}
    assert c.post("/api/records/release?consumed=true", json=ids).json()["affected"] == 2
    hist = c.get(f"/api/records/{ids[0]}/history").json()
    assert [h["action"] for h in hist][:2] == ["consumed", "leased"]


def test_checkout_generates_when_pool_empty():
    r = c.post("/api/records/checkout", json={
        "filter": {"template_name": "customer", "release": "R9", "data_contains": {"tier": "SILVER"}},
        "count": 3, "leased_by": "build-200"})
    assert r.status_code == 200 and all(x["data"]["tier"] == "SILVER" and x["release"] == "R9" for x in r.json())


def test_update_creates_revision():
    rid = c.get("/api/records", params={"release": "R1", "status": "available", "limit": 1}).json()["items"][0]["id"]
    r = c.patch(f"/api/records/{rid}", json={"data": {"tier": "PLATINUM"}, "note": "manual fix"}).json()
    assert r["revision"] == 2 and r["data"]["tier"] == "PLATINUM" and "email" in r["data"]


def test_taint_promote_cleanup():
    t = c.post("/api/taint", json={"filter": {"release": "R1", "status": "available"},
                                   "reason": "schema change in 2.0"}).json()
    assert t["affected"] > 0
    assert c.get("/api/records", params={"release": "R1", "status": "available"}).json()["total"] == 0

    p = c.post("/api/promote", json={"filter": {"release": "R9"}, "target": {"release": "R10",
                                                                             "app_version": "2.0.0"}}).json()
    assert p["affected"] == 3

    dry = c.post("/api/cleanup", json={"dry_run": True}).json()
    assert dry["affected"] >= t["affected"]
    assert c.get("/api/records", params={"status": "tainted"}).json()["total"] == t["affected"]
    done = c.post("/api/cleanup", json={"dry_run": False}).json()
    assert done["affected"] == dry["affected"]
    assert c.get("/api/records", params={"status": "tainted"}).json()["total"] == 0


def test_stats():
    st = c.get("/api/stats").json()
    assert st["total"] > 0 and st["templates"] == 1
