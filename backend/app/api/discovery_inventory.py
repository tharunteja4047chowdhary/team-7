import csv
import io
from typing import List, Optional
from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.rbac import AuthContext, require_permission
from app.models.entities import DataAsset, DataClassification, DataSource, DiscoveryScan, utcnow
from app.services.audit_service import record_audit_event
from app.services.discovery_engine import scan_authorized_source, scan_csv_content, scan_json_content

router = APIRouter(prefix="/api", tags=["Discovery & Inventory"])


class RunScanRequest(BaseModel):
    data_source_id: str
    target_schemas: Optional[List[str]] = None


class ApproveScanRequest(BaseModel):
    selected_fields: Optional[List[str]] = None


class ReclassifyAssetRequest(BaseModel):
    data_category: str
    sensitivity_classification: str
    processing_purpose: Optional[str] = None
    data_owner: Optional[str] = None
    retention_policy_name: Optional[str] = None
    legal_basis: Optional[str] = None
    rationale: str = "Manual privacy officer classification review"


@router.get("/discovery/scans")
def list_scans(ctx: AuthContext = Depends(require_permission("discovery:read")), db: Session = Depends(get_db)):
    scans = (
        db.query(DiscoveryScan, DataSource)
        .join(DataSource, DiscoveryScan.data_source_id == DataSource.id)
        .filter(DiscoveryScan.organization_id == ctx.organization.id)
        .order_by(DiscoveryScan.created_at.desc())
        .all()
    )
    return [
        {
            "id": s.id,
            "data_source_id": s.data_source_id,
            "source_name": ds.name,
            "connector_type": ds.connector_type,
            "status": s.status,
            "approved_for_inventory": s.approved_for_inventory,
            "schemas_scanned": s.schemas_scanned,
            "tables_scanned": s.tables_scanned,
            "fields_discovered": s.fields_discovered,
            "findings": s.findings_json,
            "errors": s.errors_json,
            "engine_used": s.engine_used,
            "created_at": s.created_at,
        }
        for s, ds in scans
    ]


@router.post("/discovery/scan")
def run_discovery_scan(
    payload: RunScanRequest,
    ctx: AuthContext = Depends(require_permission("discovery:scan")),
    db: Session = Depends(get_db),
):
    ds = (
        db.query(DataSource)
        .filter(DataSource.id == payload.data_source_id, DataSource.organization_id == ctx.organization.id)
        .first()
    )
    if not ds:
        raise HTTPException(status_code=404, detail="Data source not found.")
    if not ds.scan_authorized:
        raise HTTPException(
            status_code=403,
            detail="Explicit scan authorization is required before scanning this connected system.",
        )

    result = scan_authorized_source(ds.name, ds.approved_schemas or ["public"], payload.target_schemas)
    status_str = "PARTIAL" if result["errors"] and result["findings"] else ("FAILED" if result["errors"] and not result["findings"] else "COMPLETED")

    scan = DiscoveryScan(
        organization_id=ctx.organization.id,
        data_source_id=ds.id,
        initiated_by=ctx.user.id,
        status=status_str,
        approved_for_inventory=False,
        schemas_scanned=result["schemas_scanned"],
        tables_scanned=result["tables_scanned"],
        fields_discovered=len(result["findings"]),
        findings_json=result["findings"],
        errors_json=result["errors"],
        engine_used=result["engine_used"],
    )
    db.add(scan)
    ds.last_sync_at = utcnow()
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="DISCOVERY_SCAN_EXECUTED",
        resource_type="DataSource",
        resource_reference=ds.name,
        metadata={"fields_discovered": len(result["findings"]), "schemas": result["schemas_scanned"]},
    )
    db.commit()
    return {
        "scan_id": scan.id,
        "status": scan.status,
        "fields_discovered": scan.fields_discovered,
        "findings": scan.findings_json,
        "errors": scan.errors_json,
        "engine_used": scan.engine_used,
    }


