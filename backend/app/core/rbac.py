from dataclasses import dataclass
from typing import Callable, List, Optional, Set
from fastapi import Depends, Header, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import check_rate_limit, decode_access_token, hash_api_key
from app.models.entities import (
    AccessEvent,
    ApiKey,
    Organization,
    OrganizationMember,
    Permission,
    Role,
    RolePermission,
    User,
)

bearer_scheme = HTTPBearer(auto_error=False)

ALL_PERMISSIONS: List[tuple[str, str, str, str]] = [
    ("dashboard:read", "dashboard", "read", "View enterprise governance dashboard"),
    ("discovery:read", "discovery", "read", "View discovery scans and results"),
    ("discovery:scan", "discovery", "scan", "Trigger authorized data discovery scans"),
    ("discovery:approve", "discovery", "approve", "Approve discovered PII fields into inventory"),
    ("inventory:read", "inventory", "read", "View data inventory and classifications"),
    ("inventory:write", "inventory", "write", "Edit asset classifications and ownership"),
    ("inventory:export", "inventory", "export", "Export authorized data inventory reports"),
    ("lineage:read", "lineage", "read", "View data lineage graph"),
    ("lineage:write", "lineage", "write", "Create and edit lineage relationships"),
    ("consent:read", "consent", "read", "View consent purposes and consent records"),
    ("consent:write", "consent", "write", "Manage consent purposes and record consents"),
    ("consent:withdraw", "consent", "withdraw", "Withdraw recorded consent"),
    ("governance:read", "governance", "read", "View access governance and role assignments"),
    ("governance:write", "governance", "write", "Request or modify access groups and scopes"),
    ("governance:approve", "governance", "approve", "Approve or reject access elevation requests"),
    ("policies:read", "policies", "read", "View privacy policies and evaluation logs"),
    ("policies:write", "policies", "write", "Create, edit, activate, and deactivate policies"),
    ("policies:evaluate", "policies", "evaluate", "Evaluate policies in playground or API"),
    ("retention:read", "retention", "read", "View retention rules and expiration tasks"),
    ("retention:write", "retention", "write", "Create and manage retention rules"),
    ("retention:approve", "retention", "approve", "Approve destructive retention actions"),
    ("retention:execute", "retention", "execute", "Execute approved retention tasks"),
    ("deletion:read", "deletion", "read", "View privacy and deletion requests"),
    ("deletion:create", "deletion", "create", "Create privacy deletion/access/correction requests"),
    ("deletion:approve", "deletion", "approve", "Approve privacy deletion requests"),
    ("deletion:execute", "deletion", "execute", "Orchestrate and retry deletion tasks"),
    ("security:read", "security", "read", "View access events and security alerts"),
    ("security:investigate", "security", "investigate", "Investigate, assign, and resolve security alerts"),
    ("audit:read", "audit", "read", "Search and verify tamper-evident audit events"),
    ("audit:export", "audit", "export", "Export audit trail evidence packages"),
    ("integrations:read", "integrations", "read", "View connected systems and health status"),
    ("integrations:write", "integrations", "write", "Configure, authorize, and disconnect integrations"),
    ("integrations:test", "integrations", "test", "Test third-party integration connections"),
    ("reports:read", "reports", "read", "View compliance and governance reports"),
    ("reports:export", "reports", "export", "Export PDF and CSV compliance reports"),
    ("developer:read", "developer", "read", "View developer API docs, keys, and request logs"),
    ("developer:write", "developer", "write", "Create and revoke scoped API keys"),
    ("org:read", "org", "read", "View organization settings"),
    ("org:write", "org", "write", "Modify organization settings and create orgs"),
    ("users:manage", "users", "manage", "Invite users and manage organization roles"),
    ("notifications:read", "notifications", "read", "View and acknowledge notifications"),
    ("portal:use", "portal", "use", "Access Individual Privacy Portal for own records"),
]

