"""Deterministic claims calculation engine using integer paise."""

from __future__ import annotations

from decimal import ROUND_HALF_UP
from typing import Any

from backend.services.money import apply_bp


def _compute_single_insurer(
    eligible_paise: int,
    policy: dict[str, Any],
    steps: list[str],
    label: str,
) -> dict[str, int]:
    """Compute liability and payment for one insurer on eligible_paise."""
    rem_ded = policy["remaining_deductible_paise"]
    insurer_bp = policy["coinsurance"]["insurer_pct_bp"]
    copay_paise = policy.get("copay_paise", 0)
    rem_limit = policy["remaining_limit_paise"]
    rounding = policy.get("rounding_mode", ROUND_HALF_UP)

    ded_applied = min(rem_ded, eligible_paise)
    post_ded = eligible_paise - ded_applied
    steps.append(f"{label}: deductible applied = {ded_applied} paise, post_ded = {post_ded} paise")

    insurer_share = apply_bp(post_ded, insurer_bp, rounding=rounding)
    after_copay = max(0, insurer_share - copay_paise)
    liability = after_copay
    payment = min(liability, rem_limit)
    steps.append(
        f"{label}: coinsurance ({insurer_bp} bp) = {insurer_share} paise, "
        f"after copay ({copay_paise}) = {liability} paise, payment (capped at limit {rem_limit}) = {payment} paise"
    )

    return {
        "deductible_applied_paise": ded_applied,
        "coinsurance_insurer_paise": insurer_share,
        "copay_paise": copay_paise,
        "liability_paise": liability,
        "payment_paise": payment,
        "limit_remaining_after_paise": rem_limit - payment,
    }


def calculate_claim(
    claim_id: str,
    billed_paise: int,
    primary_policy: dict[str, Any],
    secondary_policy: dict[str, Any],
    excluded_paise: int = 0,
    required_cpts: list[str] | None = None,
) -> dict[str, Any]:
    """Compute primary, secondary, and patient responsibility deterministically."""
    missing: list[str] = []
    for cpt in required_cpts or []:
        cov = primary_policy.get("treatment_coverage", {}).get(cpt, {})
        if cov.get("covered") is not True:
            missing.append(f"primary_coverage:{cpt}")
        if secondary_policy.get("treatment_coverage", {}).get(cpt, {}).get("covered") is not True:
            missing.append(f"secondary_coverage:{cpt}")

    if missing:
        return {
            "claim_id": claim_id,
            "currency": "INR",
            "money_unit": "paise",
            "billed_paise": billed_paise,
            "status": "cannot_determine",
            "missing_fields": missing,
            "invariants_passed": True,
        }

    steps: list[str] = []
    eligible_paise = max(0, billed_paise - excluded_paise)
    steps.append(f"billed = {billed_paise} paise, excluded = {excluded_paise} paise, eligible = {eligible_paise} paise")

    prim = _compute_single_insurer(eligible_paise, primary_policy, steps, "primary")
    remaining_eligible = max(0, eligible_paise - prim["payment_paise"])
    steps.append(f"remaining_eligible_after_primary = {remaining_eligible} paise")

    sec_method = (
        secondary_policy.get("cob_rules", {})
        .get("secondary_contribution", {})
        .get("method", "standard_on_remaining_balance")
    )
    if sec_method == "no_secondary_benefit":
        sec_payment = 0
        sec_liability = 0
        steps.append("secondary: method = no_secondary_benefit -> payment = 0 paise")
    else:
        sec_raw = _compute_single_insurer(remaining_eligible, secondary_policy, steps, "secondary")
        sec_liability = sec_raw["liability_paise"]
        sec_payment = min(sec_raw["payment_paise"], remaining_eligible)

    patient_resp = billed_paise - prim["payment_paise"] - sec_payment
    invariants_ok = (
        prim["payment_paise"] >= 0
        and sec_payment >= 0
        and patient_resp >= 0
        and (prim["payment_paise"] + sec_payment) <= eligible_paise <= billed_paise
        and (prim["payment_paise"] + sec_payment + patient_resp) == billed_paise
    )

    return {
        "claim_id": claim_id,
        "currency": "INR",
        "money_unit": "paise",
        "policy_config_versions": {
            "primary": primary_policy.get("config_version", "unknown"),
            "secondary": secondary_policy.get("config_version", "unknown"),
        },
        "rounding_mode": "ROUND_HALF_UP",
        "billed_paise": billed_paise,
        "excluded_paise": excluded_paise,
        "eligible_paise": eligible_paise,
        "primary": {
            "insurer": primary_policy["insurer"],
            **prim,
        },
        "remaining_eligible_after_primary_paise": remaining_eligible,
        "secondary": {
            "insurer": secondary_policy["insurer"],
            "method": sec_method,
            "liability_paise": sec_liability,
            "payment_paise": sec_payment,
        },
        "patient_responsibility_paise": patient_resp,
        "status": "estimated",
        "invariants_passed": invariants_ok,
        "steps": steps,
    }