@router.post("/discovery/upload")
async def upload_and_scan_file(
    file: UploadFile = File(...),
    source_name: str = Form("Uploaded Dataset"),
    ctx: AuthContext = Depends(require_permission("discovery:scan")),
    db: Session = Depends(get_db),
):
    filename = (file.filename or "upload.csv").lower()
    if not (filename.endswith(".csv") or filename.endswith(".json")):
        raise HTTPException(status_code=400, detail="Only .csv and .json files are allowed for discovery scanning.")
    raw_bytes = await file.read()
    if len(raw_bytes) > 2 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Uploaded file exceeds 2 MB safety limit.")

    content = raw_bytes.decode("utf-8", errors="replace")
    ds = (
        db.query(DataSource)
        .filter(DataSource.organization_id == ctx.organization.id, DataSource.name == source_name)
        .first()
    )
    if not ds:
        ds = DataSource(
            organization_id=ctx.organization.id,
            name=source_name,
            category="File Upload",
            connector_type="CSV" if filename.endswith(".csv") else "JSON",
            host_or_endpoint=filename,
            approved_schemas=["upload"],
            scan_authorized=True,
            is_simulated=False,
            supports_automated_deletion=False,
            health_status="HEALTHY",
            last_sync_at=utcnow(),
        )
        db.add(ds)
        db.flush()

    table_label = filename.rsplit(".", 1)[0]
    res = scan_csv_content(table_label, content) if filename.endswith(".csv") else scan_json_content(table_label, content)

    scan = DiscoveryScan(
        organization_id=ctx.organization.id,
        data_source_id=ds.id,
        initiated_by=ctx.user.id,
        status="COMPLETED" if not res["errors"] else "FAILED",
        approved_for_inventory=False,
        schemas_scanned=["upload"],
        tables_scanned=1,
        fields_discovered=len(res["findings"]),
        findings_json=res["findings"],
        errors_json=res["errors"],
        engine_used=res.get("engine_used", "regex+configurable_rules"),
    )
    db.add(scan)
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="FILE_DISCOVERY_SCAN",
        resource_type="DiscoveryScan",
        resource_reference=filename,
        metadata={"fields_discovered": len(res["findings"]), "rows_inspected": res.get("rows_inspected", 0)},
    )
    db.commit()
    return {
        "scan_id": scan.id,
        "source_name": ds.name,
        "fields_discovered": scan.fields_discovered,
        "findings": scan.findings_json,
        "errors": scan.errors_json,
        "engine_used": scan.engine_used,
    }


@router.post("/discovery/scans/{scan_id}/approve")
def approve_discovery_scan(
    scan_id: str,
    payload: ApproveScanRequest,
    ctx: AuthContext = Depends(require_permission("discovery:approve")),
    db: Session = Depends(get_db),
):
    scan = (
        db.query(DiscoveryScan)
        .filter(DiscoveryScan.id == scan_id, DiscoveryScan.organization_id == ctx.organization.id)
        .first()
    )
    if not scan:
        raise HTTPException(status_code=404, detail="Discovery scan not found.")
    ds = db.query(DataSource).filter(DataSource.id == scan.data_source_id).first()
    selected = set(payload.selected_fields) if payload.selected_fields else None

    added = 0
    for f in scan.findings_json or []:
        if selected and f["field_name"] not in selected:
            continue
        tbl = f.get("table_name", "public.unknown")
        existing = (
            db.query(DataAsset)
            .filter(
                DataAsset.organization_id == ctx.organization.id,
                DataAsset.source_system == ds.name,
                DataAsset.table_name == tbl,
                DataAsset.field_name == f["field_name"],
            )
            .first()
        )
        if existing:
            existing.data_category = f["data_category"]
            existing.sensitivity_classification = f["sensitivity_classification"]
            existing.confidence_score = f["confidence_score"]
            existing.masked_sample = f["masked_sample"]
            existing.last_scan_at = utcnow()
            existing.review_status = "APPROVED"
        else:
            count = db.query(DataAsset).filter(DataAsset.organization_id == ctx.organization.id).count()
            asset = DataAsset(
                organization_id=ctx.organization.id,
                data_source_id=ds.id,
                asset_code=f"AST-{count + 1:03d}",
                asset_name=f"{f['field_name'].replace('_', ' ').title()}",
                source_system=ds.name,
                database_or_app=ds.connector_type.lower(),
                table_name=tbl,
                field_name=f["field_name"],
                data_category=f["data_category"],
                sensitivity_classification=f["sensitivity_classification"],
                processing_purpose="Pending Purpose Mapping",
                data_owner=ctx.user.full_name,
                masked_sample=f["masked_sample"],
                confidence_score=f["confidence_score"],
                review_status="APPROVED",
                history_json=[{"timestamp": utcnow().isoformat(), "event": "APPROVED_FROM_DISCOVERY", "actor": ctx.user.email}],
            )
            db.add(asset)
            added += 1

    scan.approved_for_inventory = True
    scan.approved_by = ctx.user.id
    scan.approved_at = utcnow()
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="DISCOVERY_RESULTS_APPROVED",
        resource_type="DiscoveryScan",
        resource_reference=scan.id,
        metadata={"assets_added": added},
    )
    db.commit()
    return {"status": "approved", "assets_added": added}


