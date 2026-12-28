import uuid
from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship
from app.core.database import Base


def new_uuid() -> str:
    return str(uuid.uuid4())


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class TimestampMixin:
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class Organization(Base, TimestampMixin):
    __tablename__ = "organizations"

    id = Column(String(36), primary_key=True, default=new_uuid)
    name = Column(String(160), nullable=False)
    slug = Column(String(100), nullable=False, unique=True, index=True)
    industry = Column(String(100), default="E-Commerce / SaaS")
    region = Column(String(64), default="ap-south-1")
    compliance_frameworks = Column(JSON, default=lambda: ["DPDP", "GDPR"])
    settings_json = Column(JSON, default=dict)
    is_demo = Column(Boolean, default=False, nullable=False)


class User(Base, TimestampMixin):
    __tablename__ = "users"

    id = Column(String(36), primary_key=True, default=new_uuid)
    email = Column(String(255), nullable=False, unique=True, index=True)
    full_name = Column(String(160), nullable=False)
    password_hash = Column(String(255), nullable=True)
    supabase_uid = Column(String(64), nullable=True, unique=True, index=True)
    email_verified = Column(Boolean, default=False, nullable=False)
    is_super_admin = Column(Boolean, default=False, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    last_login_at = Column(DateTime(timezone=True), nullable=True)
    verification_token = Column(String(128), nullable=True)
    reset_token = Column(String(128), nullable=True)
    reset_token_expires_at = Column(DateTime(timezone=True), nullable=True)


class Role(Base, TimestampMixin):
    __tablename__ = "roles"

    id = Column(String(36), primary_key=True, default=new_uuid)
    name = Column(String(80), nullable=False, unique=True, index=True)
    slug = Column(String(80), nullable=False, unique=True, index=True)
    description = Column(Text, default="")
    is_system = Column(Boolean, default=True, nullable=False)


class Permission(Base, TimestampMixin):
    __tablename__ = "permissions"

    id = Column(String(36), primary_key=True, default=new_uuid)
    code = Column(String(120), nullable=False, unique=True, index=True)
    resource = Column(String(80), nullable=False)
    action = Column(String(40), nullable=False)
    description = Column(Text, default="")


class RolePermission(Base, TimestampMixin):
    __tablename__ = "role_permissions"
    __table_args__ = (
        UniqueConstraint("role_id", "permission_id", name="uq_role_permission"),
    )

    id = Column(String(36), primary_key=True, default=new_uuid)
    role_id = Column(String(36), ForeignKey("roles.id", ondelete="CASCADE"), nullable=False, index=True)
    permission_id = Column(String(36), ForeignKey("permissions.id", ondelete="CASCADE"), nullable=False, index=True)


class OrganizationMember(Base, TimestampMixin):
    __tablename__ = "organization_members"
    __table_args__ = (
        UniqueConstraint("organization_id", "user_id", name="uq_org_member"),
        Index("ix_org_members_org_role", "organization_id", "role_id"),
    )

    id = Column(String(36), primary_key=True, default=new_uuid)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    role_id = Column(String(36), ForeignKey("roles.id", ondelete="RESTRICT"), nullable=False, index=True)
    permission_group = Column(String(80), default="Default")
    resource_scope = Column(JSON, default=lambda: ["*"])
    granted_by = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    approved_by = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    granted_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    status = Column(String(32), default="ACTIVE", nullable=False)


class OrganizationInvitation(Base, TimestampMixin):
    __tablename__ = "organization_invitations"
    __table_args__ = (
        UniqueConstraint("organization_id", "email", name="uq_org_invite_email"),
    )

    id = Column(String(36), primary_key=True, default=new_uuid)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    email = Column(String(255), nullable=False)
    role_id = Column(String(36), ForeignKey("roles.id", ondelete="RESTRICT"), nullable=False)
    invited_by = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    token = Column(String(128), nullable=False, unique=True, index=True)
    status = Column(String(32), default="PENDING", nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)


class AccessApproval(Base, TimestampMixin):
    __tablename__ = "access_approvals"

    id = Column(String(36), primary_key=True, default=new_uuid)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    requester_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    target_user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    requested_role_slug = Column(String(80), nullable=False)
    resource_scope = Column(JSON, default=lambda: ["*"])
    justification = Column(Text, nullable=False)
    status = Column(String(32), default="PENDING", nullable=False)  # PENDING | APPROVED | REJECTED
    reviewed_by = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reviewed_at = Column(DateTime(timezone=True), nullable=True)


class DataSource(Base, TimestampMixin):
    __tablename__ = "data_sources"
    __table_args__ = (
        UniqueConstraint("organization_id", "name", name="uq_org_datasource_name"),
    )

    id = Column(String(36), primary_key=True, default=new_uuid)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(160), nullable=False)
    category = Column(String(64), nullable=False)  # Database | Business Application | Cloud Platform | REST API | Analytics
    connector_type = Column(String(64), nullable=False)  # POSTGRESQL | SUPABASE | CSV | JSON | REST_API
    host_or_endpoint = Column(String(255), default="")
    approved_schemas = Column(JSON, default=lambda: ["public"])
    permission_scope = Column(String(64), default="READ_METADATA_AND_DELETION")
    scan_authorized = Column(Boolean, default=False, nullable=False)
    is_simulated = Column(Boolean, default=True, nullable=False)
    supports_automated_deletion = Column(Boolean, default=True, nullable=False)
    health_status = Column(String(32), default="HEALTHY", nullable=False)  # HEALTHY | DEGRADED | ERROR | DISCONNECTED
    last_sync_at = Column(DateTime(timezone=True), nullable=True)
    last_error = Column(Text, nullable=True)
    error_logs = Column(JSON, default=list)
    config_json = Column(JSON, default=dict)


