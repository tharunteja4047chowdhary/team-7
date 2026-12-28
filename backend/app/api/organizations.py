import secrets
from datetime import timedelta
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.rbac import AuthContext, get_current_context, require_permission
from app.models.entities import (
    AccessApproval,
    Organization,
    OrganizationInvitation,
    OrganizationMember,
    Permission,
    Role,
    RolePermission,
    User,
    utcnow,
)
from app.services.audit_service import record_audit_event
from app.services.notification_service import create_notification

router = APIRouter(prefix="/api/organizations", tags=["Organizations & Access Governance"])


class CreateOrgRequest(BaseModel):
    name: str
    industry: str = "Enterprise SaaS"
    region: str = "ap-south-1"
    compliance_frameworks: List[str] = ["DPDP", "GDPR"]


class UpdateOrgRequest(BaseModel):
    name: Optional[str] = None
    industry: Optional[str] = None
    region: Optional[str] = None
    compliance_frameworks: Optional[List[str]] = None
    settings_json: Optional[dict] = None


class InviteUserRequest(BaseModel):
    email: EmailStr
    role_slug: str


class UpdateMemberRoleRequest(BaseModel):
    role_slug: str
    permission_group: Optional[str] = None
    resource_scope: Optional[List[str]] = None


class AccessApprovalCreate(BaseModel):
    target_user_id: str
    requested_role_slug: str
    resource_scope: List[str] = ["*"]
    justification: str


class AccessApprovalDecision(BaseModel):
    decision: str  # APPROVED | REJECTED


@router.get("/current")
def get_current_org(ctx: AuthContext = Depends(require_permission("org:read")), db: Session = Depends(get_db)):
    o = ctx.organization
    return {
        "id": o.id,
        "name": o.name,
        "slug": o.slug,
        "industry": o.industry,
        "region": o.region,
        "compliance_frameworks": o.compliance_frameworks,
        "settings_json": o.settings_json,
        "is_demo": o.is_demo,
        "created_at": o.created_at,
    }


@router.put("/current")
def update_current_org(
    payload: UpdateOrgRequest,
    ctx: AuthContext = Depends(require_permission("org:write")),
    db: Session = Depends(get_db),
):
    o = ctx.organization
    if payload.name is not None:
        o.name = payload.name
    if payload.industry is not None:
        o.industry = payload.industry
    if payload.region is not None:
        o.region = payload.region
    if payload.compliance_frameworks is not None:
        o.compliance_frameworks = payload.compliance_frameworks
    if payload.settings_json is not None:
        o.settings_json = {**(o.settings_json or {}), **payload.settings_json}

    record_audit_event(
        db,
        organization_id=o.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="ORGANIZATION_SETTINGS_UPDATED",
        resource_type="Organization",
        resource_reference=o.slug,
    )
    db.commit()
    return {"status": "updated", "organization": {"id": o.id, "name": o.name, "industry": o.industry, "region": o.region, "compliance_frameworks": o.compliance_frameworks, "settings_json": o.settings_json}}


@router.post("")
def create_organization(
    payload: CreateOrgRequest,
    ctx: AuthContext = Depends(require_permission("org:write")),
    db: Session = Depends(get_db),
):
    base_slug = "".join(c if c.isalnum() else "-" for c in payload.name.lower()).strip("-") or "org"
    slug = f"{base_slug}-{secrets.token_hex(2)}"
    org = Organization(
        name=payload.name.strip(),
        slug=slug,
        industry=payload.industry,
        region=payload.region,
        compliance_frameworks=payload.compliance_frameworks,
        is_demo=False,
    )
    db.add(org)
    db.flush()

    admin_role = db.query(Role).filter(Role.slug == "org_admin").first()
    db.add(
        OrganizationMember(
            organization_id=org.id,
            user_id=ctx.user.id,
            role_id=admin_role.id,
            permission_group="Organization Creators",
            granted_by=ctx.user.id,
            approved_by=ctx.user.id,
        )
    )
    record_audit_event(
        db,
        organization_id=org.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="ORGANIZATION_CREATED",
        resource_type="Organization",
        resource_reference=org.slug,
    )
    db.commit()
    return {"id": org.id, "name": org.name, "slug": org.slug}


