from contextlib import asynccontextmanager
import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import (
    auth,
    dashboard,
    developer_v1,
    discovery_inventory,
    lineage_consent_policies,
    organizations,
    retention_deletion,
    security_audit_integrations,
)
from app.core.config import get_settings
from app.core.database import Base, SessionLocal, engine
from app.services.seed_service import seed_demo_data

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_demo_data(db)
    finally:
        db.close()
    yield


app = FastAPI(
    title="PrivacyGuard Enterprise Governance API",
    description="Know Your Data. Control Your Privacy. Prove Your Compliance.",
    version=settings.APP_VERSION,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list + ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(organizations.router)
app.include_router(dashboard.router)
app.include_router(discovery_inventory.router)
app.include_router(lineage_consent_policies.router)
app.include_router(retention_deletion.router)
app.include_router(security_audit_integrations.router)
app.include_router(developer_v1.router)


@app.get("/api/health")
def health_check():
    supa_reachable = False
    db_dialect = engine.dialect.name
    if settings.supabase_configured:
        try:
            apikey = settings.NEXT_PUBLIC_SUPABASE_ANON_KEY or settings.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY
            r = httpx.get(
                f"{settings.NEXT_PUBLIC_SUPABASE_URL.rstrip('/')}/auth/v1/health",
                headers={"apikey": apikey},
                timeout=3.0,
            )
            supa_reachable = r.status_code == 200
        except Exception:
            supa_reachable = False
    return {
        "status": "ok",
        "service": "PrivacyGuard Backend",
        "version": settings.APP_VERSION,
        "demo_mode": settings.PRIVACYGUARD_DEMO_MODE,
        "database_dialect": db_dialect,
        "supabase_configured": settings.supabase_configured,
        "supabase_project_ref": settings.SUPABASE_PROJECT_REF,
        "supabase_url": settings.NEXT_PUBLIC_SUPABASE_URL if settings.supabase_configured else None,
        "supabase_live_reachable": supa_reachable,
    }
