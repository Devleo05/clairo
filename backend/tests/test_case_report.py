"""Released report downloads and household unknown propagation."""
import fitz
from fastapi.testclient import TestClient

from backend.api.cases import _CASES
from backend.main import app


def test_report_and_household_totals_share_released_backend_figures():
    client = TestClient(app)
    case_id = client.post("/api/cases", json={}).json()["case_id"]
    path = f"/api/cases/{case_id}"
    try:
        assert client.get(f"{path}/report/pdf").status_code == 400
        blocked = client.post(f"{path}/run?insurer_scenario=timeout").json()
        assert blocked["financial_summary"] is None
        assert client.get(f"{path}/report/pdf").status_code == 400

        state = client.post(f"{path}/run").json()
        summary = state["financial_summary"]
        assert summary["household"]["billed_paise"] == 48_000_000
        assert summary["household"]["eligible_paise"] == 48_000_000
        assert summary["household"]["primary_payment_paise"] == 37_300_000
        assert summary["household"]["secondary_payment_paise"] == 10_700_000
        assert summary["household"]["patient_responsibility_paise"] == 0
        assert summary["claims"][0]["secondary_payment_paise"] == 9_800_000
        assert summary["claims"][0]["patient_responsibility_paise"] == 0
        assert summary["claims"][1]["primary_payment_paise"] == 2_100_000
        assert summary["claims"][1]["secondary_payment_paise"] == 900_000
        assert summary["claims"][1]["patient_responsibility_paise"] == 0
        assert client.get(path).json()["financial_summary"] == summary

        response = client.get(f"{path}/report/pdf")
        assert response.status_code == 200
        assert "attachment" in response.headers["content-disposition"]
        with fitz.open(stream=response.content, filetype="pdf") as pdf:
            text = "\n".join(page.get_text() for page in pdf)
        for expected in (
            "INR 4,80,000", "INR 3,73,000", "INR 1,07,000", "INR 98,000", "INR 0",
            "Insurer1", "Insurer2", "Validation and audit trail", "eligibility CPT 29888",
        ):
            assert expected in text
    finally:
        del _CASES[case_id]
