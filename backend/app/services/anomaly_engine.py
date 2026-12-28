from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
import numpy as np
from sklearn.ensemble import IsolationForest
from sqlalchemy.orm import Session

from app.models.entities import AccessEvent, SecurityAlert
from app.services.notification_service import create_notification

# Baseline synthetic access feature vectors: [records_accessed, is_denied, is_privileged_action, hour_utc]
_BASELINE_NORMAL = np.array([
    [1, 0, 0, 10],
    [5, 0, 0, 11],
    [12, 0, 0, 14],
    [3, 0, 0, 9],
    [20, 0, 0, 16],
    [2, 0, 0, 13],
    [8, 0, 0, 15],
    [15, 0, 0, 12],
    [1, 0, 0, 17],
    [25, 0, 0, 10],
    [4, 0, 0, 11],
    [6, 0, 0, 14],
], dtype=float)

_iso_model = IsolationForest(contamination=0.1, random_state=42)
_iso_model.fit(_BASELINE_NORMAL)


def evaluate_access_event(
    db: Session,
    organization_id: str,
    actor_identity: str,
    actor_type: str,
    resource_name: str,
    action: str,
    records_accessed: int = 1,
    outcome: str = "ALLOWED",
    source_ip: str = "10.24.8.15",
) -> Dict[str, Any]:
    flags: List[str] = []
    reasons: List[str] = []
    severity = "LOW"
    event_type = "NORMAL_ACCESS"

    is_denied = 1 if outcome.upper() == "DENIED" else 0
    is_priv = 1 if action.upper() in {"PERMISSION_CHANGE", "POLICY_OVERRIDE", "BULK_EXPORT"} else 0
    hour = datetime.now(timezone.utc).hour

    # Rule-based explainable checks
    if records_accessed >= 500 or action.upper() == "BULK_EXPORT":
        flags.append("UNUSUAL_BULK_ACCESS")
        reasons.append(f"High-volume access ({records_accessed} records) via {action} on {resource_name}.")
        severity = "HIGH" if records_accessed < 5000 else "CRITICAL"
        event_type = "UNUSUAL_BULK_DATA_ACCESS"

    if action.upper() in {"PERMISSION_CHANGE", "POLICY_OVERRIDE"}:
        flags.append("UNEXPECTED_PRIVILEGED_CHANGE")
        reasons.append(f"Privileged configuration operation ({action}) targeting {resource_name}.")
        severity = "HIGH" if severity == "LOW" else severity
        event_type = "UNEXPECTED_PERMISSION_CHANGE"

    recent_denials = (
        db.query(AccessEvent)
        .filter(
            AccessEvent.organization_id == organization_id,
            AccessEvent.actor_identity == actor_identity,
            AccessEvent.outcome == "DENIED",
        )
        .count()
    )
    if is_denied and recent_denials >= 2:
        flags.append("REPEATED_DENIED_ACCESS")
        reasons.append(f"Actor has {recent_denials + 1} denied access attempts across organizational resources.")
        severity = "HIGH"
        event_type = "REPEATED_DENIED_ACCESS"

    if action.upper() == "LOGIN_FAILED" and recent_denials >= 2:
        flags.append("REPEATED_FAILED_AUTH")
        reasons.append("Multiple failed authentication attempts observed for identity.")
        severity = "HIGH"
        event_type = "REPEATED_FAILED_AUTHENTICATION"

    # Scikit-learn IsolationForest scoring
    sample = np.array([[float(records_accessed), float(is_denied), float(is_priv), float(hour)]])
    raw_score = float(_iso_model.decision_function(sample)[0])
    pred = int(_iso_model.predict(sample)[0])
    # Convert decision score into intuitive 0..1 risk score
    anomaly_score = round(min(0.99, max(0.05, 0.5 - raw_score)), 2)

    if pred == -1 and not flags:
        flags.append("ML_ANOMALY_DEVIATION")
        reasons.append(
            f"Access profile deviates from historical baseline (IsolationForest score={anomaly_score}). "
            "Requires analyst review; anomaly alone does not confirm malicious intent."
        )
        severity = "MEDIUM"
        event_type = "STATISTICAL_ACCESS_ANOMALY"

    access_event = AccessEvent(
        organization_id=organization_id,
        actor_identity=actor_identity,
        actor_type=actor_type,
        resource_name=resource_name,
        action=action.upper(),
        records_accessed=records_accessed,
        outcome=outcome.upper(),
        source_ip=source_ip,
        anomaly_score=anomaly_score,
        rule_flags=flags,
    )
    db.add(access_event)
    db.flush()

    created_alert: Optional[SecurityAlert] = None
    if flags:
        created_alert = SecurityAlert(
            organization_id=organization_id,
            access_event_id=access_event.id,
            severity=severity,
            event_type=event_type,
            actor_identity=actor_identity,
            related_resource=resource_name,
            detection_reason=" ".join(reasons),
            detection_engine="RULE+ISOLATION_FOREST",
            recommended_investigation=(
                f"Verify business justification with {actor_identity}, inspect recent RBAC scope changes, "
                "and confirm whether access aligns with an approved ticket or data export request."
            ),
            investigation_status="OPEN",
            analyst_notes=[],
        )
        db.add(created_alert)
        db.flush()
        create_notification(
            db,
            organization_id=organization_id,
            category="SECURITY_ALERT",
            severity="CRITICAL" if severity == "CRITICAL" else "WARNING",
            title=f"Suspicious Access Indicator: {event_type}",
            message=f"{actor_identity} triggered {event_type} on {resource_name}. Review required.",
            action_url="/security",
        )

    return {
        "access_event": access_event,
        "alert": created_alert,
        "anomaly_score": anomaly_score,
        "flags": flags,
    }