@router.get("/inventory/assets")
def list_inventory_assets(
    search: Optional[str] = None,
    category: Optional[str] = None,
    sensitivity: Optional[str] = None,
    ctx: AuthContext = Depends(require_permission("inventory:read")),
    db: Session = Depends(get_db),
):
    q = db.query(DataAsset).filter(DataAsset.organization_id == ctx.organization.id)
    if category and category != "ALL":
        q = q.filter(DataAsset.data_category == category)
    if sensitivity and sensitivity != "ALL":
        q = q.filter(DataAsset.sensitivity_classification == sensitivity)
    assets = q.order_by(DataAsset.asset_code.asc()).all()
    if search:
        s = search.lower()
        assets = [
            a for a in assets
            if s in a.asset_name.lower() or s in a.field_name.lower() or s in a.source_system.lower() or s in a.table_name.lower()
        ]
    return [
        {
            "id": a.id,
            "asset_code": a.asset_code,
            "asset_name": a.asset_name,
            "organization_id": a.organization_id,
            "source_system": a.source_system,
            "database_or_app": a.database_or_app,
            "table_name": a.table_name,
            "field_name": a.field_name,
            "data_category": a.data_category,
            "sensitivity_classification": a.sensitivity_classification,
            "processing_purpose": a.processing_purpose,
            "legal_basis": a.legal_basis,
            "data_owner": a.data_owner,
            "retention_policy_name": a.retention_policy_name,
            "masked_sample": a.masked_sample,
            "confidence_score": a.confidence_score,
            "review_status": a.review_status,
            "discovered_at": a.discovered_at,
            "last_scan_at": a.last_scan_at,
            "history": a.history_json or [],
        }
        for a in assets
    ]


@router.put("/inventory/assets/{asset_id}")
def update_inventory_asset(
    asset_id: str,
    payload: ReclassifyAssetRequest,
    ctx: AuthContext = Depends(require_permission("inventory:write")),
    db: Session = Depends(get_db),
):
    asset = (
        db.query(DataAsset)
        .filter(DataAsset.id == asset_id, DataAsset.organization_id == ctx.organization.id)
        .first()
    )
    if not asset:
        raise HTTPException(status_code=404, detail="Data asset not found.")

    prev_cat = asset.data_category
    prev_sens = asset.sensitivity_classification
    asset.data_category = payload.data_category
    asset.sensitivity_classification = payload.sensitivity_classification
    if payload.processing_purpose is not None:
        asset.processing_purpose = payload.processing_purpose
    if payload.data_owner is not None:
        asset.data_owner = payload.data_owner
    if payload.retention_policy_name is not None:
        asset.retention_policy_name = payload.retention_policy_name
    if payload.legal_basis is not None:
        asset.legal_basis = payload.legal_basis
    asset.confidence_score = 1.0

    hist = list(asset.history_json or [])
    hist.append({
        "timestamp": utcnow().isoformat(),
        "event": "MANUAL_RECLASSIFICATION",
        "actor": ctx.user.email,
        "from": f"{prev_cat}/{prev_sens}",
        "to": f"{payload.data_category}/{payload.sensitivity_classification}",
        "rationale": payload.rationale,
    })
    asset.history_json = hist

    db.add(
        DataClassification(
            organization_id=ctx.organization.id,
            data_asset_id=asset.id,
            previous_category=prev_cat,
            new_category=payload.data_category,
            previous_sensitivity=prev_sens,
            new_sensitivity=payload.sensitivity_classification,
            confidence_score=1.0,
            method="MANUAL",
            classified_by=ctx.user.id,
            rationale=payload.rationale,
        )
    )
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="DATA_ASSET_RECLASSIFIED",
        resource_type="DataAsset",
        resource_reference=asset.asset_code,
        metadata={"new_category": payload.data_category, "new_sensitivity": payload.sensitivity_classification},
    )
    db.commit()
    return {"status": "updated", "id": asset.id}


@router.get("/inventory/export")
def export_inventory_csv(
    ctx: AuthContext = Depends(require_permission("inventory:export")),
    db: Session = Depends(get_db),
):
    assets = (
        db.query(DataAsset)
        .filter(DataAsset.organization_id == ctx.organization.id)
        .order_by(DataAsset.asset_code.asc())
        .all()
    )
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Asset Code", "Asset Name", "Source System", "Table", "Field", "Category", "Sensitivity", "Purpose", "Legal Basis", "Owner", "Retention Policy", "Masked Sample"])
    for a in assets:
        writer.writerow([
            a.asset_code, a.asset_name, a.source_system, a.table_name, a.field_name,
            a.data_category, a.sensitivity_classification, a.processing_purpose,
            a.legal_basis, a.data_owner, a.retention_policy_name, a.masked_sample,
        ])
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="DATA_INVENTORY_EXPORTED",
        resource_type="DataAsset",
        resource_reference="csv_export",
        metadata={"rows": len(assets)},
    )
    db.commit()
    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=privacyguard-data-inventory.csv"},
    )
