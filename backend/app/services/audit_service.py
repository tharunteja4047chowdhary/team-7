import hashlib
import json
from typing import Any, Dict, Optional
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.entities import AuditEvent, utcnow


def _compute_event_hash(
    organization_id: str,
    sequence_number: int,
    actor_id: Optional[str],
    actor_email: str,
    action: str,
    resource_type: str,
    resource_reference: str,
    outcome: str,
    metadata_json: Dict[str, Any],
    previous_event_hash: str,
    created_at_iso: str,
) -> str:
    payload = {
        "organization_id": organization_id,
        "sequence_number": sequence_number,
        "actor_id": actor_id or "",
        "actor_email": actor_email,
        "action": action,
        "resource_type": resource_type,
        "resource_reference": resource_reference,
        "outcome": outcome,
        "metadata": metadata_json,
        "previous_event_hash": previous_event_hash,
        "created_at": created_at_iso,
    }
    serialized = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def record_audit_event(
    db: Session,
    organization_id: str,
    actor_id: Optional[str],
    actor_email: str,
    action: str,
    resource_type: str,
    resource_reference: str,
    outcome: str = "SUCCESS",
    metadata: Optional[Dict[str, Any]] = None,
) -> AuditEvent:
    latest = (
        db.query(AuditEvent)
        .filter(AuditEvent.organization_id == organization_id)
        .order_by(AuditEvent.sequence_number.desc())
        .first()
    )
    next_seq = (latest.sequence_number + 1) if latest else 1
    prev_hash = latest.current_event_hash if latest else ("0" * 64)
    ts = utcnow().replace(microsecond=0)
    ts_iso = ts.isoformat()
    meta = metadata or {}

    current_hash = _compute_event_hash(
        organization_id=organization_id,
        sequence_number=next_seq,
        actor_id=actor_id,
        actor_email=actor_email,
        action=action,
        resource_type=resource_type,
        resource_reference=resource_reference,
        outcome=outcome,
        metadata_json=meta,
        previous_event_hash=prev_hash,
        created_at_iso=ts_iso,
    )

    event = AuditEvent(
        organization_id=organization_id,
        sequence_number=next_seq,
        actor_id=actor_id,
        actor_email=actor_email,
        action=action,
        resource_type=resource_type,
        resource_reference=resource_reference,
        outcome=outcome,
        metadata_json=meta,
        previous_event_hash=prev_hash,
        current_event_hash=current_hash,
        created_at=ts,
    )
    db.add(event)
    db.flush()
    return event


def verify_audit_chain(db: Session, organization_id: str) -> Dict[str, Any]:
    events = (
        db.query(AuditEvent)
        .filter(AuditEvent.organization_id == organization_id)
        .order_by(AuditEvent.sequence_number.asc())
        .all()
    )
    broken = []
    expected_prev = "0" * 64
    for idx, ev in enumerate(events, start=1):
        if ev.sequence_number != idx:
            broken.append({"event_id": ev.id, "reason": f"Sequence gap at {ev.sequence_number}, expected {idx}"})
        if ev.previous_event_hash != expected_prev:
            broken.append({"event_id": ev.id, "reason": "previous_event_hash mismatch"})
        ts_iso = ev.created_at.replace(microsecond=0, tzinfo=ev.created_at.tzinfo or None).isoformat()
        if "+" not in ts_iso and "Z" not in ts_iso:
            ts_iso = ts_iso + "+00:00"
        recomputed = _compute_event_hash(
            organization_id=ev.organization_id,
            sequence_number=ev.sequence_number,
            actor_id=ev.actor_id,
            actor_email=ev.actor_email,
            action=ev.action,
            resource_type=ev.resource_type,
            resource_reference=ev.resource_reference,
            outcome=ev.outcome,
            metadata_json=ev.metadata_json or {},
            previous_event_hash=ev.previous_event_hash,
            created_at_iso=ts_iso,
        )
        if recomputed != ev.current_event_hash:
            broken.append({"event_id": ev.id, "reason": "current_event_hash mismatch"})
        expected_prev = ev.current_event_hash

    return {
        "verified": len(broken) == 0,
        "checked_events": len(events),
        "broken_links": broken,
        "integrity_note": (
            "Hash-chain verification provides application-level tamper evidence across sequential audit records. "
            "It complements, rather than replaces, privileged infrastructure controls such as WORM storage and DB permissions."
        ),
    }
