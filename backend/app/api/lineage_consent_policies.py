from datetime import timedelta
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.rbac import AuthContext, require_permission
from app.core.security import mask_value
from app.models.entities import (
    ConsentPurpose,
    ConsentRecord,
    DataLineage,
    PolicyEvaluation,
    PolicyVersion,
    PrivacyPolicy,
    utcnow,
)
from app.services.audit_service import record_audit_event
from app.services.notification_service import create_notification
from app.services.policy_engine import evaluate_policies, validate_conditions_schema

router = APIRouter(prefix="/api", tags=["Lineage, Consent & Policy Engine"])


class LineageCreate(BaseModel):
    source_system: str
    source_node_type: str = "Application"
    destination_system: str
    destination_node_type: str = "Database"
    data_fields_transferred: List[str]
    processing_purpose: str
    integration_type: str = "Manual Mapping"
    ownership: str = "Platform Engineering"
    related_policy_names: List[str] = []


class PurposeCreate(BaseModel):
    code: str
    name: str
    category: str = "Marketing"
    description: str = ""
    legal_basis: str = "Consent"
    default_expiry_days: Optional[int] = 365
    active_version: str = "v1.0"


class ConsentRecordCreate(BaseModel):
    purpose_id: str
    subject_reference: str
    subject_email: Optional[str] = None
    collection_method: str = "API / Web Form"
    evidence_reference: str = ""


class ConsentWithdrawRequest(BaseModel):
    consent_id: str
    reason: str = "Withdrawn by data subject / operator"


class PolicyCreate(BaseModel):
    code: str
    name: str
    description: str = ""
    framework: str = "DPDP / GDPR"
    effect: str = "DENY"
    conditions_json: Dict[str, Any]
    explanation_template: str
    activate: bool = True


class PolicyUpdateVersion(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    effect: str
    conditions_json: Dict[str, Any]
    explanation_template: str


class PolicyEvaluateInput(BaseModel):
    context: Dict[str, Any]
    policy_id: Optional[str] = None


# --- LINEAGE ---
@router.get("/lineage")
def get_lineage(ctx: AuthContext = Depends(require_permission("lineage:read")), db: Session = Depends(get_db)):
    edges = (
        db.query(DataLineage)
        .filter(DataLineage.organization_id == ctx.organization.id)
        .order_by(DataLineage.created_at.asc())
        .all()
    )
    nodes_map: Dict[str, Dict[str, Any]] = {}
    for e in edges:
        if e.source_system not in nodes_map:
            nodes_map[e.source_system] = {
                "id": e.source_system,
                "label": e.source_system,
                "node_type": e.source_node_type,
                "ownership": e.ownership,
            }
        if e.destination_system not in nodes_map:
            nodes_map[e.destination_system] = {
                "id": e.destination_system,
                "label": e.destination_system,
                "node_type": e.destination_node_type,
                "ownership": e.ownership,
            }
    return {
        "nodes": list(nodes_map.values()),
        "edges": [
            {
                "id": e.id,
                "source_system": e.source_system,
                "source_node_type": e.source_node_type,
                "destination_system": e.destination_system,
                "destination_node_type": e.destination_node_type,
                "data_fields_transferred": e.data_fields_transferred,
                "processing_purpose": e.processing_purpose,
                "integration_type": e.integration_type,
                "observation_mode": e.observation_mode,
                "last_observed_transfer": e.last_observed_transfer,
                "ownership": e.ownership,
                "related_policy_names": e.related_policy_names,
            }
            for e in edges
        ],
    }


@router.post("/lineage")
def create_lineage_edge(
    payload: LineageCreate,
    ctx: AuthContext = Depends(require_permission("lineage:write")),
    db: Session = Depends(get_db),
):
    edge = DataLineage(
        organization_id=ctx.organization.id,
        source_system=payload.source_system.strip(),
        source_node_type=payload.source_node_type,
        destination_system=payload.destination_system.strip(),
        destination_node_type=payload.destination_node_type,
        data_fields_transferred=payload.data_fields_transferred,
        processing_purpose=payload.processing_purpose,
        integration_type=payload.integration_type,
        observation_mode="DECLARED",
        ownership=payload.ownership,
        related_policy_names=payload.related_policy_names,
    )
    db.add(edge)
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="LINEAGE_RELATIONSHIP_CREATED",
        resource_type="DataLineage",
        resource_reference=f"{payload.source_system} -> {payload.destination_system}",
    )
    db.commit()
    return {"id": edge.id, "status": "created"}


