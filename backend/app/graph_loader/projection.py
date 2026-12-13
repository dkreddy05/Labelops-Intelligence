"""Projection: a validated document set → the exact nodes and relationships of a build.

This module is pure Python. It never touches a database, so its output can be
unit-tested and checksummed before anything is written (design §11, G-01).

Beginner note: every node gets a stable ``key`` (ADR-0003) and every
relationship a ``link_uid`` = ``<evidence_ref>|<TYPE>|<target key>``
(ADR-0004 §5). Each also records ``evidence_ref``: the document revision and
item that state the fact. Nothing here is inferred; every node and
relationship comes from a statement in a released document.

``GraphBuild`` nodes and ``INCLUDES`` relationships are build metadata and are
added by the loader, not here (ADR-0005 §3–4).
"""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from app.source_docs import ids
from app.source_docs.manifest import Manifest
from app.source_docs.models import Verification
from app.source_docs.reader import DocumentSet
from app.source_docs.validation.rules import resolved_variants

PropValue = str | int | float | bool | list[str]

#: Node labels and the relationship types (with their endpoint labels) that a
#: build may contain. Cypher labels and types are taken only from these lists,
#: never from data (they cannot be passed as query parameters).
NODE_LABELS: tuple[str, ...] = (
    "Product", "ProductVariant", "Parameter", "ECO", "ChangeLine", "LabelElement",
    "Symbol", "RegulatorySource", "Requirement", "Market", "Language", "Packaging",
    "Label", "LabelRevision", "LabelConfiguration", "DocumentRevision", "GraphBuild",
)

REL_TYPES: dict[str, tuple[str, str]] = {
    "HAS_VARIANT": ("Product", "ProductVariant"),
    "HAS_PARAMETER": ("ProductVariant", "Parameter"),
    "HAS_CHANGE": ("ECO", "ChangeLine"),
    "PROPOSES_CHANGE_TO": ("ChangeLine", "Parameter"),
    "DERIVED_FROM": ("LabelElement", "Parameter"),
    "USES_SYMBOL": ("LabelElement", "Symbol"),
    "DEFINES": ("RegulatorySource", "Requirement"),
    "APPLIES_IN": ("Requirement", "Market"),
    "SATISFIED_BY": ("Requirement", "LabelElement"),
    "HAS_REVISION": ("Label", "LabelRevision"),
    "SUPERSEDES": ("LabelRevision", "LabelRevision"),
    "CONTAINS": ("LabelRevision", "LabelElement"),
    "CONFIGURES": ("LabelConfiguration", "ProductVariant"),
    "FOR_MARKET": ("LabelConfiguration", "Market"),
    "IN_LANGUAGE": ("LabelConfiguration", "Language"),
    "USES_PACKAGING": ("LabelConfiguration", "Packaging"),
    "USES_REVISION": ("LabelConfiguration", "LabelRevision"),
    "TRACES_LANGUAGE": ("Market", "Language"),
    "INCLUDES": ("GraphBuild", "DocumentRevision"),
}

STRUCTURAL, JUDGEMENT, PROPOSAL = "STRUCTURAL", "JUDGEMENT", "PROPOSAL"


class ProjectionError(Exception):
    """The document set cannot be projected (duplicate identity or dangling link)."""


@dataclass(frozen=True, slots=True)
class NodeSpec:
    label: str
    key: str
    props: Mapping[str, PropValue]


@dataclass(frozen=True, slots=True)
class RelSpec:
    type: str
    link_uid: str
    from_key: str
    to_key: str
    props: Mapping[str, PropValue]

    @property
    def from_label(self) -> str:
        return REL_TYPES[self.type][0]

    @property
    def to_label(self) -> str:
        return REL_TYPES[self.type][1]


@dataclass(frozen=True, slots=True)
class GraphModel:
    manifest_id: str
    nodes: tuple[NodeSpec, ...]
    rels: tuple[RelSpec, ...]

    def node_counts(self) -> Counter[str]:
        return Counter(n.label for n in self.nodes)

    def rel_counts(self) -> Counter[str]:
        return Counter(r.type for r in self.rels)


