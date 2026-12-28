import secrets
from datetime import timedelta
from typing import Optional
import httpx
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.rbac import AuthContext, get_current_context
from app.core.security import create_access_token, hash_password, verify_password
from app.models.entities import (
    Organization,
    OrganizationInvitation,
    OrganizationMember,
    Role,
    User,
    utcnow,
)
from app.services.anomaly_engine import evaluate_access_event
from app.services.audit_service import record_audit_event

router = APIRouter(prefix="/api/auth", tags=["Authentication"])
settings = get_settings()


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str
    full_name: str
    organization_name: Optional[str] = None
    invitation_token: Optional[str] = None


class LoginRequest(BaseModel):
    email: EmailStr
    password: str
    organization_slug: Optional[str] = None


class PasswordResetRequest(BaseModel):
    email: EmailStr


class PasswordResetConfirm(BaseModel):
    token: str
    new_password: str


class VerifyEmailRequest(BaseModel):
    token: str


class SupabaseSessionRequest(BaseModel):
    supabase_access_token: str
    full_name: Optional[str] = None
    organization_name: Optional[str] = None
    invitation_token: Optional[str] = None


def _build_session_response(db: Session, user: User, org: Organization, member: OrganizationMember, role: Role):
    from app.core.rbac import ALL_PERMISSIONS
    from app.models.entities import Permission, RolePermission

    if user.is_super_admin:
        perms = sorted([p[0] for p in ALL_PERMISSIONS])
    else:
        rows = (
            db.query(Permission.code)
            .join(RolePermission, RolePermission.permission_id == Permission.id)
            .filter(RolePermission.role_id == role.id)
            .all()
        )
        perms = sorted([r[0] for r in rows])

    token = create_access_token(
        user_id=user.id,
        email=user.email,
        org_id=org.id,
        role_slug=role.slug,
    )
    memberships = (
        db.query(OrganizationMember, Organization, Role)
        .join(Organization, OrganizationMember.organization_id == Organization.id)
        .join(Role, OrganizationMember.role_id == Role.id)
        .filter(OrganizationMember.user_id == user.id, OrganizationMember.status == "ACTIVE")
        .all()
    )
    return {
        "access_token": token,
        "token_type": "bearer",
        "demo_mode": settings.PRIVACYGUARD_DEMO_MODE,
        "supabase_configured": settings.supabase_configured,
        "user": {
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "email_verified": user.email_verified,
            "is_super_admin": user.is_super_admin,
        },
        "organization": {
            "id": org.id,
            "name": org.name,
            "slug": org.slug,
            "industry": org.industry,
            "region": org.region,
            "compliance_frameworks": org.compliance_frameworks,
            "is_demo": org.is_demo,
        },
        "role": {"id": role.id, "name": role.name, "slug": role.slug},
        "permissions": perms,
        "organizations": [
            {"id": o.id, "name": o.name, "slug": o.slug, "role": r.name, "role_slug": r.slug}
            for _m, o, r in memberships
        ],
    }


@router.post("/register")
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    if db.query(User).filter(User.email == payload.email.lower()).first():
        raise HTTPException(status_code=409, detail="An account with this email already exists.")
    if len(payload.password) < 8:
        raise HTTPException(status_code=400, detail="Password must be at least 8 characters.")

    verify_token = secrets.token_urlsafe(24)
    user = User(
        email=payload.email.lower(),
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        email_verified=settings.PRIVACYGUARD_DEMO_MODE,
        verification_token=verify_token,
    )
    db.add(user)
    db.flush()

    if payload.invitation_token:
        invite = (
            db.query(OrganizationInvitation)
            .filter(
                OrganizationInvitation.token == payload.invitation_token,
                OrganizationInvitation.status == "PENDING",
            )
            .first()
        )
        if not invite or invite.expires_at < utcnow():
            raise HTTPException(status_code=400, detail="Invalid or expired invitation token.")
        org = db.query(Organization).filter(Organization.id == invite.organization_id).first()
        role = db.query(Role).filter(Role.id == invite.role_id).first()
        invite.status = "ACCEPTED"
        member = OrganizationMember(
            organization_id=org.id,
            user_id=user.id,
            role_id=role.id,
            permission_group="Invited Member",
            granted_by=invite.invited_by,
            approved_by=invite.invited_by,
        )
        db.add(member)
    else:
        org_name = (payload.organization_name or f"{payload.full_name.split()[0]}'s Workspace").strip()
        base_slug = "".join(c if c.isalnum() else "-" for c in org_name.lower()).strip("-") or "workspace"
        slug = f"{base_slug}-{secrets.token_hex(3)}"
        org = Organization(name=org_name, slug=slug, industry="Enterprise SaaS", is_demo=False)
        db.add(org)
        db.flush()
        role = db.query(Role).filter(Role.slug == "org_admin").first()
        member = OrganizationMember(
            organization_id=org.id,
            user_id=user.id,
            role_id=role.id,
            permission_group="Organization Founders",
            granted_by=user.id,
            approved_by=user.id,
        )
        db.add(member)

    db.flush()
    record_audit_event(
        db,
        organization_id=org.id,
        actor_id=user.id,
        actor_email=user.email,
        action="USER_REGISTERED",
        resource_type="User",
        resource_reference=user.email,
        metadata={"role": role.slug, "demo_auto_verified": settings.PRIVACYGUARD_DEMO_MODE},
    )
    db.commit()
    res = _build_session_response(db, user, org, member, role)
    res["verification_token_preview"] = verify_token if settings.PRIVACYGUARD_DEMO_MODE else None
    return res


