import csv
import io
import json
import secrets
from typing import List, Optional
import httpx
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.rbac import AuthContext, require_permission
from app.core.security import encrypt_secret, key_fingerprint, mask_value
from app.models.entities import (
    AccessEvent,
    AuditEvent,
    ConsentPurpose,
    ConsentRecord,
    DataAsset,
    DataSource,
    IntegrationCredential,
    NotificationEvent,
    PrivacyPolicy,
    PrivacyRequest,
    RetentionRule,
    RetentionTask,
    SecurityAlert,
    User,
    utcnow,
)
from app.services.anomaly_engine import evaluate_access_event
from app.services.audit_service import record_audit_event, verify_audit_chain
from app.services.notification_service import create_notification
from app.workers.deletion_worker import plan_deletion_tasks

router = APIRouter(prefix="/api", tags=["Security, Audit, Integrations, Reports & Portal"])


class SimulateAccessPayload(BaseModel):
    actor_identity: str = "analytics-exporter@shopsphere.demo"
    actor_type: str = "SERVICE"
    resource_name: str = "public.customers"
    action: str = "BULK_EXPORT"
    records_accessed: int = 2400
    outcome: str = "ALLOWED"
    source_ip: str = "198.51.100.44"


class UpdateAlertPayload(BaseModel):
    investigation_status: Optional[str] = None
    assigned_to: Optional[str] = None
    note: Optional[str] = None


class CreateIntegrationPayload(BaseModel):
    name: str
    category: str = "Database"
    connector_type: str = "POSTGRESQL"
    host_or_endpoint: str
    approved_schemas: List[str] = ["public"]
    permission_scope: str = "READ_METADATA_AND_DELETION"
    scan_authorized: bool = False
    supports_automated_deletion: bool = True
    secret_credential: str = "demo-secret-placeholder"


class PortalRequestCreate(BaseModel):
    request_type: str = "DELETION"
    notes: str = ""


class PortalConsentWithdraw(BaseModel):
    consent_id: str


# --- SECURITY MONITORING ---
@router.get("/security/events")
def list_access_events(ctx: AuthContext = Depends(require_permission("security:read")), db: Session = Depends(get_db)):
    events = (
        db.query(AccessEvent)
        .filter(AccessEvent.organization_id == ctx.organization.id)
        .order_by(AccessEvent.created_at.desc())
        .limit(50)
        .all()
    )
    return [
        {
            "id": e.id,
            "actor_identity": e.actor_identity,
            "actor_type": e.actor_type,
            "resource_name": e.resource_name,
            "action": e.action,
            "records_accessed": e.records_accessed,
            "outcome": e.outcome,
            "source_ip": e.source_ip,
            "anomaly_score": e.anomaly_score,
            "rule_flags": e.rule_flags,
            "created_at": e.created_at,
        }
        for e in events
    ]


@router.post("/security/simulate-event")
def simulate_security_event(
    payload: SimulateAccessPayload,
    ctx: AuthContext = Depends(require_permission("security:investigate")),
    db: Session = Depends(get_db),
):
    res = evaluate_access_event(
        db,
        organization_id=ctx.organization.id,
        actor_identity=payload.actor_identity,
        actor_type=payload.actor_type,
        resource_name=payload.resource_name,
        action=payload.action,
        records_accessed=payload.records_accessed,
        outcome=payload.outcome,
        source_ip=payload.source_ip,
    )
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="ACCESS_ANOMALY_EVALUATED",
        resource_type="AccessEvent",
        resource_reference=payload.resource_name,
        metadata={"anomaly_score": res["anomaly_score"], "flags": res["flags"]},
    )
    db.commit()
    return {
        "access_event_id": res["access_event"].id,
        "anomaly_score": res["anomaly_score"],
        "flags": res["flags"],
        "alert_created": res["alert"].id if res["alert"] else None,
    }


