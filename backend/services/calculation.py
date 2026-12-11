"""Deterministic coordination of benefits for configured fictional policies."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP
from typing import Any

from backend.services.money import apply_bp


CALCULATION_ORDER = ["exclusions", "sublimits", "deductible", "coinsurance", "copay", "limits"]


@dataclass(frozen=True)
class ClaimLine:
    line_id: str
    cpt: str
    billed_paise: int


def undetermined(claim_id: str, billed_paise: int | None, missing: list[str], *, valid: bool = True) -> dict:
    return {
        "claim_id": claim_id, "currency": "INR", "money_unit": "paise",
        "billed_paise": billed_paise, "status": "cannot_determine",
        "missing_fields": missing, "invariants_passed": valid,
    }


def _nonnegative(value: Any) -> bool:
    return type(value) is int and value >= 0


def _policy_errors(policy: dict, role: str) -> list[str]:
    if (policy.get("currency"), policy.get("money_unit"), policy.get("rounding_mode")) != (
        "INR", "paise", ROUND_HALF_UP
    ) or policy.get("calculation_order") != CALCULATION_ORDER:
        return [f"{role}_calculation_terms"]
    balances = [policy.get(key) for key in (
        "remaining_deductible_paise", "remaining_limit_paise", "copay_paise"
    )]
    bp = policy.get("coinsurance", {}).get("insurer_pct_bp")
    if not all(map(_nonnegative, balances)) or not _nonnegative(bp) or bp > 10_000:
        return [f"{role}_benefits"]
    if not policy.get("insurer") or not isinstance(policy.get("treatment_coverage"), dict):
        return [f"{role}_policy"]
    if policy.get("exclusions") != []:
        return [f"{role}_unsupported_exclusion_rules"]
    return []


def _secondary_method(policy: dict) -> str | None:
    rules = policy.get("cob_rules", {})
    contribution = rules.get("secondary_contribution", {})
    method = contribution.get("method")
    if method == "no_secondary_benefit":
        return method
    if method in {"standard_lesser_of", "standard_on_remaining_balance"} and (
        all(contribution.get(term) is True for term in (
            "applies_own_deductible", "applies_own_coinsurance", "applies_own_copay"
        ))
        and contribution.get("cap") == "min(own_benefit, remaining_eligible_after_primary)"
        and rules.get("restrictions", {}).get("secondary_excludes_copay_already_paid_by_member") is False
    ):
        return method
    return None


def _allocate(amount: int, weights: dict[str, int]) -> dict[str, int]:
    """Largest remainders, using stable line IDs to break ties."""
    total = sum(weights.values())
    if total == 0:
        return dict.fromkeys(weights, 0)
    shares = {key: divmod(amount * weight, total) for key, weight in weights.items()}
    allocated = {key: share for key, (share, _) in shares.items()}
    remainder = amount - sum(allocated.values())
    for key in sorted(shares, key=lambda key: (-shares[key][1], key))[:remainder]:
        allocated[key] += 1
    return allocated


def _allowed_charges(lines: list[ClaimLine], policy: dict, role: str) -> tuple[dict[str, int], list[str]]:
    by_cpt: dict[str, dict[str, int]] = {}
    for line in lines:
        by_cpt.setdefault(line.cpt, {})[line.line_id] = line.billed_paise
    allowed = {}
    missing = []
    for cpt, charges in by_cpt.items():
        coverage = policy["treatment_coverage"].get(cpt, {})
        covered = coverage.get("covered")
        sublimit = coverage.get("sublimit_paise")
        if covered is False:
            allowed.update(dict.fromkeys(charges, 0))
        elif covered is not True:
            missing.append(f"{role}_coverage:{cpt}")
        elif sublimit is not None and not _nonnegative(sublimit):
            missing.append(f"{role}_sublimit:{cpt}")
        else:
            billed = sum(charges.values())
            allowed.update(_allocate(min(billed, sublimit) if sublimit is not None else billed, charges))
    return allowed, missing


def _pay(eligible: int, policy: dict) -> dict:
    deductible = min(policy["remaining_deductible_paise"], eligible)
    insurer_share = apply_bp(eligible - deductible, policy["coinsurance"]["insurer_pct_bp"])
    copay = min(policy["copay_paise"], insurer_share)
    liability = insurer_share - copay
    payment = min(liability, policy["remaining_limit_paise"])
    return {
        "insurer": policy["insurer"], "eligible_paise": eligible,
        "deductible_applied_paise": deductible,
        "deductible_remaining_after_paise": policy["remaining_deductible_paise"] - deductible,
        "coinsurance_insurer_paise": insurer_share, "copay_paise": copay,
        "liability_paise": liability, "payment_paise": payment,
        "limit_remaining_after_paise": policy["remaining_limit_paise"] - payment,
    }


def calculate_line_claim(
    claim_id: str, billed_paise: int, lines: list[ClaimLine], primary_policy: dict, secondary_policy: dict,
) -> dict:
    """Estimate both payers' liability without consuming policy balances."""
    if (
        not _nonnegative(billed_paise) or not lines
        or any(not line.line_id or not line.cpt or not _nonnegative(line.billed_paise) for line in lines)
        or len({line.line_id for line in lines}) != len(lines)
        or sum(line.billed_paise for line in lines) != billed_paise
    ):
        return undetermined(claim_id, billed_paise, ["reconciled_claim_lines"], valid=False)

    missing = _policy_errors(primary_policy, "primary") + _policy_errors(secondary_policy, "secondary")
    method = _secondary_method(secondary_policy)
    if method is None:
        missing.append("supported_secondary_contribution_terms")
    if primary_policy.get("insurer") == secondary_policy.get("insurer"):
        missing.append("distinct_payers")
    if missing:
        return undetermined(claim_id, billed_paise, missing)

    primary_allowed, missing_primary = _allowed_charges(lines, primary_policy, "primary")
    if method == "no_secondary_benefit":
        secondary_allowed, missing_secondary = dict.fromkeys(primary_allowed, 0), []
    else:
        secondary_allowed, missing_secondary = _allowed_charges(lines, secondary_policy, "secondary")
    if missing_primary or missing_secondary:
        return undetermined(claim_id, billed_paise, missing_primary + missing_secondary)

    primary = _pay(sum(primary_allowed.values()), primary_policy)
    primary_paid = _allocate(primary["payment_paise"], primary_allowed)
    secondary_eligible = {
        line.line_id: min(secondary_allowed[line.line_id], line.billed_paise - primary_paid[line.line_id])
        for line in lines
    }
    secondary_as_primary = _pay(sum(secondary_allowed.values()), secondary_policy)
    remaining_after_primary = sum(secondary_eligible.values())
    secondary_payment = min(secondary_as_primary["payment_paise"], remaining_after_primary)
    secondary = {
        **secondary_as_primary,
        "eligible_paise": remaining_after_primary,
        "own_benefit_paise": secondary_as_primary["payment_paise"],
        "payment_paise": secondary_payment,
        "limit_remaining_after_paise": secondary_policy["remaining_limit_paise"] - secondary_payment,
        "method": method,
    }
    secondary_paid = _allocate(secondary["payment_paise"], secondary_eligible)
    line_results = []
    for line in sorted(lines, key=lambda item: item.line_id):
        key = line.line_id
        eligible = min(line.billed_paise, primary_allowed[key] + secondary_eligible[key])
        paid = primary_paid[key] + secondary_paid[key]
        if not (0 <= primary_paid[key] <= primary_allowed[key]
                and 0 <= secondary_paid[key] <= secondary_eligible[key] and 0 <= paid <= eligible):
            return undetermined(claim_id, billed_paise, ["payment_reconciliation"], valid=False)
        line_results.append({
            "line_id": key, "cpt": line.cpt, "billed_paise": line.billed_paise,
            "eligible_paise": eligible, "primary_eligible_paise": primary_allowed[key],
            "primary_payment_paise": primary_paid[key], "secondary_allowed_paise": secondary_allowed[key],
            "secondary_eligible_paise": secondary_eligible[key], "secondary_payment_paise": secondary_paid[key],
            "patient_responsibility_paise": line.billed_paise - paid,
        })

    eligible = sum(line["eligible_paise"] for line in line_results)
    oop = sum(line["patient_responsibility_paise"] for line in line_results)
    if (
        sum(primary_paid.values()) != primary["payment_paise"]
        or sum(secondary_paid.values()) != secondary["payment_paise"]
        or primary["payment_paise"] + secondary["payment_paise"] + oop != billed_paise
    ):
        return undetermined(claim_id, billed_paise, ["payment_reconciliation"], valid=False)

    return {
        "claim_id": claim_id, "currency": "INR", "money_unit": "paise",
        "policy_config_versions": {
            "primary": primary_policy.get("config_version", "unknown"),
            "secondary": secondary_policy.get("config_version", "unknown"),
        },
        "rounding_mode": ROUND_HALF_UP, "calculation_order": CALCULATION_ORDER.copy(),
        "billed_paise": billed_paise, "eligible_paise": eligible, "excluded_paise": billed_paise - eligible,
        "primary": primary, "secondary": secondary, "line_items": line_results,
        "remaining_eligible_after_primary_paise": secondary["eligible_paise"],
        "patient_responsibility_paise": oop, "status": "estimated", "invariants_passed": True,
        "steps": [
            f"{role}: eligible {payer['eligible_paise']}, deductible {payer['deductible_applied_paise']}, "
            f"coinsurance share {payer['coinsurance_insurer_paise']}, copay {payer['copay_paise']}, "
            f"payment {payer['payment_paise']} (paise)"
            for role, payer in (("primary", primary), ("secondary", secondary))
        ],
    }


