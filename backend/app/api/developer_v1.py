import time
import secrets
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.rbac import ApiKeyContext, AuthContext, require_api_scope, require_permission
from app.core.security import generate_api_key, mask_value, redact_payload
from app.models.entities import (
    ApiKey,
    ApiRequestLog,
    AuditEvent,
    ConsentPurpose,
    ConsentRecord,
    DataAsset,
    DataSource,
    PrivacyRequest,
    utcnow,
)
from app.services.audit_service import record_audit_event
from app.services.policy_engine import evaluate_policies
from app.workers.deletion_worker import plan_deletion_tasks

router = APIRouter(tags=["Developer Portal & Public v1 API"])


class CreateApiKeyPayload(BaseModel):
    name: str
    scopes: List[str] = ["policies:evaluate", "assets:read", "consents:read"]


class V1PolicyEvalPayload(BaseModel):
    context: Dict[str, Any]
    policy_id: Optional[str] = None


class V1ConsentCreatePayload(BaseModel):
    purpose_code: str
    subject_reference: str
    subject_email: Optional[str] = None
    collection_method: str = "Developer API v1"


class V1ConsentWithdrawPayload(BaseModel):
    consent_id: str
    reason: str = "API withdrawal request"


class V1PrivacyRequestPayload(BaseModel):
    request_type: str = "DELETION"
    subject_reference: str
    notes: str = ""


class V1IntegrationTestPayload(BaseModel):
    data_source_id: str


def _log_v1_call(
    db: Session,
    ctx: ApiKeyContext,
    method: str,
    path: str,
    status_code: int,
    started_at: float,
    req_body: Any,
    resp_body: Any,
) -> None:
    db.add(
        ApiRequestLog(
            organization_id=ctx.organization.id,
            api_key_id=ctx.api_key.id,
            method=method,
            path=path,
            status_code=status_code,
            latency_ms=round((time.perf_counter() - started_at) * 1000, 2),
            redacted_request_json=redact_payload(req_body),
            redacted_response_json=redact_payload(resp_body),
        )
    )


# --- DEVELOPER PORTAL MANAGEMENT (JWT Auth) ---
@router.get("/api/developer/keys")
def list_api_keys(ctx: AuthContext = Depends(require_permission("developer:read")), db: Session = Depends(get_db)):
    keys = (
        db.query(ApiKey)
        .filter(ApiKey.organization_id == ctx.organization.id)
        .order_by(ApiKey.created_at.desc())
        .all()
    )
    return [
        {
            "id": k.id,
            "name": k.name,
            "key_prefix": k.key_prefix,
            "scopes": k.scopes,
            "is_active": k.is_active,
            "last_used_at": k.last_used_at,
            "revoked_at": k.revoked_at,
            "created_at": k.created_at,
        }
        for k in keys
    ]


@router.post("/api/developer/keys")
def create_api_key(
    payload: CreateApiKeyPayload,
    ctx: AuthContext = Depends(require_permission("developer:write")),
    db: Session = Depends(get_db),
):
    allowed_scopes = {
        "policies:evaluate",
        "assets:read",
        "consents:read",
        "consents:write",
        "requests:read",
        "requests:write",
        "audit:read",
        "integrations:test",
    }
    invalid = [s for s in payload.scopes if s not in allowed_scopes]
    if invalid:
        raise HTTPException(status_code=400, detail=f"Unsupported or disallowed administrative API scopes: {invalid}")

    full_key, prefix, key_hash = generate_api_key()
    ak = ApiKey(
        organization_id=ctx.organization.id,
        name=payload.name,
        key_prefix=prefix,
        key_hash=key_hash,
        scopes=payload.scopes,
        created_by=ctx.user.id,
        is_active=True,
    )
    db.add(ak)
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="API_KEY_CREATED",
        resource_type="ApiKey",
        resource_reference=prefix,
        metadata={"scopes": payload.scopes},
    )
    db.commit()
    return {
        "id": ak.id,
        "name": ak.name,
        "api_key": full_key,
        "key_prefix": prefix,
        "scopes": ak.scopes,
        "note": "Store this key securely; it will not be displayed again.",
    }


@router.post("/api/developer/keys/{key_id}/revoke")
def revoke_api_key(
    key_id: str,
    ctx: AuthContext = Depends(require_permission("developer:write")),
    db: Session = Depends(get_db),
):
    ak = db.query(ApiKey).filter(ApiKey.id == key_id, ApiKey.organization_id == ctx.organization.id).first()
    if not ak:
        raise HTTPException(status_code=404, detail="API key not found.")
    ak.is_active = False
    ak.revoked_at = utcnow()
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="API_KEY_REVOKED",
        resource_type="ApiKey",
        resource_reference=ak.key_prefix,
    )
    db.commit()
    return {"id": ak.id, "is_active": False}