@router.post("/login")
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email.lower()).first()
    if not user or not verify_password(payload.password, user.password_hash or ""):
        # Log failed login attempt on ShopSphere/default org if user exists
        if user:
            mem = db.query(OrganizationMember).filter(OrganizationMember.user_id == user.id).first()
            if mem:
                evaluate_access_event(
                    db,
                    organization_id=mem.organization_id,
                    actor_identity=payload.email.lower(),
                    actor_type="USER",
                    resource_name="auth.login",
                    action="LOGIN_FAILED",
                    records_accessed=0,
                    outcome="DENIED",
                )
                db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")

    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is disabled.")

    memberships = (
        db.query(OrganizationMember)
        .filter(OrganizationMember.user_id == user.id, OrganizationMember.status == "ACTIVE")
        .all()
    )
    if not memberships:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User has no active organization membership.")

    selected_member = memberships[0]
    if payload.organization_slug:
        target_org = db.query(Organization).filter(Organization.slug == payload.organization_slug).first()
        if not target_org:
            raise HTTPException(status_code=404, detail="Organization not found.")
        match = next((m for m in memberships if m.organization_id == target_org.id), None)
        if not match and not user.is_super_admin:
            raise HTTPException(status_code=403, detail="Not a member of this organization.")
        if match:
            selected_member = match

    org = db.query(Organization).filter(Organization.id == selected_member.organization_id).first()
    role = db.query(Role).filter(Role.id == selected_member.role_id).first()

    user.last_login_at = utcnow()
    record_audit_event(
        db,
        organization_id=org.id,
        actor_id=user.id,
        actor_email=user.email,
        action="USER_LOGIN",
        resource_type="Session",
        resource_reference=user.email,
        metadata={"role": role.slug},
    )
    db.commit()
    return _build_session_response(db, user, org, selected_member, role)


@router.post("/logout")
def logout(ctx: AuthContext = Depends(get_current_context), db: Session = Depends(get_db)):
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="USER_LOGOUT",
        resource_type="Session",
        resource_reference=ctx.user.email,
    )
    db.commit()
    return {"status": "logged_out"}


@router.get("/me")
def get_me(ctx: AuthContext = Depends(get_current_context), db: Session = Depends(get_db)):
    return _build_session_response(db, ctx.user, ctx.organization, ctx.member, ctx.role)


@router.post("/password-reset/request")
def request_password_reset(payload: PasswordResetRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email.lower()).first()
    token = None
    if user:
        token = secrets.token_urlsafe(24)
        user.reset_token = token
        user.reset_token_expires_at = utcnow() + timedelta(hours=1)
        db.commit()
    return {
        "message": "If an account exists for that email, a password recovery token has been issued.",
        "demo_reset_token": token if settings.PRIVACYGUARD_DEMO_MODE else None,
    }


@router.post("/password-reset/confirm")
def confirm_password_reset(payload: PasswordResetConfirm, db: Session = Depends(get_db)):
    if len(payload.new_password) < 8:
        raise HTTPException(status_code=400, detail="New password must be at least 8 characters.")
    user = db.query(User).filter(User.reset_token == payload.token).first()
    if not user or not user.reset_token_expires_at or user.reset_token_expires_at < utcnow():
        raise HTTPException(status_code=400, detail="Invalid or expired reset token.")
    user.password_hash = hash_password(payload.new_password)
    user.reset_token = None
    user.reset_token_expires_at = None
    db.commit()
    return {"status": "password_updated"}


