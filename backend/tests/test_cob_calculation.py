"""Unit tests for money utilities, COB rule evaluator, and calculation engine."""

import json
from pathlib import Path

from backend.services.calculation import calculate_claim
from backend.services.cob import evaluate_cob_rules
from backend.services.money import (
    apply_bp,
    paise_to_inr_str,
    parse_indian_amount_to_paise,
)

ROOT = Path(__file__).resolve().parents[2]


def _load_policy(name: str) -> dict:
    return json.loads((ROOT / "mock_data" / "policies" / name).read_text())


def test_indian_amount_parsing_and_formatting():
    assert parse_indian_amount_to_paise("₹4,50,000") == 45000000
    assert parse_indian_amount_to_paise("Rs. 30,000") == 3000000
    assert parse_indian_amount_to_paise("INR 450000") == 45000000
    assert paise_to_inr_str(45000000) == "₹4,50,000"
    assert paise_to_inr_str(2940000) == "₹29,400"


def test_apply_bp_rounding():
    assert apply_bp(44000000, 8000) == 35200000
    assert apply_bp(9800000, 7000) == 6860000
    assert apply_bp(101, 5000) == 51  # 50.5 -> ROUND_HALF_UP -> 51


def test_cob_decision_aarav_and_priya():
    pol_a = _load_policy("insurer1_plan_a.json")
    pol_b = _load_policy("insurer2_plan_b.json")

    aarav = evaluate_cob_rules("Aarav Sen", pol_a, pol_b)
    assert aarav["status"] == "determined"
    assert aarav["primary"]["insurer"] == "Insurer2"
    assert aarav["secondary"]["insurer"] == "Insurer1"

    priya = evaluate_cob_rules("Priya Sen", pol_a, pol_b)
    assert priya["status"] == "determined"
    assert priya["primary"]["insurer"] == "Insurer1"
    assert priya["secondary"]["insurer"] == "Insurer2"


def test_sen_scenario_aarav_surgery_calculation():
    pol_a = _load_policy("insurer1_plan_a.json")
    pol_b = _load_policy("insurer2_plan_b.json")
    oracle = json.loads((ROOT / "mock_data" / "expected_outputs" / "sen_scenario_oracle.json").read_text())
    expected = oracle["claims"]["CLM-AARAV-ACL"]["expected_with_mock_2026_01"]

    res = calculate_claim(
        claim_id="CLM-AARAV-ACL",
        billed_paise=45000000,
        primary_policy=pol_b,
        secondary_policy=pol_a,
        required_cpts=["29888", "29881"],
    )
    assert res["status"] == "estimated"
    assert res["invariants_passed"] is True
    assert res["primary"]["payment_paise"] == expected["primary_payment_paise"]
    assert res["secondary"]["payment_paise"] == expected["secondary_payment_paise"]
    assert res["patient_responsibility_paise"] == expected["patient_responsibility_paise"]


def test_priya_pt_missing_coverage_cannot_determine():
    pol_a = _load_policy("insurer1_plan_a.json")
    pol_b = _load_policy("insurer2_plan_b.json")

    res = calculate_claim(
        claim_id="CLM-PRIYA-PT",
        billed_paise=3000000,
        primary_policy=pol_a,
        secondary_policy=pol_b,
        required_cpts=["97110"],
    )
    assert res["status"] == "cannot_determine"
    assert "primary_coverage:97110" in res["missing_fields"]
