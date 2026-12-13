"""Effective-status overlay using PostgreSQL link-review snapshots (ADR-0002, design §9.3)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from app.db.stores import LinkReviewSnapshot
from app.impact_engine.models import StatusBasisEntry


@dataclass(frozen=True, slots=True)
class EffectiveStatus:
    evidence_ref: str
    document_status: str
    effective_status: str
    basis: Literal["DOCUMENT", "REVIEW"]
    review_id: int | None


def resolve_effective_statuses(
    links: list[tuple[str, str]],
    snapshot: LinkReviewSnapshot,
) -> tuple[dict[str, EffectiveStatus], list[StatusBasisEntry]]:
    """Resolve effective status per revisioned evidence_ref without cross-revision carry-over (G7)."""
    resolved: dict[str, EffectiveStatus] = {}
    entries: list[StatusBasisEntry] = []
    for evidence_ref, document_status in sorted(set(links)):
        review = snapshot.reviews_by_ref.get(evidence_ref)
        if review is not None:
            eff = EffectiveStatus(
                evidence_ref=evidence_ref,
                document_status=document_status,
                effective_status=review.new_status,
                basis="REVIEW",
                review_id=review.review_id,
            )
        else:
            eff = EffectiveStatus(
                evidence_ref=evidence_ref,
                document_status=document_status,
                effective_status=document_status,
                basis="DOCUMENT",
                review_id=None,
            )
        resolved[evidence_ref] = eff
        entries.append(
            StatusBasisEntry(
                evidence_ref=eff.evidence_ref,
                document_status=eff.document_status,
                effective_status=eff.effective_status,
                basis=eff.basis,
                review_id=eff.review_id,
            )
        )
    return resolved, entries
