"""Tests for mock insurer FastAPI endpoints."""

from fastapi.testclient import TestClient

from backend.main import app

client = TestClient(app)


def test_health_and_benefits():
    assert client.get("/health").status_code == 200
    r = client.get("/insurer2/insurance/benefits/MOCK-MEM-B-AARAV")
    assert r.status_code == 200
    data = r.json()
    assert data["deductible_paise"] == 1000000
    assert data["coinsurance"]["insurer_pct_bp"] == 8000


def test_eligibility_and_cob_rules():
    r1 = client.get("/insurer2/insurance/eligibility/MOCK-MEM-B-AARAV?cpt=29888")
    assert r1.status_code == 200
    assert r1.json()["active"] is True
    assert r1.json()["service_covered"] is True

    r2 = client.get("/insurer1/insurance/cob-rules/MOCK-MEM-A-PRIYA")
    assert r2.status_code == 200
    assert r2.json()["ordering_rules"][0]["rule_id"] == "ORD-1"


def test_scenario_toggles():
    r_timeout = client.get(
        "/insurer1/insurance/benefits/MOCK-MEM-A-PRIYA",
        headers={"X-Mock-Scenario": "timeout"},
    )
    assert r_timeout.status_code == 504

    r_lapsed = client.get(
        "/insurer1/insurance/eligibility/MOCK-MEM-A-PRIYA",
        headers={"X-Mock-Scenario": "lapsed"},
    )
    assert r_lapsed.status_code == 200
    assert r_lapsed.json()["active"] is False


def test_preauth_submit_and_poll():
    payload = {
        "insurer": "Insurer2",
        "member_id": "MOCK-MEM-B-AARAV",
        "policy_id": "MOCK-POL-B-0001",
        "coverage_designation": "primary",
        "patient": {"name": "Aarav Sen"},
        "diagnosis": [{"text": "Complete ACL tear", "icd10": None}],
        "procedures": [{"cpt": "29888", "estimated_amount_paise": 35000000}],
        "estimated_total_paise": 35000000,
    }
    res = client.post("/insurer2/insurance/preauthorization", json=payload)
    assert res.status_code == 202
    req_id = res.json()["request_id"]
    poll = client.get(f"/insurer2/insurance/preauthorization/{req_id}")
    assert poll.status_code == 200
    assert poll.json()["status"] == "pending"
