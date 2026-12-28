import secrets
from datetime import timedelta
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.rbac import AuthContext, require_permission
from app.core.security import mask_value
from app.models.entities import (
    DeletionTask,
    PrivacyRequest,
    RetentionRule,
    RetentionTask,
    utcnow,
)
from app.services.audit_service import record_audit_event
from app.services.notification_service import create_notification
from app.workers.deletion_worker import execute_deletion_orchestration, plan_deletion_tasks

router = APIRouter(prefix="/api", tags=["Retention & Deletion Orchestration"])


class RetentionRuleCreate(BaseModel):
    name: str
    data_category: str
    retention_days: int
    action_type: str = "ANONYMIZE"
    require_approval: bool = True
    legal_hold_exempt: bool = False


class RetentionTaskCreate(BaseModel):
    retention_rule_id: str
    record_batch_ref: str
    records_affected: int = 100
    days_until_expiration: int = -1
    legal_hold_active: bool = False


class PrivacyRequestCreate(BaseModel):
    request_type: str = "DELETION"
    subject_reference: str
    subject_name: Optional[str] = None
    verification_method: str = "Email OTP + Session"
    notes: str = ""
    auto_verify_demo: bool = False


class VerifyIdentityPayload(BaseModel):
    verification_code: str = "OTP-VERIFIED"


class ManualTaskConfirmPayload(BaseModel):
    confirmation_note: str


# --- RETENTION MANAGEMENT ---
@router.get("/retention/rules")
def list_retention_rules(ctx: AuthContext = Depends(require_permission("retention:read")), db: Session = Depends(get_db)):
    rules = (
        db.query(RetentionRule)
        .filter(RetentionRule.organization_id == ctx.organization.id)
        .order_by(RetentionRule.created_at.desc())
        .all()
    )
    return [
        {
            "id": r.id,
            "name": r.name,
            "data_category": r.data_category,
            "retention_days": r.retention_days,
            "action_type": r.action_type,
            "require_approval": r.require_approval,
            "legal_hold_exempt": r.legal_hold_exempt,
            "is_active": r.is_active,
        }
        for r in rules
    ]


@router.post("/retention/rules")
def create_retention_rule(
    payload: RetentionRuleCreate,
    ctx: AuthContext = Depends(require_permission("retention:write")),
    db: Session = Depends(get_db),
):
    if payload.action_type not in {"ARCHIVE", "ANONYMIZE", "DELETE"}:
        raise HTTPException(status_code=400, detail="Action type must be ARCHIVE, ANONYMIZE, or DELETE.")
    rule = RetentionRule(
        organization_id=ctx.organization.id,
        name=payload.name,
        data_category=payload.data_category,
        retention_days=payload.retention_days,
        action_type=payload.action_type,
        require_approval=payload.require_approval,
        legal_hold_exempt=payload.legal_hold_exempt,
        is_active=True,
    )
    db.add(rule)
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="RETENTION_RULE_CREATED",
        resource_type="RetentionRule",
        resource_reference=rule.name,
    )
    db.commit()
    return {"id": rule.id, "name": rule.name}


@router.get("/retention/tasks")
def list_retention_tasks(ctx: AuthContext = Depends(require_permission("retention:read")), db: Session = Depends(get_db)):
    rows = (
        db.query(RetentionTask, RetentionRule)
        .join(RetentionRule, RetentionTask.retention_rule_id == RetentionRule.id)
        .filter(RetentionTask.organization_id == ctx.organization.id)
        .order_by(RetentionTask.expiration_date.asc())
        .all()
    )
    return [
        {
            "id": t.id,
            "rule_name": r.name,
            "data_category": r.data_category,
            "record_batch_ref": t.record_batch_ref,
            "records_affected": t.records_affected,
            "expiration_date": t.expiration_date,
            "legal_hold_active": t.legal_hold_active,
            "policy_check_status": t.policy_check_status,
            "action_type": t.action_type,
            "status": t.status,
            "executed_at": t.executed_at,
            "evidence": t.evidence_json,
        }
        for t, r in rows
    ]