@router.get("/api/developer/logs")
def list_api_logs(ctx: AuthContext = Depends(require_permission("developer:read")), db: Session = Depends(get_db)):
    logs = (
        db.query(ApiRequestLog)
        .filter(ApiRequestLog.organization_id == ctx.organization.id)
        .order_by(ApiRequestLog.created_at.desc())
        .limit(50)
        .all()
    )
    return [
        {
            "id": l.id,
            "method": l.method,
            "path": l.path,
            "status_code": l.status_code,
            "latency_ms": l.latency_ms,
            "redacted_request": l.redacted_request_json,
            "redacted_response": l.redacted_response_json,
            "created_at": l.created_at,
        }
        for l in logs
    ]


# --- PUBLIC DEVELOPER PRIVACY API (/api/v1/*) ---
@router.post("/api/v1/policies/evaluate")
def v1_evaluate_policy(
    payload: V1PolicyEvalPayload,
    ctx: ApiKeyContext = Depends(require_api_scope("policies:evaluate")),
    db: Session = Depends(get_db),
):
    t0 = time.perf_counter()
    res = evaluate_policies(
        db,
        organization_id=ctx.organization.id,
        context=payload.context,
        policy_id=payload.policy_id,
        actor_label=f"api_key:{ctx.api_key.key_prefix}",
        persist=True,
    )
    _log_v1_call(db, ctx, "POST", "/api/v1/policies/evaluate", 200, t0, payload.model_dump(), res)
    db.commit()
    return res


@router.get("/api/v1/data-assets")
def v1_list_data_assets(
    ctx: ApiKeyContext = Depends(require_api_scope("assets:read")),
    db: Session = Depends(get_db),
):
    t0 = time.perf_counter()
    assets = db.query(DataAsset).filter(DataAsset.organization_id == ctx.organization.id).all()
    resp = [
        {
            "id": a.id,
            "asset_code": a.asset_code,
            "asset_name": a.asset_name,
            "source_system": a.source_system,
            "table_name": a.table_name,
            "field_name": a.field_name,
            "data_category": a.data_category,
            "sensitivity_classification": a.sensitivity_classification,
            "masked_sample": a.masked_sample,
        }
        for a in assets
    ]
    _log_v1_call(db, ctx, "GET", "/api/v1/data-assets", 200, t0, {}, {"count": len(resp)})
    db.commit()
    return resp


@router.get("/api/v1/data-assets/{asset_id}")
def v1_get_data_asset(
    asset_id: str,
    ctx: ApiKeyContext = Depends(require_api_scope("assets:read")),
    db: Session = Depends(get_db),
):
    t0 = time.perf_counter()
    a = db.query(DataAsset).filter(DataAsset.id == asset_id, DataAsset.organization_id == ctx.organization.id).first()
    if not a:
        raise HTTPException(status_code=404, detail="Data asset not found.")
    resp = {
        "id": a.id,
        "asset_code": a.asset_code,
        "asset_name": a.asset_name,
        "source_system": a.source_system,
        "table_name": a.table_name,
        "field_name": a.field_name,
        "data_category": a.data_category,
        "sensitivity_classification": a.sensitivity_classification,
        "processing_purpose": a.processing_purpose,
        "masked_sample": a.masked_sample,
    }
    _log_v1_call(db, ctx, "GET", f"/api/v1/data-assets/{asset_id}", 200, t0, {}, resp)
    db.commit()
    return resp


@router.get("/api/v1/consents")
def v1_list_consents(
    subject_reference: Optional[str] = None,
    ctx: ApiKeyContext = Depends(require_api_scope("consents:read")),
    db: Session = Depends(get_db),
):
    t0 = time.perf_counter()
    q = (
        db.query(ConsentRecord, ConsentPurpose)
        .join(ConsentPurpose, ConsentRecord.purpose_id == ConsentPurpose.id)
        .filter(ConsentRecord.organization_id == ctx.organization.id)
    )
    if subject_reference:
        q = q.filter(ConsentRecord.subject_reference == subject_reference)
    rows = q.all()
    resp = [
        {
            "id": c.id,
            "subject_reference": c.subject_reference,
            "purpose_code": p.code,
            "status": c.status,
            "consent_version": c.consent_version,
            "granted_at": c.granted_at.isoformat(),
        }
        for c, p in rows
    ]
    _log_v1_call(db, ctx, "GET", "/api/v1/consents", 200, t0, {"subject_reference": subject_reference}, {"count": len(resp)})
    db.commit()
    return resp


@router.post("/api/v1/consents")
def v1_create_consent(
    payload: V1ConsentCreatePayload,
    ctx: ApiKeyContext = Depends(require_api_scope("consents:write")),
    db: Session = Depends(get_db),
):
    t0 = time.perf_counter()
    purpose = (
        db.query(ConsentPurpose)
        .filter(ConsentPurpose.organization_id == ctx.organization.id, ConsentPurpose.code == payload.purpose_code.upper())
        .first()
    )
    if not purpose:
        raise HTTPException(status_code=404, detail="Consent purpose code not found.")
    rec = ConsentRecord(
        organization_id=ctx.organization.id,
        purpose_id=purpose.id,
        subject_reference=payload.subject_reference,
        subject_email_masked=mask_value(payload.subject_email or payload.subject_reference, "email"),
        status="GRANTED",
        consent_version=purpose.active_version,
        collection_method=payload.collection_method,
        evidence_reference=f"API-V1-{secrets.token_hex(4)}",
    )
    db.add(rec)
    db.flush()
    resp = {"id": rec.id, "status": rec.status, "evidence_reference": rec.evidence_reference}
    _log_v1_call(db, ctx, "POST", "/api/v1/consents", 200, t0, payload.model_dump(), resp)
    db.commit()
    return resp


