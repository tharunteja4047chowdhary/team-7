from datetime import datetime, timedelta, timezone
from sqlalchemy.orm import Session

from app.core.rbac import ALL_PERMISSIONS, ROLE_MATRIX
from app.core.security import encrypt_secret, hash_api_key, hash_password, key_fingerprint
from app.models.entities import (
    AccessApproval,
    AccessEvent,
    ApiKey,
    ApiRequestLog,
    ConsentPurpose,
    ConsentRecord,
    DataAsset,
    DataClassification,
    DataLineage,
    DataSource,
    DeletionTask,
    DiscoveryScan,
    IntegrationCredential,
    NotificationEvent,
    Organization,
    OrganizationMember,
    Permission,
    PolicyEvaluation,
    PolicyVersion,
    PrivacyPolicy,
    PrivacyRequest,
    RetentionRule,
    RetentionTask,
    Role,
    RolePermission,
    SecurityAlert,
    User,
    utcnow,
)
from app.services.audit_service import record_audit_event

DEMO_PASSWORD = "PrivacyGuard!2026"
DEMO_API_KEY = "pg_live_shopsphere_demo_key_9f8e7d6c5b4a3210"


def ensure_roles_and_permissions(db: Session) -> dict[str, Role]:
    perm_map: dict[str, Permission] = {}
    for code, resource, action, desc in ALL_PERMISSIONS:
        p = db.query(Permission).filter(Permission.code == code).first()
        if not p:
            p = Permission(code=code, resource=resource, action=action, description=desc)
            db.add(p)
            db.flush()
        perm_map[code] = p

    role_map: dict[str, Role] = {}
    for slug, (name, desc, perm_codes) in ROLE_MATRIX.items():
        r = db.query(Role).filter(Role.slug == slug).first()
        if not r:
            r = Role(slug=slug, name=name, description=desc, is_system=True)
            db.add(r)
            db.flush()
        role_map[slug] = r

        existing_rp = {
            rp.permission_id
            for rp in db.query(RolePermission).filter(RolePermission.role_id == r.id).all()
        }
        for pcode in perm_codes:
            perm = perm_map.get(pcode)
            if perm and perm.id not in existing_rp:
                db.add(RolePermission(role_id=r.id, permission_id=perm.id))
                existing_rp.add(perm.id)

    db.flush()
    return role_map


