"""Typed in-process HTTP client for the fictional insurer service."""
from __future__ import annotations

import asyncio
from typing import Any, Callable, Literal, TypeVar

import httpx
from fastapi import FastAPI
from pydantic import BaseModel, Field, ValidationError

from backend.api.mock_insurers import PreauthRequest, router


mock_app = FastAPI()
mock_app.include_router(router)
Audit = Callable[[str], None]
ResponseModel = TypeVar("ResponseModel", bound=BaseModel)


class InsurerError(Exception):
    """An insurer response could not safely be used."""


class Policy(BaseModel):
    insurer: str
    plan: str
    config_version: str
    status: str
    primary_policyholder: dict[str, Any]
    dependents: list[dict[str, Any]]
    rounding_mode: str


class Member(BaseModel):
    name: str
    policy_id: str
    role: Literal["policyholder", "dependent"]


class Eligibility(BaseModel):
    active: bool
    service_covered: bool | None
    preauth_required: bool | None


class Coverage(BaseModel):
    treatment_coverage: dict[str, dict[str, Any]]
    exclusions: list[Any]


class Coinsurance(BaseModel):
    insurer_pct_bp: int = Field(ge=0, le=10_000)


class Benefits(BaseModel):
    currency: Literal["INR"]
    money_unit: Literal["paise"]
    config_version: str
    remaining_deductible_paise: int = Field(ge=0)
    remaining_limit_paise: int = Field(ge=0)
    copay_paise: int = Field(ge=0)
    coinsurance: Coinsurance
    calculation_order: list[str]


class CobRules(BaseModel):
    ordering_rules: list[dict[str, Any]]
    secondary_contribution: dict[str, Any]
    restrictions: dict[str, Any]


class PreauthStatus(BaseModel):
    request_id: str
    status: Literal["submitted", "pending", "approved", "rejected", "clarification_required"]


# Fixture identifiers address the APIs. Coverage, amounts and order come from responses.
POLICY_IDS = {"Insurer1": "MOCK-POL-A-0001", "Insurer2": "MOCK-POL-B-0001"}
MEMBER_IDS = {
    "Aarav Sen": {"Insurer1": "MOCK-MEM-A-AARAV", "Insurer2": "MOCK-MEM-B-AARAV"},
    "Priya Sen": {"Insurer1": "MOCK-MEM-A-PRIYA", "Insurer2": "MOCK-MEM-B-PRIYA"},
}


class InsurerClient:
    def __init__(self, audit: Audit, scenario: str | None = None):
        self.audit = audit
        self.scenario = scenario

    async def _request(
        self, client: httpx.AsyncClient, method: str, path: str,
        model: type[ResponseModel], *, payload: dict | None = None,
        cpt: str | None = None,
    ) -> ResponseModel:
        headers = {"X-Mock-Scenario": self.scenario} if self.scenario else {}
        attempts = 2 if method == "GET" else 1
        insurer, _, operation, *_ = path.split("/")[1:]
        tool = f"{insurer} {operation}" + (f" CPT {cpt}" if cpt else "")
        for attempt in range(1, attempts + 1):
            try:
                response = await asyncio.wait_for(client.request(
                    method, path, headers=headers, json=payload,
                    params={"cpt": cpt} if cpt else None,
                ), timeout=3)
                self.audit(f"{tool} attempt {attempt}: HTTP {response.status_code}")
                if response.is_success:
                    return model.model_validate(response.json())
                if response.status_code not in {500, 502, 503, 504}:
                    break
            except (TimeoutError, httpx.TransportError):
                self.audit(f"{tool} attempt {attempt}: transport unavailable")
            except (ValidationError, ValueError):
                self.audit(f"{tool}: invalid response")
                break
            if attempt < attempts:
                await asyncio.sleep(0.05)
        raise InsurerError(f"{tool} unavailable or returned an unusable response")

    def _client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            transport=httpx.ASGITransport(app=mock_app, raise_app_exceptions=False),
            base_url="http://fictional-insurers",
        )

    async def _lookup(self, patient: str, cpts: list[str]) -> dict[str, dict]:
        snapshots = {}
        async with self._client() as client:
            for insurer, member_id in MEMBER_IDS[patient].items():
                prefix = f"/{insurer}/insurance"
                policy_id = POLICY_IDS[insurer]
                policy = await self._request(client, "GET", f"{prefix}/policies/{policy_id}", Policy)
                member = await self._request(client, "GET", f"{prefix}/members/{member_id}", Member)
                eligibility = await self._request(client, "GET", f"{prefix}/eligibility/{member_id}", Eligibility)
                if (policy.status != "active" or not eligibility.active or member.name != patient
                        or member.policy_id != policy_id or policy.insurer != insurer):
                    raise InsurerError(f"{insurer} did not verify active coverage for the case member")
                coverage = await self._request(client, "GET", f"{prefix}/coverage/{member_id}", Coverage)
                benefits = await self._request(client, "GET", f"{prefix}/benefits/{member_id}", Benefits)
                rules = await self._request(client, "GET", f"{prefix}/cob-rules/{member_id}", CobRules)
                if benefits.config_version != policy.config_version:
                    raise InsurerError(f"{insurer} returned inconsistent policy versions")
                requirements = {}
                for cpt in cpts:
                    service = await self._request(client, "GET", f"{prefix}/eligibility/{member_id}", Eligibility, cpt=cpt)
                    if not service.active:
                        raise InsurerError(f"{insurer} did not verify active procedure eligibility")
                    configured = coverage.treatment_coverage.get(cpt, {})
                    if configured.get("covered") != service.service_covered:
                        raise InsurerError(f"{insurer} returned inconsistent procedure coverage")
                    requirements[cpt] = service.preauth_required
                snapshots[insurer] = {
                    **policy.model_dump(), **benefits.model_dump(), **coverage.model_dump(),
                    "cob_rules": rules.model_dump(), "preauth_requirements": requirements,
                    "member_id": member_id, "policy_id": policy_id, "verified_role": member.role,
                }
        return snapshots

    def lookup(self, patient: str, cpts: list[str]) -> dict[str, dict]:
        if patient not in MEMBER_IDS:
            raise InsurerError("No fictional membership identifiers for the case patient")
        return asyncio.run(self._lookup(patient, cpts))

    async def _preauth(self, insurer: str, payload: PreauthRequest | None, request_id: str | None) -> PreauthStatus:
        async with self._client() as client:
            path = f"/{insurer}/insurance/preauthorization"
            if payload is not None:
                return await self._request(client, "POST", path, PreauthStatus, payload=payload.model_dump())
            return await self._request(client, "GET", f"{path}/{request_id}", PreauthStatus)

    def submit(self, payload: PreauthRequest) -> PreauthStatus:
        return asyncio.run(self._preauth(payload.insurer, payload, None))

    def poll(self, insurer: str, request_id: str) -> PreauthStatus:
        return asyncio.run(self._preauth(insurer, None, request_id))