class IntegrationCredential(Base, TimestampMixin):
    __tablename__ = "integration_credentials"
    __table_args__ = (
        UniqueConstraint("organization_id", "data_source_id", name="uq_org_source_cred"),
    )

    id = Column(String(36), primary_key=True, default=new_uuid)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    data_source_id = Column(String(36), ForeignKey("data_sources.id", ondelete="CASCADE"), nullable=False, index=True)
    auth_type = Column(String(48), default="CONNECTION_STRING", nullable=False)
    encrypted_payload = Column(Text, nullable=False)
    key_fingerprint = Column(String(64), nullable=False)
    rotated_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class DiscoveryScan(Base, TimestampMixin):
    __tablename__ = "discovery_scans"

    id = Column(String(36), primary_key=True, default=new_uuid)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    data_source_id = Column(String(36), ForeignKey("data_sources.id", ondelete="CASCADE"), nullable=False, index=True)
    initiated_by = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    status = Column(String(32), default="COMPLETED", nullable=False)  # RUNNING | COMPLETED | PARTIAL | FAILED
    approved_for_inventory = Column(Boolean, default=False, nullable=False)
    approved_by = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    approved_at = Column(DateTime(timezone=True), nullable=True)
    schemas_scanned = Column(JSON, default=list)
    tables_scanned = Column(Integer, default=0, nullable=False)
    fields_discovered = Column(Integer, default=0, nullable=False)
    findings_json = Column(JSON, default=list)
    errors_json = Column(JSON, default=list)
    engine_used = Column(String(64), default="regex+rules+presidio", nullable=False)


