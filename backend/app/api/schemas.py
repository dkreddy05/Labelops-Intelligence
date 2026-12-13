"""Strict Pydantic v2 request schemas for the FastAPI layer."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class FreezeManifestRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    frozen_by: str = Field(min_length=1)
    frozen_by_role: str | None = Field(default=None, min_length=1)


class BuildGraphRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    manifest_id: str = Field(pattern=r"^MAN-[0-9a-f]{16}$")


class LinkReviewRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    evidence_ref: str = Field(min_length=1)
    doc_ref: str = Field(min_length=1)
    previous_status: Literal["VERIFIED", "UNVERIFIED", "REJECTED"]
    new_status: Literal["VERIFIED", "UNVERIFIED", "REJECTED"]
    reviewer_id: str = Field(min_length=1)
    reviewer_role: str = Field(min_length=1)
    rationale: str = Field(min_length=1)
    manifest_id: str | None = Field(default=None, pattern=r"^MAN-[0-9a-f]{16}$")


class FindingDecisionRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    finding_id: str = Field(min_length=1)
    decision: Literal["ACCEPTED", "ACTIONED", "DEFERRED", "DISPUTED"]
    decided_by_id: str = Field(min_length=1)
    decided_by_role: str = Field(min_length=1)
    rationale: str = Field(min_length=1)


class CcbDecisionRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    run_id: str = Field(min_length=1)
    decision: Literal["APPROVED", "REJECTED"]
    decided_by_id: str = Field(min_length=1)
    decided_by_role: str = Field(min_length=1)
    rationale: str = Field(min_length=1)


class EcoTransitionRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    to_state: Literal[
        "PROPOSED",
        "UNDER_IMPACT_ASSESSMENT",
        "APPROVED",
        "REJECTED",
        "IMPLEMENTED",
        "CANCELLED",
    ]
    actor_id: str = Field(min_length=1)
    actor_role: str = Field(min_length=1)
    rationale: str = Field(min_length=1)
    ccb_decision_id: int | None = None
    run_id: str | None = Field(default=None, min_length=1)
    manifest_id: str | None = Field(default=None, pattern=r"^MAN-[0-9a-f]{16}$")
    implemented_ps_ref: str | None = Field(default=None, min_length=1)
