"""Final negative coverage for upload limits and revoked case artifacts."""
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.api.cases import _CASES
from backend.main import app

CLIENT = TestClient(app)


def test_http_upload_limits_and_invalid_type_reject_without_mutating_case():
    case_id = CLIENT.post("/api/cases", json={}).json()["case_id"]
    path = f"/api/cases/{case_id}"
    try:
        invalid = CLIENT.post(f"{path}/documents", files={"files": ("document.bin", b"invalid")})
        assert invalid.status_code == 400
        large = CLIENT.post(f"{path}/documents", files={"files": ("user_query.txt", b"x" * (10 * 1024 * 1024 + 1))})
        assert large.status_code == 400 and "limit" in large.json()["detail"]
        with patch("backend.api.cases.MAX_TOTAL_BYTES", 64):
            combined = CLIENT.post(f"{path}/documents", files=[
                ("files", ("user_query.txt", b"x" * 40)), ("files", ("other.txt", b"x" * 40)),
            ])
        assert combined.status_code == 413 and "Combined upload" in combined.json()["detail"]
        assert CLIENT.get(path).json()["documents"] == []
    finally:
        del _CASES[case_id]


def test_artifacts_and_household_summary_are_revoked_after_evidence_changes():
    case_id = CLIENT.post("/api/cases", json={}).json()["case_id"]
    path = f"/api/cases/{case_id}"
    outputs = ("/report/pdf", "/letters/Insurer1", "/letters/Insurer1/pdf",
               "/letters/Insurer2/pdf", "/audio")
    try:
        assert CLIENT.post(f"{path}/run").json()["status"] == "completed"
        assert all(CLIENT.get(path + route).status_code == 200 for route in outputs)
        replacement = CLIENT.post(f"{path}/documents", files={"files": ("user_query.txt", b"Which plan pays first?")})
        assert replacement.status_code == 201
        state = CLIENT.get(path).json()
        assert state["financial_summary"] is None and not state["calculations"] and not state["preauth"]
        assert all(CLIENT.get(path + route).status_code == 400 for route in outputs)
    finally:
        del _CASES[case_id]
