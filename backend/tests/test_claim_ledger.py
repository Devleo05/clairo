"""Regression checks for deterministic allocation and fictional claim posting."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from dataclasses import replace
from datetime import date
import json
from pathlib import Path
from unittest.mock import patch

from backend.services.calculation import CALCULATION_ORDER, ClaimLine, calculate_line_claim
from backend.services.claim_ledger import (
    ClaimLedger,
    LedgerClaim,
    PostingConflict,
    calculate_pt_assumption_scenarios,
)


ROOT = Path(__file__).resolve().parents[2]


def _scenario():
    raw = json.loads((ROOT / "mock_data/expected_outputs/fictional_rollover_scenario.json").read_text(encoding="utf-8-sig"))
    policies = []
    refs = []
    for index, balances in enumerate(raw["opening_balances"]):
        ref = (balances["insurer"], balances["policy_id"])
        refs.append(ref)
        for period in raw["periods"]:
            policies.append({
                "insurer": ref[0], "policy_id": ref[1], "plan": ref[1], "status": "active",
                "coverage_period": period, "config_version": "fictional-rollover-v1",
                "primary_policyholder": {"name": "Synthetic Holder"},
                "dependents": [{"name": name} for name in raw["members"]],
                "currency": "INR", "money_unit": "paise", "rounding_mode": "ROUND_HALF_UP",
                "calculation_order": CALCULATION_ORDER.copy(), "copay_paise": 0,
                "remaining_deductible_paise": balances["deductible_paise"],
                "remaining_limit_paise": balances["limit_paise"],
                "coinsurance": {"insurer_pct_bp": balances["insurer_pct_bp"]},
                "treatment_coverage": {raw["cpt"]: {"covered": True, "sublimit_paise": None}},
                "exclusions": [],
                "cob_rules": {
                    "ordering_rules": [{
                        "condition": {"patient_role_in_plan": "dependent"},
                        "result": "this_plan_is_primary", "rule_id": "SYN-ORDER",
                    }] if index == 0 else [],
                    "secondary_contribution": {
                        "method": "standard_on_remaining_balance",
                        "applies_own_deductible": True, "applies_own_coinsurance": True, "applies_own_copay": True,
                        "cap": "min(own_benefit, remaining_eligible_after_primary)",
                    },
                    "restrictions": {"secondary_excludes_copay_already_paid_by_member": False},
                },
            })
    claims = [LedgerClaim(
        item["id"], item["member"], date.fromisoformat(item["date"]), item["billed_paise"],
        (ClaimLine("line-1", raw["cpt"], item["billed_paise"]),), tuple(refs),
    ) for item in raw["claims"]]
    return policies, claims, [item["expected_payments_and_oop_paise"] for item in raw["claims"]]


def _payments(result):
    return [
        result["primary"]["payment_paise"], result["secondary"]["payment_paise"],
        result["patient_responsibility_paise"],
    ]


def _reject_post(ledger, claim):
    try:
        ledger.post(claim)
    except PostingConflict:
        return
    raise AssertionError("Expected a posting conflict")


def test_rollover_is_shared_across_members_and_resets_on_configured_boundary():
    policies, claims, expected = _scenario()
    ledger = ClaimLedger(policies)
    receipts = [ledger.post(claim) for claim in claims]
    assert all(receipt["status"] == "posted" for receipt in receipts)
    assert [_payments(result) for result in receipts] == expected
    assert receipts[0]["primary"]["deductible_applied_paise"] == 3000
    assert receipts[0]["secondary"]["deductible_applied_paise"] == 1500
    assert receipts[1]["primary"]["deductible_applied_paise"] == 0
    assert receipts[1]["secondary"]["deductible_applied_paise"] == 0
    assert receipts[1]["primary"]["limit_remaining_after_paise"] == 86_400
    assert receipts[1]["secondary"]["limit_remaining_after_paise"] == 97_550
    assert receipts[2]["primary"]["limit_remaining_after_paise"] == 94_400
    assert receipts[2]["secondary"]["limit_remaining_after_paise"] == 98_550
    assert ledger.post(claims[0]) == receipts[0]


def test_concurrent_retries_post_once_and_changed_or_retroactive_claims_reject():
    policies, claims, expected = _scenario()
    ledger = ClaimLedger(policies)
    with ThreadPoolExecutor(max_workers=4) as workers:
        results = list(workers.map(ledger.post, [claims[0]] * 12))
    assert results == [results[0]] * 12
    results[0]["primary"]["payment_paise"] = 0
    assert _payments(ledger.post(claims[0])) == expected[0]
    _reject_post(ledger, replace(claims[0], patient=claims[1].patient))
    assert _payments(ledger.post(claims[1])) == expected[1]
    _reject_post(ledger, replace(claims[0], claim_id="SYN-000"))


def test_estimates_unresolved_and_failed_calculations_do_not_consume_balances():
    policies, claims, expected = _scenario()
    ledger = ClaimLedger(policies)
    claim = claims[0]
    estimate = calculate_line_claim(claim.claim_id, claim.billed_paise, list(claim.lines), policies[0], policies[2])
    assert estimate["status"] == "estimated"
    assert _payments(estimate) == expected[0]

    invalid = ledger.post(replace(claim, claim_id="invalid", billed_paise=10_001))
    assert not invalid["invariants_passed"]
    unknown = ledger.post(replace(claim, claim_id="unknown", lines=(ClaimLine("l", "UNKNOWN", 10_000),)))
    assert unknown["status"] == "cannot_determine" and "primary" not in unknown
    with patch("backend.services.claim_ledger.calculate_line_claim", side_effect=RuntimeError("simulated failure")):
        try:
            ledger.post(claim)
        except RuntimeError:
            pass
        else:
            raise AssertionError("Expected simulated posting failure")
    assert _payments(ledger.post(claim)) == expected[0]


def test_missing_overlapping_or_lapsed_policy_periods_are_undetermined():
    policies, claims, _ = _scenario()
    claim = claims[0]
    overlapping = [*policies, deepcopy(policies[0])]
    lapsed = deepcopy(policies)
    lapsed[0]["status"] = "lapsed"
    scenarios = [
        (policies, replace(claim, service_date=date(2026, 3, 31))),
        (overlapping, claim),
        (lapsed, claim),
    ]
    for terms, candidate in scenarios:
        result = ClaimLedger(terms).post(candidate)
        assert result["status"] == "cannot_determine"
        assert "primary" not in result and "patient_responsibility_paise" not in result


def test_payer_specific_sublimits_copay_and_limit_reconcile_by_line():
    policies, _, _ = _scenario()
    primary, secondary = policies[0], policies[2]
    primary["treatment_coverage"] = {"A": {"covered": True, "sublimit_paise": 5000}, "B": {"covered": False}}
    secondary["treatment_coverage"] = {"A": {"covered": False}, "B": {"covered": True, "sublimit_paise": 4000}}
    primary["copay_paise"] = 100
    secondary["copay_paise"] = 75
    secondary["remaining_limit_paise"] = 1000
    lines = [ClaimLine("a1", "A", 4000), ClaimLine("a2", "A", 4000), ClaimLine("b", "B", 6000)]
    result = calculate_line_claim("caps", 14_000, lines, primary, secondary)
    assert _payments(result) == [1500, 1000, 11_500]
    assert result["eligible_paise"] == 9000
    assert result["primary"]["copay_paise"] == 100
    assert result["secondary"]["copay_paise"] == 75
    assert result["secondary"]["limit_remaining_after_paise"] == 0
    first, second, third = result["line_items"]
    assert [first["primary_payment_paise"], second["primary_payment_paise"], third["primary_payment_paise"]] == [750, 750, 0]
    assert [first["secondary_payment_paise"], second["secondary_payment_paise"], third["secondary_payment_paise"]] == [0, 0, 1000]


def test_largest_remainders_are_stable_by_line_id_and_secondary_stays_bounded():
    policies, _, _ = _scenario()
    primary, secondary = policies[0], policies[2]
    for policy in (primary, secondary):
        policy["remaining_deductible_paise"] = 0
    primary["coinsurance"]["insurer_pct_bp"] = 5000
    secondary["coinsurance"]["insurer_pct_bp"] = 10_000
    lines = [ClaimLine(key, "29888", 1) for key in ("c", "a", "b")]
    result = calculate_line_claim("rounding", 3, lines, primary, secondary)
    assert result == calculate_line_claim("rounding", 3, list(reversed(lines)), primary, secondary)
    assert _payments(result) == [2, 1, 0]
    assert [line["primary_payment_paise"] for line in result["line_items"]] == [1, 1, 0]
    assert [line["secondary_payment_paise"] for line in result["line_items"]] == [0, 0, 1]


def test_unknown_or_unsupported_policy_terms_fail_closed():
    policies, claims, _ = _scenario()
    primary, secondary = policies[0], policies[2]
    claim = claims[0]
    for override in (
        {"calculation_order": ["limits", "deductible"]},
        {"exclusions": [{"cpt": "29888"}]},
        {"rounding_mode": "ROUND_HALF_DOWN"},
        {"copay_paise": -1},
        {"treatment_coverage": {"29888": {"covered": None}}},
    ):
        result = calculate_line_claim(claim.claim_id, claim.billed_paise, list(claim.lines), {**primary, **override}, secondary)
        assert result["status"] == "cannot_determine"
        assert "primary" not in result and "patient_responsibility_paise" not in result


def test_balances_follow_policy_when_payer_roles_swap():
    policies, claims, _ = _scenario()
    for policy in policies:
        first_plan = policy["insurer"] == "Synthetic1"
        policy["primary_policyholder"] = {"name": "Synthetic Member A" if first_plan else "Synthetic Member B"}
        policy["dependents"] = [{"name": "Synthetic Member B" if first_plan else "Synthetic Member A"}]
        policy["cob_rules"]["ordering_rules"] = [{
            "condition": {"patient_role_in_plan": "policyholder"}, "result": "this_plan_is_primary",
        }]
    ledger = ClaimLedger(policies)
    assert _payments(ledger.post(claims[0])) == [5600, 1450, 2950]
    second = ledger.post(claims[1])
    assert second["primary"]["insurer"] == "Synthetic2"
    assert second["secondary"]["insurer"] == "Synthetic1"
    assert _payments(second) == [5000, 4000, 1000]
    assert second["primary"]["limit_remaining_after_paise"] == 93_550
    assert second["secondary"]["limit_remaining_after_paise"] == 90_400


def test_pt_assumption_scenarios_reconcile_both_rollover_models_without_mutating_policies():
    pol_a = json.loads((ROOT / "mock_data/policies/insurer1_plan_a.json").read_text())
    pol_b = json.loads((ROOT / "mock_data/policies/insurer2_plan_b.json").read_text())
    orig_a, orig_b = deepcopy(pol_a), deepcopy(pol_b)

    aarav_claim = {
        "claim_id": "CLM-AARAV-ACL",
        "patient": "Aarav Sen",
        "kind": "surgery",
        "billed_paise": 45_000_000,
        "line_items": [
            {"code": "29888", "description": "ACL reconstruction", "amount_rupees": 350_000},
            {"code": "29881", "description": "Meniscectomy", "amount_rupees": 100_000},
        ],
    }
    aarav_calc = calculate_line_claim(
        "CLM-AARAV-ACL",
        45_000_000,
        [ClaimLine("0", "29888", 35_000_000), ClaimLine("1", "29881", 10_000_000)],
        pol_b,
        pol_a,
    )
    priya_claim = {
        "claim_id": "CLM-PRIYA-PT",
        "patient": "Priya Sen",
        "kind": "physical_therapy",
        "billed_paise": 3_000_000,
        "cpts": ["97110"],
    }

    result = calculate_pt_assumption_scenarios(
        aarav_claim, aarav_calc, priya_claim, pol_a, pol_b, deductible_model="per_member",
    )
    assert result is not None
    assert result["status"] == "estimated_with_assumptions"
    assert result["selected_deductible_model"] == "per_member"
    assert len(result["assumptions"]) >= 2

    per_member = result["scenarios"]["per_member"]
    assert _payments(per_member["priya_pt"]) == [2_100_000, 0, 900_000]
    assert per_member["household"]["billed_paise"] == 48_000_000
    assert per_member["household"]["patient_responsibility_paise"] == 3_840_000
    assert per_member["household"]["invariants_passed"] is True

    family_shared = result["scenarios"]["family_shared"]
    assert _payments(family_shared["priya_pt"]) == [2_100_000, 720_000, 180_000]
    assert family_shared["priya_pt"]["secondary"]["deductible_applied_paise"] == 0
    assert family_shared["household"]["billed_paise"] == 48_000_000
    assert family_shared["household"]["patient_responsibility_paise"] == 3_120_000
    assert family_shared["household"]["invariants_passed"] is True

    # Shared fictional policy configurations must never be mutated.
    assert pol_a == orig_a
    assert pol_b == orig_b