@router.get("/roles")
def list_roles(ctx: AuthContext = Depends(get_current_context), db: Session = Depends(get_db)):
    roles = db.query(Role).all()
    out = []
    for r in roles:
        perms = (
            db.query(Permission.code)
            .join(RolePermission, RolePermission.permission_id == Permission.id)
            .filter(RolePermission.role_id == r.id)
            .all()
        )
        out.append({
            "id": r.id,
            "name": r.name,
            "slug": r.slug,
            "description": r.description,
            "permissions": sorted([p[0] for p in perms]),
        })
    return out


@router.get("/members")
def list_members(ctx: AuthContext = Depends(require_permission("governance:read")), db: Session = Depends(get_db)):
    rows = (
        db.query(OrganizationMember, User, Role)
        .join(User, OrganizationMember.user_id == User.id)
        .join(Role, OrganizationMember.role_id == Role.id)
        .filter(OrganizationMember.organization_id == ctx.organization.id)
        .all()
    )
    user_lookup = {u.id: u.email for u in db.query(User).all()}
    return [
        {
            "member_id": m.id,
            "user_id": u.id,
            "email": u.email,
            "full_name": u.full_name,
            "role_id": r.id,
            "role_name": r.name,
            "role_slug": r.slug,
            "permission_group": m.permission_group,
            "resource_scope": m.resource_scope,
            "granted_by": user_lookup.get(m.granted_by, "system"),
            "approved_by": user_lookup.get(m.approved_by, "system"),
            "granted_at": m.granted_at,
            "status": m.status,
            "last_login_at": u.last_login_at,
        }
        for m, u, r in rows
    ]


@router.post("/invitations")
def invite_user(
    payload: InviteUserRequest,
    ctx: AuthContext = Depends(require_permission("users:manage")),
    db: Session = Depends(get_db),
):
    role = db.query(Role).filter(Role.slug == payload.role_slug).first()
    if not role:
        raise HTTPException(status_code=404, detail="Role not found.")

    existing_user = db.query(User).filter(User.email == payload.email.lower()).first()
    if existing_user:
        already_member = (
            db.query(OrganizationMember)
            .filter(
                OrganizationMember.organization_id == ctx.organization.id,
                OrganizationMember.user_id == existing_user.id,
            )
            .first()
        )
        if already_member:
            raise HTTPException(status_code=409, detail="User is already a member of this organization.")

    token = secrets.token_urlsafe(24)
    invite = (
        db.query(OrganizationInvitation)
        .filter(
            OrganizationInvitation.organization_id == ctx.organization.id,
            OrganizationInvitation.email == payload.email.lower(),
        )
        .first()
    )
    if invite:
        invite.role_id = role.id
        invite.token = token
        invite.status = "PENDING"
        invite.expires_at = utcnow() + timedelta(days=7)
    else:
        invite = OrganizationInvitation(
            organization_id=ctx.organization.id,
            email=payload.email.lower(),
            role_id=role.id,
            invited_by=ctx.user.id,
            token=token,
            status="PENDING",
            expires_at=utcnow() + timedelta(days=7),
        )
        db.add(invite)

    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="USER_INVITED",
        resource_type="OrganizationInvitation",
        resource_reference=payload.email.lower(),
        metadata={"role_slug": role.slug},
    )
    db.commit()
    return {"id": invite.id, "email": invite.email, "role": role.name, "token": invite.token, "status": invite.status}


@router.get("/invitations")
def list_invitations(ctx: AuthContext = Depends(require_permission("governance:read")), db: Session = Depends(get_db)):
    invs = (
        db.query(OrganizationInvitation, Role)
        .join(Role, OrganizationInvitation.role_id == Role.id)
        .filter(OrganizationInvitation.organization_id == ctx.organization.id)
        .order_by(OrganizationInvitation.created_at.desc())
        .all()
    )
    return [
        {
            "id": i.id,
            "email": i.email,
            "role_name": r.name,
            "role_slug": r.slug,
            "status": i.status,
            "token": i.token,
            "expires_at": i.expires_at,
        }
        for i, r in invs
    ]