@router.delete("/lineage/{edge_id}")
def delete_lineage_edge(
    edge_id: str,
    ctx: AuthContext = Depends(require_permission("lineage:write")),
    db: Session = Depends(get_db),
):
    edge = (
        db.query(DataLineage)
        .filter(DataLineage.id == edge_id, DataLineage.organization_id == ctx.organization.id)
        .first()
    )
    if not edge:
        raise HTTPException(status_code=404, detail="Lineage relationship not found.")
    db.delete(edge)
    db.commit()
    return {"status": "deleted"}


# --- CONSENT MANAGEMENT ---
@router.get("/consents/purposes")
def list_consent_purposes(ctx: AuthContext = Depends(require_permission("consent:read")), db: Session = Depends(get_db)):
    purposes = (
        db.query(ConsentPurpose)
        .filter(ConsentPurpose.organization_id == ctx.organization.id)
        .order_by(ConsentPurpose.created_at.asc())
        .all()
    )
    return [
        {
            "id": p.id,
            "code": p.code,
            "name": p.name,
            "category": p.category,
            "description": p.description,
            "legal_basis": p.legal_basis,
            "default_expiry_days": p.default_expiry_days,
            "active_version": p.active_version,
            "is_active": p.is_active,
        }
        for p in purposes
    ]


@router.post("/consents/purposes")
def create_consent_purpose(
    payload: PurposeCreate,
    ctx: AuthContext = Depends(require_permission("consent:write")),
    db: Session = Depends(get_db),
):
    exists = (
        db.query(ConsentPurpose)
        .filter(ConsentPurpose.organization_id == ctx.organization.id, ConsentPurpose.code == payload.code.upper())
        .first()
    )
    if exists:
        raise HTTPException(status_code=409, detail="Consent purpose code already exists.")
    cp = ConsentPurpose(
        organization_id=ctx.organization.id,
        code=payload.code.upper(),
        name=payload.name,
        category=payload.category,
        description=payload.description,
        legal_basis=payload.legal_basis,
        default_expiry_days=payload.default_expiry_days,
        active_version=payload.active_version,
        is_active=True,
    )
    db.add(cp)
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="CONSENT_PURPOSE_CREATED",
        resource_type="ConsentPurpose",
        resource_reference=cp.code,
    )
    db.commit()
    return {"id": cp.id, "code": cp.code}


@router.get("/consents")
def list_consents(
    subject_reference: Optional[str] = None,
    status_filter: Optional[str] = None,
    ctx: AuthContext = Depends(require_permission("consent:read")),
    db: Session = Depends(get_db),
):
    q = (
        db.query(ConsentRecord, ConsentPurpose)
        .join(ConsentPurpose, ConsentRecord.purpose_id == ConsentPurpose.id)
        .filter(ConsentRecord.organization_id == ctx.organization.id)
    )
    if subject_reference:
        q = q.filter(ConsentRecord.subject_reference == subject_reference)
    if status_filter and status_filter != "ALL":
        q = q.filter(ConsentRecord.status == status_filter)
    rows = q.order_by(ConsentRecord.granted_at.desc()).all()
    return [
        {
            "id": c.id,
            "subject_reference": c.subject_reference,
            "subject_email_masked": c.subject_email_masked,
            "purpose_id": p.id,
            "purpose_code": p.code,
            "purpose_name": p.name,
            "purpose_category": p.category,
            "legal_basis": p.legal_basis,
            "status": c.status,
            "consent_version": c.consent_version,
            "collection_method": c.collection_method,
            "granted_at": c.granted_at,
            "expires_at": c.expires_at,
            "withdrawn_at": c.withdrawn_at,
            "evidence_reference": c.evidence_reference,
            "history": c.history_json or [],
        }
        for c, p in rows
    ]


