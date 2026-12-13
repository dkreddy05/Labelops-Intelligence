"""Pydantic models for Impact Engine inputs, immutable runs, and module views (O-4, MA-17)."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

IMPACT_RULES_VERSION = "IMPACT-RULES 1.0.0"

DISCLAIMER = (
    "Impact findings are traceability results computed from synthetic source documents. "
    "They are not regulatory determinations, compliance findings or evidence of non-compliance. "
    "MUST_CHANGE means the documented links indicate that content changes if the proposed change "
    "is approved. Only authorized humans approve changes and release labels. Requirements marked "
    "SYNTHETIC_PLACEHOLDER are not real regulatory requirements."
)

Classification = Literal["MUST_CHANGE", "REVIEW_REQUIRED", "UNMAPPED_GAP"]
ModuleName = Literal["authoring", "compliance", "translation", "artwork", "workflow"]


class ValidatedChangeEvent(BaseModel):
    """Change event contract (docs/source-docs/02-engineering-change-order.md §3)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    eco_ref: str = Field(min_length=1)
    eco_content_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    manifest_id: str = Field(pattern=r"^MAN-[0-9a-f]{16}$")

    @field_validator("eco_ref")
    @classmethod
    def _reject_whitespace_or_control(cls, v: str) -> str:
        if v != v.strip() or any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in v):
            raise ValueError("eco_ref must not contain leading/trailing whitespace or control characters")
        return v

    def canonical_request_hash(self, *, method: str = "POST", path: str = "/impact-runs") -> str:
        """Compute canonical SHA-256 request digest scoped to the endpoint."""
        canonical = json.dumps(
            {
                "method": method,
                "path": path,
                "eco_ref": self.eco_ref,
                "eco_content_hash": self.eco_content_hash,
                "manifest_id": self.manifest_id,
            },
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        )
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class StatusBasisEntry(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    evidence_ref: str
    document_status: str
    effective_status: str
    basis: Literal["DOCUMENT", "REVIEW"]
    review_id: int | None = None


class ChangeLineSummary(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    change_line: str
    parameter: str
    old_value: Any
    new_value: Any
    resolved_variant_keys: list[str]
    evidence_ref: str


class ArtworkRef(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    revision: str
    artwork_id: str
    artwork_revision: str


class TraceRowInfo(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    row: str
    requirement: str
    market: str
    status_at_release: str
    effective_status: str
    status_basis: Literal["DOCUMENT", "REVIEW"]
    source_status: str
    source: str
    evidence_ref: str


class ImpactFinding(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    finding_id: str
    classification: Classification
    subject_key: str
    subject_label: str
    link_key: str | None = None
    evidence_ref: str
    derivation_type: str | None = None
    effective_status: str | None = None
    status_basis: Literal["DOCUMENT", "REVIEW"] | None = None
    proposed_content: str | None = None
    label_revisions: list[str] = Field(default_factory=list)
    artwork_refs: list[ArtworkRef] = Field(default_factory=list)
    configurations: list[str] = Field(default_factory=list)
    markets: list[str] = Field(default_factory=list)
    languages: list[str] = Field(default_factory=list)
    packaging: list[str] = Field(default_factory=list)
    trace_rows: list[TraceRowInfo] = Field(default_factory=list)
    trace_warnings: list[str] = Field(default_factory=list)
    unconfigured_applicable_markets: list[str] = Field(default_factory=list)
    non_applicable_config_markets: list[str] = Field(default_factory=list)
    evidence_path: list[str] = Field(default_factory=list)


class ExcludedLink(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    link_key: str
    element: str
    evidence_ref: str
    status_at_release: str
    effective_status: str
    status_basis: Literal["DOCUMENT", "REVIEW"]
    origin: str
    rationale: str | None = None


class DeclaredVsComputed(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    declared_elements: list[str]
    computed_elements: list[str]
    matched: list[str]
    declared_only: list[str]
    computed_additional: list[str]


class ValidationSummary(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    freeze_gaps: list[str]
    runtime_gaps: list[str]
    in_scope_gaps: list[str]
    out_of_scope_gaps: list[str]
    info_notes: list[str]


class ImpactRun(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    run_id: str
    created_at: datetime
    manifest_id: str
    eco_ref: str
    eco_content_hash: str
    build_id: str
    graph_checksum: str
    src_rules_version: str
    impact_rules_version: str
    status_high_water_mark: int
    status_basis: list[StatusBasisEntry]
    change_lines: list[ChangeLineSummary]
    findings: list[ImpactFinding]
    excluded_links: list[ExcludedLink]
    declared_vs_computed: DeclaredVsComputed
    validation_summary: ValidationSummary
    scope_keys: list[str]
    synthetic: bool = True
    disclaimer: str = DISCLAIMER


def project_view(
    run_payload: dict[str, Any],
    module: ModuleName,
    *,
    decided_finding_ids: set[str] | None = None,
) -> dict[str, Any]:
    """Project an immutable ImpactRun into a read-only downstream module view (MA-17)."""
    findings = run_payload.get("findings", [])
    base = {
        "run_id": run_payload["run_id"],
        "eco_ref": run_payload["eco_ref"],
        "manifest_id": run_payload["manifest_id"],
        "module": module,
        "synthetic": run_payload.get("synthetic", True),
        "disclaimer": run_payload["disclaimer"],
    }
    if module == "authoring":
        return {
            **base,
            "targets": [
                {
                    "finding_id": f["finding_id"],
                    "classification": f["classification"],
                    "element": f["subject_key"],
                    "derivation_type": f.get("derivation_type"),
                    "proposed_content": f.get("proposed_content"),
                    "label_revisions": f.get("label_revisions", []),
                }
                for f in findings
                if f["classification"] in {"MUST_CHANGE", "REVIEW_REQUIRED"}
            ],
        }
    if module == "compliance":
        return {
            **base,
            "review_required": [f for f in findings if f["classification"] == "REVIEW_REQUIRED"],
            "unmapped_gaps": [f for f in findings if f["classification"] == "UNMAPPED_GAP"],
            "excluded_links": run_payload.get("excluded_links", []),
            "status_basis": run_payload.get("status_basis", []),
        }
    if module == "translation":
        notes = run_payload.get("validation_summary", {}).get("info_notes", [])
        return {
            **base,
            "affected_configurations": sorted(
                {cfg for f in findings for cfg in f.get("configurations", [])}
            ),
            "languages": sorted({lang for f in findings for lang in f.get("languages", [])}),
            "unmapped_gaps": [f for f in findings if f["classification"] == "UNMAPPED_GAP"],
            "info_notes": notes,
        }
    if module == "artwork":
        revs: dict[str, dict[str, Any]] = {}
        for f in findings:
            for art in f.get("artwork_refs", []):
                revs[art["revision"]] = art
        return {
            **base,
            "artwork_revisions": [revs[k] for k in sorted(revs)],
            "must_change_elements": [
                {
                    "finding_id": f["finding_id"],
                    "element": f["subject_key"],
                    "proposed_content": f.get("proposed_content"),
                    "packaging": f.get("packaging", []),
                }
                for f in findings
                if f["classification"] == "MUST_CHANGE"
            ],
        }
    decided = decided_finding_ids or set()
    finding_ids = {f["finding_id"] for f in findings}
    return {
        **base,
        "eco_content_hash": run_payload["eco_content_hash"],
        "total_findings": len(findings),
        "decided_findings": len(finding_ids & decided),
        "pending_findings": sorted(finding_ids - decided),
        "declared_vs_computed": run_payload.get("declared_vs_computed", {}),
        "ready_for_ccb_approval": len(finding_ids - decided) == 0,
    }