@dataclass
class _Builder:
    nodes: dict[tuple[str, str], NodeSpec] = field(default_factory=dict)
    rels: dict[str, RelSpec] = field(default_factory=dict)

    def node(self, label: str, key: str, declared_in: str, evidence_ref: str, local_id: str,
             **props: Any) -> None:
        if (label, key) in self.nodes:
            raise ProjectionError(f"duplicate node {label} {key}")
        clean = _clean(props)
        clean.update(key=key, local_id=local_id, declared_in=declared_in,
                     evidence_ref=evidence_ref, synthetic=True)
        self.nodes[(label, key)] = NodeSpec(label, key, clean)

    def rel(self, rel_type: str, from_key: str, to_key: str, evidence_ref: str, link_class: str,
            **props: Any) -> None:
        uid = ids.link_uid(evidence_ref, rel_type, to_key)
        if uid in self.rels:
            raise ProjectionError(f"duplicate relationship identity {uid}")
        clean = _clean(props)
        clean.update(link_uid=uid, evidence_ref=evidence_ref,
                     declared_in=ids.EvidenceRef.parse(evidence_ref).doc_ref, link_class=link_class)
        self.rels[uid] = RelSpec(rel_type, uid, from_key, to_key, clean)

    def build(self, manifest_id: str) -> GraphModel:
        keys_by_label = {(label, key) for (label, key) in self.nodes}
        for rel in self.rels.values():
            for label, key in ((rel.from_label, rel.from_key), (rel.to_label, rel.to_key)):
                if (label, key) not in keys_by_label:
                    raise ProjectionError(f"{rel.link_uid}: endpoint {label} {key} does not exist")
        nodes = tuple(sorted(self.nodes.values(), key=lambda n: (n.label, n.key)))
        rels = tuple(sorted(self.rels.values(), key=lambda r: (r.type, r.link_uid)))
        return GraphModel(manifest_id, nodes, rels)


def _prop(value: Any) -> PropValue | None:
    """Neo4j properties are primitives or lists of primitives (no maps, no nulls)."""
    if value is None:
        return None
    if hasattr(value, "isoformat"):
        return value.isoformat()
    if isinstance(value, (list, tuple)):
        return [str(v) for v in value]
    return value


def _clean(props: Mapping[str, Any]) -> dict[str, PropValue]:
    return {k: v for k, v in ((k, _prop(v)) for k, v in props.items()) if v is not None}


def _verif_props(v: Verification) -> dict[str, Any]:
    """README §5.2 verification block, flattened, as it was at release (ADR-0004 §7)."""
    return {
        "verif_status_at_release": v.status,
        "verif_origin": v.origin,
        "verif_reviewer_role": v.reviewer_role,
        "verif_reviewer_id": v.reviewer_id,
        "verif_reviewed_on": v.reviewed_on,
        "verif_rationale": v.rationale,
        "verif_suggested_by": v.suggested_by,
        "verif_suggested_on": v.suggested_on,
    }


def _json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, default=str)


def _external_refs(refs: tuple[Any, ...]) -> list[str] | None:
    return [f"{r.source_system}|{r.source_record_id}" for r in refs] or None