class DataAsset(Base, TimestampMixin):
    __tablename__ = "data_assets"
    __table_args__ = (
        UniqueConstraint("organization_id", "source_system", "table_name", "field_name", name="uq_org_asset_field"),
        Index("ix_data_assets_org_cat_sens", "organization_id", "data_category", "sensitivity_classification"),
    )

    id = Column(String(36), primary_key=True, default=new_uuid)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    data_source_id = Column(String(36), ForeignKey("data_sources.id", ondelete="SET NULL"), nullable=True, index=True)
    asset_code = Column(String(64), nullable=False)
    asset_name = Column(String(180), nullable=False)
    source_system = Column(String(120), nullable=False)
    database_or_app = Column(String(120), nullable=False)
    table_name = Column(String(120), nullable=False)
    field_name = Column(String(120), nullable=False)
    data_category = Column(String(64), nullable=False)  # Email | Phone | Name | Customer ID | Address | IP Address | Financial | Order
    sensitivity_classification = Column(String(32), default="Confidential", nullable=False)  # Public | Internal | Confidential | Restricted
    processing_purpose = Column(String(160), default="Service Delivery", nullable=False)
    legal_basis = Column(String(64), default="Contract", nullable=False)  # Contract | Consent | Legal Obligation | Legitimate Interest
    data_owner = Column(String(160), default="Privacy Operations", nullable=False)
    retention_policy_name = Column(String(160), default="Standard 24 Months", nullable=False)
    masked_sample = Column(String(255), default="[REDACTED]", nullable=False)
    confidence_score = Column(Float, default=0.95, nullable=False)
    review_status = Column(String(32), default="APPROVED", nullable=False)  # PENDING_REVIEW | APPROVED | REJECTED
    discovered_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    last_scan_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    history_json = Column(JSON, default=list)


class DataClassification(Base, TimestampMixin):
    __tablename__ = "data_classifications"

    id = Column(String(36), primary_key=True, default=new_uuid)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    data_asset_id = Column(String(36), ForeignKey("data_assets.id", ondelete="CASCADE"), nullable=False, index=True)
    previous_category = Column(String(64), nullable=True)
    new_category = Column(String(64), nullable=False)
    previous_sensitivity = Column(String(32), nullable=True)
    new_sensitivity = Column(String(32), nullable=False)
    confidence_score = Column(Float, default=1.0, nullable=False)
    method = Column(String(64), default="MANUAL", nullable=False)  # REGEX | PRESIDIO | MANUAL
    classified_by = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    rationale = Column(Text, default="")


class DataLineage(Base, TimestampMixin):
    __tablename__ = "data_lineage"

    id = Column(String(36), primary_key=True, default=new_uuid)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    source_system = Column(String(160), nullable=False)
    source_node_type = Column(String(64), default="Application", nullable=False)
    destination_system = Column(String(160), nullable=False)
    destination_node_type = Column(String(64), default="Database", nullable=False)
    data_fields_transferred = Column(JSON, default=list)
    processing_purpose = Column(String(160), nullable=False)
    integration_type = Column(String(64), default="Manual Mapping", nullable=False)  # Manual Mapping | REST Webhook | CDC Stream | ETL Batch
    observation_mode = Column(String(48), default="DECLARED", nullable=False)  # DECLARED | CONNECTOR_OBSERVED
    last_observed_transfer = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    ownership = Column(String(160), default="Platform Engineering", nullable=False)
    related_policy_names = Column(JSON, default=list)
    metadata_json = Column(JSON, default=dict)


class ConsentPurpose(Base, TimestampMixin):
    __tablename__ = "consent_purposes"
    __table_args__ = (
        UniqueConstraint("organization_id", "code", name="uq_org_consent_purpose"),
    )

    id = Column(String(36), primary_key=True, default=new_uuid)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    code = Column(String(80), nullable=False)
    name = Column(String(160), nullable=False)
    category = Column(String(80), default="Marketing", nullable=False)
    description = Column(Text, default="")
    legal_basis = Column(String(64), default="Consent", nullable=False)
    default_expiry_days = Column(Integer, nullable=True)
    active_version = Column(String(32), default="v1.0", nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)


class ConsentRecord(Base, TimestampMixin):
    __tablename__ = "consent_records"
    __table_args__ = (
        Index("ix_consent_org_subject_purpose", "organization_id", "subject_reference", "purpose_id"),
    )

    id = Column(String(36), primary_key=True, default=new_uuid)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    purpose_id = Column(String(36), ForeignKey("consent_purposes.id", ondelete="CASCADE"), nullable=False, index=True)
    subject_reference = Column(String(160), nullable=False, index=True)
    subject_email_masked = Column(String(160), default="", nullable=False)
    status = Column(String(32), default="GRANTED", nullable=False)  # GRANTED | WITHDRAWN | EXPIRED | PENDING
    consent_version = Column(String(32), default="v1.0", nullable=False)
    collection_method = Column(String(80), default="Web Preference Center", nullable=False)
    granted_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=True)
    withdrawn_at = Column(DateTime(timezone=True), nullable=True)
    evidence_reference = Column(String(160), default="", nullable=False)
    history_json = Column(JSON, default=list)


