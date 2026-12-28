from typing import Any, Dict, List, Optional, Tuple
from sqlalchemy.orm import Session

from app.models.entities import PolicyEvaluation, PolicyVersion, PrivacyPolicy


ALLOWED_OPERATORS = {
    "equals",
    "not_equals",
    "in",
    "not_in",
    "contains",
    "gt",
    "lt",
    "is_present",
    "is_empty",
}


def validate_conditions_schema(conditions: Dict[str, Any]) -> Tuple[bool, str]:
    if not isinstance(conditions, dict):
        return False, "conditions_json must be an object"
    logic = str(conditions.get("logic", "AND")).upper()
    if logic not in {"AND", "OR"}:
        return False, "conditions_json.logic must be 'AND' or 'OR'"
    rules = conditions.get("rules")
    if not isinstance(rules, list) or len(rules) == 0:
        return False, "conditions_json.rules must be a non-empty list"
    for idx, rule in enumerate(rules):
        if not isinstance(rule, dict):
            return False, f"Rule {idx} must be an object"
        if not rule.get("field"):
            return False, f"Rule {idx} missing 'field'"
        op = rule.get("operator", "equals")
        if op not in ALLOWED_OPERATORS:
            return False, f"Rule {idx} uses unsupported operator '{op}'"
    return True, "valid"


def _evaluate_single_rule(rule: Dict[str, Any], ctx: Dict[str, Any]) -> Tuple[bool, str]:
    field = str(rule["field"])
    op = str(rule.get("operator", "equals"))
    expected = rule.get("value")
    actual = ctx.get(field)

    actual_str = "" if actual is None else str(actual).strip().lower()
    expected_str = "" if expected is None else str(expected).strip().lower()

    if op == "equals":
        matched = actual_str == expected_str
    elif op == "not_equals":
        matched = actual_str != expected_str
    elif op == "in":
        items = [str(x).strip().lower() for x in (expected if isinstance(expected, list) else [expected])]
        matched = actual_str in items
    elif op == "not_in":
        items = [str(x).strip().lower() for x in (expected if isinstance(expected, list) else [expected])]
        matched = actual_str not in items
    elif op == "contains":
        matched = expected_str in actual_str
    elif op == "gt":
        try:
            matched = float(actual or 0) > float(expected or 0)
        except (TypeError, ValueError):
            matched = False
    elif op == "lt":
        try:
            matched = float(actual or 0) < float(expected or 0)
        except (TypeError, ValueError):
            matched = False
    elif op == "is_present":
        matched = actual is not None and actual != "" and actual is not False
    elif op == "is_empty":
        matched = actual is None or actual == "" or actual is False
    else:
        matched = False

    desc = f"{field} {op} {expected!r} (actual={actual!r}) -> {'MATCH' if matched else 'NO_MATCH'}"
    return matched, desc


def evaluate_rule_ast(conditions: Dict[str, Any], context: Dict[str, Any]) -> Tuple[bool, List[str]]:
    logic = str(conditions.get("logic", "AND")).upper()
    rules = conditions.get("rules", [])
    traces: List[str] = []
    results: List[bool] = []
    for rule in rules:
        matched, desc = _evaluate_single_rule(rule, context)
        results.append(matched)
        traces.append(desc)

    if not results:
        return False, traces
    overall = all(results) if logic == "AND" else any(results)
    return overall, traces


def evaluate_policies(
    db: Session,
    organization_id: str,
    context: Dict[str, Any],
    policy_id: Optional[str] = None,
    actor_label: str = "policy-engine",
    persist: bool = True,
) -> Dict[str, Any]:
    query = db.query(PrivacyPolicy).filter(
        PrivacyPolicy.organization_id == organization_id,
        PrivacyPolicy.status == "ACTIVE",
    )
    if policy_id:
        query = db.query(PrivacyPolicy).filter(
            PrivacyPolicy.organization_id == organization_id,
            PrivacyPolicy.id == policy_id,
        )
    policies = query.order_by(PrivacyPolicy.created_at.asc()).all()

    matched_policies: List[Dict[str, Any]] = []
    decision_priority = {"DENY": 3, "REQUIRE_REVIEW": 2, "ALLOW": 1}
    final_decision = "ALLOW"
    winning_policy: Optional[PrivacyPolicy] = None
    winning_version: Optional[PolicyVersion] = None
    winning_explanation = "No restrictive privacy policies triggered; processing is permitted under baseline governance rules."

    for pol in policies:
        ver = (
            db.query(PolicyVersion)
            .filter(
                PolicyVersion.policy_id == pol.id,
                PolicyVersion.version_number == pol.current_version,
            )
            .first()
        )
        if not ver:
            continue
        matched, traces = evaluate_rule_ast(ver.conditions_json, context)
        if matched:
            matched_policies.append(
                {
                    "policy_id": pol.id,
                    "policy_code": pol.code,
                    "policy_name": pol.name,
                    "version": ver.version_number,
                    "effect": ver.effect,
                    "traces": traces,
                }
            )
            if decision_priority.get(ver.effect, 0) >= decision_priority.get(final_decision, 0):
                final_decision = ver.effect
                winning_policy = pol
                winning_version = ver
                winning_explanation = f"[{pol.code} v{ver.version_number}] {ver.explanation_template}"

    is_violation = final_decision == "DENY"

    evaluation_id = None
    if persist:
        ev = PolicyEvaluation(
            organization_id=organization_id,
            policy_id=winning_policy.id if winning_policy else None,
            policy_version=winning_version.version_number if winning_version else None,
            input_context_json=context,
            decision=final_decision,
            explanation=winning_explanation,
            matched_rule=winning_policy.name if winning_policy else "Baseline Governance Default",
            is_violation=is_violation,
            evaluated_by=actor_label,
        )
        db.add(ev)
        db.flush()
        evaluation_id = ev.id

    return {
        "evaluation_id": evaluation_id,
        "decision": final_decision,
        "explanation": winning_explanation,
        "matched_policies": matched_policies,
        "is_violation": is_violation,
        "evaluated_policies_count": len(policies),
    }