@router.post("/retention/tasks")
def create_retention_task(
    payload: RetentionTaskCreate,
    ctx: AuthContext = Depends(require_permission("retention:write")),
    db: Session = Depends(get_db),
):
    rule = (
        db.query(RetentionRule)
        .filter(RetentionRule.id == payload.retention_rule_id, RetentionRule.organization_id == ctx.organization.id)
        .first()
    )
    if not rule:
        raise HTTPException(status_code=404, detail="Retention rule not found.")
    exp = utcnow() + timedelta(days=payload.days_until_expiration)
    if payload.legal_hold_active:
        st = "BLOCKED_LEGAL_HOLD"
    elif payload.days_until_expiration <= 0:
        st = "APPROVAL_REQUIRED" if rule.require_approval else "EXPIRED"
    else:
        st = "APPROACHING"
    task = RetentionTask(
        organization_id=ctx.organization.id,
        retention_rule_id=rule.id,
        record_batch_ref=payload.record_batch_ref,
        records_affected=payload.records_affected,
        expiration_date=exp,
        legal_hold_active=payload.legal_hold_active,
        policy_check_status="HOLD_ACTIVE" if payload.legal_hold_active else "PASSED",
        action_type=rule.action_type,
        status=st,
        evidence_json={"created_by": ctx.user.email},
    )
    db.add(task)
    db.commit()
    return {"id": task.id, "status": task.status}


@router.post("/retention/tasks/{task_id}/approve")
def approve_retention_task(
    task_id: str,
    ctx: AuthContext = Depends(require_permission("retention:approve")),
    db: Session = Depends(get_db),
):
    task = (
        db.query(RetentionTask)
        .filter(RetentionTask.id == task_id, RetentionTask.organization_id == ctx.organization.id)
        .first()
    )
    if not task:
        raise HTTPException(status_code=404, detail="Retention task not found.")
    if task.legal_hold_active:
        raise HTTPException(status_code=409, detail="Cannot approve retention task while legal hold is active.")
    task.status = "APPROVED"
    task.approved_by = ctx.user.id
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="RETENTION_TASK_APPROVED",
        resource_type="RetentionTask",
        resource_reference=task.record_batch_ref,
    )
    db.commit()
    return {"id": task.id, "status": task.status}


@router.post("/retention/tasks/{task_id}/execute")
def execute_retention_task(
    task_id: str,
    ctx: AuthContext = Depends(require_permission("retention:execute")),
    db: Session = Depends(get_db),
):
    task = (
        db.query(RetentionTask)
        .filter(RetentionTask.id == task_id, RetentionTask.organization_id == ctx.organization.id)
        .first()
    )
    if not task:
        raise HTTPException(status_code=404, detail="Retention task not found.")
    if task.legal_hold_active:
        raise HTTPException(status_code=409, detail="Blocked by active legal hold.")
    rule = db.query(RetentionRule).filter(RetentionRule.id == task.retention_rule_id).first()
    if rule and rule.require_approval and task.status != "APPROVED":
        raise HTTPException(status_code=409, detail="Approval is required before executing destructive retention action.")

    task.status = "EXECUTED"
    task.executed_at = utcnow()
    task.evidence_json = {
        **(task.evidence_json or {}),
        "executed_by": ctx.user.email,
        "action_executed": task.action_type,
        "executed_at": task.executed_at.isoformat(),
        "simulated_in_demo": True,
    }
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        action=f"RETENTION_EXECUTED_{task.action_type}",
        resource_type="RetentionTask",
        resource_reference=task.record_batch_ref,
        metadata={"records_affected": task.records_affected},
    )
    db.commit()
    return {"id": task.id, "status": task.status, "evidence": task.evidence_json}


@router.post("/retention/tasks/{task_id}/toggle-hold")
def toggle_legal_hold(
    task_id: str,
    ctx: AuthContext = Depends(require_permission("retention:approve")),
    db: Session = Depends(get_db),
):
    task = (
        db.query(RetentionTask)
        .filter(RetentionTask.id == task_id, RetentionTask.organization_id == ctx.organization.id)
        .first()
    )
    if not task:
        raise HTTPException(status_code=404, detail="Retention task not found.")
    task.legal_hold_active = not task.legal_hold_active
    task.policy_check_status = "HOLD_ACTIVE" if task.legal_hold_active else "PASSED"
    if task.legal_hold_active:
        task.status = "BLOCKED_LEGAL_HOLD"
    elif task.status == "BLOCKED_LEGAL_HOLD":
        task.status = "APPROVAL_REQUIRED"
    db.commit()
    return {"id": task.id, "legal_hold_active": task.legal_hold_active, "status": task.status}