@router.get("/security/alerts")
def list_security_alerts(
    status_filter: Optional[str] = None,
    ctx: AuthContext = Depends(require_permission("security:read")),
    db: Session = Depends(get_db),
):
    q = db.query(SecurityAlert).filter(SecurityAlert.organization_id == ctx.organization.id)
    if status_filter and status_filter != "ALL":
        q = q.filter(SecurityAlert.investigation_status == status_filter)
    alerts = q.order_by(SecurityAlert.created_at.desc()).all()
    users = {u.id: u.email for u in db.query(User).all()}
    return [
        {
            "id": a.id,
            "severity": a.severity,
            "event_type": a.event_type,
            "actor_identity": a.actor_identity,
            "related_resource": a.related_resource,
            "detection_reason": a.detection_reason,
            "detection_engine": a.detection_engine,
            "recommended_investigation": a.recommended_investigation,
            "investigation_status": a.investigation_status,
            "assigned_to": a.assigned_to,
            "assigned_to_email": users.get(a.assigned_to) if a.assigned_to else None,
            "analyst_notes": a.analyst_notes or [],
            "created_at": a.created_at,
            "resolved_at": a.resolved_at,
        }
        for a in alerts
    ]


@router.put("/security/alerts/{alert_id}")
def update_security_alert(
    alert_id: str,
    payload: UpdateAlertPayload,
    ctx: AuthContext = Depends(require_permission("security:investigate")),
    db: Session = Depends(get_db),
):
    alert = (
        db.query(SecurityAlert)
        .filter(SecurityAlert.id == alert_id, SecurityAlert.organization_id == ctx.organization.id)
        .first()
    )
    if not alert:
        raise HTTPException(status_code=404, detail="Security alert not found.")
    if payload.investigation_status:
        if payload.investigation_status not in {"OPEN", "INVESTIGATING", "FALSE_POSITIVE", "RESOLVED"}:
            raise HTTPException(status_code=400, detail="Invalid investigation status.")
        alert.investigation_status = payload.investigation_status
        if payload.investigation_status in {"RESOLVED", "FALSE_POSITIVE"}:
            alert.resolved_at = utcnow()
    if payload.assigned_to is not None:
        alert.assigned_to = payload.assigned_to or None
    if payload.note:
        notes = list(alert.analyst_notes or [])
        notes.append({"author": ctx.user.email, "timestamp": utcnow().isoformat(), "note": payload.note})
        alert.analyst_notes = notes

    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="SECURITY_ALERT_UPDATED",
        resource_type="SecurityAlert",
        resource_reference=alert.event_type,
        metadata={"status": alert.investigation_status},
    )
    db.commit()
    return {"id": alert.id, "investigation_status": alert.investigation_status}


# --- TAMPER-EVIDENT AUDIT TRAIL ---
@router.get("/audit/events")
def list_audit_events(
    search: Optional[str] = None,
    action_filter: Optional[str] = None,
    ctx: AuthContext = Depends(require_permission("audit:read")),
    db: Session = Depends(get_db),
):
    q = db.query(AuditEvent).filter(AuditEvent.organization_id == ctx.organization.id)
    if action_filter and action_filter != "ALL":
        q = q.filter(AuditEvent.action == action_filter)
    events = q.order_by(AuditEvent.sequence_number.desc()).limit(200).all()
    if search:
        s = search.lower()
        events = [
            e for e in events
            if s in e.action.lower() or s in e.actor_email.lower() or s in e.resource_reference.lower() or s in e.resource_type.lower()
        ]
    return [
        {
            "id": e.id,
            "sequence_number": e.sequence_number,
            "actor_email": e.actor_email,
            "action": e.action,
            "resource_type": e.resource_type,
            "resource_reference": e.resource_reference,
            "outcome": e.outcome,
            "metadata": e.metadata_json,
            "previous_event_hash": e.previous_event_hash,
            "current_event_hash": e.current_event_hash,
            "created_at": e.created_at,
        }
        for e in events
    ]