@router.post("/consents")
def record_consent(
    payload: ConsentRecordCreate,
    ctx: AuthContext = Depends(require_permission("consent:write")),
    db: Session = Depends(get_db),
):
    purpose = (
        db.query(ConsentPurpose)
        .filter(ConsentPurpose.id == payload.purpose_id, ConsentPurpose.organization_id == ctx.organization.id)
        .first()
    )
    if not purpose:
        raise HTTPException(status_code=404, detail="Consent purpose not found.")
    now = utcnow()
    expires = (now + timedelta(days=purpose.default_expiry_days)) if purpose.default_expiry_days else None
    evd = payload.evidence_reference or f"EVD-CNS-{now.strftime('%H%M%S')}"
    rec = ConsentRecord(
        organization_id=ctx.organization.id,
        purpose_id=purpose.id,
        subject_reference=payload.subject_reference,
        subject_email_masked=mask_value(payload.subject_email or payload.subject_reference, "email"),
        status="GRANTED",
        consent_version=purpose.active_version,
        collection_method=payload.collection_method,
        granted_at=now,
        expires_at=expires,
        evidence_reference=evd,
        history_json=[{"timestamp": now.isoformat(), "action": "GRANTED", "version": purpose.active_version, "method": payload.collection_method}],
    )
    db.add(rec)
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="CONSENT_RECORDED",
        resource_type="ConsentRecord",
        resource_reference=f"{payload.subject_reference}:{purpose.code}",
    )
    db.commit()
    return {"id": rec.id, "status": rec.status, "evidence_reference": rec.evidence_reference}


@router.post("/consents/withdraw")
def withdraw_consent(
    payload: ConsentWithdrawRequest,
    ctx: AuthContext = Depends(require_permission("consent:withdraw")),
    db: Session = Depends(get_db),
):
    rec = (
        db.query(ConsentRecord)
        .filter(ConsentRecord.id == payload.consent_id, ConsentRecord.organization_id == ctx.organization.id)
        .first()
    )
    if not rec:
        raise HTTPException(status_code=404, detail="Consent record not found.")
    now = utcnow()
    rec.status = "WITHDRAWN"
    rec.withdrawn_at = now
    hist = list(rec.history_json or [])
    hist.append({"timestamp": now.isoformat(), "action": "WITHDRAWN", "actor": ctx.user.email, "reason": payload.reason})
    rec.history_json = hist
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="CONSENT_WITHDRAWN",
        resource_type="ConsentRecord",
        resource_reference=rec.subject_reference,
        metadata={"consent_id": rec.id, "reason": payload.reason},
    )
    db.commit()
    return {"id": rec.id, "status": rec.status, "withdrawn_at": rec.withdrawn_at}


# --- PRIVACY POLICY ENGINE ---
@router.get("/policies")
def list_policies(ctx: AuthContext = Depends(require_permission("policies:read")), db: Session = Depends(get_db)):
    policies = (
        db.query(PrivacyPolicy)
        .filter(PrivacyPolicy.organization_id == ctx.organization.id)
        .order_by(PrivacyPolicy.created_at.desc())
        .all()
    )
    out = []
    for p in policies:
        versions = (
            db.query(PolicyVersion)
            .filter(PolicyVersion.policy_id == p.id)
            .order_by(PolicyVersion.version_number.desc())
            .all()
        )
        current_v = next((v for v in versions if v.version_number == p.current_version), versions[0] if versions else None)
        out.append({
            "id": p.id,
            "code": p.code,
            "name": p.name,
            "description": p.description,
            "framework": p.framework,
            "status": p.status,
            "current_version": p.current_version,
            "effect": current_v.effect if current_v else "ALLOW",
            "conditions_json": current_v.conditions_json if current_v else {},
            "explanation_template": current_v.explanation_template if current_v else "",
            "versions": [
                {
                    "version_number": v.version_number,
                    "effect": v.effect,
                    "conditions_json": v.conditions_json,
                    "explanation_template": v.explanation_template,
                    "created_at": v.created_at,
                }
                for v in versions
            ],
        })
    return out


@router.post("/policies")
def create_policy(
    payload: PolicyCreate,
    ctx: AuthContext = Depends(require_permission("policies:write")),
    db: Session = Depends(get_db),
):
    valid, msg = validate_conditions_schema(payload.conditions_json)
    if not valid:
        raise HTTPException(status_code=400, detail=msg)
    if payload.effect not in {"ALLOW", "DENY", "REQUIRE_REVIEW"}:
        raise HTTPException(status_code=400, detail="Effect must be ALLOW, DENY, or REQUIRE_REVIEW.")
    if db.query(PrivacyPolicy).filter(PrivacyPolicy.organization_id == ctx.organization.id, PrivacyPolicy.code == payload.code.upper()).first():
        raise HTTPException(status_code=409, detail="Policy code already exists.")

    pol = PrivacyPolicy(
        organization_id=ctx.organization.id,
        code=payload.code.upper(),
        name=payload.name,
        description=payload.description,
        framework=payload.framework,
        status="ACTIVE" if payload.activate else "INACTIVE",
        current_version=1,
        created_by=ctx.user.id,
    )
    db.add(pol)
    db.flush()
    db.add(
        PolicyVersion(
            organization_id=ctx.organization.id,
            policy_id=pol.id,
            version_number=1,
            conditions_json=payload.conditions_json,
            effect=payload.effect,
            explanation_template=payload.explanation_template,
            created_by=ctx.user.id,
        )
    )
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="POLICY_CREATED",
        resource_type="PrivacyPolicy",
        resource_reference=pol.code,
        metadata={"effect": payload.effect, "status": pol.status},
    )
    create_notification(
        db,
        organization_id=ctx.organization.id,
        category="POLICY",
        severity="INFO",
        title=f"Privacy Policy Created: {pol.code}",
        message=f"{ctx.user.email} created policy '{pol.name}' ({pol.status}).",
        action_url="/policies",
    )
    db.commit()
    return {"id": pol.id, "code": pol.code, "status": pol.status}


