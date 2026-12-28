-- PrivacyGuard PostgreSQL & Supabase Row Level Security (RLS) Migration
-- Run against PostgreSQL 15+ / Supabase after SQLAlchemy / Alembic creates tables.

-- Helper function reading current organization context from JWT claims or session setting
CREATE OR REPLACE FUNCTION public.current_org_id()
RETURNS TEXT AS $$
BEGIN
  RETURN COALESCE(
    NULLIF(current_setting('app.current_organization_id', true), ''),
    (auth.jwt() -> 'app_metadata' ->> 'organization_id')
  );
END;
$$ LANGUAGE plpgsql STABLE;

-- Enable RLS on all organization-scoped tables
ALTER TABLE organization_members ENABLE ROW LEVEL SECURITY;
ALTER TABLE organization_invitations ENABLE ROW LEVEL SECURITY;
ALTER TABLE access_approvals ENABLE ROW LEVEL SECURITY;
ALTER TABLE data_sources ENABLE ROW LEVEL SECURITY;
ALTER TABLE integration_credentials ENABLE ROW LEVEL SECURITY;
ALTER TABLE discovery_scans ENABLE ROW LEVEL SECURITY;
ALTER TABLE data_assets ENABLE ROW LEVEL SECURITY;
ALTER TABLE data_classifications ENABLE ROW LEVEL SECURITY;
ALTER TABLE data_lineage ENABLE ROW LEVEL SECURITY;
ALTER TABLE consent_purposes ENABLE ROW LEVEL SECURITY;
ALTER TABLE consent_records ENABLE ROW LEVEL SECURITY;
ALTER TABLE privacy_policies ENABLE ROW LEVEL SECURITY;
ALTER TABLE policy_versions ENABLE ROW LEVEL SECURITY;
ALTER TABLE policy_evaluations ENABLE ROW LEVEL SECURITY;
ALTER TABLE retention_rules ENABLE ROW LEVEL SECURITY;
ALTER TABLE retention_tasks ENABLE ROW LEVEL SECURITY;
ALTER TABLE privacy_requests ENABLE ROW LEVEL SECURITY;
ALTER TABLE deletion_tasks ENABLE ROW LEVEL SECURITY;
ALTER TABLE access_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE security_alerts ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE api_keys ENABLE ROW LEVEL SECURITY;
ALTER TABLE api_request_logs ENABLE ROW LEVEL SECURITY;
ALTER TABLE notification_events ENABLE ROW LEVEL SECURITY;

-- Enforce tenant isolation policies
DO $$
DECLARE
  tbl TEXT;
  org_tables TEXT[] := ARRAY[
    'organization_members', 'organization_invitations', 'access_approvals',
    'data_sources', 'integration_credentials', 'discovery_scans',
    'data_assets', 'data_classifications', 'data_lineage',
    'consent_purposes', 'consent_records', 'privacy_policies',
    'policy_versions', 'policy_evaluations', 'retention_rules',
    'retention_tasks', 'privacy_requests', 'deletion_tasks',
    'access_events', 'security_alerts', 'audit_events',
    'api_keys', 'api_request_logs', 'notification_events'
  ];
BEGIN
  FOREACH tbl IN ARRAY org_tables LOOP
    EXECUTE format('DROP POLICY IF EXISTS org_isolation_policy ON %I', tbl);
    EXECUTE format(
      'CREATE POLICY org_isolation_policy ON %I USING (organization_id = public.current_org_id()) WITH CHECK (organization_id = public.current_org_id())',
      tbl
    );
  END LOOP;
END $$;

-- Protect audit_events from application-level UPDATE or DELETE
REVOKE UPDATE, DELETE ON audit_events FROM PUBLIC;
