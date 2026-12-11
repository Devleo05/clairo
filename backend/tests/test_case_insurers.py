"""Case API contracts across the real in-process fictional insurer routes."""
from contextlib import contextmanager
from unittest.mock import patch
from backend.services.insurers import InsurerClient

from fastapi.testclient import TestClient

from backend.api import mock_insurers
from backend.api.cases import _CASES
from backend.main import app

CLIENT = TestClient(app)


@contextmanager
def case_url():
    case_id = CLIENT.post("/api/cases", json={}).json()["case_id"]
    try:
        yield f"/api/cases/{case_id}"
    finally:
        del _CASES[case_id]


def test_case_invokes_both_insurers_and_verifies_every_surgery_code():
    with case_url() as url:
        state = CLIENT.post(f"{url}/run").json()
        assert state["status"] == "completed"
        assert state["calculations"][0]["secondary"]["payment_paise"] == 9_800_000
        assert state["calculations"][0]["patient_responsibility_paise"] == 0
        assert state["calculations"][1]["status"] == "estimated"
        assert state["calculations"][1]["primary"]["payment_paise"] == 2_100_000
        assert state["calculations"][1]["secondary"]["payment_paise"] == 900_000
        assert state["calculations"][1]["patient_responsibility_paise"] == 0
        audit = [event["details"] for event in state["audit"] if event["event_type"] == "tool_call"]
        for insurer in ("Insurer1", "Insurer2"):
            for tool in ("policies", "members", "eligibility", "coverage", "benefits", "cob-rules"):
                assert f"{insurer} {tool} attempt 1: HTTP 200" in audit
            draft = next(item for item in state["preauth"] if item["insurer"] == insurer)
            assert draft["requirements_by_cpt"] == {"29888": True, "29881": True}
            for cpt in draft["requirements_by_cpt"]:
                assert f"{insurer} eligibility CPT {cpt} attempt 1: HTTP 200" in audit
        assert {item["check"] for item in state["validations"]} >= {
            "extraction", "insurer_lookup", "cob_decision", "math", "output_release"
        }


def assert_blocked(url, state):
    assert state["status"] == "blocked"
    assert not state["calculations"] and not state["preauth"]
    assert state["validations"][-1]["result"] == "fail"
    assert CLIENT.get(f"{url}/audio").status_code == 400
    assert CLIENT.get(f"{url}/letters/Insurer1").status_code == 400
    assert CLIENT.get(f"{url}/letters/Insurer1/pdf").status_code == 400
    assert CLIENT.post(f"{url}/preauthorizations/Insurer1", json={}).status_code == 400


def test_insurer_failures_retry_only_when_transient_and_case_can_recover():
    for scenario, attempts in (("timeout", 2), ("error_500", 2), ("lapsed", 3)):
        with case_url() as url:
            state = CLIENT.post(f"{url}/run", params={"insurer_scenario": scenario}).json()
            assert_blocked(url, state)
            audit = [event["details"] for event in state["audit"] if event["event_type"] == "tool_call"]
            assert len(audit) == attempts
            if scenario != "lapsed":
                assert "attempt 2" in audit[-1]
            recovered = CLIENT.post(f"{url}/run").json()
            assert recovered["status"] == "completed"


def test_conflicting_rules_block_and_reversed_rules_drive_outputs():
    load = mock_insurers._load_insurer_policy

    def override(insurer, reverse):
        policy = load(insurer)
        if reverse or insurer.lower() == "insurer1":
            rule = policy["cob_rules"]["ordering_rules"][0]
            rule["condition"]["patient_role_in_plan"] = "dependent"
        return policy

    with case_url() as url:
        with patch.object(mock_insurers, "_load_insurer_policy", side_effect=lambda insurer: override(insurer, False)):
            state = CLIENT.post(f"{url}/run").json()
            assert_blocked(url, state)
            assert state["cob_decisions"][0]["status"] == "conflict"
        with patch.object(mock_insurers, "_load_insurer_policy", side_effect=lambda insurer: override(insurer, True)):
            state = CLIENT.post(f"{url}/run").json()
            assert state["status"] == "completed"
            assert state["calculations"][0]["primary"]["insurer"] == "Insurer1"
            assert state["preauth"][0]["coverage_designation"] == "primary"
            assert state["preauth"][0]["insurer"] == "Insurer1"