class PrivacyPolicy(Base, TimestampMixin):
    __tablename__ = "privacy_policies"
    __table_args__ = (
        UniqueConstraint("organization_id", "code", name="uq_org_policy_code"),
    )

    id = Column(String(36), primary_key=True, default=new_uuid)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    code = Column(String(80), nullable=False)
    name = Column(String(180), nullable=False)
    description = Column(Text, default="")
    framework = Column(String(64), default="DPDP / GDPR", nullable=False)
    status = Column(String(32), default="ACTIVE", nullable=False)  # DRAFT | ACTIVE | INACTIVE
    current_version = Column(Integer, default=1, nullable=False)
    created_by = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)


class PolicyVersion(Base, TimestampMixin):
    __tablename__ = "policy_versions"
    __table_args__ = (
        UniqueConstraint("policy_id", "version_number", name="uq_policy_version"),
    )

    id = Column(String(36), primary_key=True, default=new_uuid)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    policy_id = Column(String(36), ForeignKey("privacy_policies.id", ondelete="CASCADE"), nullable=False, index=True)
    version_number = Column(Integer, nullable=False)
    conditions_json = Column(JSON, nullable=False)  # Structured rule AST (no code execution)
    effect = Column(String(32), nullable=False)  # ALLOW | DENY | REQUIRE_REVIEW
    explanation_template = Column(Text, nullable=False)
    created_by = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)


class PolicyEvaluation(Base, TimestampMixin):
    __tablename__ = "policy_evaluations"
    __table_args__ = (
        Index("ix_policy_eval_org_created", "organization_id", "created_at"),
    )

    id = Column(String(36), primary_key=True, default=new_uuid)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    policy_id = Column(String(36), ForeignKey("privacy_policies.id", ondelete="SET NULL"), nullable=True, index=True)
    policy_version = Column(Integer, nullable=True)
    input_context_json = Column(JSON, nullable=False)
    decision = Column(String(32), nullable=False)  # ALLOW | DENY | REQUIRE_REVIEW
    explanation = Column(Text, nullable=False)
    matched_rule = Column(String(180), nullable=True)
    is_violation = Column(Boolean, default=False, nullable=False)
    evaluated_by = Column(String(120), default="policy-engine", nullable=False)


class RetentionRule(Base, TimestampMixin):
    __tablename__ = "retention_rules"
    __table_args__ = (
        UniqueConstraint("organization_id", "name", name="uq_org_retention_name"),
    )

    id = Column(String(36), primary_key=True, default=new_uuid)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(160), nullable=False)
    data_category = Column(String(64), nullable=False)
    retention_days = Column(Integer, nullable=False)
    action_type = Column(String(32), default="ANONYMIZE", nullable=False)  # ARCHIVE | ANONYMIZE | DELETE
    require_approval = Column(Boolean, default=True, nullable=False)
    legal_hold_exempt = Column(Boolean, default=False, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)


class RetentionTask(Base, TimestampMixin):
    __tablename__ = "retention_tasks"

    id = Column(String(36), primary_key=True, default=new_uuid)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    retention_rule_id = Column(String(36), ForeignKey("retention_rules.id", ondelete="CASCADE"), nullable=False, index=True)
    data_asset_id = Column(String(36), ForeignKey("data_assets.id", ondelete="SET NULL"), nullable=True)
    record_batch_ref = Column(String(160), nullable=False)
    records_affected = Column(Integer, default=0, nullable=False)
    expiration_date = Column(DateTime(timezone=True), nullable=False)
    legal_hold_active = Column(Boolean, default=False, nullable=False)
    policy_check_status = Column(String(32), default="PASSED", nullable=False)
    action_type = Column(String(32), default="ANONYMIZE", nullable=False)
    status = Column(String(32), default="APPROVAL_REQUIRED", nullable=False)  # APPROACHING | EXPIRED | APPROVAL_REQUIRED | APPROVED | EXECUTED | BLOCKED_LEGAL_HOLD
    approved_by = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    executed_at = Column(DateTime(timezone=True), nullable=True)
    evidence_json = Column(JSON, default=dict)