ROLE_MATRIX: dict[str, tuple[str, str, List[str]]] = {
    "super_admin": (
        "Super Administrator",
        "Full platform administration across organizations and governance modules",
        [p[0] for p in ALL_PERMISSIONS],
    ),
    "org_admin": (
        "Organization Administrator",
        "Full administrative control within assigned organization",
        [p[0] for p in ALL_PERMISSIONS],
    ),
    "privacy_officer": (
        "Privacy Officer",
        "Leads privacy governance, consent, policies, retention, deletion approvals, and compliance reporting",
        [
            "dashboard:read",
            "discovery:read", "discovery:scan", "discovery:approve",
            "inventory:read", "inventory:write", "inventory:export",
            "lineage:read", "lineage:write",
            "consent:read", "consent:write", "consent:withdraw",
            "governance:read", "governance:approve",
            "policies:read", "policies:write", "policies:evaluate",
            "retention:read", "retention:write", "retention:approve", "retention:execute",
            "deletion:read", "deletion:create", "deletion:approve", "deletion:execute",
            "security:read",
            "audit:read", "audit:export",
            "integrations:read",
            "reports:read", "reports:export",
            "org:read",
            "notifications:read",
        ],
    ),
    "security_analyst": (
        "Security Analyst",
        "Monitors suspicious access, investigates anomalies, reviews audit logs and integrations",
        [
            "dashboard:read",
            "discovery:read",
            "inventory:read",
            "lineage:read",
            "governance:read",
            "policies:read", "policies:evaluate",
            "security:read", "security:investigate",
            "audit:read",
            "integrations:read", "integrations:test",
            "reports:read",
            "notifications:read",
        ],
    ),
    "developer": (
        "Developer",
        "Manages API keys, tests privacy policies, views lineage and integrations",
        [
            "dashboard:read",
            "discovery:read",
            "inventory:read",
            "lineage:read", "lineage:write",
            "consent:read", "consent:write",
            "policies:read", "policies:write", "policies:evaluate",
            "integrations:read", "integrations:test",
            "developer:read", "developer:write",
            "notifications:read",
        ],
    ),
    "auditor": (
        "Auditor",
        "Independent read-only audit, verification, and compliance evidence export access",
        [
            "dashboard:read",
            "discovery:read",
            "inventory:read", "inventory:export",
            "lineage:read",
            "consent:read",
            "governance:read",
            "policies:read",
            "retention:read",
            "deletion:read",
            "security:read",
            "audit:read", "audit:export",
            "reports:read", "reports:export",
            "notifications:read",
        ],
    ),
    "individual": (
        "Individual / Customer",
        "Self-service access to personal privacy portal, consent preferences, and privacy requests",
        [
            "portal:use",
            "consent:withdraw",
            "notifications:read",
        ],
    ),
}


@dataclass
class AuthContext:
    user: User
    organization: Organization
    member: OrganizationMember
    role: Role
    permissions: Set[str]


@dataclass
class ApiKeyContext:
    api_key: ApiKey
    organization: Organization
    scopes: Set[str]