@router.post("/api/v1/consents/withdraw")
def v1_withdraw_consent(
    payload: V1ConsentWithdrawPayload,
    ctx: ApiKeyContext = Depends(require_api_scope("consents:write")),
    db: Session = Depends(get_db),
):
    t0 = time.perf_counter()
    rec = (
        db.query(ConsentRecord)
        .filter(ConsentRecord.id == payload.consent_id, ConsentRecord.organization_id == ctx.organization.id)
        .first()
    )
    if not rec:
        raise HTTPException(status_code=404, detail="Consent record not found.")
    rec.status = "WITHDRAWN"
    rec.withdrawn_at = utcnow()
    resp = {"id": rec.id, "status": rec.status}
    _log_v1_call(db, ctx, "POST", "/api/v1/consents/withdraw", 200, t0, payload.model_dump(), resp)
    db.commit()
    return resp


@router.post("/api/v1/privacy-requests")
def v1_create_privacy_request(
    payload: V1PrivacyRequestPayload,
    ctx: ApiKeyContext = Depends(require_api_scope("requests:write")),
    db: Session = Depends(get_db),
):
    t0 = time.perf_counter()
    req = PrivacyRequest(
        organization_id=ctx.organization.id,
        request_code=f"REQ-2026-{secrets.randbelow(9000) + 1000}",
        request_type=payload.request_type.upper(),
        subject_reference=payload.subject_reference,
        subject_name_masked=mask_value(payload.subject_reference, "name"),
        status="VERIFICATION_PENDING",
        verification_status="PENDING",
        notes=payload.notes,
    )
    db.add(req)
    db.flush()
    plan_deletion_tasks(db, req, None, f"api_key:{ctx.api_key.key_prefix}")
    resp = {"id": req.id, "request_code": req.request_code, "status": req.status}
    _log_v1_call(db, ctx, "POST", "/api/v1/privacy-requests", 200, t0, payload.model_dump(), resp)
    db.commit()
    return resp


@router.get("/api/v1/privacy-requests/{request_id}")
def v1_get_privacy_request(
    request_id: str,
    ctx: ApiKeyContext = Depends(require_api_scope("requests:read")),
    db: Session = Depends(get_db),
):
    t0 = time.perf_counter()
    req = (
        db.query(PrivacyRequest)
        .filter(PrivacyRequest.id == request_id, PrivacyRequest.organization_id == ctx.organization.id)
        .first()
    )
    if not req:
        raise HTTPException(status_code=404, detail="Privacy request not found.")
    resp = {
        "id": req.id,
        "request_code": req.request_code,
        "request_type": req.request_type,
        "status": req.status,
        "verification_status": req.verification_status,
        "created_at": req.created_at.isoformat(),
    }
    _log_v1_call(db, ctx, "GET", f"/api/v1/privacy-requests/{request_id}", 200, t0, {}, resp)
    db.commit()
    return resp


@router.get("/api/v1/audit-events")
def v1_list_audit_events(
    ctx: ApiKeyContext = Depends(require_api_scope("audit:read")),
    db: Session = Depends(get_db),
):
    t0 = time.perf_counter()
    events = (
        db.query(AuditEvent)
        .filter(AuditEvent.organization_id == ctx.organization.id)
        .order_by(AuditEvent.sequence_number.desc())
        .limit(50)
        .all()
    )
    resp = [
        {
            "id": e.id,
            "sequence_number": e.sequence_number,
            "action": e.action,
            "resource_type": e.resource_type,
            "outcome": e.outcome,
            "current_event_hash": e.current_event_hash,
            "created_at": e.created_at.isoformat(),
        }
        for e in events
    ]
    _log_v1_call(db, ctx, "GET", "/api/v1/audit-events", 200, t0, {}, {"count": len(resp)})
    db.commit()
    return resp


@router.post("/api/v1/integrations/test")
def v1_test_integration(
    payload: V1IntegrationTestPayload,
    ctx: ApiKeyContext = Depends(require_api_scope("integrations:test")),
    db: Session = Depends(get_db),
):
    t0 = time.perf_counter()
    ds = (
        db.query(DataSource)
        .filter(DataSource.id == payload.data_source_id, DataSource.organization_id == ctx.organization.id)
        .first()
    )
    if not ds:
        raise HTTPException(status_code=404, detail="Data source not found.")
    resp = {"id": ds.id, "name": ds.name, "health_status": ds.health_status, "is_simulated": ds.is_simulated}
    _log_v1_call(db, ctx, "POST", "/api/v1/integrations/test", 200, t0, payload.model_dump(), resp)
    db.commit()
    return resp
