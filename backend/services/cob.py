"""Deterministic Coordination of Benefits (COB) rule evaluator."""

from __future__ import annotations

from typing import Any


def _get_patient_role(policy: dict[str, Any], patient_name: str) -> str | None:
    """Return 'policyholder', 'dependent', or None for patient_name in policy."""
    if "verified_role" in policy:
        return policy["verified_role"]
    holder = policy.get("primary_policyholder", {}).get("name", "")
    if holder.lower() == patient_name.lower():
        return "policyholder"
    for dep in policy.get("dependents", []):
        if dep.get("name", "").lower() == patient_name.lower():
            return "dependent"
    return None


def evaluate_cob_rules(
    patient_name: str,
    policy_a: dict[str, Any],
    policy_b: dict[str, Any],
) -> dict[str, Any]:
    """Determine primary and secondary insurer from configured COB rules."""
    role_a = _get_patient_role(policy_a, patient_name)
    role_b = _get_patient_role(policy_b, patient_name)

    if role_a is None or role_b is None:
        return {
            "patient": patient_name,
            "primary": None,
            "secondary": None,
            "rationale": "Patient not covered under both policies.",
            "conflicts": ["MISSING_COVERAGE"],
            "status": "cannot_determine",
            "requires_human_review": True,
        }

    primary_candidates: list[tuple[dict[str, Any], str]] = []
    for pol, role in ((policy_a, role_a), (policy_b, role_b)):
        rules = pol.get("cob_rules", {}).get("ordering_rules", [])
        for rule in sorted(rules, key=lambda r: r.get("priority", 999)):
            cond = rule.get("condition", {})
            if cond.get("patient_role_in_plan") == role and rule.get("result") == "this_plan_is_primary":
                primary_candidates.append((pol, rule.get("rule_id", "UNKNOWN")))
                break

    if len(primary_candidates) == 1:
        prim_pol, rule_id = primary_candidates[0]
        sec_pol = policy_b if prim_pol is policy_a else policy_a
        return {
            "patient": patient_name,
            "primary": {
                "insurer": prim_pol["insurer"],
                "plan": prim_pol["plan"],
                "basis": "mock_config",
                "rule_id": rule_id,
            },
            "secondary": {
                "insurer": sec_pol["insurer"],
                "plan": sec_pol["plan"],
                "basis": "mock_config",
                "rule_id": rule_id,
            },
            "rationale": f"Configured rule {rule_id} (fictional): the plan matching the configured patient-role condition is primary.",
            "conflicts": [],
            "status": "determined",
            "requires_human_review": False,
        }

    return {
        "patient": patient_name,
        "primary": None,
        "secondary": None,
        "rationale": "COB rules conflicting or incomplete; human review required.",
        "conflicts": ["COB_CONFLICT" if len(primary_candidates) > 1 else "COB_INCOMPLETE"],
        "status": "conflict",
        "requires_human_review": True,
    }