@router.get("/audit/verify")
def verify_audit_integrity(ctx: AuthContext = Depends(require_permission("audit:read")), db: Session = Depends(get_db)):
    return verify_audit_chain(db, ctx.organization.id)


@router.get("/audit/export")
def export_audit_events(ctx: AuthContext = Depends(require_permission("audit:export")), db: Session = Depends(get_db)):
    events = (
        db.query(AuditEvent)
        .filter(AuditEvent.organization_id == ctx.organization.id)
        .order_by(AuditEvent.sequence_number.asc())
        .all()
    )
    verification = verify_audit_chain(db, ctx.organization.id)
    payload = {
        "organization": ctx.organization.name,
        "exported_at": utcnow().isoformat(),
        "chain_verification": verification,
        "events": [
            {
                "sequence_number": e.sequence_number,
                "id": e.id,
                "actor_email": e.actor_email,
                "action": e.action,
                "resource_type": e.resource_type,
                "resource_reference": e.resource_reference,
                "outcome": e.outcome,
                "previous_event_hash": e.previous_event_hash,
                "current_event_hash": e.current_event_hash,
                "created_at": e.created_at.isoformat(),
            }
            for e in events
        ],
    }
    return Response(
        content=json.dumps(payload, indent=2),
        media_type="application/json",
        headers={"Content-Disposition": "attachment; filename=privacyguard-audit-evidence.json"},
    )


# --- INTEGRATIONS ---
@router.get("/integrations")
def list_integrations(ctx: AuthContext = Depends(require_permission("integrations:read")), db: Session = Depends(get_db)):
    sources = (
        db.query(DataSource)
        .filter(DataSource.organization_id == ctx.organization.id)
        .order_by(DataSource.created_at.asc())
        .all()
    )
    creds = {
        c.data_source_id: c
        for c in db.query(IntegrationCredential).filter(IntegrationCredential.organization_id == ctx.organization.id).all()
    }
    return [
        {
            "id": s.id,
            "name": s.name,
            "category": s.category,
            "connector_type": s.connector_type,
            "host_or_endpoint": s.host_or_endpoint,
            "approved_schemas": s.approved_schemas,
            "permission_scope": s.permission_scope,
            "scan_authorized": s.scan_authorized,
            "is_simulated": s.is_simulated,
            "supports_automated_deletion": s.supports_automated_deletion,
            "health_status": s.health_status,
            "last_sync_at": s.last_sync_at,
            "last_error": s.last_error,
            "error_logs": s.error_logs or [],
            "credential_fingerprint": creds[s.id].key_fingerprint if s.id in creds else None,
            "credential_auth_type": creds[s.id].auth_type if s.id in creds else None,
        }
        for s in sources
    ]


@router.post("/integrations")
def create_integration(
    payload: CreateIntegrationPayload,
    ctx: AuthContext = Depends(require_permission("integrations:write")),
    db: Session = Depends(get_db),
):
    if db.query(DataSource).filter(DataSource.organization_id == ctx.organization.id, DataSource.name == payload.name).first():
        raise HTTPException(status_code=409, detail="Integration with this name already exists.")
    ds = DataSource(
        organization_id=ctx.organization.id,
        name=payload.name,
        category=payload.category,
        connector_type=payload.connector_type.upper(),
        host_or_endpoint=payload.host_or_endpoint,
        approved_schemas=payload.approved_schemas,
        permission_scope=payload.permission_scope,
        scan_authorized=payload.scan_authorized,
        is_simulated=True,
        supports_automated_deletion=payload.supports_automated_deletion,
        health_status="HEALTHY",
        last_sync_at=utcnow(),
    )
    db.add(ds)
    db.flush()
    db.add(
        IntegrationCredential(
            organization_id=ctx.organization.id,
            data_source_id=ds.id,
            auth_type="API_TOKEN" if payload.connector_type.upper() == "REST_API" else "CONNECTION_STRING",
            encrypted_payload=encrypt_secret(payload.secret_credential),
            key_fingerprint=key_fingerprint(payload.secret_credential),
        )
    )
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="INTEGRATION_CONNECTED",
        resource_type="DataSource",
        resource_reference=ds.name,
        metadata={"connector_type": ds.connector_type, "scan_authorized": ds.scan_authorized},
    )
    db.commit()
    return {"id": ds.id, "name": ds.name, "health_status": ds.health_status}


