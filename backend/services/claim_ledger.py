"""Process-local posting ledger for fully specified fictional claims."""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from datetime import date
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
