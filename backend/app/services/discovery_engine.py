import csv
import io
import json
import re
from typing import Any, Dict, List, Optional, Tuple
from app.core.security import mask_value

# Configurable regex & field-name rules for deterministic PII discovery
REGEX_RULES: List[Tuple[str, str, re.Pattern, float, str]] = [
    ("Email", "Confidential", re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$"), 0.98, "Email address pattern"),
    ("Phone", "Confidential", re.compile(r"^\+?[\d\s\-()]{7,18}$"), 0.91, "Telephone number pattern"),
    ("IP Address", "Internal", re.compile(r"^(?:\d{1,3}\.){3}\d{1,3}$"), 0.95, "IPv4 network address"),
    ("Financial", "Restricted", re.compile(r"^(?:\d{4}[-\s]?){3}\d{4}$|^[A-Z]{2}\d{2}[A-Z0-9]{11,26}$"), 0.96, "Payment card or IBAN identifier"),
    ("Customer ID", "Internal", re.compile(r"^(?:CUST|USR|ORD|ACC|SUB)[-_]?\d{3,12}$", re.IGNORECASE), 0.92, "Customer/account identifier format"),
]

COLUMN_HINTS: List[Tuple[List[str], str, str, float]] = [
    (["email", "e_mail", "mail"], "Email", "Confidential", 0.96),
    (["phone", "mobile", "tel", "contact_no"], "Phone", "Confidential", 0.94),
    (["full_name", "customer_name", "first_name", "last_name", "name"], "Name", "Confidential", 0.90),
    (["customer_id", "customer_ref", "user_id", "account_id", "subject_id"], "Customer ID", "Internal", 0.91),
    (["address", "street", "postal", "zip", "city", "shipping"], "Address", "Confidential", 0.89),
    (["ip_address", "client_ip", "remote_addr", "ip"], "IP Address", "Internal", 0.95),
    (["card", "iban", "bank", "pan", "tax_id", "ssn", "aadhaar", "payment"], "Financial", "Restricted", 0.97),
    (["order_id", "order_ref", "invoice"], "Order Reference", "Internal", 0.87),
]

_presidio_analyzer = None
_presidio_status = "not_initialized"


def _get_presidio():
    global _presidio_analyzer, _presidio_status
    if _presidio_status != "not_initialized":
        return _presidio_analyzer
    try:
        from presidio_analyzer import AnalyzerEngine
        _presidio_analyzer = AnalyzerEngine()
        _presidio_status = "active"
    except Exception:
        _presidio_analyzer = None
        _presidio_status = "fallback_regex"
    return _presidio_analyzer


def classify_field_samples(field_name: str, samples: List[str]) -> Dict[str, Any]:
    col_lower = field_name.lower().strip()
    clean_samples = [str(s).strip() for s in samples if s is not None and str(s).strip() != ""]

    best_category = "General"
    best_sensitivity = "Internal"
    best_confidence = 0.45
    method = "HEURISTIC"

    # 1. Column-name rule matching
    for keywords, cat, sens, conf in COLUMN_HINTS:
        if any(kw in col_lower for kw in keywords):
            best_category = cat
            best_sensitivity = sens
            best_confidence = conf
            method = "CONFIGURABLE_RULE"
            break

    # 2. Value regex scoring
    for cat, sens, pattern, conf, _desc in REGEX_RULES:
        if clean_samples:
            hits = sum(1 for val in clean_samples[:20] if pattern.match(val))
            ratio = hits / min(len(clean_samples), 20)
            if ratio >= 0.5 and conf >= best_confidence:
                best_category = cat
                best_sensitivity = sens
                best_confidence = round(min(0.99, conf * (0.85 + 0.15 * ratio)), 2)
                method = "REGEX+RULE"

    # 3. Optional Microsoft Presidio NLP entity analysis
    analyzer = _get_presidio()
    presidio_used = False
    if analyzer and clean_samples:
        try:
            joined = " ; ".join(clean_samples[:5])
            results = analyzer.analyze(text=joined, language="en")
            if results:
                presidio_used = True
                top = max(results, key=lambda r: r.score)
                entity_map = {
                    "EMAIL_ADDRESS": ("Email", "Confidential"),
                    "PHONE_NUMBER": ("Phone", "Confidential"),
                    "PERSON": ("Name", "Confidential"),
                    "LOCATION": ("Address", "Confidential"),
                    "IP_ADDRESS": ("IP Address", "Internal"),
                    "CREDIT_CARD": ("Financial", "Restricted"),
                    "IBAN_CODE": ("Financial", "Restricted"),
                }
                if top.entity_type in entity_map and top.score > best_confidence:
                    best_category, best_sensitivity = entity_map[top.entity_type]
                    best_confidence = round(float(top.score), 2)
                    method = "PRESIDIO+REGEX"
        except Exception:
            presidio_used = False

    sample_preview = mask_value(clean_samples[0], best_category) if clean_samples else "[NO_SAMPLE]"
    is_pii = best_category in {"Email", "Phone", "Name", "Customer ID", "Address", "IP Address", "Financial"}

    return {
        "field_name": field_name,
        "data_category": best_category,
        "sensitivity_classification": best_sensitivity,
        "confidence_score": round(best_confidence, 2),
        "masked_sample": sample_preview,
        "is_personal_data": is_pii,
        "method": method,
        "presidio_active": presidio_used,
    }


def scan_csv_content(table_name: str, csv_text: str) -> Dict[str, Any]:
    reader = csv.DictReader(io.StringIO(csv_text))
    if not reader.fieldnames:
        return {"findings": [], "errors": ["CSV header row is missing or empty."], "rows_inspected": 0}
    columns: Dict[str, List[str]] = {col: [] for col in reader.fieldnames}
    row_count = 0
    for row in reader:
        row_count += 1
        if row_count <= 25:
            for col in reader.fieldnames:
                val = row.get(col)
                if val is not None:
                    columns[col].append(str(val))
    findings = []
    for col, vals in columns.items():
        res = classify_field_samples(col, vals)
        if res["is_personal_data"] or res["confidence_score"] >= 0.7:
            res["table_name"] = table_name
            findings.append(res)
    return {
        "findings": findings,
        "errors": [],
        "rows_inspected": row_count,
        "engine_used": "presidio+regex+rules" if any(f["presidio_active"] for f in findings) else "regex+configurable_rules",
    }


def scan_json_content(table_name: str, json_text: str) -> Dict[str, Any]:
    data = json.loads(json_text)
    if isinstance(data, dict):
        records = data.get("records") or data.get("data") or [data]
    elif isinstance(data, list):
        records = data
    else:
        return {"findings": [], "errors": ["JSON payload must be an object or array of objects."], "rows_inspected": 0}

    columns: Dict[str, List[str]] = {}
    for rec in records[:25]:
        if isinstance(rec, dict):
            for k, v in rec.items():
                columns.setdefault(str(k), []).append("" if v is None else str(v))
    findings = []
    for col, vals in columns.items():
        res = classify_field_samples(col, vals)
        if res["is_personal_data"] or res["confidence_score"] >= 0.7:
            res["table_name"] = table_name
            findings.append(res)
    return {
        "findings": findings,
        "errors": [],
        "rows_inspected": len(records),
        "engine_used": "presidio+regex+rules" if any(f["presidio_active"] for f in findings) else "regex+configurable_rules",
    }


SIMULATED_CONNECTOR_SCHEMAS: Dict[str, Dict[str, Dict[str, List[str]]]] = {
    "ShopSphere Customer DB": {
        "public": {
            "customers": {
                "customer_reference": ["CUST-10492", "CUST-10493"],
                "customer_name": ["Aarav Mehta", "Priya Nair"],
                "customer_email": ["aarav.mehta@example.net", "priya.nair@example.net"],
                "customer_phone": ["+91-98201-44210", "+91-98111-77234"],
                "billing_address": ["42 MG Road, Bengaluru 560001", "18 Marine Drive, Mumbai 400020"],
                "signup_ip": ["103.42.88.14", "49.36.112.90"],
            }
        }
    },
    "ShopSphere Order Management": {
        "public": {
            "orders": {
                "order_reference": ["ORD-889120", "ORD-889121"],
                "customer_reference": ["CUST-10492", "CUST-10493"],
                "shipping_address": ["42 MG Road, Bengaluru 560001", "18 Marine Drive, Mumbai 400020"],
                "payment_card_last4_token": ["4532-8812-1190-4412", "5412-9901-3312-7781"],
            }
        }
    },
    "ShopSphere Marketing App": {
        "marketing": {
            "campaign_subscribers": {
                "subscriber_email": ["aarav.mehta@example.net", "rohan.kapoor@example.net"],
                "customer_reference": ["CUST-10492", "CUST-10494"],
                "mobile_optin_phone": ["+91-98201-44210", "+91-99002-12004"],
            }
        }
    },
    "ShopSphere Support Desk": {
        "support": {
            "tickets": {
                "ticket_requester_email": ["aarav.mehta@example.net", "neha.sharma@example.net"],
                "requester_name": ["Aarav Mehta", "Neha Sharma"],
                "client_ip": ["103.42.88.14", "122.161.44.8"],
            }
        }
    },
    "ShopSphere Analytics Warehouse": {
        "analytics": {
            "user_events": {
                "user_id": ["CUST-10492", "CUST-10493"],
                "session_ip": ["103.42.88.14", "49.36.112.90"],
            }
        }
    },
}


def scan_authorized_source(source_name: str, approved_schemas: List[str], target_schemas: Optional[List[str]] = None) -> Dict[str, Any]:
    catalog = SIMULATED_CONNECTOR_SCHEMAS.get(source_name, {})
    requested = target_schemas or approved_schemas or list(catalog.keys())
    errors: List[str] = []
    findings: List[Dict[str, Any]] = []
    tables_scanned = 0
    schemas_scanned: List[str] = []

    for schema in requested:
        if schema not in approved_schemas:
            errors.append(f"Schema '{schema}' skipped: not in approved_schemas allowlist.")
            continue
        schemas_scanned.append(schema)
        tables = catalog.get(schema, {})
        for tbl_name, cols in tables.items():
            tables_scanned += 1
            for col_name, samples in cols.items():
                res = classify_field_samples(col_name, samples)
                res["table_name"] = f"{schema}.{tbl_name}"
                findings.append(res)

    return {
        "schemas_scanned": schemas_scanned,
        "tables_scanned": tables_scanned,
        "findings": findings,
        "errors": errors,
        "engine_used": "regex+configurable_rules" + ("+presidio" if any(f["presidio_active"] for f in findings) else ""),
    }