def project(docs: DocumentSet, manifest: Manifest) -> GraphModel:
    """Build the node and relationship list for one manifest (one build)."""
    b = _Builder()
    ps, eco, lcs, rtm, lcm, ref = (docs.ps_model, docs.eco_model, docs.lcs_model,
                                   docs.rtm_model, docs.lcm_model, docs.ref_model)
    token = ids.product_token(ps.product_ref)

    def k(local: str) -> str:
        return ids.scoped_key(token, local)

    ps_ref, eco_ref, lcs_ref = ps.doc_ref, eco.doc_ref, lcs.doc_ref
    rtm_ref, lcm_ref, ref_ref = rtm.doc_ref, lcm.doc_ref, ref.doc_ref

    # -- DocumentRevision (provenance of the build) ---------------------------
    for parsed in docs.documents:
        entry = next(e for e in manifest.entries if e.doc_ref == parsed.doc_ref)
        header = parsed.model
        b.node("DocumentRevision", parsed.doc_ref, declared_in=parsed.doc_ref, evidence_ref=parsed.doc_ref,
               local_id=parsed.doc_ref, doc_ref=parsed.doc_ref, doc_id=header.doc_id, revision=header.revision,
               doc_type=header.doc_type, title=header.title, status_at_freeze=entry.status_at_freeze,
               content_hash=entry.sha256, effective_date=header.effective_date, owner_role=header.owner_role,
               product_ref=getattr(header, "product_ref", None), supersedes=header.supersedes,
               approvals_json=_json([a.model_dump(mode="json") for a in header.approvals]))

    # -- REF ----------------------------------------------------------------------
    for m in ref.markets:
        b.node("Market", ids.ref_key(m.market_id), ref_ref, f"{ref_ref}#{m.market_id}", m.market_id, name=m.name)
    for lang in ref.languages:
        b.node("Language", ids.ref_key(lang.language_id), ref_ref, f"{ref_ref}#{lang.language_id}",
               lang.language_id, name=lang.name)
    for p in ref.packaging:
        b.node("Packaging", ids.ref_key(p.packaging_id), ref_ref, f"{ref_ref}#{p.packaging_id}", p.packaging_id,
               name=p.name, description=p.description)
    for s in ref.symbols:
        b.node("Symbol", ids.ref_key(s.symbol_id), ref_ref, f"{ref_ref}#{s.symbol_id}", s.symbol_id,
               description=s.description, confirmation_status=s.confirmation_status)
    for src in ref.regulatory_sources:
        b.node("RegulatorySource", ids.ref_key(src.source_id), ref_ref, f"{ref_ref}#{src.source_id}",
               src.source_id, title=src.title, source_status=src.source_status)

    # -- PS -------------------------------------------------------------------------
    product_key = ids.product_key(token)
    b.node("Product", product_key, ps_ref, ps_ref, ps.product_ref, product_ref=ps.product_ref,
           name=ps.product.name, description=ps.product.description)  # evidence: document ref (S8)
    for v in ps.variants:
        b.node("ProductVariant", k(v.variant_id), ps_ref, f"{ps_ref}#{v.variant_id}", v.variant_id,
               diameter_mm=float(v.diameter_mm), length_mm=v.length_mm, status=v.status,
               external_refs=_external_refs(v.external_refs))
        b.rel("HAS_VARIANT", product_key, k(v.variant_id), f"{ps_ref}#{v.variant_id}", STRUCTURAL)
    for p in ps.parameters:
        b.node("Parameter", k(p.param_id), ps_ref, f"{ps_ref}#{p.param_id}", p.param_id, name=p.name,
               category=p.category, data_type=p.data_type, allowed_values=p.allowed_values, unit=p.unit,
               external_refs=_external_refs(p.external_refs))
        for val in p.values:
            b.rel("HAS_PARAMETER", k(val.variant), k(p.param_id), f"{ps_ref}#{p.param_id}/{val.value_id}",
                  STRUCTURAL, value=val.value, value_type=p.data_type, value_id=val.value_id)

    # -- ECO --------------------------------------------------------------------------
    eco_node_key = ids.eco_key(eco.doc_id)
    b.node("ECO", eco_node_key, eco_ref, eco_ref, eco.doc_id, title=eco.title, doc_status=eco.status,
           date_raised=eco.request.date_raised, requested_by_role=eco.request.requested_by_role,
           requested_by_id=eco.request.requested_by_id, reason_for_change=eco.request.reason_for_change,
           effectivity_type=eco.effectivity.type, effectivity_date=eco.effectivity.date,
           content_hash=manifest.entry("ECO").sha256)
    variants = {v.variant_id: v for v in ps.variants}
    for ch in eco.changes:
        line_key = ids.change_line_key(eco.doc_id, ch.change_id)
        evidence = f"{eco_ref}#{ch.change_id}"
        b.node("ChangeLine", line_key, eco_ref, evidence, ch.change_id, variant_scope=ch.variant_scope,
               rationale=ch.rationale)
        b.rel("HAS_CHANGE", eco_node_key, line_key, evidence, STRUCTURAL)
        param_id = ids.EvidenceRef.parse(ch.parameter).locator or ""
        b.rel("PROPOSES_CHANGE_TO", line_key, k(param_id), evidence, PROPOSAL, old_value=ch.old_value,
              new_value=ch.new_value, variant_scope=ch.variant_scope,
              resolved_variant_keys=[k(v) for v in resolved_variants(variants, ch)])

    # -- LCS ----------------------------------------------------------------------------
    for el in lcs.label_elements:
        b.node("LabelElement", k(el.element_id), lcs_ref, f"{lcs_ref}#{el.element_id}", el.element_id,
               name=el.name, element_type=el.element_type, translatable=el.translatable,
               master_text=el.master_text, data_source=el.data_source,
               no_requirement_json=_json(el.no_requirement.model_dump(mode="json")) if el.no_requirement else None)
        for link in el.derived_from:
            evidence = f"{lcs_ref}#{el.element_id}/{link.link_id}"
            param_id = ids.EvidenceRef.parse(link.parameter).locator or ""
            link_key = k(f"{el.element_id}/{link.link_id}")
            b.rel("DERIVED_FROM", k(el.element_id), k(param_id), evidence, JUDGEMENT, link_key=link_key,
                  derivation_type=link.derivation_type,
                  value_map_json=_json(link.value_map) if link.value_map else None,
                  **_verif_props(link.verification))
            if el.element_type == "SYMBOL" and link.value_map:
                for when_value, symbol_id in sorted(link.value_map.items()):
                    b.rel("USES_SYMBOL", k(el.element_id), ids.ref_key(symbol_id), evidence, STRUCTURAL,
                          when_value=when_value, parent_link_key=link_key)

    # -- RTM --------------------------------------------------------------------------------
    for req in rtm.requirements:
        evidence = f"{rtm_ref}#{req.req_id}"
        b.node("Requirement", k(req.req_id), rtm_ref, evidence, req.req_id, text=req.text, topic=req.topic,
               requirement_version=req.requirement_version, source_status=req.source_status,
               effective_date=req.effective_date, assumed_source=req.assumed_source,
               confirmed_by_role=req.confirmed_by_role, confirmed_by_id=req.confirmed_by_id,
               confirmed_on=req.confirmed_on)
        b.rel("DEFINES", ids.ref_key(req.source_ref), k(req.req_id), evidence, STRUCTURAL)
        for market in req.applies_in:
            b.rel("APPLIES_IN", k(req.req_id), ids.ref_key(market), evidence, STRUCTURAL)
    for row in rtm.trace_rows:
        element_id = ids.EvidenceRef.parse(row.element).locator or ""
        b.rel("SATISFIED_BY", k(row.req_id), k(element_id), f"{rtm_ref}#{row.row_id}", JUDGEMENT,
              row_key=k(row.row_id), market=ids.ref_key(row.market), **_verif_props(row.verification))
    for scope in rtm.market_language_scope:
        for language in scope.languages:
            # Locator is the REF market ID (04 §3); accepted limitation, design G6.
            b.rel("TRACES_LANGUAGE", ids.ref_key(scope.market), ids.ref_key(language),
                  f"{rtm_ref}#{scope.market}", STRUCTURAL, product=token)

    # -- LCM --------------------------------------------------------------------------------
    for lbl in lcm.labels:
        b.node("Label", k(lbl.label_id), lcm_ref, f"{lcm_ref}#{lbl.label_id}", lbl.label_id, name=lbl.name,
               document_kind=lbl.document_kind, status=lbl.status)
    for rev in lcm.label_revisions:
        evidence = f"{lcm_ref}#{rev.locator}"
        b.node("LabelRevision", k(rev.locator), lcm_ref, evidence, rev.locator, label_id=rev.label_id,
               revision_id=rev.revision_id, status=rev.status, artwork_id=rev.artwork_id,
               artwork_revision=rev.artwork_revision, renders_content_of=rev.renders_content_of,
               effective_date=rev.effective_date)
        b.rel("HAS_REVISION", k(rev.label_id), k(rev.locator), evidence, STRUCTURAL)
        if rev.supersedes:
            b.rel("SUPERSEDES", k(rev.locator), k(f"{rev.label_id}/{rev.supersedes}"), evidence, STRUCTURAL)
        for element_ref in rev.elements:
            parsed = ids.EvidenceRef.parse(element_ref)
            b.rel("CONTAINS", k(rev.locator), k(parsed.locator or ""), evidence, STRUCTURAL, lcs_ref=parsed.doc_ref)
    for cfg in lcm.configurations:
        evidence = f"{lcm_ref}#{cfg.config_id}"
        b.node("LabelConfiguration", k(cfg.config_id), lcm_ref, evidence, cfg.config_id, status=cfg.status)
        b.rel("CONFIGURES", k(cfg.config_id), k(cfg.variant), evidence, STRUCTURAL)
        b.rel("FOR_MARKET", k(cfg.config_id), ids.ref_key(cfg.market), evidence, STRUCTURAL)
        b.rel("IN_LANGUAGE", k(cfg.config_id), ids.ref_key(cfg.language), evidence, STRUCTURAL)
        b.rel("USES_PACKAGING", k(cfg.config_id), ids.ref_key(cfg.packaging), evidence, STRUCTURAL)
        b.rel("USES_REVISION", k(cfg.config_id), k(cfg.label_revision), evidence, STRUCTURAL)

    _ = variants  # resolved variants are recorded on PROPOSES_CHANGE_TO
    return b.build(manifest.manifest_id)
