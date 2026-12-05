"""Process-local posting ledger for fully specified fictional claims."""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from datetime import date, timedelta
from threading import Lock

from backend.services.calculation import ClaimLine, calculate_line_claim, undetermined
from backend.services.cob import evaluate_cob_rules


PolicyRef = tuple[str, str]
PeriodKey = tuple[str, str, date, date]


@dataclass(frozen=True)
class LedgerClaim:
    claim_id: str
    patient: str
    service_date: date
    billed_paise: int
    lines: tuple[ClaimLine, ...]
    policies: tuple[PolicyRef, PolicyRef]


@dataclass(frozen=True)
class Balance:
    remaining_deductible_paise: int
    remaining_limit_paise: int
    last_claim: tuple[date, str]


class PostingConflict(ValueError):
    """An attempted posting would duplicate or reorder an existing claim."""


class ClaimLedger:
    """Own the fictional opening terms and atomically post both payer balances."""

    def __init__(self, policy_periods: list[dict]):
        self._policies: dict[PolicyRef, list[dict]] = {}
        for policy in deepcopy(policy_periods):
            ref = (policy["insurer"], policy["policy_id"])
            self._policies.setdefault(ref, []).append(policy)
        self._balances: dict[PeriodKey, Balance] = {}
        self._attempted: dict[str, LedgerClaim] = {}
        self._posted: dict[str, dict] = {}
        self._lock = Lock()

    def _select(self, ref: PolicyRef, service_date: date) -> tuple[PeriodKey, dict] | None:
        matches = []
        for policy in self._policies.get(ref, []):
            try:
                period = policy["coverage_period"]
                start, end = date.fromisoformat(period["start"]), date.fromisoformat(period["end"])
            except (KeyError, TypeError, ValueError):
                return None
            if start > end:
                return None
            if start <= service_date <= end:
                matches.append(((*ref, start, end), policy))
        return matches[0] if len(matches) == 1 else None

    def post(self, claim: LedgerClaim) -> dict:
        # Canonical order makes an equivalent retry independent of transport ordering.
        claim = LedgerClaim(
            claim.claim_id, claim.patient, claim.service_date, claim.billed_paise,
            tuple(sorted(claim.lines, key=lambda line: line.line_id)), tuple(sorted(claim.policies)),
        )
        if type(claim.service_date) is not date:
            return undetermined(claim.claim_id, claim.billed_paise, ["verified_service_date"])
        if not claim.claim_id:
            return undetermined(claim.claim_id, claim.billed_paise, ["claim_identity"], valid=False)
        with self._lock:
            previous = self._attempted.get(claim.claim_id)
            if previous is not None and previous != claim:
                raise PostingConflict("Claim identity was already used with different facts")
            if claim.claim_id in self._posted:
                return deepcopy(self._posted[claim.claim_id])
            self._attempted[claim.claim_id] = claim
            return self._post_locked(claim)

    def _post_locked(self, claim: LedgerClaim) -> dict:
        snapshots = {}
        order = (claim.service_date, claim.claim_id)
        for ref in claim.policies:
            selected = self._select(ref, claim.service_date)
            if selected is None:
                return undetermined(claim.claim_id, claim.billed_paise, [f"applicable_policy_period:{ref[0]}"])
            key, policy = selected
            if policy.get("status") != "active":
                return undetermined(claim.claim_id, claim.billed_paise, [f"active_policy:{ref[0]}"])
            balance = self._balances.get(key)
            if balance is not None:
                if order < balance.last_claim:
                    raise PostingConflict("Claim precedes an existing posting on a shared policy period")
                policy = {
                    **policy, "remaining_limit_paise": balance.remaining_limit_paise,
                    "remaining_deductible_paise": balance.remaining_deductible_paise,
                }
            snapshots[ref[0]] = (key, policy)

        if len(snapshots) != 2:
            return undetermined(claim.claim_id, claim.billed_paise, ["distinct_payers"])
        decision = evaluate_cob_rules(claim.patient, *(policy for _, policy in snapshots.values()))
        if decision["status"] != "determined":
            return undetermined(claim.claim_id, claim.billed_paise, ["verified_payer_order"])

        primary_key, primary = snapshots[decision["primary"]["insurer"]]
        secondary_key, secondary = snapshots[decision["secondary"]["insurer"]]
        result = calculate_line_claim(claim.claim_id, claim.billed_paise, list(claim.lines), primary, secondary)
        if result["status"] != "estimated" or not result["invariants_passed"]:
            return result

        updates = {
            key: Balance(payer["deductible_remaining_after_paise"], payer["limit_remaining_after_paise"], order)
            for key, payer in ((primary_key, result["primary"]), (secondary_key, result["secondary"]))
        }
        receipt = {
            **result, "status": "posted", "service_date": claim.service_date.isoformat(),
            "payer_order": decision,
            "policy_periods": {
                role: {"insurer": insurer, "policy_id": policy_id, "start": start.isoformat(), "end": end.isoformat()}
                for role, (insurer, policy_id, start, end) in (("primary", primary_key), ("secondary", secondary_key))
            },
        }
        # Readers and competing posts share this lock. Compute and validate both updates before publishing either.
        self._balances.update(updates)
        self._posted[claim.claim_id] = receipt
        return deepcopy(receipt)


ASSUMPTION_DISCLAIMERS = (
    "Illustrative assumption only: Priya's PT services are assumed covered under both fictional plans.",
    "Illustrative assumption only: a valid clinical diagnosis / ICD-10 code is assumed for Priya's PT claim.",
    "Strict default liability remains undetermined until PT coverage terms and diagnosis are verified.",
)