@router.put("/members/{member_id}")
def update_member_role(
    member_id: str,
    payload: UpdateMemberRoleRequest,
    ctx: AuthContext = Depends(require_permission("users:manage")),
    db: Session = Depends(get_db),
):
    member = (
        db.query(OrganizationMember)
        .filter(
            OrganizationMember.id == member_id,
            OrganizationMember.organization_id == ctx.organization.id,
        )
        .first()
    )
    if not member:
        raise HTTPException(status_code=404, detail="Member not found in organization.")

    role = db.query(Role).filter(Role.slug == payload.role_slug).first()
    if not role:
        raise HTTPException(status_code=404, detail="Role not found.")

    old_role = db.query(Role).filter(Role.id == member.role_id).first()
    member.role_id = role.id
    if payload.permission_group is not None:
        member.permission_group = payload.permission_group
    if payload.resource_scope is not None:
        member.resource_scope = payload.resource_scope
    member.approved_by = ctx.user.id

    target_user = db.query(User).filter(User.id == member.user_id).first()
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="PERMISSION_ROLE_CHANGED",
        resource_type="OrganizationMember",
        resource_reference=target_user.email if target_user else member.id,
        metadata={"previous_role": old_role.slug if old_role else None, "new_role": role.slug},
    )
    db.commit()
    return {"status": "updated", "role_slug": role.slug}


@router.get("/access-approvals")
def list_access_approvals(ctx: AuthContext = Depends(require_permission("governance:read")), db: Session = Depends(get_db)):
    items = (
        db.query(AccessApproval)
        .filter(AccessApproval.organization_id == ctx.organization.id)
        .order_by(AccessApproval.created_at.desc())
        .all()
    )
    users = {u.id: u.email for u in db.query(User).all()}
    return [
        {
            "id": a.id,
            "requester_email": users.get(a.requester_id, "unknown"),
            "target_user_id": a.target_user_id,
            "target_email": users.get(a.target_user_id, "unknown"),
            "requested_role_slug": a.requested_role_slug,
            "resource_scope": a.resource_scope,
            "justification": a.justification,
            "status": a.status,
            "reviewed_by": users.get(a.reviewed_by) if a.reviewed_by else None,
            "reviewed_at": a.reviewed_at,
            "created_at": a.created_at,
        }
        for a in items
    ]


@router.post("/access-approvals")
def request_access_approval(
    payload: AccessApprovalCreate,
    ctx: AuthContext = Depends(require_permission("governance:write")),
    db: Session = Depends(get_db),
):
    req = AccessApproval(
        organization_id=ctx.organization.id,
        requester_id=ctx.user.id,
        target_user_id=payload.target_user_id,
        requested_role_slug=payload.requested_role_slug,
        resource_scope=payload.resource_scope,
        justification=payload.justification,
        status="PENDING",
    )
    db.add(req)
    create_notification(
        db,
        organization_id=ctx.organization.id,
        category="APPROVAL",
        severity="INFO",
        title="Access Elevation Request Pending",
        message=f"{ctx.user.email} requested {payload.requested_role_slug} scope.",
        action_url="/governance",
    )
    db.commit()
    return {"id": req.id, "status": req.status}


@router.post("/access-approvals/{approval_id}/decide")
def decide_access_approval(
    approval_id: str,
    payload: AccessApprovalDecision,
    ctx: AuthContext = Depends(require_permission("governance:approve")),
    db: Session = Depends(get_db),
):
    req = (
        db.query(AccessApproval)
        .filter(
            AccessApproval.id == approval_id,
            AccessApproval.organization_id == ctx.organization.id,
        )
        .first()
    )
    if not req:
        raise HTTPException(status_code=404, detail="Access approval request not found.")
    decision = payload.decision.upper()
    if decision not in {"APPROVED", "REJECTED"}:
        raise HTTPException(status_code=400, detail="Decision must be APPROVED or REJECTED.")
    req.status = decision
    req.reviewed_by = ctx.user.id
    req.reviewed_at = utcnow()

    if decision == "APPROVED":
        role = db.query(Role).filter(Role.slug == req.requested_role_slug).first()
        member = (
            db.query(OrganizationMember)
            .filter(
                OrganizationMember.organization_id == ctx.organization.id,
                OrganizationMember.user_id == req.target_user_id,
            )
            .first()
        )
        if role and member:
            member.role_id = role.id
            member.resource_scope = req.resource_scope
            member.approved_by = ctx.user.id

    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        action=f"ACCESS_APPROVAL_{decision}",
        resource_type="AccessApproval",
        resource_reference=req.id,
        metadata={"requested_role": req.requested_role_slug},
    )
    db.commit()
    return {"id": req.id, "status": req.status}
