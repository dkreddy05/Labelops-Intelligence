"""Runtime re-evaluation of status-dependent coverage gaps (design §9.3, G8)."""

from __future__ import annotations

from app.impact_engine.overlay import EffectiveStatus
from app.source_docs import ids
from app.source_docs.reader import DocumentSet
from app.source_docs.validation.result import Finding, Severity
from app.source_docs.validation.rules import validate_document_set


def collect_judgement_links(docs: DocumentSet) -> list[tuple[str, str]]:
    """Collect every (evidence_ref, document_status) for DERIVED_FROM and SATISFIED_BY links."""
    links: list[tuple[str, str]] = []
    lcs_ref = docs.lcs.doc_ref
    for element in docs.lcs_model.label_elements:
        for link in element.derived_from:
            links.append((f"{lcs_ref}#{element.element_id}/{link.link_id}", link.verification.status))
    rtm_ref = docs.rtm.doc_ref
    for row in docs.rtm_model.trace_rows:
        links.append((f"{rtm_ref}#{row.row_id}", row.verification.status))
    return links


def _is_rejected(
    evidence_ref: str,
    doc_status: str,
    effective: dict[str, EffectiveStatus],
) -> bool:
    eff = effective.get(evidence_ref)
    status = eff.effective_status if eff is not None else doc_status
    return status == "REJECTED"


def evaluate_runtime_gaps(
    docs: DocumentSet,
    effective: dict[str, EffectiveStatus],
) -> tuple[list[Finding], list[Finding], list[str]]:
    """Return (freeze_gaps, runtime_gaps, info_notes) applying the effective-status snapshot.

    Re-evaluates status-dependent rules (V-10, V-11, V-15) against PostgreSQL
    effective statuses and keeps status-independent rules (V-12, V-13, V-14)
    from document validation.
    """
    freeze_report = validate_document_set(docs)
    freeze_gaps = list(freeze_report.gaps)
    info_notes = [f"{f.rule}: {f.subject} — {f.message}" for f in freeze_report.infos]

    token = ids.product_token(docs.ps_model.product_ref)
    lcs_ref = docs.lcs.doc_ref
    rtm_ref = docs.rtm.doc_ref
    ps_ref = docs.ps.doc_ref

    runtime_gaps: list[Finding] = [g for g in freeze_gaps if g.rule not in {"V-10", "V-11", "V-15"}]

    # V-10: element covered by a non-REJECTED trace row or no_requirement assessment.
    traced_elements: set[str] = set()
    for row in docs.rtm_model.trace_rows:
        ref = f"{rtm_ref}#{row.row_id}"
        if not _is_rejected(ref, row.verification.status, effective):
            parsed = ids.EvidenceRef.parse(row.element)
            if parsed.locator:
                traced_elements.add(parsed.locator)
    for element in docs.lcs_model.label_elements:
        if element.element_id not in traced_elements and element.no_requirement is None:
            runtime_gaps.append(
                Finding(
                    "V-10",
                    Severity.GAP,
                    f"{lcs_ref}#{element.element_id}",
                    f"{element.element_id} is not covered by any non-REJECTED trace row (effective status)",
                    (ids.scoped_key(token, element.element_id),),
                )
            )

    # V-11: every requirement x market in applies_in has a non-REJECTED trace row.
    for req in docs.rtm_model.requirements:
        for market in req.applies_in:
            active_rows = [
                r
                for r in docs.rtm_model.trace_rows
                if str(r.req_id) == str(req.req_id)
                and str(r.market) == str(market)
                and not _is_rejected(f"{rtm_ref}#{r.row_id}", r.verification.status, effective)
            ]
            if not active_rows:
                runtime_gaps.append(
                    Finding(
                        "V-11",
                        Severity.GAP,
                        f"{rtm_ref}#{req.req_id}/{market}",
                        f"{req.req_id} has no non-REJECTED trace row for {market} (effective status)",
                        (ids.scoped_key(token, req.req_id), ids.ref_key(market)),
                    )
                )

    # V-15: every parameter covered by a non-REJECTED DERIVED_FROM or listed in non_label_parameters.
    linked_params: set[str] = set()
    for element in docs.lcs_model.label_elements:
        for link in element.derived_from:
            ref = f"{lcs_ref}#{element.element_id}/{link.link_id}"
            if not _is_rejected(ref, link.verification.status, effective):
                loc = ids.EvidenceRef.parse(link.parameter).locator
                if loc:
                    linked_params.add(loc)
    non_label = {ids.EvidenceRef.parse(n.parameter).locator for n in docs.lcs_model.non_label_parameters}
    for param in sorted(docs.ps_model.parameters, key=lambda p: p.param_id):
        if param.param_id not in linked_params and param.param_id not in non_label:
            runtime_gaps.append(
                Finding(
                    "V-15",
                    Severity.GAP,
                    f"{ps_ref}#{param.param_id}",
                    f"{param.param_id} has no non-REJECTED derived_from link and is not in non_label_parameters",
                    (ids.scoped_key(token, param.param_id),),
                )
            )

    runtime_gaps.sort(key=lambda f: f.gap_id or f.subject)
    return freeze_gaps, runtime_gaps, info_notes