def seed_demo_data(db: Session) -> None:
    role_map = ensure_roles_and_permissions(db)

    existing_org = db.query(Organization).filter(Organization.slug == "shopsphere").first()
    if existing_org:
        return

    now = utcnow()
    pw_hash = hash_password(DEMO_PASSWORD)

    # 1. Organizations (ShopSphere Demo + FinLedger secondary tenant for isolation verification)
    shopsphere = Organization(
        name="ShopSphere",
        slug="shopsphere",
        industry="Enterprise E-Commerce",
        region="ap-south-1",
        compliance_frameworks=["DPDP", "GDPR", "ISO-27701"],
        settings_json={
            "dpo_contact": "dpo@shopsphere.demo",
            "auto_verify_customer_otp": True,
            "retention_check_frequency": "daily",
            "demo_environment": True,
        },
        is_demo=True,
    )
    finledger = Organization(
        name="FinLedger Corp",
        slug="finledger",
        industry="Digital Banking",
        region="eu-central-1",
        compliance_frameworks=["GDPR"],
        settings_json={"dpo_contact": "privacy@finledger.demo", "demo_environment": True},
        is_demo=True,
    )
    db.add_all([shopsphere, finledger])
    db.flush()

    # 2. Users for all 7 roles in ShopSphere + 1 isolated user in FinLedger
    demo_users_spec = [
        ("superadmin@privacyguard.io", "Vikram Rao", "super_admin", True, "Platform Security"),
        ("admin@shopsphere.demo", "Ananya Deshmukh", "org_admin", False, "Executive Ops"),
        ("dpo@shopsphere.demo", "Kavita Iyer", "privacy_officer", False, "Privacy Office"),
        ("soc@shopsphere.demo", "Rohan Kulkarni", "security_analyst", False, "Security Operations"),
        ("dev@shopsphere.demo", "Siddharth Verma", "developer", False, "Platform Engineering"),
        ("auditor@shopsphere.demo", "Meera Krishnan", "auditor", False, "External Compliance"),
        ("aarav.mehta@example.net", "Aarav Mehta", "individual", False, "Customer Portal"),
    ]

    users_by_role: dict[str, User] = {}
    for email, full_name, role_slug, is_super, group in demo_users_spec:
        u = User(
            email=email,
            full_name=full_name,
            password_hash=pw_hash,
            email_verified=True,
            is_super_admin=is_super,
            is_active=True,
        )
        db.add(u)
        db.flush()
        users_by_role[role_slug] = u
        db.add(
            OrganizationMember(
                organization_id=shopsphere.id,
                user_id=u.id,
                role_id=role_map[role_slug].id,
                permission_group=group,
                resource_scope=["*"] if role_slug != "individual" else ["self:CUST-10492"],
                granted_by=users_by_role["super_admin"].id if "super_admin" in users_by_role else u.id,
                approved_by=users_by_role["super_admin"].id if "super_admin" in users_by_role else u.id,
                status="ACTIVE",
            )
        )

    # Isolated tenant user
    fin_user = User(
        email="admin@finledger.demo",
        full_name="Elena Rostova",
        password_hash=pw_hash,
        email_verified=True,
        is_super_admin=False,
        is_active=True,
    )
    db.add(fin_user)
    db.flush()
    db.add(
        OrganizationMember(
            organization_id=finledger.id,
            user_id=fin_user.id,
            role_id=role_map["org_admin"].id,
            permission_group="Executive Ops",
            resource_scope=["*"],
            status="ACTIVE",
        )
    )
    db.flush()

    admin_user = users_by_role["org_admin"]
    dpo_user = users_by_role["privacy_officer"]
    soc_user = users_by_role["security_analyst"]
    dev_user = users_by_role["developer"]

    # 3. Access Approval sample request
    db.add(
        AccessApproval(
            organization_id=shopsphere.id,
            requester_id=dev_user.id,
            target_user_id=dev_user.id,
            requested_role_slug="privacy_officer",
            resource_scope=["policies:*", "retention:read"],
            justification="Temporary access needed to debug retention policy evaluation hooks.",
            status="PENDING",
        )
    )

    # 4. Data Sources & Encrypted Credentials (5 ShopSphere systems)
    sources_spec = [
        ("ShopSphere Customer DB", "Database", "POSTGRESQL", "pg-prod-cust.internal:5432/customers", ["public"], True, True, "HEALTHY", None),
        ("ShopSphere Order Management", "Database", "SUPABASE", "https://krjlugnsrdbnysjioswb.supabase.co", ["public"], True, False, "HEALTHY", None),
        ("ShopSphere Marketing App", "Business Application", "REST_API", "https://api.marketing.shopsphere.demo/v2", ["marketing"], True, True, "HEALTHY", None),
        ("ShopSphere Support Desk", "Business Application", "REST_API", "https://support.shopsphere.demo/api", ["support"], False, True, "DEGRADED", "Automated deletion webhook not supported; requires manual operator confirmation."),
        ("ShopSphere Analytics Warehouse", "Analytics", "POSTGRESQL", "analytics-dw.internal:5432/events", ["analytics"], True, True, "HEALTHY", None),
    ]

    sources_by_name: dict[str, DataSource] = {}
    for name, cat, ctype, host, schemas, auto_del, sim, health, err in sources_spec:
        ds = DataSource(
            organization_id=shopsphere.id,
            name=name,
            category=cat,
            connector_type=ctype,
            host_or_endpoint=host,
            approved_schemas=schemas,
            permission_scope="READ_METADATA_AND_DELETION" if auto_del else "READ_METADATA_ONLY",
            scan_authorized=True,
            is_simulated=sim,
            supports_automated_deletion=auto_del,
            health_status=health,
            last_sync_at=now - timedelta(hours=2),
            last_error=err,
            error_logs=[{"timestamp": (now - timedelta(hours=3)).isoformat(), "message": err}] if err else [],
            config_json={"mode": "demo_simulated", "ssl": True},
        )
        db.add(ds)
        db.flush()
        sources_by_name[name] = ds

        fake_secret = f"demo-token-for-{name.lower().replace(' ', '-')}-secret"
        db.add(
            IntegrationCredential(
                organization_id=shopsphere.id,
                data_source_id=ds.id,
                auth_type="API_TOKEN" if ctype == "REST_API" else "CONNECTION_STRING",
                encrypted_payload=encrypt_secret(fake_secret),
                key_fingerprint=key_fingerprint(fake_secret),
            )
        )

    # 5. Data Assets (Synthetic ShopSphere PII inventory, strictly masked samples)
    assets_spec = [
        ("AST-001", "Customer Email Address", "ShopSphere Customer DB", "customers_pg", "public.customers", "customer_email", "Email", "Confidential", "Account & Order Notifications", "Contract", "Kavita Iyer", "Customer Profile 36 Months", "a***@e***.net", 0.99),
        ("AST-002", "Customer Phone Number", "ShopSphere Customer DB", "customers_pg", "public.customers", "customer_phone", "Phone", "Confidential", "Delivery SMS & Verification", "Contract", "Kavita Iyer", "Customer Profile 36 Months", "***-***-4210", 0.96),
        ("AST-003", "Customer Full Name", "ShopSphere Customer DB", "customers_pg", "public.customers", "customer_name", "Name", "Confidential", "Order Fulfillment & Invoicing", "Contract", "Ananya Deshmukh", "Customer Profile 36 Months", "A**** M***a", 0.94),
        ("AST-004", "Customer Reference ID", "ShopSphere Customer DB", "customers_pg", "public.customers", "customer_reference", "Customer ID", "Internal", "Cross-System Identity Link", "Legitimate Interest", "Siddharth Verma", "Core Account Lifecycle", "C********2", 0.95),
        ("AST-005", "Billing Street Address", "ShopSphere Customer DB", "customers_pg", "public.customers", "billing_address", "Address", "Confidential", "Tax & Billing Verification", "Legal Obligation", "Ananya Deshmukh", "Financial Statutory 84 Months", "4********************1", 0.91),
        ("AST-006", "Signup IP Address", "ShopSphere Customer DB", "customers_pg", "public.customers", "signup_ip", "IP Address", "Internal", "Fraud Prevention", "Legitimate Interest", "Rohan Kulkarni", "Security Logs 12 Months", "103.42.*.*", 0.95),
        ("AST-007", "Order Reference ID", "ShopSphere Order Management", "orders_supabase", "public.orders", "order_reference", "Order Reference", "Internal", "Order Tracking & Returns", "Contract", "Ananya Deshmukh", "Financial Statutory 84 Months", "O******0", 0.92),
        ("AST-008", "Shipping Address", "ShopSphere Order Management", "orders_supabase", "public.orders", "shipping_address", "Address", "Confidential", "Physical Goods Dispatch", "Contract", "Ananya Deshmukh", "Order Fulfillment 36 Months", "4********************1", 0.93),
        ("AST-009", "Payment Card Tokenized Ref", "ShopSphere Order Management", "orders_supabase", "public.orders", "payment_card_last4_token", "Financial", "Restricted", "Payment Reconciliation", "Legal Obligation", "Kavita Iyer", "Financial Statutory 84 Months", "****-****-4412", 0.98),
        ("AST-010", "Marketing Subscriber Email", "ShopSphere Marketing App", "marketing_crm", "marketing.campaign_subscribers", "subscriber_email", "Email", "Confidential", "Marketing Communications", "Consent", "Kavita Iyer", "Marketing Opt-In 24 Months", "a***@e***.net", 0.98),
        ("AST-011", "Support Ticket Requester Email", "ShopSphere Support Desk", "support_desk", "support.tickets", "ticket_requester_email", "Email", "Confidential", "Customer Support Resolution", "Contract", "Rohan Kulkarni", "Customer Support 24 Months", "a***@e***.net", 0.97),
        ("AST-012", "Analytics User Reference", "ShopSphere Analytics Warehouse", "analytics_dw", "analytics.user_events", "user_id", "Customer ID", "Internal", "Product Usage Analytics", "Consent", "Siddharth Verma", "Analytics Telemetry 12 Months", "C********2", 0.93),
        ("AST-013", "Analytics Session IP", "ShopSphere Analytics Warehouse", "analytics_dw", "analytics.user_events", "session_ip", "IP Address", "Internal", "Session Geolocation", "Consent", "Siddharth Verma", "Analytics Telemetry 12 Months", "103.42.*.*", 0.94),
    ]

    asset_objs: list[DataAsset] = []
    for code, name, src_name, db_app, tbl, fld, cat, sens, purpose, basis, owner, ret_pol, masked, conf in assets_spec:
        ds = sources_by_name[src_name]
        asset = DataAsset(
            organization_id=shopsphere.id,
            data_source_id=ds.id,
            asset_code=code,
            asset_name=name,
            source_system=src_name,
            database_or_app=db_app,
            table_name=tbl,
            field_name=fld,
            data_category=cat,
            sensitivity_classification=sens,
            processing_purpose=purpose,
            legal_basis=basis,
            data_owner=owner,
            retention_policy_name=ret_pol,
            masked_sample=masked,
            confidence_score=conf,
            review_status="APPROVED",
            discovered_at=now - timedelta(days=14),
            last_scan_at=now - timedelta(hours=4),
            history_json=[{"timestamp": (now - timedelta(days=14)).isoformat(), "event": "DISCOVERED_AND_APPROVED", "actor": dpo_user.email}],
        )
        db.add(asset)
        db.flush()
        asset_objs.append(asset)
        db.add(
            DataClassification(
                organization_id=shopsphere.id,
                data_asset_id=asset.id,
                new_category=cat,
                new_sensitivity=sens,
                confidence_score=conf,
                method="REGEX+RULE",
                classified_by=dpo_user.id,
                rationale="Initial ShopSphere discovery classification.",
            )
        )

    # 6. Discovery Scan History
    db.add(
        DiscoveryScan(
            organization_id=shopsphere.id,
            data_source_id=sources_by_name["ShopSphere Customer DB"].id,
            initiated_by=dpo_user.id,
            status="COMPLETED",
            approved_for_inventory=True,
            approved_by=dpo_user.id,
            approved_at=now - timedelta(hours=4),
            schemas_scanned=["public"],
            tables_scanned=1,
            fields_discovered=6,
            findings_json=[{"table_name": "public.customers", "field_name": "customer_email", "data_category": "Email", "confidence_score": 0.99, "masked_sample": "a***@e***.net"}],
            errors_json=[],
            engine_used="regex+configurable_rules",
        )
    )

    # 7. Data Lineage (Explicitly declared architecture flows)
    lineage_edges = [
        ("ShopSphere Storefront Web", "Web Application", "ShopSphere Checkout API", "API Gateway", ["customer_email", "customer_phone", "customer_name", "billing_address"], "Checkout & Account Registration", "REST Webhook", "DECLARED", "Platform Engineering", ["POL-MKT-001"]),
        ("ShopSphere Checkout API", "API Gateway", "ShopSphere Customer DB", "Database", ["customer_reference", "customer_email", "customer_phone", "customer_name", "billing_address", "signup_ip"], "Persistent Customer Master Record", "SQL Write", "DECLARED", "Platform Engineering", ["POL-RET-002"]),
        ("ShopSphere Customer DB", "Database", "ShopSphere Order Management", "Database", ["customer_reference", "shipping_address", "order_reference"], "Order Fulfillment & Dispatch", "CDC Stream", "DECLARED", "Order Ops", ["POL-DEL-003"]),
        ("ShopSphere Customer DB", "Database", "ShopSphere Marketing App", "Business Application", ["customer_reference", "customer_email", "customer_phone"], "Marketing Communications", "REST Webhook", "DECLARED", "Growth Team", ["POL-MKT-001"]),
        ("ShopSphere Checkout API", "API Gateway", "ShopSphere Support Desk", "Business Application", ["customer_email", "customer_name"], "Customer Support Ticket Creation", "REST Webhook", "DECLARED", "Customer Care", []),
        ("ShopSphere Order Management", "Database", "ShopSphere Analytics Warehouse", "Analytics", ["user_id", "order_reference", "session_ip"], "Product & Revenue Analytics", "ETL Batch", "DECLARED", "Data Engineering", ["POL-MKT-001"]),
    ]
    for src, stype, dst, dtype, fields, purpose, itype, mode, owner, pols in lineage_edges:
        db.add(
            DataLineage(
                organization_id=shopsphere.id,
                source_system=src,
                source_node_type=stype,
                destination_system=dst,
                destination_node_type=dtype,
                data_fields_transferred=fields,
                processing_purpose=purpose,
                integration_type=itype,
                observation_mode=mode,
                last_observed_transfer=now - timedelta(hours=1),
                ownership=owner,
                related_policy_names=pols,
            )
        )

    # 8. Consent Purposes & Records
    purposes_spec = [
        ("MKT_EMAIL", "Marketing Communications", "Marketing", "Promotional newsletters, seasonal offers, and campaign updates.", "Consent", 365, "v2.1"),
        ("ANALYTICS", "Product Usage Analytics", "Analytics", "Behavioral telemetry and funnel diagnostics to improve shopping experience.", "Consent", 365, "v1.4"),
        ("PERSONALIZATION", "Storefront Personalization", "Personalization", "Tailored product recommendations based on browsing history.", "Consent", 180, "v1.2"),
        ("SERVICE_NOTIFY", "Order & Security Notifications", "Service", "Essential transactional emails for order receipts and account security.", "Contract", None, "v1.0"),
    ]
    purposes_map: dict[str, ConsentPurpose] = {}
    for code, name, cat, desc, basis, exp_days, ver in purposes_spec:
        cp = ConsentPurpose(
            organization_id=shopsphere.id,
            code=code,
            name=name,
            category=cat,
            description=desc,
            legal_basis=basis,
            default_expiry_days=exp_days,
            active_version=ver,
            is_active=True,
        )
        db.add(cp)
        db.flush()
        purposes_map[code] = cp

    consent_rows = [
        ("CUST-10492", "a***@e***.net", "MKT_EMAIL", "WITHDRAWN", "v2.1", "Privacy Portal", now - timedelta(days=90), now + timedelta(days=275), now - timedelta(days=2), "EVD-CNS-9012"),
        ("CUST-10492", "a***@e***.net", "ANALYTICS", "GRANTED", "v1.4", "Cookie Banner", now - timedelta(days=90), now + timedelta(days=275), None, "EVD-CNS-9013"),
        ("CUST-10492", "a***@e***.net", "PERSONALIZATION", "GRANTED", "v1.2", "Checkout Flow", now - timedelta(days=45), now + timedelta(days=135), None, "EVD-CNS-9014"),
        ("CUST-10492", "a***@e***.net", "SERVICE_NOTIFY", "GRANTED", "v1.0", "Account Signup", now - timedelta(days=120), None, None, "EVD-CNS-9015"),
        ("CUST-10493", "p***@e***.net", "MKT_EMAIL", "GRANTED", "v2.1", "Web Preference Center", now - timedelta(days=30), now + timedelta(days=335), None, "EVD-CNS-9021"),
        ("CUST-10494", "r***@e***.net", "ANALYTICS", "EXPIRED", "v1.3", "Cookie Banner", now - timedelta(days=400), now - timedelta(days=35), None, "EVD-CNS-8802"),
    ]
    for subj, masked, pcode, status, ver, method, g_at, e_at, w_at, evd in consent_rows:
        hist = [{"timestamp": g_at.isoformat(), "action": "GRANTED", "version": ver, "method": method}]
        if w_at:
            hist.append({"timestamp": w_at.isoformat(), "action": "WITHDRAWN", "version": ver, "method": "Privacy Portal"})
        db.add(
            ConsentRecord(
                organization_id=shopsphere.id,
                purpose_id=purposes_map[pcode].id,
                subject_reference=subj,
                subject_email_masked=masked,
                status=status,
                consent_version=ver,
                collection_method=method,
                granted_at=g_at,
                expires_at=e_at,
                withdrawn_at=w_at,
                evidence_reference=evd,
                history_json=hist,
            )
        )

    # 9. Privacy Policies + Versions + Evaluations
    policies_spec = [
        (
            "POL-MKT-001",
            "Deny Unconsented Marketing Email Processing",
            "Blocks processing of customer Email fields for Marketing when valid consent or authorization is absent.",
            "DPDP / GDPR",
            "ACTIVE",
            "DENY",
            {
                "logic": "AND",
                "rules": [
                    {"field": "data_category", "operator": "equals", "value": "Email"},
                    {"field": "processing_purpose", "operator": "equals", "value": "Marketing"},
                    {"field": "consent_status", "operator": "not_equals", "value": "GRANTED"},
                ],
            },
            "Processing denied: Marketing use of Email data requires an active GRANTED consent record under DPDP/GDPR.",
        ),
        (
            "POL-RET-002",
            "Restrict Financial Data Access Without Governance Role",
            "Requires Privacy Officer or Admin review when Restricted financial attributes are accessed by non-privileged roles.",
            "DPDP / PCI-Privacy",
            "ACTIVE",
            "REQUIRE_REVIEW",
            {
                "logic": "AND",
                "rules": [
                    {"field": "sensitivity_classification", "operator": "equals", "value": "Restricted"},
                    {"field": "actor_role", "operator": "not_in", "value": ["privacy_officer", "org_admin", "super_admin"]},
                ],
            },
            "Review required: Accessing Restricted financial identifiers outside Privacy Officer / Admin roles requires documented approval.",
        ),
        (
            "POL-DEL-003",
            "Require Verified Identity Before Deletion Execution",
            "Prevents erasure execution unless subject identity verification has completed.",
            "GDPR Art. 17 / DPDP Sec. 12",
            "ACTIVE",
            "DENY",
            {
                "logic": "AND",
                "rules": [
                    {"field": "request_type", "operator": "equals", "value": "DELETION"},
                    {"field": "verification_status", "operator": "not_equals", "value": "VERIFIED"},
                ],
            },
            "Processing denied: Erasure requests cannot execute without completed identity verification.",
        ),
    ]
    for code, name, desc, fw, st, eff, conds, expl in policies_spec:
        pol = PrivacyPolicy(
            organization_id=shopsphere.id,
            code=code,
            name=name,
            description=desc,
            framework=fw,
            status=st,
            current_version=1,
            created_by=dpo_user.id,
        )
        db.add(pol)
        db.flush()
        db.add(
            PolicyVersion(
                organization_id=shopsphere.id,
                policy_id=pol.id,
                version_number=1,
                conditions_json=conds,
                effect=eff,
                explanation_template=expl,
                created_by=dpo_user.id,
            )
        )
        db.add(
            PolicyEvaluation(
                organization_id=shopsphere.id,
                policy_id=pol.id,
                policy_version=1,
                input_context_json={"data_category": "Email", "processing_purpose": "Marketing", "consent_status": "WITHDRAWN"},
                decision="DENY" if code == "POL-MKT-001" else "ALLOW",
                explanation=expl if code == "POL-MKT-001" else "Baseline evaluation passed.",
                matched_rule=name,
                is_violation=(code == "POL-MKT-001"),
                evaluated_by="seed-evaluator",
            )
        )

    # 10. Retention Rules & Tasks
    r_support = RetentionRule(
        organization_id=shopsphere.id,
        name="Customer Support Records — 24 Months",
        data_category="Email",
        retention_days=730,
        action_type="ANONYMIZE",
        require_approval=True,
        legal_hold_exempt=False,
        is_active=True,
    )
    r_analytics = RetentionRule(
        organization_id=shopsphere.id,
        name="Analytics Session Telemetry — 12 Months",
        data_category="IP Address",
        retention_days=365,
        action_type="DELETE",
        require_approval=True,
        legal_hold_exempt=False,
        is_active=True,
    )
    r_financial = RetentionRule(
        organization_id=shopsphere.id,
        name="Statutory Billing & Financial Tokens — 84 Months",
        data_category="Financial",
        retention_days=2555,
        action_type="ARCHIVE",
        require_approval=True,
        legal_hold_exempt=True,
        is_active=True,
    )
    db.add_all([r_support, r_analytics, r_financial])
    db.flush()

    db.add_all([
        RetentionTask(
            organization_id=shopsphere.id,
            retention_rule_id=r_support.id,
            data_asset_id=asset_objs[10].id,
            record_batch_ref="SUPPORT-BATCH-2024-Q4",
            records_affected=1420,
            expiration_date=now - timedelta(days=5),
            legal_hold_active=False,
            policy_check_status="PASSED",
            action_type="ANONYMIZE",
            status="APPROVAL_REQUIRED",
            evidence_json={"note": "Expired 5 days ago; awaiting Privacy Officer approval before anonymization."},
        ),
        RetentionTask(
            organization_id=shopsphere.id,
            retention_rule_id=r_analytics.id,
            data_asset_id=asset_objs[12].id,
            record_batch_ref="ANALYTICS-IP-2025-Q4",
            records_affected=8930,
            expiration_date=now + timedelta(days=12),
            legal_hold_active=False,
            policy_check_status="PASSED",
            action_type="DELETE",
            status="APPROACHING",
            evidence_json={"note": "Approaching 12-month expiration threshold."},
        ),
        RetentionTask(
            organization_id=shopsphere.id,
            retention_rule_id=r_financial.id,
            data_asset_id=asset_objs[8].id,
            record_batch_ref="TAX-AUDIT-2022-HOLD",
            records_affected=310,
            expiration_date=now - timedelta(days=1),
            legal_hold_active=True,
            policy_check_status="HOLD_ACTIVE",
            action_type="ARCHIVE",
            status="BLOCKED_LEGAL_HOLD",
            evidence_json={"note": "Blocked by statutory tax audit legal hold LH-2026-04."},
        ),
    ])

    # 11. Privacy Requests & Deletion Tasks (Demonstrating ShopSphere scenario)
    req_partial = PrivacyRequest(
        organization_id=shopsphere.id,
        request_code="REQ-2026-1042",
        request_type="DELETION",
        subject_user_id=users_by_role["individual"].id,
        subject_reference="CUST-10492",
        subject_name_masked="A**** M***a",
        status="PARTIALLY_COMPLETED",
        verification_status="VERIFIED",
        verification_method="Authenticated Portal Session + OTP",
        legal_exception_check="CLEAR",
        legal_exception_notes="Marketing & analytics data eligible for erasure; statutory financial invoices retained under legal obligation.",
        approval_required=True,
        approved_by=dpo_user.id,
        approved_at=now - timedelta(hours=3),
        affected_asset_ids=[a.id for a in asset_objs[:6]],
        notes="Customer requested erasure of eligible marketing, support, and profile data.",
        evidence_report_json={
            "request_code": "REQ-2026-1042",
            "subject_reference": "CUST-10492",
            "overall_status": "PARTIALLY_COMPLETED",
            "demo_disclaimer": "Simulated connector results are clearly marked is_simulated=true; manual review task awaits operator confirmation.",
        },
    )
    req_done = PrivacyRequest(
        organization_id=shopsphere.id,
        request_code="REQ-2026-1018",
        request_type="DELETION",
        subject_reference="CUST-10311",
        subject_name_masked="V**** S***h",
        status="COMPLETED",
        verification_status="VERIFIED",
        verification_method="Email OTP Verification",
        legal_exception_check="CLEAR",
        legal_exception_notes="All eligible systems confirmed erasure.",
        approval_required=True,
        approved_by=dpo_user.id,
        approved_at=now - timedelta(days=3),
        completed_at=now - timedelta(days=2),
        affected_asset_ids=[asset_objs[0].id, asset_objs[9].id],
        notes="Completed customer erasure request.",
        evidence_report_json={"request_code": "REQ-2026-1018", "overall_status": "COMPLETED", "is_simulated": True},
    )
    req_review = PrivacyRequest(
        organization_id=shopsphere.id,
        request_code="REQ-2026-1049",
        request_type="ACCESS",
        subject_user_id=users_by_role["individual"].id,
        subject_reference="CUST-10492",
        subject_name_masked="A**** M***a",
        status="UNDER_REVIEW",
        verification_status="VERIFIED",
        verification_method="Authenticated Portal Session",
        legal_exception_check="CLEAR",
        approval_required=True,
        affected_asset_ids=[asset_objs[0].id, asset_objs[2].id],
        notes="Data portability / subject access export requested.",
    )
    db.add_all([req_partial, req_done, req_review])
    db.flush()

    del_tasks = [
        DeletionTask(
            organization_id=shopsphere.id,
            privacy_request_id=req_partial.id,
            data_source_id=sources_by_name["ShopSphere Customer DB"].id,
            system_name="ShopSphere Customer DB",
            target_table="public.customers",
            idempotency_key=f"{req_partial.id}:ShopSphere Customer DB:public.customers",
            execution_mode="SIMULATED_CONNECTOR",
            status="COMPLETED",
            attempt_count=1,
            verified=True,
            is_simulated=True,
            result_summary="[SIMULATED CONNECTOR] Anonymized profile fields for CUST-10492 in public.customers.",
            executed_at=now - timedelta(hours=2),
            execution_history_json=[{"timestamp": (now - timedelta(hours=2)).isoformat(), "status": "COMPLETED", "simulated": True}],
        ),
        DeletionTask(
            organization_id=shopsphere.id,
            privacy_request_id=req_partial.id,
            data_source_id=sources_by_name["ShopSphere Marketing App"].id,
            system_name="ShopSphere Marketing App",
            target_table="marketing.campaign_subscribers",
            idempotency_key=f"{req_partial.id}:ShopSphere Marketing App:marketing.campaign_subscribers",
            execution_mode="SIMULATED_CONNECTOR",
            status="COMPLETED",
            attempt_count=1,
            verified=True,
            is_simulated=True,
            result_summary="[SIMULATED CONNECTOR] Removed subscriber profile CUST-10492 via Marketing REST adapter.",
            executed_at=now - timedelta(hours=2),
            execution_history_json=[{"timestamp": (now - timedelta(hours=2)).isoformat(), "status": "COMPLETED", "simulated": True}],
        ),
        DeletionTask(
            organization_id=shopsphere.id,
            privacy_request_id=req_partial.id,
            data_source_id=sources_by_name["ShopSphere Analytics Warehouse"].id,
            system_name="ShopSphere Analytics Warehouse",
            target_table="analytics.user_events",
            idempotency_key=f"{req_partial.id}:ShopSphere Analytics Warehouse:analytics.user_events",
            execution_mode="SIMULATED_CONNECTOR",
            status="FAILED",
            attempt_count=1,
            verified=False,
            is_simulated=True,
            error_message="Simulated connector timeout while acquiring lock on analytics.user_events.",
            result_summary="Execution failed on attempt 1; retry available.",
            execution_history_json=[{"timestamp": (now - timedelta(hours=2)).isoformat(), "status": "FAILED", "note": "Lock timeout"}],
        ),
        DeletionTask(
            organization_id=shopsphere.id,
            privacy_request_id=req_partial.id,
            data_source_id=sources_by_name["ShopSphere Support Desk"].id,
            system_name="ShopSphere Support Desk",
            target_table="support.tickets",
            idempotency_key=f"{req_partial.id}:ShopSphere Support Desk:support.tickets",
            execution_mode="MANUAL_REVIEW",
            status="MANUAL_REVIEW_REQUIRED",
            attempt_count=1,
            verified=False,
            is_simulated=True,
            result_summary="Support Desk does not support automated erasure API; awaiting manual operator confirmation.",
            execution_history_json=[{"timestamp": (now - timedelta(hours=2)).isoformat(), "status": "MANUAL_REVIEW_REQUIRED"}],
        ),
    ]
    db.add_all(del_tasks)

    # 12. Access Events & Security Alerts
    ae1 = AccessEvent(
        organization_id=shopsphere.id,
        actor_identity="etl-sync-svc@shopsphere.demo",
        actor_type="SERVICE",
        resource_name="public.customers",
        action="BULK_EXPORT",
        records_accessed=4850,
        outcome="ALLOWED",
        source_ip="10.24.19.82",
        anomaly_score=0.89,
        rule_flags=["UNUSUAL_BULK_ACCESS"],
    )
    ae2 = AccessEvent(
        organization_id=shopsphere.id,
        actor_identity="dev@shopsphere.demo",
        actor_type="USER",
        resource_name="orders.payment_card_last4_token",
        action="READ",
        records_accessed=12,
        outcome="DENIED",
        source_ip="172.16.4.22",
        anomaly_score=0.67,
        rule_flags=["REPEATED_DENIED_ACCESS"],
    )
    ae3 = AccessEvent(
        organization_id=shopsphere.id,
        actor_identity="admin@shopsphere.demo",
        actor_type="USER",
        resource_name="organization_members.role_id",
        action="PERMISSION_CHANGE",
        records_accessed=1,
        outcome="ALLOWED",
        source_ip="10.24.2.10",
        anomaly_score=0.72,
        rule_flags=["UNEXPECTED_PRIVILEGED_CHANGE"],
    )
    db.add_all([ae1, ae2, ae3])
    db.flush()

    db.add_all([
        SecurityAlert(
            organization_id=shopsphere.id,
            access_event_id=ae1.id,
            severity="HIGH",
            event_type="UNUSUAL_BULK_DATA_ACCESS",
            actor_identity="etl-sync-svc@shopsphere.demo",
            related_resource="public.customers",
            detection_reason="High-volume bulk export (4,850 customer records) exceeded normal baseline of <50 records/request.",
            detection_engine="RULE+ISOLATION_FOREST",
            recommended_investigation="Confirm whether ETL job #882 was scheduled and verify destination bucket encryption.",
            investigation_status="OPEN",
            assigned_to=soc_user.id,
            analyst_notes=[],
        ),
        SecurityAlert(
            organization_id=shopsphere.id,
            access_event_id=ae2.id,
            severity="MEDIUM",
            event_type="REPEATED_DENIED_ACCESS",
            actor_identity="dev@shopsphere.demo",
            related_resource="orders.payment_card_last4_token",
            detection_reason="Repeated RBAC denial accessing Restricted financial asset without Privacy Officer privilege.",
            detection_engine="RULE+ISOLATION_FOREST",
            recommended_investigation="Verify developer ticket scope and remind user to use masked test fixtures.",
            investigation_status="INVESTIGATING",
            assigned_to=soc_user.id,
            analyst_notes=[{"author": soc_user.email, "timestamp": (now - timedelta(hours=1)).isoformat(), "note": "Reached out to developer in Slack #sec-ops."}],
        ),
    ])

    # 13. Developer API Key & Redacted Request Logs
    demo_api = ApiKey(
        organization_id=shopsphere.id,
        name="ShopSphere Checkout Service Key",
        key_prefix=DEMO_API_KEY[:16],
        key_hash=hash_api_key(DEMO_API_KEY),
        scopes=["policies:evaluate", "assets:read", "consents:read", "consents:write", "requests:read", "requests:write", "audit:read", "integrations:test"],
        created_by=dev_user.id,
        last_used_at=now - timedelta(minutes=18),
        is_active=True,
    )
    db.add(demo_api)
    db.flush()

    db.add(
        ApiRequestLog(
            organization_id=shopsphere.id,
            api_key_id=demo_api.id,
            method="POST",
            path="/api/v1/policies/evaluate",
            status_code=200,
            latency_ms=14.2,
            redacted_request_json={"data_category": "Email", "processing_purpose": "Marketing", "email": "a***@e***.net"},
            redacted_response_json={"decision": "DENY", "is_violation": True},
        )
    )

    # 14. Notifications
    db.add_all([
        NotificationEvent(
            organization_id=shopsphere.id,
            category="DELETION_FAILURE",
            severity="WARNING",
            title="Deletion Task Failed on Analytics Warehouse",
            message="REQ-2026-1042 failed on analytics.user_events (simulated lock timeout). Ready for idempotent retry.",
            action_url="/deletions",
        ),
        NotificationEvent(
            organization_id=shopsphere.id,
            category="RETENTION",
            severity="WARNING",
            title="Retention Batch Awaiting Privacy Officer Approval",
            message="SUPPORT-BATCH-2024-Q4 (1,420 records) exceeded 24-month retention rule.",
            action_url="/retention",
        ),
        NotificationEvent(
            organization_id=shopsphere.id,
            category="SECURITY_ALERT",
            severity="CRITICAL",
            title="Unusual Bulk Data Access Detected",
            message="etl-sync-svc@shopsphere.demo exported 4,850 rows from public.customers.",
            action_url="/security",
        ),
        NotificationEvent(
            organization_id=shopsphere.id,
            category="PRIVACY_REQUEST",
            severity="INFO",
            title="New Subject Access Request Under Review",
            message="REQ-2026-1049 submitted by verified customer CUST-10492.",
            action_url="/privacy-requests",
        ),
    ])

    # 15. Sequential Tamper-Evident Audit Chain
    seed_audits = [
        (admin_user.id, admin_user.email, "ORGANIZATION_INITIALIZED", "Organization", "shopsphere", "SUCCESS", {"frameworks": ["DPDP", "GDPR"]}),
        (dpo_user.id, dpo_user.email, "DISCOVERY_SCAN_APPROVED", "DiscoveryScan", "ShopSphere Customer DB", "SUCCESS", {"fields_approved": 6}),
        (dpo_user.id, dpo_user.email, "POLICY_ACTIVATED", "PrivacyPolicy", "POL-MKT-001", "SUCCESS", {"version": 1}),
        (dpo_user.id, dpo_user.email, "DELETION_REQUEST_APPROVED", "PrivacyRequest", "REQ-2026-1042", "SUCCESS", {"subject": "CUST-10492"}),
        (soc_user.id, soc_user.email, "SECURITY_ALERT_ASSIGNED", "SecurityAlert", "UNUSUAL_BULK_DATA_ACCESS", "SUCCESS", {"assigned_to": soc_user.email}),
    ]
    for actor_id, actor_email, action, rtype, rref, outcome, meta in seed_audits:
        record_audit_event(
            db,
            organization_id=shopsphere.id,
            actor_id=actor_id,
            actor_email=actor_email,
            action=action,
            resource_type=rtype,
            resource_reference=rref,
            outcome=outcome,
            metadata=meta,
        )

    record_audit_event(
        db,
        organization_id=finledger.id,
        actor_id=fin_user.id,
        actor_email=fin_user.email,
        action="ORGANIZATION_INITIALIZED",
        resource_type="Organization",
        resource_reference="finledger",
        outcome="SUCCESS",
        metadata={"isolated_tenant": True},
    )

    db.commit()