@router.post("/integrations/{source_id}/test")
def test_integration(
    source_id: str,
    ctx: AuthContext = Depends(require_permission("integrations:test")),
    db: Session = Depends(get_db),
):
    ds = (
        db.query(DataSource)
        .filter(DataSource.id == source_id, DataSource.organization_id == ctx.organization.id)
        .first()
    )
    if not ds:
        raise HTTPException(status_code=404, detail="Integration not found.")

    ds.last_sync_at = utcnow()
    if ds.connector_type == "SUPABASE" and ds.host_or_endpoint.startswith("https://") and ".supabase.co" in ds.host_or_endpoint:
        try:
            from app.core.config import get_settings
            st = get_settings()
            apikey = st.NEXT_PUBLIC_SUPABASE_ANON_KEY or st.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY
            probe = httpx.get(
                f"{ds.host_or_endpoint.rstrip('/')}/auth/v1/health",
                headers={"apikey": apikey} if apikey else {},
                timeout=5.0,
            )
            if probe.status_code == 200:
                ds.health_status = "HEALTHY"
                ds.is_simulated = False
                msg = f"Live Supabase connection verified ({ds.host_or_endpoint})."
            else:
                ds.health_status = "DEGRADED"
                msg = f"Supabase endpoint responded with HTTP {probe.status_code}."
        except Exception as exc:
            ds.health_status = "ERROR"
            ds.last_error = str(exc)
            msg = f"Supabase probe failed: {exc}"
    elif ds.supports_automated_deletion:
        ds.health_status = "HEALTHY"
        msg = f"Connection check succeeded ({ds.connector_type}; simulated demo adapter)."
    else:
        ds.health_status = "DEGRADED"
        msg = "Metadata endpoint reachable; automated deletion adapter unavailable (manual review mode)."
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="INTEGRATION_TESTED",
        resource_type="DataSource",
        resource_reference=ds.name,
        metadata={"health_status": ds.health_status},
    )
    db.commit()
    return {"id": ds.id, "health_status": ds.health_status, "message": msg, "is_simulated": ds.is_simulated}


@router.post("/integrations/{source_id}/toggle-auth")
def toggle_scan_authorization(
    source_id: str,
    ctx: AuthContext = Depends(require_permission("integrations:write")),
    db: Session = Depends(get_db),
):
    ds = (
        db.query(DataSource)
        .filter(DataSource.id == source_id, DataSource.organization_id == ctx.organization.id)
        .first()
    )
    if not ds:
        raise HTTPException(status_code=404, detail="Integration not found.")
    ds.scan_authorized = not ds.scan_authorized
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="INTEGRATION_SCAN_AUTH_TOGGLED",
        resource_type="DataSource",
        resource_reference=ds.name,
        metadata={"scan_authorized": ds.scan_authorized},
    )
    db.commit()
    return {"id": ds.id, "scan_authorized": ds.scan_authorized}


@router.post("/integrations/{source_id}/disconnect")
def disconnect_integration(
    source_id: str,
    ctx: AuthContext = Depends(require_permission("integrations:write")),
    db: Session = Depends(get_db),
):
    ds = (
        db.query(DataSource)
        .filter(DataSource.id == source_id, DataSource.organization_id == ctx.organization.id)
        .first()
    )
    if not ds:
        raise HTTPException(status_code=404, detail="Integration not found.")
    ds.health_status = "DISCONNECTED"
    ds.scan_authorized = False
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="INTEGRATION_DISCONNECTED",
        resource_type="DataSource",
        resource_reference=ds.name,
    )
    db.commit()
    return {"id": ds.id, "health_status": ds.health_status}