def test_shared_and_payer_specific_exclusions_reconcile_in_case_api():
    load = mock_insurers._load_insurer_policy

    def override(insurer, shared):
        policy = load(insurer)
        if shared or insurer.lower() == "insurer2":
            policy["treatment_coverage"]["29888"]["covered"] = False
        return policy

    for shared in (True, False):
        with case_url() as url, patch.object(
            mock_insurers, "_load_insurer_policy", side_effect=lambda insurer: override(insurer, shared)
        ):
            state = CLIENT.post(f"{url}/run").json()
            result = state["calculations"][0]
            if shared:
                assert result["eligible_paise"] == 10_000_000
                assert result["excluded_paise"] == 35_000_000
                assert result["primary"]["payment_paise"] + result["secondary"]["payment_paise"] <= 10_000_000
            else:
                assert result["status"] == "estimated"
                assert result["primary"]["payment_paise"] == 7_200_000
                assert result["secondary"]["payment_paise"] == 31_500_000
                assert result["patient_responsibility_paise"] == 6_300_000
                acl = next(line for line in result["line_items"] if line["cpt"] == "29888")
                assert acl["primary_payment_paise"] == 0 and acl["secondary_payment_paise"] > 0


def test_mock_preauth_is_explicit_idempotent_and_polled_per_insurer():
    for scenario in (None, "approved", "rejected", "clarification_required"):
        with case_url() as url:
            state = CLIENT.post(f"{url}/run").json()
            assert all(item["status"] == "draft" for item in state["preauth"])
            endpoint = f"{url}/preauthorizations/Insurer1"
            assert CLIENT.get(endpoint).status_code == 409
            failure = CLIENT.post(endpoint, json={"scenario": "timeout"})
            assert failure.status_code == 502
            assert CLIENT.get(url).json()["preauth"][1]["status"] == "draft"
            response = CLIENT.post(endpoint, json={"scenario": scenario})
            assert response.status_code == 202
            submitted = response.json()
            try:
                assert submitted["status"] == (scenario or "pending")
                assert submitted["status_source"] == "mock_api"
                assert CLIENT.post(endpoint, json={}).json()["request_id"] == submitted["request_id"]
                assert CLIENT.get(endpoint).json()["status"] == submitted["status"]
                assert f"Insurer1: {submitted['status'].replace('_', ' ')}" in CLIENT.get(f"{url}/audio").json()["transcript"]
                letter = CLIENT.get(f"{url}/letters/Insurer1").json()
                assert letter["status"] == "draft"
                assert "MOCK-MEM-A-AARAV" in letter["content"]
                assert CLIENT.get(f"/Insurer2/insurance/preauthorization/{submitted['request_id']}").status_code == 404
            finally:
                del mock_insurers._PREAUTH_STORE[submitted["request_id"]]


def test_run_cannot_publish_after_evidence_changes_during_insurer_lookup():
    lookup = InsurerClient.lookup
    with case_url() as url:
        def replace_evidence(client, patient, cpts):
            response = CLIENT.post(
                f"{url}/documents", files={"files": ("user_query.txt", b"Which plan pays first?")}
            )
            assert response.status_code == 201
            return lookup(client, patient, cpts)

        with patch.object(InsurerClient, "lookup", replace_evidence):
            assert CLIENT.post(f"{url}/run").status_code == 409
        state = CLIENT.get(url).json()
        assert not state["calculations"] and not state["preauth"]
        assert CLIENT.get(f"{url}/audio").status_code == 400
        rerun = CLIENT.post(f"{url}/run").json()
        assert rerun["status"] == "completed"
        assert rerun["query_intents"] == ["payer_order"]
        assert not rerun["preauth"]