def _prepare_assumed_policy(policy: dict, pt_cpts: list[str], default_period: dict[str, str]) -> dict:
    """Deep-copy a fictional policy and enable PT CPT coverage for illustrative estimates only."""
    copy = deepcopy(policy)
    copy.pop("verified_role", None)
    copy.setdefault("coverage_period", dict(default_period))
    coverage = copy.setdefault("treatment_coverage", {})
    for cpt in pt_cpts:
        existing = coverage.get(cpt, {})
        coverage[cpt] = {
            **existing,
            "covered": True,
            "preauth_required": (
                existing.get("preauth_required")
                if existing.get("preauth_required") is not None
                else False
            ),
            "sublimit_paise": existing.get("sublimit_paise"),
        }
    return copy


def calculate_pt_assumption_scenarios(
    aarav_claim: dict,
    aarav_calculation: dict,
    priya_claim: dict,
    policy_a: dict,
    policy_b: dict,
    deductible_model: str = "family_shared",
) -> dict | None:
    """Compute clearly labeled illustrative PT & household rollover scenarios without mutating inputs."""
    if deductible_model not in {"per_member", "family_shared"}:
        raise ValueError("Unsupported deductible_model; expected 'per_member' or 'family_shared'")
    if aarav_calculation.get("status") != "estimated" or not aarav_calculation.get("invariants_passed"):
        return None
    priya_billed = priya_claim.get("billed_paise")
    aarav_billed = aarav_claim.get("billed_paise")
    if type(priya_billed) is not int or priya_billed <= 0 or type(aarav_billed) is not int or aarav_billed <= 0:
        return None

    pt_cpts = [code for code in (priya_claim.get("cpts") or priya_claim.get("candidate_cpts") or ["97110"]) if code]
    pt_cpt = pt_cpts[0]
    default_period = {"start": "2026-04-01", "end": "2027-03-31"}
    assumed_a = _prepare_assumed_policy(policy_a, pt_cpts, default_period)
    assumed_b = _prepare_assumed_policy(policy_b, pt_cpts, default_period)

    priya_order = evaluate_cob_rules(priya_claim["patient"], assumed_a, assumed_b)
    if priya_order.get("status") != "determined":
        return None
    by_insurer = {assumed_a["insurer"]: assumed_a, assumed_b["insurer"]: assumed_b}
    priya_primary = by_insurer[priya_order["primary"]["insurer"]]
    priya_secondary = by_insurer[priya_order["secondary"]["insurer"]]

    pt_lines = [ClaimLine("pt-0", pt_cpt, priya_billed)]
    per_member_pt = calculate_line_claim(
        priya_claim["claim_id"], priya_billed, pt_lines, priya_primary, priya_secondary,
    )
    if per_member_pt.get("status") != "estimated" or not per_member_pt.get("invariants_passed"):
        return None

    aarav_lines = tuple(
        ClaimLine(str(index), item["code"], int(item["amount_rupees"]) * 100)
        for index, item in enumerate(aarav_claim.get("line_items", []))
        if item.get("code") and type(item.get("amount_rupees")) is int
    )
    if not aarav_lines or sum(line.billed_paise for line in aarav_lines) != aarav_billed:
        return None

    period_start = date.fromisoformat(assumed_a["coverage_period"]["start"])
    period_end = date.fromisoformat(assumed_a["coverage_period"]["end"])
    priya_date = min(period_start + timedelta(days=1), period_end)
    policy_refs = (
        (assumed_a["insurer"], assumed_a["policy_id"]),
        (assumed_b["insurer"], assumed_b["policy_id"]),
    )
    ledger = ClaimLedger([assumed_a, assumed_b])
    aarav_receipt = ledger.post(LedgerClaim(
        aarav_claim["claim_id"], aarav_claim["patient"], period_start, aarav_billed, aarav_lines, policy_refs,
    ))
    if aarav_receipt.get("status") != "posted" or not aarav_receipt.get("invariants_passed"):
        return None
    family_shared_pt = ledger.post(LedgerClaim(
        priya_claim["claim_id"], priya_claim["patient"], priya_date, priya_billed, tuple(pt_lines), policy_refs,
    ))
    if family_shared_pt.get("status") != "posted" or not family_shared_pt.get("invariants_passed"):
        return None

    def _household(aarav_calc: dict, priya_calc: dict) -> dict:
        billed = aarav_calc["billed_paise"] + priya_calc["billed_paise"]
        primary_paid = aarav_calc["primary"]["payment_paise"] + priya_calc["primary"]["payment_paise"]
        secondary_paid = aarav_calc["secondary"]["payment_paise"] + priya_calc["secondary"]["payment_paise"]
        oop = aarav_calc["patient_responsibility_paise"] + priya_calc["patient_responsibility_paise"]
        return {
            "currency": "INR",
            "money_unit": "paise",
            "billed_paise": billed,
            "primary_payment_paise": primary_paid,
            "secondary_payment_paise": secondary_paid,
            "patient_responsibility_paise": oop,
            "status": "estimated_with_assumptions",
            "invariants_passed": (primary_paid + secondary_paid + oop == billed),
        }

    return {
        "status": "estimated_with_assumptions",
        "selected_deductible_model": deductible_model,
        "assumptions": list(ASSUMPTION_DISCLAIMERS),
        "scenarios": {
            "per_member": {
                "deductible_model": "per_member",
                "label": "Per-member deductible (Plan B deductible not shared with Aarav)",
                "priya_pt": {**per_member_pt, "status": "estimated_with_assumptions"},
                "household": _household(aarav_calculation, per_member_pt),
            },
            "family_shared": {
                "deductible_model": "family_shared",
                "label": "Family-shared deductible rollover (Plan B deductible satisfied by Aarav's surgery)",
                "priya_pt": {**family_shared_pt, "status": "estimated_with_assumptions"},
                "household": _household(aarav_receipt, family_shared_pt),
            },
        },
    }