# --- COMPLIANCE & GOVERNANCE REPORTS ---
@router.get("/reports/generate")
def generate_report(
    report_type: str = "data_inventory",
    format: str = "json",
    ctx: AuthContext = Depends(require_permission("reports:read")),
    db: Session = Depends(get_db),
):
    org_id = ctx.organization.id
    rows: List[dict] = []
    title = "Governance Report"

    if report_type == "data_inventory":
        title = "Data Inventory Report"
        for a in db.query(DataAsset).filter(DataAsset.organization_id == org_id).all():
            rows.append({"asset_code": a.asset_code, "name": a.asset_name, "source": a.source_system, "field": a.field_name, "category": a.data_category, "sensitivity": a.sensitivity_classification, "owner": a.data_owner})
    elif report_type == "data_classification":
        title = "Data Classification Report"
        for a in db.query(DataAsset).filter(DataAsset.organization_id == org_id).all():
            rows.append({"asset_code": a.asset_code, "field": a.field_name, "category": a.data_category, "sensitivity": a.sensitivity_classification, "confidence": a.confidence_score, "review_status": a.review_status})
    elif report_type == "consent_history":
        title = "Consent History Report"
        for c, p in db.query(ConsentRecord, ConsentPurpose).join(ConsentPurpose, ConsentRecord.purpose_id == ConsentPurpose.id).filter(ConsentRecord.organization_id == org_id).all():
            rows.append({"subject": c.subject_reference, "purpose": p.name, "status": c.status, "version": c.consent_version, "granted_at": c.granted_at.isoformat(), "withdrawn_at": c.withdrawn_at.isoformat() if c.withdrawn_at else ""})
    elif report_type == "data_retention":
        title = "Data Retention Report"
        for t, r in db.query(RetentionTask, RetentionRule).join(RetentionRule, RetentionTask.retention_rule_id == RetentionRule.id).filter(RetentionTask.organization_id == org_id).all():
            rows.append({"batch": t.record_batch_ref, "rule": r.name, "action": t.action_type, "records": t.records_affected, "legal_hold": t.legal_hold_active, "status": t.status})
    elif report_type == "deletion_requests":
        title = "Deletion Request Report"
        for r in db.query(PrivacyRequest).filter(PrivacyRequest.organization_id == org_id).all():
            rows.append({"request_code": r.request_code, "type": r.request_type, "subject": r.subject_reference, "verification": r.verification_status, "status": r.status, "created_at": r.created_at.isoformat()})
    elif report_type == "access_activity":
        title = "Access Activity Report"
        for e in db.query(AccessEvent).filter(AccessEvent.organization_id == org_id).all():
            rows.append({"actor": e.actor_identity, "resource": e.resource_name, "action": e.action, "records": e.records_accessed, "outcome": e.outcome, "anomaly_score": e.anomaly_score})
    elif report_type == "privacy_risk":
        title = "Privacy Risk Report"
        for a in db.query(SecurityAlert).filter(SecurityAlert.organization_id == org_id).all():
            rows.append({"severity": a.severity, "event_type": a.event_type, "actor": a.actor_identity, "resource": a.related_resource, "status": a.investigation_status})
    elif report_type == "audit_evidence":
        title = "Audit Evidence Report"
        for ev in db.query(AuditEvent).filter(AuditEvent.organization_id == org_id).order_by(AuditEvent.sequence_number.desc()).limit(100).all():
            rows.append({"seq": ev.sequence_number, "actor": ev.actor_email, "action": ev.action, "resource": ev.resource_reference, "outcome": ev.outcome, "hash": ev.current_event_hash[:16] + "..."})
    else:
        raise HTTPException(status_code=400, detail="Unsupported report_type.")

    if format.lower() == "csv":
        buf = io.StringIO()
        if rows:
            writer = csv.DictWriter(buf, fieldnames=list(rows[0].keys()))
            writer.writeheader()
            writer.writerows(rows)
        return Response(
            content=buf.getvalue(),
            media_type="text/csv",
            headers={"Content-Disposition": f"attachment; filename=privacyguard-{report_type}.csv"},
        )

    return {
        "title": title,
        "report_type": report_type,
        "organization": ctx.organization.name,
        "frameworks": ctx.organization.compliance_frameworks,
        "generated_at": utcnow().isoformat(),
        "total_rows": len(rows),
        "compliance_disclaimer": (
            "This report aggregates operational governance evidence aligned with DPDP and GDPR workflows. "
            "It does not constitute automatic legal certification."
        ),
        "rows": rows,
    }