class PrivacyRequest(Base, TimestampMixin):
    __tablename__ = "privacy_requests"
    __table_args__ = (
        Index("ix_privacy_requests_org_status", "organization_id", "status"),
    )

    id = Column(String(36), primary_key=True, default=new_uuid)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    request_code = Column(String(64), nullable=False, unique=True, index=True)
    request_type = Column(String(32), nullable=False)  # DELETION | ACCESS | CORRECTION
    subject_user_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    subject_reference = Column(String(160), nullable=False)
    subject_name_masked = Column(String(160), default="", nullable=False)
    status = Column(String(32), default="SUBMITTED", nullable=False)
    # SUBMITTED | VERIFICATION_PENDING | UNDER_REVIEW | APPROVED | PROCESSING | PARTIALLY_COMPLETED | COMPLETED | REJECTED | FAILED
    verification_status = Column(String(32), default="PENDING", nullable=False)  # PENDING | VERIFIED | FAILED
    verification_method = Column(String(64), default="Authenticated Session + OTP", nullable=False)
    verification_code_hash = Column(String(128), nullable=True)
    legal_exception_check = Column(String(64), default="PENDING", nullable=False)
    legal_exception_notes = Column(Text, default="")
    approval_required = Column(Boolean, default=True, nullable=False)
    approved_by = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    approved_at = Column(DateTime(timezone=True), nullable=True)
    affected_asset_ids = Column(JSON, default=list)
    notes = Column(Text, default="")
    evidence_report_json = Column(JSON, default=dict)
    completed_at = Column(DateTime(timezone=True), nullable=True)


class DeletionTask(Base, TimestampMixin):
    __tablename__ = "deletion_tasks"
    __table_args__ = (
        UniqueConstraint("idempotency_key", name="uq_deletion_idempotency"),
        Index("ix_deletion_tasks_req_status", "privacy_request_id", "status"),
    )

    id = Column(String(36), primary_key=True, default=new_uuid)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    privacy_request_id = Column(String(36), ForeignKey("privacy_requests.id", ondelete="CASCADE"), nullable=False, index=True)
    data_source_id = Column(String(36), ForeignKey("data_sources.id", ondelete="SET NULL"), nullable=True)
    system_name = Column(String(160), nullable=False)
    target_table = Column(String(160), nullable=False)
    idempotency_key = Column(String(128), nullable=False)
    execution_mode = Column(String(32), default="SIMULATED_CONNECTOR", nullable=False)  # SIMULATED_CONNECTOR | LIVE_CONNECTOR | MANUAL_REVIEW
    status = Column(String(32), default="PENDING", nullable=False)  # PENDING | RUNNING | COMPLETED | MANUAL_REVIEW_REQUIRED | FAILED
    attempt_count = Column(Integer, default=0, nullable=False)
    max_attempts = Column(Integer, default=3, nullable=False)
    verified = Column(Boolean, default=False, nullable=False)
    is_simulated = Column(Boolean, default=True, nullable=False)
    result_summary = Column(Text, default="")
    error_message = Column(Text, nullable=True)
    execution_history_json = Column(JSON, default=list)
    executed_at = Column(DateTime(timezone=True), nullable=True)


class AccessEvent(Base, TimestampMixin):
    __tablename__ = "access_events"
    __table_args__ = (
        Index("ix_access_events_org_created", "organization_id", "created_at"),
    )

    id = Column(String(36), primary_key=True, default=new_uuid)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    actor_identity = Column(String(180), nullable=False)
    actor_type = Column(String(32), default="USER", nullable=False)  # USER | SERVICE | API_KEY
    resource_name = Column(String(180), nullable=False)
    action = Column(String(48), nullable=False)  # READ | BULK_EXPORT | PERMISSION_CHANGE | POLICY_OVERRIDE | LOGIN
    records_accessed = Column(Integer, default=1, nullable=False)
    outcome = Column(String(32), default="ALLOWED", nullable=False)  # ALLOWED | DENIED
    source_ip = Column(String(64), default="10.24.8.15", nullable=False)
    anomaly_score = Column(Float, default=0.0, nullable=False)
    rule_flags = Column(JSON, default=list)