def calculate_claim(
    claim_id: str, billed_paise: int, primary_policy: dict, secondary_policy: dict,
    excluded_paise: int = 0, required_cpts: list[str] | None = None,
) -> dict:
    """Compatibility entry point for aggregate claims with fully covered charges."""
    missing = []
    for role, policy in (("primary", primary_policy), ("secondary", secondary_policy)):
        for cpt in required_cpts or []:
            coverage = policy.get("treatment_coverage", {}).get(cpt, {})
            if coverage.get("covered") is not True:
                missing.append(f"{role}_coverage:{cpt}")
            elif coverage.get("sublimit_paise") is not None:
                missing.append(f"{role}_itemized_sublimit:{cpt}")
    if missing:
        return undetermined(claim_id, billed_paise, missing)
    if not _nonnegative(billed_paise) or not _nonnegative(excluded_paise) or excluded_paise > billed_paise:
        return undetermined(claim_id, billed_paise, ["reconciled_claim_total"], valid=False)
    eligible = billed_paise - excluded_paise
    charged = {cpt: {"covered": cpt == "covered"} for cpt in ("covered", "excluded")}
    return calculate_line_claim(
        claim_id, billed_paise,
        [ClaimLine("covered", "covered", eligible), ClaimLine("excluded", "excluded", excluded_paise)],
        {**primary_policy, "treatment_coverage": charged}, {**secondary_policy, "treatment_coverage": charged},
    )
