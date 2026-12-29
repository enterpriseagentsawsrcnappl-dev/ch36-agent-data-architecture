import pytest
from fastapi.testclient import TestClient

from app import main
from app.seed import seed
from app.store import MemoryStore

STEWARD = {"X-Role": "data-steward"}
DEV = {"X-Role": "agent-developer"}


@pytest.fixture
def client():
    store = MemoryStore()
    seed(store)
    main._state["store"] = store
    return TestClient(main.app)


def test_health(client):
    assert client.get("/health/live").json() == {"status": "ok"}


def test_missing_role_is_unauthenticated(client):
    r = client.get("/v1/sources")
    assert r.status_code == 401 and r.json()["code"] == "unauthenticated"


def test_developer_cannot_approve_or_run_pipeline(client):
    assert client.post("/v1/sources/SRC-POLICY/approve", headers=DEV).status_code == 403
    assert client.post("/v1/pipeline/runs", headers=DEV).status_code == 403


def test_approve_unknown_source_is_404(client):
    r = client.post("/v1/sources/SRC-NOPE/approve", headers=STEWARD)
    assert r.status_code == 404


def test_approve_run_and_read_context_masked_for_developer(client):
    for sid in ("SRC-POLICY", "SRC-CLAIMS", "SRC-CUSTOMER"):
        assert client.post(f"/v1/sources/{sid}/approve", headers=STEWARD).json()["approved"] is True
    run = client.post("/v1/pipeline/runs", headers=STEWARD)
    assert run.status_code == 201 and run.json()["ingested"] == 8
    records = client.get("/v1/context-records", params={"subject_id": "CUST-002"}, headers=DEV).json()
    assert records and all(r["fields"].get("customer_email", "[restricted]") == "[restricted]" for r in records)


def test_lineage_endpoint_and_not_found(client):
    client.post("/v1/sources/SRC-POLICY/approve", headers=STEWARD)
    client.post("/v1/pipeline/runs", headers=STEWARD)
    assert client.get("/v1/context-records/ctx:SRC-POLICY:0/lineage", headers=DEV).json()["path"][0] == "SRC-POLICY"
    assert client.get("/v1/context-records/ctx:none/lineage", headers=DEV).status_code == 404


def test_lineage_question_cites_catalogue(client):
    r = client.post("/v1/lineage/questions", json={"question": "Where does policy premium come from?"}, headers=DEV)
    assert r.status_code == 200 and r.json()["citations"] == ["CAT-POLICY-PREMIUM"]


def test_lineage_question_validation(client):
    assert client.post("/v1/lineage/questions", json={"question": "x"}, headers=DEV).status_code == 422


def test_catalogue_and_freshness_endpoints(client):
    assert len(client.get("/v1/catalogue", params={"q": "customer"}, headers=DEV).json()) >= 3
    assert client.get("/v1/freshness", headers=DEV).status_code == 200


def test_openapi_documents_routes(client):
    spec = client.get("/openapi.json").json()
    for path in ("/v1/sources", "/v1/pipeline/runs", "/v1/lineage/questions", "/v1/catalogue"):
        assert "summary" in next(iter(spec["paths"][path].values()))