# --- NOTIFICATIONS ---
@router.get("/notifications")
def list_notifications(ctx: AuthContext = Depends(require_permission("notifications:read")), db: Session = Depends(get_db)):
    items = (
        db.query(NotificationEvent)
        .filter(NotificationEvent.organization_id == ctx.organization.id)
        .order_by(NotificationEvent.created_at.desc())
        .limit(50)
        .all()
    )
    return [
        {
            "id": n.id,
            "category": n.category,
            "severity": n.severity,
            "title": n.title,
            "message": n.message,
            "action_url": n.action_url,
            "is_read": n.is_read,
            "created_at": n.created_at,
        }
        for n in items
    ]


@router.post("/notifications/{notif_id}/read")
def mark_notification_read(notif_id: str, ctx: AuthContext = Depends(require_permission("notifications:read")), db: Session = Depends(get_db)):
    n = (
        db.query(NotificationEvent)
        .filter(NotificationEvent.id == notif_id, NotificationEvent.organization_id == ctx.organization.id)
        .first()
    )
    if not n:
        raise HTTPException(status_code=404, detail="Notification not found.")
    n.is_read = True
    db.commit()
    return {"id": n.id, "is_read": True}


@router.post("/notifications/read-all")
def mark_all_notifications_read(ctx: AuthContext = Depends(require_permission("notifications:read")), db: Session = Depends(get_db)):
    db.query(NotificationEvent).filter(
        NotificationEvent.organization_id == ctx.organization.id,
        NotificationEvent.is_read == False,
    ).update({"is_read": True})
    db.commit()
    return {"status": "all_marked_read"}


# --- INDIVIDUAL PRIVACY PORTAL (Strictly self-scoped) ---
def _resolve_subject_ref(ctx: AuthContext) -> str:
    for scope in (ctx.member.resource_scope or []):
        if str(scope).startswith("self:"):
            return str(scope).split(":", 1)[1]
    if ctx.user.email == "aarav.mehta@example.net":
        return "CUST-10492"
    return f"USR-{ctx.user.id[:8].upper()}"


@router.get("/portal/summary")
def get_individual_portal_summary(ctx: AuthContext = Depends(require_permission("portal:use")), db: Session = Depends(get_db)):
    subject_ref = _resolve_subject_ref(ctx)
    consents = (
        db.query(ConsentRecord, ConsentPurpose)
        .join(ConsentPurpose, ConsentRecord.purpose_id == ConsentPurpose.id)
        .filter(
            ConsentRecord.organization_id == ctx.organization.id,
            ConsentRecord.subject_reference == subject_ref,
        )
        .all()
    )
    requests = (
        db.query(PrivacyRequest)
        .filter(
            PrivacyRequest.organization_id == ctx.organization.id,
            PrivacyRequest.subject_reference == subject_ref,
        )
        .order_by(PrivacyRequest.created_at.desc())
        .all()
    )
    categories = (
        db.query(DataAsset)
        .filter(DataAsset.organization_id == ctx.organization.id)
        .all()
    )
    unique_categories = sorted({a.data_category for a in categories})
    return {
        "subject_reference": subject_ref,
        "verified_identity": ctx.user.email,
        "personal_data_categories": unique_categories,
        "consents": [
            {
                "id": c.id,
                "purpose_name": p.name,
                "purpose_description": p.description,
                "legal_basis": p.legal_basis,
                "status": c.status,
                "consent_version": c.consent_version,
                "granted_at": c.granted_at,
                "withdrawn_at": c.withdrawn_at,
            }
            for c, p in consents
        ],
        "requests": [
            {
                "id": r.id,
                "request_code": r.request_code,
                "request_type": r.request_type,
                "status": r.status,
                "verification_status": r.verification_status,
                "notes": r.notes,
                "created_at": r.created_at,
                "completed_at": r.completed_at,
            }
            for r in requests
        ],
    }


