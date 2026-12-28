# PrivacyGuard

**Tagline:** *Know Your Data. Control Your Privacy. Prove Your Compliance.*

PrivacyGuard is an enterprise Data Privacy, Governance & Compliance SaaS platform built with **Next.js (TypeScript, Tailwind CSS, Recharts, React Flow)** and **Python FastAPI (SQLAlchemy, Pydantic, scikit-learn, Cryptography)**.

## Architecture & Modules

1. **Enterprise Dashboard (`/dashboard`)**: Live governance KPIs, discovery trends, sensitivity distribution, deletion status charts, security alerts, audit feed, and connector health.
2. **Personal Data Discovery Engine (`/discovery`)**: Authorized connector scanning, CSV/JSON upload classifier using regex patterns, configurable rules, and optional Microsoft Presidio integration. All sample values are masked (`a***@e***.net`) before storage or display.
3. **Data Inventory & Classification (`/inventory`)**: Searchable, filterable asset catalog with manual reclassification, ownership assignment, history timeline, and CSV export.
4. **Data Lineage Explorer (`/lineage`)**: Interactive React Flow graph showing declared and observed system-to-system personal data transfers.
5. **Consent Management (`/consents`)**: Purpose definitions (Consent vs Contract legal basis), versioned consent records, expiration tracking, withdrawals, and timeline history.
6. **Access Governance (`/governance`)**: 7-role least-privilege RBAC matrix enforced on backend APIs, resource scopes, and access approval workflows.
7. **Developer-First Privacy Policy Engine (`/policies`)**: Structured rule AST (zero arbitrary code execution), versioned policies, live evaluation playground (`ALLOW` / `DENY` / `REQUIRE_REVIEW` + explanation).
8. **Data Retention Management (`/retention`)**: Configurable retention rules, expiration queue, legal-hold blocking, and Privacy Officer approval gates before anonymization/archival/deletion.
9. **Data Deletion Orchestration (`/deletions`, `/privacy-requests`)**: 12-step DSAR workflow with identity verification, legal exception checks, idempotent connector tasks, retry handling, manual-review confirmation, and evidence reports.
10. **Suspicious Access Detection (`/security`)**: Explainable rules + `scikit-learn` `IsolationForest` anomaly scoring with analyst notes, case assignment, false-positive marking, and resolution.
11. **Tamper-Evident Audit Explorer (`/audit`)**: Sequential SHA-256 hash-chained audit ledger with chain verification and JSON evidence export.
12. **Individual Privacy Portal (`/portal`)**: Authenticated customer self-service portal for data categories, eligible consent withdrawal, and Access/Correction/Deletion requests.
13. **Third-Party Integrations (`/integrations`)**: Connector management with Fernet-encrypted credentials (never exposed to frontend), health checks, and explicit scan authorization toggles.
14. **Compliance & Reporting Centre (`/reports`)**: 8 database-backed reports with CSV and PDF export aligned with DPDP and GDPR workflows.
15. **Developer Portal & Public v1 API (`/developer`)**: Scoped API keys, rate limiting, redacted request/response logs, OpenAPI docs (`/backend-api/docs`), and interactive v1 API playground.

## Quick Start (Local Demo Mode)

1. **Configure Environment**:
   ```bash
   cp .env.example .env
   ```
2. **Start FastAPI Backend** (from workspace root):
   ```powershell
   backend\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
   ```
3. **Start Next.js Frontend**:
   ```powershell
   npm run dev
   ```
4. Open `http://localhost:3000` and sign in using any ShopSphere or FinLedger role card on `/login` (demo password: `PrivacyGuard!2026`).

## Running Backend Tests

```powershell
backend\.venv\Scripts\python.exe -m pytest backend\tests -v
```

## Production / External Infrastructure Configuration

- **PostgreSQL & Supabase RLS**: Set `DATABASE_URL` to your PostgreSQL/Supabase URI and apply `backend/alembic/versions/001_initial_postgres_rls.sql`.
- **Supabase Auth**: Configure `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_ANON_KEY`, and `SUPABASE_JWT_SECRET`.
- **Celery + Redis**: Configure `REDIS_URL`, `CELERY_BROKER_URL`, and `CELERY_RESULT_BACKEND` (or run `docker compose up --build`).