class SecurityAlert(Base, TimestampMixin):
    __tablename__ = "security_alerts"
    __table_args__ = (
        Index("ix_security_alerts_org_status", "organization_id", "investigation_status"),
    )

    id = Column(String(36), primary_key=True, default=new_uuid)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    access_event_id = Column(String(36), ForeignKey("access_events.id", ondelete="SET NULL"), nullable=True)
    severity = Column(String(32), default="HIGH", nullable=False)  # LOW | MEDIUM | HIGH | CRITICAL
    event_type = Column(String(80), nullable=False)
    actor_identity = Column(String(180), nullable=False)
    related_resource = Column(String(180), nullable=False)
    detection_reason = Column(Text, nullable=False)
    detection_engine = Column(String(64), default="RULE+ISOLATION_FOREST", nullable=False)
    recommended_investigation = Column(Text, nullable=False)
    investigation_status = Column(String(32), default="OPEN", nullable=False)  # OPEN | INVESTIGATING | FALSE_POSITIVE | RESOLVED
    assigned_to = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    analyst_notes = Column(JSON, default=list)
    resolved_at = Column(DateTime(timezone=True), nullable=True)


class AuditEvent(Base):
    __tablename__ = "audit_events"
    __table_args__ = (
        Index("ix_audit_events_org_seq", "organization_id", "sequence_number"),
    )

    id = Column(String(36), primary_key=True, default=new_uuid)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    sequence_number = Column(Integer, nullable=False)
    actor_id = Column(String(64), nullable=True)
    actor_email = Column(String(255), default="system@privacyguard.local", nullable=False)
    action = Column(String(120), nullable=False)
    resource_type = Column(String(80), nullable=False)
    resource_reference = Column(String(160), nullable=False)
    outcome = Column(String(32), default="SUCCESS", nullable=False)
    metadata_json = Column(JSON, default=dict)
    previous_event_hash = Column(String(64), nullable=False)
    current_event_hash = Column(String(64), nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class ApiKey(Base, TimestampMixin):
    __tablename__ = "api_keys"

    id = Column(String(36), primary_key=True, default=new_uuid)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(120), nullable=False)
    key_prefix = Column(String(24), nullable=False)
    key_hash = Column(String(64), nullable=False, unique=True, index=True)
    scopes = Column(JSON, default=lambda: ["policies:evaluate", "assets:read", "consents:read"])
    created_by = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    last_used_at = Column(DateTime(timezone=True), nullable=True)
    revoked_at = Column(DateTime(timezone=True), nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)


class ApiRequestLog(Base):
    __tablename__ = "api_request_logs"

    id = Column(String(36), primary_key=True, default=new_uuid)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    api_key_id = Column(String(36), ForeignKey("api_keys.id", ondelete="SET NULL"), nullable=True)
    method = Column(String(16), nullable=False)
    path = Column(String(255), nullable=False)
    status_code = Column(Integer, nullable=False)
    latency_ms = Column(Float, default=0.0, nullable=False)
    redacted_request_json = Column(JSON, default=dict)
    redacted_response_json = Column(JSON, default=dict)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class NotificationEvent(Base, TimestampMixin):
    __tablename__ = "notification_events"
    __table_args__ = (
        Index("ix_notifications_org_read", "organization_id", "is_read"),
    )

    id = Column(String(36), primary_key=True, default=new_uuid)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    recipient_user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=True)
    category = Column(String(64), nullable=False)  # PRIVACY_REQUEST | APPROVAL | DELETION_FAILURE | RETENTION | SECURITY_ALERT | INTEGRATION | POLICY
    severity = Column(String(32), default="INFO", nullable=False)  # INFO | WARNING | CRITICAL
    title = Column(String(180), nullable=False)
    message = Column(Text, nullable=False)
    action_url = Column(String(255), default="/dashboard", nullable=False)
    is_read = Column(Boolean, default=False, nullable=False)
    email_dispatched = Column(Boolean, default=False, nullable=False)