@router.post("/portal/consents/withdraw")
def portal_withdraw_consent(
    payload: PortalConsentWithdraw,
    ctx: AuthContext = Depends(require_permission("portal:use")),
    db: Session = Depends(get_db),
):
    subject_ref = _resolve_subject_ref(ctx)
    rec = (
        db.query(ConsentRecord)
        .filter(
            ConsentRecord.id == payload.consent_id,
            ConsentRecord.organization_id == ctx.organization.id,
            ConsentRecord.subject_reference == subject_ref,
        )
        .first()
    )
    if not rec:
        raise HTTPException(status_code=404, detail="Consent record not found for authenticated subject.")
    purpose = db.query(ConsentPurpose).filter(ConsentPurpose.id == rec.purpose_id).first()
    if purpose and purpose.legal_basis == "Contract":
        raise HTTPException(status_code=409, detail="Essential service processing under Contract cannot be withdrawn while account is active.")
    rec.status = "WITHDRAWN"
    rec.withdrawn_at = utcnow()
    hist = list(rec.history_json or [])
    hist.append({"timestamp": utcnow().isoformat(), "action": "WITHDRAWN_BY_SUBJECT", "actor": ctx.user.email})
    rec.history_json = hist
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="PORTAL_CONSENT_WITHDRAWN",
        resource_type="ConsentRecord",
        resource_reference=subject_ref,
    )
    db.commit()
    return {"id": rec.id, "status": rec.status}


@router.post("/portal/requests")
def portal_submit_request(
    payload: PortalRequestCreate,
    ctx: AuthContext = Depends(require_permission("portal:use")),
    db: Session = Depends(get_db),
):
    rtype = payload.request_type.upper()
    if rtype not in {"ACCESS", "CORRECTION", "DELETION"}:
        raise HTTPException(status_code=400, detail="Request type must be ACCESS, CORRECTION, or DELETION.")
    subject_ref = _resolve_subject_ref(ctx)
    req = PrivacyRequest(
        organization_id=ctx.organization.id,
        request_code=f"REQ-2026-{secrets.randbelow(9000) + 1000}",
        request_type=rtype,
        subject_user_id=ctx.user.id,
        subject_reference=subject_ref,
        subject_name_masked=mask_value(ctx.user.full_name, "name"),
        status="UNDER_REVIEW",
        verification_status="VERIFIED",
        verification_method="Authenticated Individual Portal",
        notes=payload.notes,
    )
    db.add(req)
    db.flush()
    if rtype == "DELETION":
        plan_deletion_tasks(db, req, ctx.user.id, ctx.user.email)
    create_notification(
        db,
        organization_id=ctx.organization.id,
        category="PRIVACY_REQUEST",
        severity="INFO",
        title=f"Customer {rtype} Request: {req.request_code}",
        message=f"Authenticated customer {subject_ref} submitted a {rtype} request.",
        action_url="/deletions",
    )
    db.commit()
    return {"id": req.id, "request_code": req.request_code, "status": req.status}
