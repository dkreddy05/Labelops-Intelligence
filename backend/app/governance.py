"""Governance enforcement: REF actor authorization and W-05 implementation gates.

IMPORTANT SECURITY BOUNDARY (PROTOTYPE):
    ``verify_ref_actor`` validates that client-supplied actor IDs and roles exist in the
    manifest-pinned ``REF-LABELOPS`` revision, carry ``human_only=True``, match user
    role memberships, and are permitted for the requested operation. However, client-supplied
    actor IDs are **not** cryptographically authenticated in the current prototype (there is
    no JWT/OIDC/mTLS middleware binding an HTTP caller to a verified ``USR-*`` identity).
    REF validation enforces domain/audit governance rules and does **not** replace real
    authentication or identity binding in production.
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import cast

from app.source_docs.ids import EvidenceRef
from app.source_docs.manifest import Manifest
from app.source_docs.models import (
    EngineeringChangeOrder,
    LabelContentSpecification,
    ProductSpecification,
    ReferenceData,
    RegulatoryTraceabilityMatrix,
)
from app.source_docs.reader import parse_document, sha256_of
from app.source_docs.validation.rules import _same_value, resolved_variants

PROHIBITED_DECISION_ACTORS = frozenset({"AI", "SYSTEM", "IMPACT_ENGINE"})

MANIFEST_FREEZE_ROLES = frozenset(
    {
        "ENGINEERING_LEAD",
        "QUALITY",
        "LABELING_LEAD",
        "REGULATORY_AFFAIRS_LEAD",
    }
)

LINK_REVIEW_ROLES = frozenset(
    {
        "LABELING_SPECIALIST",
        "LABELING_LEAD",
        "REGULATORY_AFFAIRS_SPECIALIST",
        "REGULATORY_AFFAIRS_LEAD",
    }
)

FINDING_DECISION_ROLES = frozenset(
    {
        "LABELING_LEAD",
        "LABELING_SPECIALIST",
        "REGULATORY_AFFAIRS_LEAD",
        "REGULATORY_AFFAIRS_SPECIALIST",
        "ENGINEERING_LEAD",
        "QUALITY",
        "MANUFACTURING_ENGINEER",
    }
)

CCB_DECISION_ROLES = frozenset({"CCB_CHAIR", "CCB_MEMBER"})

ECO_TRANSITION_ROLES: dict[str, frozenset[str]] = {
    "PROPOSED": frozenset(
        {
            "MANUFACTURING_ENGINEER",
            "ENGINEERING_LEAD",
            "LABELING_LEAD",
            "QUALITY",
            "REGULATORY_AFFAIRS_LEAD",
        }
    ),
    "UNDER_IMPACT_ASSESSMENT": frozenset(
        {
            "LABELING_LEAD",
            "ENGINEERING_LEAD",
            "QUALITY",
            "REGULATORY_AFFAIRS_LEAD",
            "CCB_CHAIR",
        }
    ),
    "APPROVED": CCB_DECISION_ROLES,
    "REJECTED": CCB_DECISION_ROLES,
    "IMPLEMENTED": frozenset(
        {
            "ENGINEERING_LEAD",
            "MANUFACTURING_ENGINEER",
            "QUALITY",
            "LABELING_LEAD",
        }
    ),
    "CANCELLED": frozenset(
        {
            "MANUFACTURING_ENGINEER",
            "ENGINEERING_LEAD",
            "QUALITY",
            "LABELING_LEAD",
            "REGULATORY_AFFAIRS_LEAD",
            "CCB_CHAIR",
        }
    ),
}


class ActorAuthorizationError(PermissionError):
    """Raised when an actor fails human-only, REF membership, or role permission checks."""


class GovernanceConflictError(ValueError):
    """Raised when a governance gate (such as W-05 or REF pinning) is violated."""


def check_basic_human_actor(actor_id: str, actor_role: str | None = None) -> None:
    """Reject whitespace padding/empty strings and prohibited non-human actor literals."""
    if not actor_id or actor_id != actor_id.strip():
        raise ActorAuthorizationError("Actor ID must be non-empty without surrounding whitespace")
    if actor_id.upper() in PROHIBITED_DECISION_ACTORS:
        raise ActorAuthorizationError("Only authorized humans may record reviews or decisions (ADR-0002)")
    if actor_role is not None:
        if not actor_role or actor_role != actor_role.strip():
            raise ActorAuthorizationError("Actor role must be non-empty without surrounding whitespace")
        if actor_role.upper() in PROHIBITED_DECISION_ACTORS:
            raise ActorAuthorizationError("Only authorized humans may record reviews or decisions (ADR-0002)")


def verify_ref_actor(
    ref_model: ReferenceData,
    *,
    actor_id: str,
    actor_role: str | None = None,
    allowed_roles: frozenset[str],
) -> tuple[str, str]:
    """Validate actor identity, ``human_only`` role flag, membership, and operation permission."""
    check_basic_human_actor(actor_id, actor_role)

    users_by_id = {u.user_id: u for u in ref_model.users}
    roles_by_id = {r.role_id: r for r in ref_model.roles}

    user = users_by_id.get(actor_id)
    if user is None:
        raise ActorAuthorizationError(f"Actor {actor_id!r} is not defined in {ref_model.doc_ref}")

    if actor_role is not None:
        role_obj = roles_by_id.get(actor_role)
        if role_obj is None:
            raise ActorAuthorizationError(f"Role {actor_role!r} is not defined in {ref_model.doc_ref}")
        if role_obj.human_only is not True:
            raise ActorAuthorizationError(f"Role {actor_role!r} is not marked human_only=true")
        if actor_role not in user.roles:
            raise ActorAuthorizationError(f"User {actor_id!r} does not hold role {actor_role!r}")
        if actor_role not in allowed_roles:
            raise ActorAuthorizationError(f"Role {actor_role!r} is not permitted for this operation")
        return actor_id, actor_role

    human_roles = [
        r for r in user.roles if r in roles_by_id and roles_by_id[r].human_only is True
    ]
    if not human_roles:
        raise ActorAuthorizationError(f"User {actor_id!r} holds no valid human_only REF roles")
    permitted = [r for r in human_roles if r in allowed_roles]
    if not permitted:
        raise ActorAuthorizationError(f"User {actor_id!r} has no role permitted for this operation")
    return actor_id, permitted[0]


def _parse_manifest_pinned_doc(manifest: Manifest, doc_type: str, data_root: Path) -> object:
    try:
        entry = manifest.entry(doc_type)
    except StopIteration as exc:
        raise GovernanceConflictError(f"manifest {manifest.manifest_id} is missing {doc_type} entry") from exc
    resolved_root = data_root.resolve()
    path = (data_root / entry.path).resolve()
    if not path.is_relative_to(resolved_root):
        raise GovernanceConflictError(f"{entry.doc_ref}: pinned path escapes data_root")
    if not path.is_file():
        raise GovernanceConflictError(f"{entry.doc_ref}: pinned file {entry.path} is missing")
    actual_sha = sha256_of(path)
    if actual_sha != entry.sha256:
        raise GovernanceConflictError(f"{entry.doc_ref}: file hash mismatch against manifest {manifest.manifest_id}")
    parsed, findings = parse_document(path)
    if parsed is None:
        msg = "; ".join(str(f) for f in findings)
        raise GovernanceConflictError(f"{entry.doc_ref}: pinned file failed to parse: {msg}")
    return parsed.model


def load_pinned_ref_model(manifest: Manifest, data_root: Path) -> ReferenceData:
    """Load the ``REFERENCE_DATA`` revision pinned by ``manifest`` with SHA-256 verification."""
    model = cast(ReferenceData, _parse_manifest_pinned_doc(manifest, "REFERENCE_DATA", data_root))
    if model.status != "RELEASED":
        raise GovernanceConflictError(f"{model.doc_ref}: REF document status is {model.status!r}, expected RELEASED")
    return model


def _resolve_implementing_ps_path(
    *,
    eco_ref: str,
    baseline_ps: ProductSpecification,
    data_root: Path,
    implemented_ps_ref: str | None,
) -> Path:
    source_docs = data_root / "source-docs"
    if implemented_ps_ref is not None:
        try:
            parsed_ref = EvidenceRef.parse(implemented_ps_ref)
        except ValueError as exc:
            raise GovernanceConflictError(f"W-05: invalid implementing PS reference {implemented_ps_ref!r}") from exc
        if parsed_ref.locator is not None or not parsed_ref.doc_id.startswith("PS-"):
            raise GovernanceConflictError(f"W-05: {implemented_ps_ref!r} is not a Product Specification revision")
        ps_path = source_docs / f"{parsed_ref.doc_ref}.yaml"
        if not ps_path.is_file():
            raise GovernanceConflictError(f"W-05: implementing PS {parsed_ref.doc_ref} not found at {ps_path.name}")
        return ps_path

    candidates: list[Path] = []
    for path in sorted(source_docs.glob(f"{baseline_ps.doc_id}@*.yaml")):
        parsed, _ = parse_document(path)
        if parsed is None or parsed.doc_type != "PRODUCT_SPEC":
            continue
        ps_model = cast(ProductSpecification, parsed.model)
        if ps_model.status != "RELEASED" or str(ps_model.revision) <= str(baseline_ps.revision):
            continue
        if any(
            ch.eco_ref == eco_ref and str(ch.revision) == str(ps_model.revision)
            for ch in ps_model.change_history
        ):
            candidates.append(path)
    if not candidates:
        raise GovernanceConflictError(
            f"W-05 requires a RELEASED {baseline_ps.doc_id} revision referencing {eco_ref} in change_history"
        )
    if len(candidates) > 1:
        names = ", ".join(p.name for p in candidates)
        raise GovernanceConflictError(f"W-05: multiple implementing PS revisions found ({names}); specify one")
    return candidates[0]


def verify_w05_implementation(
    *,
    eco_ref: str,
    manifest: Manifest,
    data_root: Path,
    implemented_ps_ref: str | None = None,
) -> str:
    """Enforce W-05 for ``APPROVED -> IMPLEMENTED`` using ``parse_document()``.

    Verifies:
      1. Implementing PS exists, parses cleanly, and is ``RELEASED``.
      2. Its ``doc_id`` and ``product_ref`` match the ECO baseline.
      3. It is a newer, distinct revision from the baseline PS (and matches requested ref).
      4. Its ``change_history`` references both ``eco_ref`` and its own revision.
      5. Every changed parameter & resolved baseline variant stays ``ACTIVE`` and carries the approved ``new_value``.
      6. No unrelated variant or parameter satisfies the ECO change lines.
    """
    eco = cast(EngineeringChangeOrder, _parse_manifest_pinned_doc(manifest, "ECO", data_root))
    if eco.doc_ref != eco_ref:
        raise GovernanceConflictError(f"W-05: manifest {manifest.manifest_id} pins {eco.doc_ref}, not {eco_ref}")
    baseline_ps = cast(ProductSpecification, _parse_manifest_pinned_doc(manifest, "PRODUCT_SPEC", data_root))

    ps_path = _resolve_implementing_ps_path(
        eco_ref=eco_ref,
        baseline_ps=baseline_ps,
        data_root=data_root,
        implemented_ps_ref=implemented_ps_ref,
    )
    parsed_impl, problems = parse_document(ps_path)
    if parsed_impl is None or parsed_impl.doc_type != "PRODUCT_SPEC":
        msg = "; ".join(str(f) for f in problems) or "not a PRODUCT_SPEC document"
        raise GovernanceConflictError(f"W-05: implementing PS {ps_path.name} failed validation: {msg}")
    impl_ps = cast(ProductSpecification, parsed_impl.model)

    if implemented_ps_ref is not None and impl_ps.doc_ref != implemented_ps_ref:
        raise GovernanceConflictError(
            f"W-05: {ps_path.name} declares doc_ref {impl_ps.doc_ref}, expected {implemented_ps_ref}"
        )

    # 1. Status RELEASED
    if impl_ps.status != "RELEASED":
        raise GovernanceConflictError(f"W-05: implementing PS {impl_ps.doc_ref} is {impl_ps.status}, must be RELEASED")

    # 2. Same doc_id & product_ref as ECO/baseline
    if (
        impl_ps.doc_id != baseline_ps.doc_id
        or str(impl_ps.product_ref) != str(eco.product_ref)
        or str(impl_ps.product.product_ref) != str(eco.product_ref)
    ):
        raise GovernanceConflictError(
            f"W-05: {impl_ps.doc_ref} ({impl_ps.product_ref}) does not match baseline "
            f"{baseline_ps.doc_id} ({eco.product_ref})"
        )

    # 3. Different (newer) revision from baseline PS
    if str(impl_ps.revision) <= str(baseline_ps.revision):
        raise GovernanceConflictError(
            f"W-05: implementing PS {impl_ps.doc_ref} must be a newer revision than baseline {baseline_ps.doc_ref}"
        )

    # 4. change_history references both eco_ref AND impl_ps.revision
    if not any(
        ch.eco_ref == eco_ref and str(ch.revision) == str(impl_ps.revision)
        for ch in impl_ps.change_history
    ):
        raise GovernanceConflictError(
            f"W-05: {impl_ps.doc_ref} change_history must include an entry for revision {impl_ps.revision} "
            f"referencing {eco_ref}"
        )

    # Guard against duplicate variant_id / param_id collapsing in dict lookups
    dup_variants = [vid for vid, cnt in Counter(v.variant_id for v in impl_ps.variants).items() if cnt > 1]
    if dup_variants:
        raise GovernanceConflictError(f"W-05: duplicate variant_id(s) in {impl_ps.doc_ref}: {', '.join(dup_variants)}")
    dup_params = [pid for pid, cnt in Counter(p.param_id for p in impl_ps.parameters).items() if cnt > 1]
    if dup_params:
        raise GovernanceConflictError(f"W-05: duplicate param_id(s) in {impl_ps.doc_ref}: {', '.join(dup_params)}")

    # 5 & 6. Every applicable changed parameter + resolved baseline variant has approved new_value
    baseline_variants = {v.variant_id: v for v in baseline_ps.variants}
    impl_variants = {v.variant_id: v for v in impl_ps.variants}
    impl_params = {p.param_id: p for p in impl_ps.parameters}

    for change in eco.changes:
        param_id = EvidenceRef.parse(change.parameter).locator
        if param_id is None:
            raise GovernanceConflictError(f"W-05: invalid change parameter reference {change.parameter!r}")
        target_param = impl_params.get(param_id)
        if target_param is None:
            raise GovernanceConflictError(
                f"W-05: implementing PS {impl_ps.doc_ref} is missing parameter {param_id}"
            )
        target_variants = resolved_variants(baseline_variants, change)
        if not target_variants:
            raise GovernanceConflictError(f"W-05: change {change.change_id} resolved to zero baseline variants")
        values_by_variant: dict[str, list[object]] = {}
        for entry in target_param.values:
            values_by_variant.setdefault(entry.variant, []).append(entry.value)
        for variant_id in target_variants:
            impl_var = impl_variants.get(variant_id)
            if impl_var is None or impl_var.status != "ACTIVE":
                raise GovernanceConflictError(
                    f"W-05: implementing PS {impl_ps.doc_ref} variant {variant_id} is missing or not ACTIVE"
                )
            matched = values_by_variant.get(variant_id, [])
            if len(matched) != 1 or not _same_value(matched[0], change.new_value):
                actual_val = matched[0] if matched else None
                raise GovernanceConflictError(
                    f"W-05: {impl_ps.doc_ref}#{param_id} for {variant_id} is {actual_val!r}, "
                    f"expected {change.new_value!r}"
                )

    return str(impl_ps.doc_ref)


def parse_link_review_ref(*, evidence_ref: str, doc_ref: str) -> EvidenceRef:
    """Parse and validate an item-level ``EvidenceRef`` matching ``doc_ref``."""
    if (
        evidence_ref != evidence_ref.strip()
        or doc_ref != doc_ref.strip()
        or "\n" in evidence_ref
        or "\r" in evidence_ref
    ):
        raise ValueError(f"evidence_ref {evidence_ref!r} contains disallowed whitespace")
    parsed = EvidenceRef.parse(evidence_ref)
    if parsed.locator is None:
        raise ValueError(f"evidence_ref {evidence_ref!r} must include a judgement link locator (#...)")
    if parsed.doc_ref != doc_ref:
        raise ValueError(f"evidence_ref {evidence_ref!r} belongs to {parsed.doc_ref!r}, not doc_ref {doc_ref!r}")
    return parsed


def resolve_pinned_link_status(
    *,
    manifest: Manifest,
    data_root: Path,
    evidence_ref: str,
    doc_ref: str,
) -> str:
    """Verify ``evidence_ref`` exists as a judgement link in ``manifest`` and return its release status."""
    parsed = parse_link_review_ref(evidence_ref=evidence_ref, doc_ref=doc_ref)
    if parsed.doc_id.startswith("LCS-"):
        doc_type = "LABEL_CONTENT_SPEC"
    elif parsed.doc_id.startswith("RTM-"):
        doc_type = "REG_TRACE_MATRIX"
    else:
        raise LookupError(f"{doc_ref} is not a reviewable LCS or RTM document")

    try:
        entry = manifest.entry(doc_type)
    except StopIteration as exc:
        raise LookupError(f"manifest {manifest.manifest_id} has no {doc_type} entry") from exc
    if entry.doc_ref != doc_ref:
        raise LookupError(f"document {doc_ref} is not pinned by manifest {manifest.manifest_id} (pins {entry.doc_ref})")

    pinned_model = _parse_manifest_pinned_doc(manifest, doc_type, data_root)
    if doc_type == "LABEL_CONTENT_SPEC":
        lcs = cast(LabelContentSpecification, pinned_model)
        for element in lcs.label_elements:
            for link in element.derived_from:
                if f"{lcs.doc_ref}#{element.element_id}/{link.link_id}" == evidence_ref:
                    return str(link.verification.status)
    else:
        rtm = cast(RegulatoryTraceabilityMatrix, pinned_model)
        for row in rtm.trace_rows:
            if f"{rtm.doc_ref}#{row.row_id}" == evidence_ref:
                return str(row.verification.status)

    raise LookupError(f"judgement link {evidence_ref} not found in manifest-pinned {doc_ref}")