@router.post("/verify-email")
def verify_email(payload: VerifyEmailRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.verification_token == payload.token).first()
    if not user:
        raise HTTPException(status_code=400, detail="Invalid verification token.")
    user.email_verified = True
    user.verification_token = None
    db.commit()
    return {"status": "email_verified", "email": user.email}


@router.post("/supabase-session")
def exchange_supabase_session(payload: SupabaseSessionRequest, db: Session = Depends(get_db)):
    if not settings.supabase_configured:
        raise HTTPException(status_code=400, detail="Supabase Auth is not configured.")

    apikey = settings.NEXT_PUBLIC_SUPABASE_ANON_KEY or settings.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY
    try:
        resp = httpx.get(
            f"{settings.NEXT_PUBLIC_SUPABASE_URL.rstrip('/')}/auth/v1/user",
            headers={
                "apikey": apikey,
                "Authorization": f"Bearer {payload.supabase_access_token}",
            },
            timeout=8.0,
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Failed to contact Supabase Auth: {exc}")

    if resp.status_code != 200:
        raise HTTPException(status_code=401, detail="Invalid or expired Supabase Auth token.")

    supa_user = resp.json()
    supa_uid = supa_user.get("id")
    email = (supa_user.get("email") or "").lower().strip()
    if not supa_uid or not email:
        raise HTTPException(status_code=401, detail="Supabase user payload missing id or email.")

    user = db.query(User).filter((User.supabase_uid == supa_uid) | (User.email == email)).first()
    if not user:
        display_name = (
            payload.full_name
            or (supa_user.get("user_metadata") or {}).get("full_name")
            or email.split("@")[0].replace(".", " ").title()
        )
        user = User(
            email=email,
            full_name=display_name,
            supabase_uid=supa_uid,
            email_verified=bool(supa_user.get("email_confirmed_at")),
            is_active=True,
        )
        db.add(user)
        db.flush()
    else:
        user.supabase_uid = supa_uid
        if supa_user.get("email_confirmed_at"):
            user.email_verified = True

    memberships = (
        db.query(OrganizationMember)
        .filter(OrganizationMember.user_id == user.id, OrganizationMember.status == "ACTIVE")
        .all()
    )
    if memberships:
        member = memberships[0]
        org = db.query(Organization).filter(Organization.id == member.organization_id).first()
        role = db.query(Role).filter(Role.id == member.role_id).first()
    elif payload.invitation_token:
        invite = (
            db.query(OrganizationInvitation)
            .filter(
                OrganizationInvitation.token == payload.invitation_token,
                OrganizationInvitation.status == "PENDING",
            )
            .first()
        )
        if not invite or invite.expires_at < utcnow():
            raise HTTPException(status_code=400, detail="Invalid or expired invitation token.")
        org = db.query(Organization).filter(Organization.id == invite.organization_id).first()
        role = db.query(Role).filter(Role.id == invite.role_id).first()
        invite.status = "ACCEPTED"
        member = OrganizationMember(
            organization_id=org.id,
            user_id=user.id,
            role_id=role.id,
            permission_group="Invited Member",
            granted_by=invite.invited_by,
            approved_by=invite.invited_by,
        )
        db.add(member)
    else:
        org_name = (payload.organization_name or f"{user.full_name.split()[0]}'s Organization").strip()
        base_slug = "".join(c if c.isalnum() else "-" for c in org_name.lower()).strip("-") or "org"
        org = Organization(name=org_name, slug=f"{base_slug}-{secrets.token_hex(3)}", industry="Enterprise SaaS", is_demo=False)
        db.add(org)
        db.flush()
        role = db.query(Role).filter(Role.slug == "org_admin").first()
        member = OrganizationMember(
            organization_id=org.id,
            user_id=user.id,
            role_id=role.id,
            permission_group="Organization Founders",
            granted_by=user.id,
            approved_by=user.id,
        )
        db.add(member)

    user.last_login_at = utcnow()
    record_audit_event(
        db,
        organization_id=org.id,
        actor_id=user.id,
        actor_email=user.email,
        action="SUPABASE_AUTH_LOGIN",
        resource_type="Session",
        resource_reference=user.email,
        metadata={"supabase_uid": supa_uid, "role": role.slug},
    )
    db.commit()
    res = _build_session_response(db, user, org, member, role)
    res["auth_provider"] = "supabase"
    return res
