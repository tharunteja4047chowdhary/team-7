"use client";

import React from "react";
import Link from "next/link";
import { ArrowLeft, Code2, Database, Lock, Shield } from "lucide-react";
import { Badge, Card } from "@/components/ui";

export default function DocsPage() {
  return (
    <div className="min-h-screen bg-pg-bg text-pg-text">
      <div className="mx-auto max-w-5xl px-4 py-10 sm:px-6">
        <div className="mb-8 flex items-center justify-between border-b border-pg-border pb-4">
          <div className="flex items-center gap-3">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-gradient-to-br from-violet-600 to-blue-600 text-white">
              <Shield className="h-4 w-4" />
            </div>
            <div>
              <h1 className="text-lg font-semibold">PrivacyGuard Architecture & API Reference</h1>
              <p className="text-xs text-pg-muted">Developer-first privacy governance documentation</p>
            </div>
          </div>
          <Link href="/" className="inline-flex items-center gap-1.5 text-xs text-violet-400 hover:underline">
            <ArrowLeft className="h-3.5 w-3.5" /> Back Home
          </Link>
        </div>

        <div className="grid gap-6">
          <Card>
            <div className="mb-2 flex items-center gap-2">
              <Database className="h-4 w-4 text-violet-400" />
              <h2 className="text-sm font-semibold">Deployment & External Infrastructure Configuration</h2>
              <Badge variant="violet">Demo Mode Enabled Locally</Badge>
            </div>
            <p className="text-xs leading-relaxed text-pg-muted">
              PrivacyGuard runs immediately in local demo mode using SQLAlchemy (SQLite fallback) and in-process background
              workers. For production enterprise deployments, configure `.env` with:
            </p>
            <ul className="mt-3 list-disc space-y-1 pl-5 text-xs text-pg-muted">
              <li><code className="font-mono text-pg-text">DATABASE_URL</code>: PostgreSQL / Supabase connection URI, then apply <code className="font-mono text-pg-text">backend/alembic/versions/001_initial_postgres_rls.sql</code> for Row Level Security.</li>
              <li><code className="font-mono text-pg-text">NEXT_PUBLIC_SUPABASE_URL</code>, <code className="font-mono text-pg-text">NEXT_PUBLIC_SUPABASE_ANON_KEY</code>, and <code className="font-mono text-pg-text">SUPABASE_JWT_SECRET</code> for Supabase Auth verification.</li>
              <li><code className="font-mono text-pg-text">CELERY_BROKER_URL</code> & <code className="font-mono text-pg-text">REDIS_URL</code> for distributed Celery deletion workers.</li>
              <li><code className="font-mono text-pg-text">CREDENTIALS_ENCRYPTION_KEY</code>: 32-byte URL-safe base64 Fernet key for encrypting integration secrets.</li>
            </ul>
          </Card>

          <Card>
            <div className="mb-2 flex items-center gap-2">
              <Code2 className="h-4 w-4 text-blue-400" />
              <h2 className="text-sm font-semibold">Developer Privacy API v1 Endpoints</h2>
            </div>
            <p className="mb-3 text-xs text-pg-muted">
              Authenticate via <code className="font-mono text-pg-text">X-API-Key: pg_live_...</code>. Administrative endpoints are strictly blocked from API keys.
            </p>
            <div className="grid gap-2 font-mono text-xs">
              {[
                "POST /api/v1/policies/evaluate",
                "GET  /api/v1/data-assets",
                "GET  /api/v1/data-assets/{id}",
                "GET  /api/v1/consents",
                "POST /api/v1/consents",
                "POST /api/v1/consents/withdraw",
                "POST /api/v1/privacy-requests",
                "GET  /api/v1/privacy-requests/{id}",
                "GET  /api/v1/audit-events",
                "POST /api/v1/integrations/test",
              ].map((ep) => (
                <div key={ep} className="rounded-lg border border-pg-border bg-pg-panel px-3 py-2 text-pg-text">
                  {ep}
                </div>
              ))}
            </div>
          </Card>

          <Card>
            <div className="mb-2 flex items-center gap-2">
              <Lock className="h-4 w-4 text-emerald-400" />
              <h2 className="text-sm font-semibold">Security & Honesty Guarantees</h2>
            </div>
            <ul className="list-disc space-y-1.5 pl-5 text-xs text-pg-muted">
              <li>All organization isolation and 7-role RBAC checks are enforced on FastAPI backend endpoints and PostgreSQL RLS policies.</li>
              <li>Raw personal data values are masked before reaching dashboard responses or API logs.</li>
              <li>Data lineage relationships distinguish manually declared architecture flows from connector-observed metadata.</li>
              <li>Hash-chained audit logs provide application-layer tamper evidence and do not replace infrastructure WORM storage.</li>
              <li>Compliance reports support DPDP and GDPR workflows and do not automatically certify legal compliance.</li>
            </ul>
          </Card>
        </div>
      </div>
    </div>
  );
}
