"""In-process HTTP client for the fictional mock insurer API."""

from __future__ import annotations

from typing import Any, Optional

from fastapi.testclient import TestClient

from backend.api.mock_insurers import PreauthRequest


PRIMARY_MEMBER_IDS = {
    "Insurer1": "MOCK-MEM-A-PRIYA",
    "Insurer2": "MOCK-MEM-B-AARAV",
}
PERSON_MEMBER_IDS = {
    ("Insurer1", "Priya Sen"): "MOCK-MEM-A-PRIYA",
    ("Insurer1", "Aarav Sen"): "MOCK-MEM-A-AARAV",
    ("Insurer2", "Aarav Sen"): "MOCK-MEM-B-AARAV",
    ("Insurer2", "Priya Sen"): "MOCK-MEM-B-PRIYA",
}


class MockInsurerError(RuntimeError):
    def __init__(self, operation: str, status_code: int, detail: Any):
        self.operation = operation
        self.status_code = status_code
        self.detail = detail
        super().__init__("{} returned HTTP {}".format(operation, status_code))


class MockInsurerClient:
    """Call the same FastAPI routes exposed to the dashboard over an in-process ASGI client."""

    def __init__(self, scenario: Optional[str] = None):
        # Delayed import avoids a module cycle: main imports both API routers and the orchestrator.
        from backend.main import app

        self.client = TestClient(app)
        self.scenario = scenario
        self.calls: list[tuple[str, str, int]] = []

    def _request(
        self,
        method: str,
        path: str,
        operation: str,
        *,
        params: Optional[dict[str, Any]] = None,
        payload: Optional[dict[str, Any]] = None,
        scenario: Optional[str] = None,
        include_scenario: bool = True,
    ) -> dict[str, Any]:
        use_scenario = (self.scenario if scenario is None else scenario) if include_scenario else None
        headers = {"X-Mock-Scenario": use_scenario} if use_scenario else {}
        response = self.client.request(method, path, params=params, json=payload, headers=headers)
        self.calls.append((method, operation, response.status_code))
        if not response.is_success:
            try:
                detail = response.json().get("detail", response.text)
            except ValueError:
                detail = response.text
            raise MockInsurerError(operation, response.status_code, detail)
        return response.json()

    def load_policy_bundle(
        self,
        required_codes: dict[str, list[str]],
    ) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
        """Fetch policy, member, coverage, benefit, COB and eligibility data from API routes."""
        policies: dict[str, dict[str, Any]] = {}
        eligibility: list[dict[str, Any]] = []
        for insurer in ("Insurer1", "Insurer2"):
            key = insurer.lower()
            primary_id = PRIMARY_MEMBER_IDS[insurer]
            member = self._request(
                "GET", "/{}/insurance/members/{}".format(key, primary_id), "member lookup"
            )
            policy = self._request(
                "GET", "/{}/insurance/policies/{}".format(key, member["policy_id"]), "policy lookup"
            )
            coverage = self._request(
                "GET", "/{}/insurance/coverage/{}".format(key, primary_id), "coverage lookup"
            )
            benefits = self._request(
                "GET", "/{}/insurance/benefits/{}".format(key, primary_id), "benefits lookup"
            )
            cob_rules = self._request(
                "GET", "/{}/insurance/cob-rules/{}".format(key, primary_id), "COB rules lookup"
            )
            policy["treatment_coverage"] = coverage["treatment_coverage"]
            for field in (
                "currency", "money_unit", "deductible_paise", "remaining_deductible_paise",
                "coinsurance", "copay_paise", "annual_limit_paise", "remaining_limit_paise",
                "calculation_order", "config_version",
            ):
                policy[field] = benefits[field]
            policy["cob_rules"] = {key: value for key, value in cob_rules.items() if not key.startswith("_") and key != "member_id"}
            policies[insurer] = policy

            members = [policy["primary_policyholder"], *policy.get("dependents", [])]
            for covered_person in members:
                for code in required_codes.get(covered_person["name"], []):
                    eligibility.append(self._request(
                        "GET",
                        "/{}/insurance/eligibility/{}".format(key, covered_person["member_id"]),
                        "eligibility lookup",
                        params={"cpt": code},
                    ) | {"insurer": insurer, "patient": covered_person["name"], "cpt": code})
        return policies, eligibility

    def submit_preauth(
        self,
        insurer: str,
        patient_name: str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        key = insurer.lower()
        member_id = PERSON_MEMBER_IDS[(insurer, patient_name)]
        member = self._request(
            "GET", "/{}/insurance/members/{}".format(key, member_id), "pre-authorization member lookup"
        )
        request = PreauthRequest(
            insurer=insurer,
            member_id=member_id,
            policy_id=member["policy_id"],
            patient=payload["patient"],
            coverage_designation=payload["coverage_designation"],
            diagnosis=[
                item if isinstance(item, dict) else {"text": str(item)}
                for item in payload["diagnosis"]
            ],
            procedures=payload["procedures"],
            estimated_total_paise=payload["estimated_total_paise"],
            clinical_evidence=[
                item if isinstance(item, dict) else {"source_filename": str(item)}
                for item in payload.get("clinical_evidence", [])
            ],
            missing_fields=payload.get("missing_fields", []),
        )
        submitted = self._request(
            "POST",
            "/{}/insurance/preauthorization".format(key),
            "pre-authorization submission",
            payload=request.model_dump(),
            scenario=self.scenario,
        )
        status = self._request(
            "GET",
            "/{}/insurance/preauthorization/{}".format(key, submitted["request_id"]),
            "pre-authorization status poll",
            include_scenario=False,
        )
        return {**submitted, "status": status["status"], "status_details": status}

    def close(self) -> None:
        self.client.close()
