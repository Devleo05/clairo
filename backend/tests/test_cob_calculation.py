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


def test_priya_pt_covered_and_missing_coverage_fails_closed():
    pol_a = _load_policy("insurer1_plan_a.json")
    pol_b = _load_policy("insurer2_plan_b.json")
    oracle = json.loads((ROOT / "mock_data" / "expected_outputs" / "sen_scenario_oracle.json").read_text())
    expected = oracle["claims"]["CLM-PRIYA-PT"]["expected_with_mock_2026_01"]

    covered = calculate_claim(
        claim_id="CLM-PRIYA-PT",
        billed_paise=3000000,
        primary_policy=pol_a,
        secondary_policy=pol_b,
        required_cpts=["97110"],
    )
    assert covered["status"] == "estimated"
    assert covered["invariants_passed"] is True
    assert covered["primary"]["payment_paise"] == expected["primary_payment_paise"]
    assert covered["secondary"]["payment_paise"] == expected["secondary_payment_paise"]
    assert covered["patient_responsibility_paise"] == expected["patient_responsibility_paise"]

    # Fail closed if a policy omits PT coverage.
    pol_a_missing = {
        **pol_a,
        "treatment_coverage": {**pol_a["treatment_coverage"], "97110": {"covered": None, "preauth_required": None}},
    }
    res = calculate_claim(
        claim_id="CLM-PRIYA-PT",
        billed_paise=3000000,
        primary_policy=pol_a_missing,
        secondary_policy=pol_b,
        required_cpts=["97110"],
    )
    assert res["status"] == "cannot_determine"
    assert "primary_coverage:97110" in res["missing_fields"]


def test_workflow_assumption_mode_is_opt_in_and_reconciles_household_totals():
    from fastapi.testclient import TestClient

    from backend.api.cases import _CASES
    from backend.main import app

    client = TestClient(app)
    default_id = client.post("/api/cases", json={}).json()["case_id"]
    optin_id = client.post("/api/cases", json={}).json()["case_id"]
    try:
        default_res = client.post(f"/api/cases/{default_id}/run")
        assert default_res.status_code == 200
        default_data = default_res.json()
        assert default_data["assumption_scenarios"] is None
        household = default_data["financial_summary"]["household"]
        assert household["billed_paise"] == 48_000_000
        assert household["primary_payment_paise"] == 37_300_000
        assert household["secondary_payment_paise"] == 10_700_000
        assert household["patient_responsibility_paise"] == 0
        priya_default = next(c for c in default_data["calculations"] if c["claim_id"] == "CLM-PRIYA-PT")
        assert priya_default["status"] == "estimated"
        assert priya_default["primary"]["payment_paise"] == 2_100_000
        assert priya_default["secondary"]["payment_paise"] == 900_000
        assert priya_default["patient_responsibility_paise"] == 0

        optin_res = client.post(
            f"/api/cases/{optin_id}/run",
            params={"assumption_mode": "true", "deductible_model": "family_shared"},
        )
        assert optin_res.status_code == 200
        optin_data = optin_res.json()
        assert optin_data["financial_summary"]["household"]["patient_responsibility_paise"] == 0

        scenarios = optin_data["assumption_scenarios"]
        assert scenarios is not None
        assert scenarios["status"] == "estimated_with_assumptions"
        assert scenarios["selected_deductible_model"] == "family_shared"
        assert scenarios["assumptions"]

        per_member = scenarios["scenarios"]["per_member"]
        assert per_member["priya_pt"]["primary"]["payment_paise"] == 2_100_000
        assert per_member["priya_pt"]["secondary"]["payment_paise"] == 900_000
        assert per_member["priya_pt"]["patient_responsibility_paise"] == 0
        assert per_member["household"]["patient_responsibility_paise"] == 0
        assert per_member["household"]["invariants_passed"] is True

        family_shared = scenarios["scenarios"]["family_shared"]
        assert family_shared["priya_pt"]["primary"]["payment_paise"] == 2_100_000
        assert family_shared["priya_pt"]["secondary"]["payment_paise"] == 900_000
        assert family_shared["priya_pt"]["patient_responsibility_paise"] == 0
        assert family_shared["household"]["patient_responsibility_paise"] == 0
        assert family_shared["household"]["invariants_passed"] is True

        assert any(
            event["node"] == "calculation" and "assumption scenarios" in event["details"]
            for event in optin_data["audit"]
        )
    finally:
        _CASES.pop(default_id, None)
        _CASES.pop(optin_id, None)