def get_current_context(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    x_organization_id: Optional[str] = Header(default=None, alias="X-Organization-Id"),
    db: Session = Depends(get_db),
) -> AuthContext:
    if not credentials or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
        )
    try:
        payload = decode_access_token(credentials.credentials)
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session token",
        )

    user_id = payload.get("sub")
    user_email = payload.get("email")
    user = None
    if user_id:
        user = db.query(User).filter(User.id == user_id).first()
        if not user:
            user = db.query(User).filter(User.supabase_uid == user_id).first()
    if not user and user_email:
        user = db.query(User).filter(User.email == user_email).first()

    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User account inactive or not found")

    requested_org_id = x_organization_id or payload.get("org_id")

    memberships = (
        db.query(OrganizationMember)
        .filter(OrganizationMember.user_id == user.id, OrganizationMember.status == "ACTIVE")
        .all()
    )
    if not memberships:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No active organization membership")

    selected_member: Optional[OrganizationMember] = None
    if requested_org_id:
        for m in memberships:
            if m.organization_id == requested_org_id:
                selected_member = m
                break
        if not selected_member:
            if user.is_super_admin:
                org = db.query(Organization).filter(Organization.id == requested_org_id).first()
                if org:
                    selected_member = memberships[0]
                    role = db.query(Role).filter(Role.slug == "super_admin").first() or db.query(Role).filter(Role.id == selected_member.role_id).first()
                    perms = {p[0] for p in ALL_PERMISSIONS}
                    return AuthContext(user=user, organization=org, member=selected_member, role=role, permissions=perms)
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Cross-organization access denied",
            )
    else:
        selected_member = memberships[0]

    org = db.query(Organization).filter(Organization.id == selected_member.organization_id).first()
    role = db.query(Role).filter(Role.id == selected_member.role_id).first()
    if not org or not role:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid organization or role mapping")

    role_perms = (
        db.query(Permission.code)
        .join(RolePermission, RolePermission.permission_id == Permission.id)
        .filter(RolePermission.role_id == role.id)
        .all()
    )
    perms = {row[0] for row in role_perms}
    if user.is_super_admin:
        perms = {p[0] for p in ALL_PERMISSIONS}

    return AuthContext(user=user, organization=org, member=selected_member, role=role, permissions=perms)


def require_permission(permission_code: str) -> Callable[[AuthContext, Session], AuthContext]:
    def dependency(
        ctx: AuthContext = Depends(get_current_context),
        db: Session = Depends(get_db),
    ) -> AuthContext:
        if permission_code not in ctx.permissions:
            # Record denied access event for security monitoring
            denied = AccessEvent(
                organization_id=ctx.organization.id,
                actor_identity=ctx.user.email,
                actor_type="USER",
                resource_name=permission_code,
                action="PERMISSION_CHECK",
                records_accessed=0,
                outcome="DENIED",
                source_ip="127.0.0.1",
                anomaly_score=0.45,
                rule_flags=["RBAC_PERMISSION_DENIED"],
            )
            db.add(denied)
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Permission '{permission_code}' required for role '{ctx.role.name}'",
            )
        return ctx

    return dependency


def get_api_key_context(
    request: Request,
    x_api_key: Optional[str] = Header(default=None, alias="X-API-Key"),
    db: Session = Depends(get_db),
) -> ApiKeyContext:
    raw_key = x_api_key
    if not raw_key:
        auth_header = request.headers.get("Authorization", "")
        if auth_header.startswith("Bearer pg_live_"):
            raw_key = auth_header.removeprefix("Bearer ").strip()

    if not raw_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing X-API-Key header or pg_live_ Bearer token",
        )

    key_hash = hash_api_key(raw_key)
    api_key = (
        db.query(ApiKey)
        .filter(ApiKey.key_hash == key_hash, ApiKey.is_active == True)
        .first()
    )
    if not api_key or api_key.revoked_at is not None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or revoked API key")

    allowed, remaining = check_rate_limit(f"apikey:{api_key.id}")
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="API rate limit exceeded (120 req/min)",
        )

    org = db.query(Organization).filter(Organization.id == api_key.organization_id).first()
    if not org:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Organization not found")

    from app.models.entities import utcnow
    api_key.last_used_at = utcnow()
    db.commit()

    return ApiKeyContext(
        api_key=api_key,
        organization=org,
        scopes=set(api_key.scopes or []),
    )


def require_api_scope(scope: str) -> Callable[[ApiKeyContext], ApiKeyContext]:
    def dependency(ctx: ApiKeyContext = Depends(get_api_key_context)) -> ApiKeyContext:
        if scope not in ctx.scopes and "*" not in ctx.scopes:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"API key lacks required scope '{scope}'",
            )
        return ctx
    return dependency
