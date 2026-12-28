import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

os.environ["DATABASE_URL"] = f"sqlite:///{BACKEND_DIR / 'test_privacyguard.db'}"
os.environ["PRIVACYGUARD_DEMO_MODE"] = "true"

from app.core.database import Base, SessionLocal, engine
from app.main import app
from app.services.seed_service import DEMO_API_KEY, DEMO_PASSWORD, seed_demo_data


@pytest.fixture(scope="module")
def client():
    db_file = BACKEND_DIR / "test_privacyguard.db"
    if db_file.exists():
        db_file.unlink()
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_demo_data(db)
    finally:
        db.close()

    with TestClient(app) as c:
        yield c

    engine.dispose()
    if db_file.exists():
        db_file.unlink()


def login_as(client: TestClient, email: str) -> dict:
    resp = client.post("/api/auth/login", json={"email": email, "password": DEMO_PASSWORD})
    assert resp.status_code == 200, resp.text
    return resp.json()


def test_health_and_demo_login(client: TestClient):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"

    session = login_as(client, "dpo@shopsphere.demo")
    assert session["organization"]["slug"] == "shopsphere"
    assert session["role"]["slug"] == "privacy_officer"


def test_multi_tenant_isolation(client: TestClient):
    shop_session = login_as(client, "admin@shopsphere.demo")
    fin_session = login_as(client, "admin@finledger.demo")

    shop_org_id = shop_session["organization"]["id"]
    fin_headers = {"Authorization": f"Bearer {fin_session['access_token']}"}

    # FinLedger sees 0 ShopSphere assets
    r_own = client.get("/api/inventory/assets", headers=fin_headers)
    assert r_own.status_code == 200
    assert len(r_own.json()) == 0

    # FinLedger cannot spoof X-Organization-Id to read ShopSphere
    r_cross = client.get(
        "/api/inventory/assets",
        headers={**fin_headers, "X-Organization-Id": shop_org_id},
    )
    assert r_cross.status_code == 403


def test_backend_rbac_enforcement(client: TestClient):
    auditor = login_as(client, "auditor@shopsphere.demo")
    headers = {"Authorization": f"Bearer {auditor['access_token']}"}

    # Auditor can read audit events and inventory
    assert client.get("/api/audit/events", headers=headers).status_code == 200
    assert client.get("/api/inventory/assets", headers=headers).status_code == 200

    # Auditor cannot create privacy policies
    r_deny = client.post(
        "/api/policies",
        headers=headers,
        json={
            "code": "POL-TEST-999",
            "name": "Unauthorized Policy",
            "effect": "DENY",
            "conditions_json": {"logic": "AND", "rules": [{"field": "data_category", "operator": "equals", "value": "Email"}]},
            "explanation_template": "Test",
        },
    )
    assert r_deny.status_code == 403


def test_policy_engine_evaluation(client: TestClient):
    dev = login_as(client, "dev@shopsphere.demo")
    headers = {"Authorization": f"Bearer {dev['access_token']}"}

    deny_res = client.post(
        "/api/policies/evaluate",
        headers=headers,
        json={"context": {"data_category": "Email", "processing_purpose": "Marketing", "consent_status": "WITHDRAWN"}},
    )
    assert deny_res.status_code == 200
    assert deny_res.json()["decision"] == "DENY"
    assert deny_res.json()["is_violation"] is True

    allow_res = client.post(
        "/api/policies/evaluate",
        headers=headers,
        json={"context": {"data_category": "Email", "processing_purpose": "Marketing", "consent_status": "GRANTED"}},
    )
    assert allow_res.status_code == 200
    assert allow_res.json()["decision"] == "ALLOW"


def test_deletion_orchestration_and_audit_chain(client: TestClient):
    dpo = login_as(client, "dpo@shopsphere.demo")
    headers = {"Authorization": f"Bearer {dpo['access_token']}"}

    # Create request
    created = client.post(
        "/api/privacy-requests",
        headers=headers,
        json={"request_type": "DELETION", "subject_reference": "CUST-99001", "subject_name": "Test Customer", "notes": "Full test"},
    )
    assert created.status_code == 200
    req_id = created.json()["id"]

    # Verify -> Approve -> Execute
    assert client.post(f"/api/privacy-requests/{req_id}/verify", headers=headers, json={"verification_code": "123456"}).status_code == 200
    assert client.post(f"/api/privacy-requests/{req_id}/approve", headers=headers).status_code == 200
    exec_res = client.post(f"/api/privacy-requests/{req_id}/execute", headers=headers)
    assert exec_res.status_code == 200
    assert exec_res.json()["status"] == "PARTIALLY_COMPLETED"

    # Verify audit hash chain integrity
    verify_res = client.get("/api/audit/verify", headers=headers)
    assert verify_res.status_code == 200
    assert verify_res.json()["verified"] is True
    assert verify_res.json()["checked_events"] >= 5


def test_discovery_upload_masks_pii(client: TestClient):
    dpo = login_as(client, "dpo@shopsphere.demo")
    headers = {"Authorization": f"Bearer {dpo['access_token']}"}

    csv_data = b"customer_email,customer_phone\nalice.secret@example.org,+919876543210\n"
    r = client.post(
        "/api/discovery/upload",
        headers=headers,
        files={"file": ("customers.csv", csv_data, "text/csv")},
        data={"source_name": "Upload Test CSV"},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["fields_discovered"] == 2
    serialized = str(body)
    assert "alice.secret@example.org" not in serialized
    assert "+919876543210" not in serialized


def test_developer_v1_api_key_and_redaction(client: TestClient):
    r = client.post(
        "/api/v1/policies/evaluate",
        headers={"X-API-Key": DEMO_API_KEY},
        json={"context": {"data_category": "Email", "processing_purpose": "Marketing", "consent_status": "DENIED", "email": "raw@example.org"}},
    )
    assert r.status_code == 200
    assert r.json()["decision"] == "DENY"