# --- PRIVACY REQUESTS & DELETION ORCHESTRATION ---
@router.get("/privacy-requests")
def list_privacy_requests(
    status_filter: Optional[str] = None,
    ctx: AuthContext = Depends(require_permission("deletion:read")),
    db: Session = Depends(get_db),
):
    q = db.query(PrivacyRequest).filter(PrivacyRequest.organization_id == ctx.organization.id)
    if status_filter and status_filter != "ALL":
        q = q.filter(PrivacyRequest.status == status_filter)
    reqs = q.order_by(PrivacyRequest.created_at.desc()).all()
    out = []
    for r in reqs:
        tasks = db.query(DeletionTask).filter(DeletionTask.privacy_request_id == r.id).all()
        out.append({
            "id": r.id,
            "request_code": r.request_code,
            "request_type": r.request_type,
            "subject_reference": r.subject_reference,
            "subject_name_masked": r.subject_name_masked,
            "status": r.status,
            "verification_status": r.verification_status,
            "verification_method": r.verification_method,
            "legal_exception_check": r.legal_exception_check,
            "legal_exception_notes": r.legal_exception_notes,
            "approval_required": r.approval_required,
            "approved_at": r.approved_at,
            "affected_asset_count": len(r.affected_asset_ids or []),
            "notes": r.notes,
            "evidence_report": r.evidence_report_json,
            "created_at": r.created_at,
            "completed_at": r.completed_at,
            "tasks": [
                {
                    "id": t.id,
                    "system_name": t.system_name,
                    "target_table": t.target_table,
                    "execution_mode": t.execution_mode,
                    "status": t.status,
                    "attempt_count": t.attempt_count,
                    "verified": t.verified,
                    "is_simulated": t.is_simulated,
                    "result_summary": t.result_summary,
                    "error_message": t.error_message,
                    "execution_history": t.execution_history_json,
                    "executed_at": t.executed_at,
                }
                for t in tasks
            ],
        })
    return out


@router.post("/privacy-requests")
def create_privacy_request(
    payload: PrivacyRequestCreate,
    ctx: AuthContext = Depends(require_permission("deletion:create")),
    db: Session = Depends(get_db),
):
    code = f"REQ-2026-{secrets.randbelow(9000) + 1000}"
    req = PrivacyRequest(
        organization_id=ctx.organization.id,
        request_code=code,
        request_type=payload.request_type.upper(),
        subject_reference=payload.subject_reference.strip(),
        subject_name_masked=mask_value(payload.subject_name or payload.subject_reference, "name"),
        status="UNDER_REVIEW" if payload.auto_verify_demo else "VERIFICATION_PENDING",
        verification_status="VERIFIED" if payload.auto_verify_demo else "PENDING",
        verification_method=payload.verification_method,
        notes=payload.notes,
    )
    db.add(req)
    db.flush()
    plan_deletion_tasks(db, req, ctx.user.id, ctx.user.email)
    create_notification(
        db,
        organization_id=ctx.organization.id,
        category="PRIVACY_REQUEST",
        severity="INFO",
        title=f"New Privacy Request {req.request_code}",
        message=f"{req.request_type} request created for {req.subject_reference}.",
        action_url="/deletions",
    )
    db.commit()
    return {"id": req.id, "request_code": req.request_code, "status": req.status}


@router.post("/privacy-requests/{request_id}/verify")
def verify_privacy_request(
    request_id: str,
    payload: VerifyIdentityPayload,
    ctx: AuthContext = Depends(require_permission("deletion:approve")),
    db: Session = Depends(get_db),
):
    req = (
        db.query(PrivacyRequest)
        .filter(PrivacyRequest.id == request_id, PrivacyRequest.organization_id == ctx.organization.id)
        .first()
    )
    if not req:
        raise HTTPException(status_code=404, detail="Privacy request not found.")
    req.verification_status = "VERIFIED"
    if req.status in {"SUBMITTED", "VERIFICATION_PENDING"}:
        req.status = "UNDER_REVIEW"
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="PRIVACY_REQUEST_IDENTITY_VERIFIED",
        resource_type="PrivacyRequest",
        resource_reference=req.request_code,
    )
    db.commit()
    return {"id": req.id, "verification_status": req.verification_status, "status": req.status}