@router.put("/policies/{policy_id}")
def update_policy_version(
    policy_id: str,
    payload: PolicyUpdateVersion,
    ctx: AuthContext = Depends(require_permission("policies:write")),
    db: Session = Depends(get_db),
):
    valid, msg = validate_conditions_schema(payload.conditions_json)
    if not valid:
        raise HTTPException(status_code=400, detail=msg)
    pol = (
        db.query(PrivacyPolicy)
        .filter(PrivacyPolicy.id == policy_id, PrivacyPolicy.organization_id == ctx.organization.id)
        .first()
    )
    if not pol:
        raise HTTPException(status_code=404, detail="Policy not found.")

    if payload.name is not None:
        pol.name = payload.name
    if payload.description is not None:
        pol.description = payload.description
    pol.current_version += 1
    db.add(
        PolicyVersion(
            organization_id=ctx.organization.id,
            policy_id=pol.id,
            version_number=pol.current_version,
            conditions_json=payload.conditions_json,
            effect=payload.effect,
            explanation_template=payload.explanation_template,
            created_by=ctx.user.id,
        )
    )
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="POLICY_VERSION_PUBLISHED",
        resource_type="PrivacyPolicy",
        resource_reference=pol.code,
        metadata={"version": pol.current_version, "effect": payload.effect},
    )
    db.commit()
    return {"id": pol.id, "current_version": pol.current_version}


@router.post("/policies/{policy_id}/toggle")
def toggle_policy_status(
    policy_id: str,
    ctx: AuthContext = Depends(require_permission("policies:write")),
    db: Session = Depends(get_db),
):
    pol = (
        db.query(PrivacyPolicy)
        .filter(PrivacyPolicy.id == policy_id, PrivacyPolicy.organization_id == ctx.organization.id)
        .first()
    )
    if not pol:
        raise HTTPException(status_code=404, detail="Policy not found.")
    pol.status = "INACTIVE" if pol.status == "ACTIVE" else "ACTIVE"
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        action=f"POLICY_{pol.status}",
        resource_type="PrivacyPolicy",
        resource_reference=pol.code,
    )
    db.commit()
    return {"id": pol.id, "status": pol.status}


@router.post("/policies/evaluate")
def evaluate_policy_playground(
    payload: PolicyEvaluateInput,
    ctx: AuthContext = Depends(require_permission("policies:evaluate")),
    db: Session = Depends(get_db),
):
    res = evaluate_policies(
        db,
        organization_id=ctx.organization.id,
        context=payload.context,
        policy_id=payload.policy_id,
        actor_label=ctx.user.email,
        persist=True,
    )
    db.commit()
    return res


@router.get("/policies/evaluations")
def list_policy_evaluations(
    ctx: AuthContext = Depends(require_permission("policies:read")),
    db: Session = Depends(get_db),
):
    evals = (
        db.query(PolicyEvaluation)
        .filter(PolicyEvaluation.organization_id == ctx.organization.id)
        .order_by(PolicyEvaluation.created_at.desc())
        .limit(50)
        .all()
    )
    return [
        {
            "id": e.id,
            "policy_id": e.policy_id,
            "policy_version": e.policy_version,
            "input_context": e.input_context_json,
            "decision": e.decision,
            "explanation": e.explanation,
            "matched_rule": e.matched_rule,
            "is_violation": e.is_violation,
            "evaluated_by": e.evaluated_by,
            "created_at": e.created_at,
        }
        for e in evals
    ]