@router.post("/privacy-requests/{request_id}/approve")
def approve_privacy_request(
    request_id: str,
    ctx: AuthContext = Depends(require_permission("deletion:approve")),
    db: Session = Depends(get_db),
):
    req = (
        db.query(PrivacyRequest)
        .filter(PrivacyRequest.id == request_id, PrivacyRequest.organization_id == ctx.organization.id)
        .first()
    )
    if not req:
        raise HTTPException(status_code=404, detail="Privacy request not found.")
    if req.verification_status != "VERIFIED":
        raise HTTPException(status_code=409, detail="Cannot approve request before identity verification completes.")
    req.status = "APPROVED"
    req.approved_by = ctx.user.id
    req.approved_at = utcnow()
    plan_deletion_tasks(db, req, ctx.user.id, ctx.user.email)
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="PRIVACY_REQUEST_APPROVED",
        resource_type="PrivacyRequest",
        resource_reference=req.request_code,
    )
    db.commit()
    return {"id": req.id, "status": req.status}


@router.post("/privacy-requests/{request_id}/reject")
def reject_privacy_request(
    request_id: str,
    ctx: AuthContext = Depends(require_permission("deletion:approve")),
    db: Session = Depends(get_db),
):
    req = (
        db.query(PrivacyRequest)
        .filter(PrivacyRequest.id == request_id, PrivacyRequest.organization_id == ctx.organization.id)
        .first()
    )
    if not req:
        raise HTTPException(status_code=404, detail="Privacy request not found.")
    req.status = "REJECTED"
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="PRIVACY_REQUEST_REJECTED",
        resource_type="PrivacyRequest",
        resource_reference=req.request_code,
    )
    db.commit()
    return {"id": req.id, "status": req.status}


@router.post("/privacy-requests/{request_id}/execute")
def execute_privacy_request(
    request_id: str,
    task_id: Optional[str] = None,
    ctx: AuthContext = Depends(require_permission("deletion:execute")),
    db: Session = Depends(get_db),
):
    req = (
        db.query(PrivacyRequest)
        .filter(PrivacyRequest.id == request_id, PrivacyRequest.organization_id == ctx.organization.id)
        .first()
    )
    if not req:
        raise HTTPException(status_code=404, detail="Privacy request not found.")
    try:
        execute_deletion_orchestration(db, req, ctx.user.id, ctx.user.email, task_id=task_id)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    db.commit()
    return {"id": req.id, "status": req.status, "evidence_report": req.evidence_report_json}


@router.post("/deletion-tasks/{task_id}/manual-confirm")
def confirm_manual_deletion_task(
    task_id: str,
    payload: ManualTaskConfirmPayload,
    ctx: AuthContext = Depends(require_permission("deletion:execute")),
    db: Session = Depends(get_db),
):
    task = (
        db.query(DeletionTask)
        .filter(DeletionTask.id == task_id, DeletionTask.organization_id == ctx.organization.id)
        .first()
    )
    if not task:
        raise HTTPException(status_code=404, detail="Deletion task not found.")

    task.status = "COMPLETED"
    task.verified = True
    task.executed_at = utcnow()
    task.result_summary = f"Manual erasure confirmed by {ctx.user.email}: {payload.confirmation_note}"
    hist = list(task.execution_history_json or [])
    hist.append({
        "timestamp": utcnow().isoformat(),
        "status": "COMPLETED",
        "mode": "MANUAL_CONFIRMED",
        "actor": ctx.user.email,
        "note": payload.confirmation_note,
    })
    task.execution_history_json = hist

    req = db.query(PrivacyRequest).filter(PrivacyRequest.id == task.privacy_request_id).first()
    all_tasks = db.query(DeletionTask).filter(DeletionTask.privacy_request_id == req.id).all()
    if all_tasks and all(t.status == "COMPLETED" and t.verified for t in all_tasks):
        req.status = "COMPLETED"
        req.completed_at = utcnow()
    req.evidence_report_json = {
        **(req.evidence_report_json or {}),
        "overall_status": req.status,
        "updated_at": utcnow().isoformat(),
        "tasks": [
            {
                "task_id": t.id,
                "system_name": t.system_name,
                "target_table": t.target_table,
                "status": t.status,
                "verified": t.verified,
                "is_simulated": t.is_simulated,
                "summary": t.result_summary,
            }
            for t in all_tasks
        ],
    }

    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="MANUAL_DELETION_CONFIRMED",
        resource_type="DeletionTask",
        resource_reference=f"{req.request_code}:{task.system_name}",
        metadata={"note": payload.confirmation_note},
    )
    db.commit()
    return {"task_id": task.id, "task_status": task.status, "request_status": req.status}
