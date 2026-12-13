"""Deterministic Impact Engine classifier and Neo4j/projection traversal adapters."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from app.db.stores import LinkReviewSnapshot
from app.graph_loader.projection import GraphModel
from app.graph_query.candidates import (
    Q_CHANGES,
    Q_CONFIGURATIONS,
    Q_LINKS,
    Q_REVISIONS,
    Q_TRACE_ROWS,
    _proposed_content,
)
from app.graph_query.repository import GraphRepository
from app.impact_engine.gap_eval import collect_judgement_links, evaluate_runtime_gaps
from app.impact_engine.models import (
    DISCLAIMER,
    IMPACT_RULES_VERSION,
    ArtworkRef,
    ChangeLineSummary,
    Classification,
    DeclaredVsComputed,
    ExcludedLink,
    ImpactFinding,
    ImpactRun,
    TraceRowInfo,
    ValidatedChangeEvent,
    ValidationSummary,
)
from app.impact_engine.overlay import EffectiveStatus, resolve_effective_statuses
from app.source_docs import ids
from app.source_docs.manifest import Manifest
from app.source_docs.reader import DocumentSet
from app.source_docs.validation.result import Finding, Severity

Q_REQ_APPLIES_IN = """
MATCH (req:Requirement {build_id: $build_id})-[a:APPLIES_IN]->(m:Market)
WHERE a.build_id = $build_id
RETURN req.key AS requirement, collect(DISTINCT m.key) AS markets
"""

Q_GAP_ARTIFACTS = """
MATCH (cfg:LabelConfiguration {build_id: $build_id})
WHERE cfg.key IN $keys
OPTIONAL MATCH (cfg)-[:USES_REVISION]->(rev:LabelRevision)
OPTIONAL MATCH (cfg)-[:FOR_MARKET]->(m:Market)
OPTIONAL MATCH (cfg)-[:IN_LANGUAGE]->(lang:Language)
OPTIONAL MATCH (cfg)-[:USES_PACKAGING]->(pkg:Packaging)
RETURN cfg.key AS configuration, rev.key AS revision, m.key AS market,
       lang.key AS language, pkg.key AS packaging
"""

_CLASSIFICATION_ORDER: dict[Classification, int] = {
    "MUST_CHANGE": 0,
    "REVIEW_REQUIRED": 1,
    "UNMAPPED_GAP": 2,
}


@dataclass(frozen=True, slots=True)
class TraversalData:
    """Graph facts consumed by the pure classifier."""

    change_lines: list[dict[str, Any]]
    links_by_param: dict[str, list[dict[str, Any]]]
    revisions_by_element: dict[str, list[dict[str, Any]]]
    configs_by_element: dict[str, list[dict[str, Any]]]
    trace_rows_by_element: dict[str, list[dict[str, Any]]]
    req_applies_in: dict[str, list[str]]
    gap_context_by_key: dict[str, dict[str, list[str]]] = field(default_factory=dict)


def fetch_traversal_data(repo: GraphRepository, eco_key: str) -> TraversalData:
    """Fetch read-only candidate graph facts from Neo4j for one ECO."""
    change_lines = repo.run(Q_CHANGES, eco_key=eco_key)
    links_by_param: dict[str, list[dict[str, Any]]] = {}
    revisions_by_element: dict[str, list[dict[str, Any]]] = {}
    configs_by_element: dict[str, list[dict[str, Any]]] = {}
    trace_rows_by_element: dict[str, list[dict[str, Any]]] = {}

    for line in change_lines:
        param = line["parameter"]
        variant_keys = list(line.get("resolved_variant_keys") or [])
        links = repo.run(Q_LINKS, parameter=param)
        links_by_param[param] = links
        for link in links:
            el = link["element"]
            if el not in revisions_by_element:
                revisions_by_element[el] = repo.run(Q_REVISIONS, element=el)
            if el not in configs_by_element:
                configs_by_element[el] = repo.run(Q_CONFIGURATIONS, element=el, variant_keys=variant_keys)
            if el not in trace_rows_by_element:
                trace_rows_by_element[el] = repo.run(Q_TRACE_ROWS, element=el)

    req_rows = repo.run(Q_REQ_APPLIES_IN)
    req_applies_in = {r["requirement"]: sorted(r["markets"]) for r in req_rows}

    all_cfg_keys = sorted(
        {c["configuration"] for cfgs in configs_by_element.values() for c in cfgs}
    )
    gap_context_by_key: dict[str, dict[str, list[str]]] = {}
    if all_cfg_keys:
        for row in repo.run(Q_GAP_ARTIFACTS, keys=all_cfg_keys):
            cfg = row["configuration"]
            gap_context_by_key[cfg] = {
                "label_revisions": [row["revision"]] if row.get("revision") else [],
                "configurations": [cfg],
                "markets": [row["market"]] if row.get("market") else [],
                "languages": [row["language"]] if row.get("language") else [],
                "packaging": [row["packaging"]] if row.get("packaging") else [],
            }

    return TraversalData(
        change_lines=change_lines,
        links_by_param=links_by_param,
        revisions_by_element=revisions_by_element,
        configs_by_element=configs_by_element,
        trace_rows_by_element=trace_rows_by_element,
        req_applies_in=req_applies_in,
        gap_context_by_key=gap_context_by_key,
    )


def traversal_data_from_projection(model: GraphModel, eco_key: str) -> TraversalData:
    """Build TraversalData in pure Python from a projected GraphModel (unit/mutation tests)."""
    nodes = {n.key: n for n in model.nodes}
    by_type: dict[str, list[Any]] = {}
    for rel in model.rels:
        by_type.setdefault(rel.type, []).append(rel)

    def targets(rel_type: str, src: str) -> list[str]:
        return [r.to_key for r in by_type.get(rel_type, []) if r.from_key == src]

    change_lines: list[dict[str, Any]] = []
    for hc in sorted(by_type.get("HAS_CHANGE", []), key=lambda r: r.to_key):
        if hc.from_key != eco_key:
            continue
        for prop in by_type.get("PROPOSES_CHANGE_TO", []):
            if prop.from_key == hc.to_key:
                change_lines.append(
                    {
                        "change_line": hc.to_key,
                        "parameter": prop.to_key,
                        "old_value": prop.props["old_value"],
                        "new_value": prop.props["new_value"],
                        "resolved_variant_keys": list(prop.props["resolved_variant_keys"]),
                        "evidence_ref": prop.props["evidence_ref"],
                    }
                )

    current_revs = {
        r.to_key: nodes[r.to_key]
        for r in by_type.get("HAS_REVISION", [])
        if nodes[r.from_key].props["status"] == "ACTIVE" and nodes[r.to_key].props["status"] == "CURRENT"
    }

    links_by_param: dict[str, list[dict[str, Any]]] = {}
    revisions_by_element: dict[str, list[dict[str, Any]]] = {}
    configs_by_element: dict[str, list[dict[str, Any]]] = {}
    trace_rows_by_element: dict[str, list[dict[str, Any]]] = {}
    gap_context_by_key: dict[str, dict[str, list[str]]] = {}

    for line in change_lines:
        param = line["parameter"]
        variant_keys = set(line["resolved_variant_keys"])
        links: list[dict[str, Any]] = []
        for rel in sorted(by_type.get("DERIVED_FROM", []), key=lambda r: str(r.props["link_key"])):
            if rel.to_key != param:
                continue
            el = rel.from_key
            el_node = nodes[el]
            links.append(
                {
                    "element": el,
                    "name": el_node.props["name"],
                    "link_key": rel.props["link_key"],
                    "evidence_ref": rel.props["evidence_ref"],
                    "derivation_type": rel.props["derivation_type"],
                    "status_at_release": rel.props["verif_status_at_release"],
                    "origin": rel.props["verif_origin"],
                    "rationale": rel.props.get("verif_rationale"),
                    "value_map_json": rel.props.get("value_map_json"),
                }
            )
            revs = sorted(
                r.from_key for r in by_type.get("CONTAINS", []) if r.to_key == el and r.from_key in current_revs
            )
            revisions_by_element[el] = [
                {
                    "revision": rev_key,
                    "artwork_id": current_revs[rev_key].props["artwork_id"],
                    "artwork_revision": current_revs[rev_key].props["artwork_revision"],
                }
                for rev_key in revs
            ]
            cfgs: list[dict[str, Any]] = []
            for use_rev in sorted(by_type.get("USES_REVISION", []), key=lambda r: r.from_key):
                cfg_key = use_rev.from_key
                if use_rev.to_key not in revs or nodes[cfg_key].props["status"] != "ACTIVE":
                    continue
                if not (set(targets("CONFIGURES", cfg_key)) & variant_keys):
                    continue
                m = targets("FOR_MARKET", cfg_key)[0]
                lang = targets("IN_LANGUAGE", cfg_key)[0]
                pkg = targets("USES_PACKAGING", cfg_key)[0]
                cfgs.append(
                    {
                        "configuration": cfg_key,
                        "revision": use_rev.to_key,
                        "market": m,
                        "language": lang,
                        "packaging": pkg,
                    }
                )
                gap_context_by_key[cfg_key] = {
                    "label_revisions": [use_rev.to_key],
                    "configurations": [cfg_key],
                    "markets": [m],
                    "languages": [lang],
                    "packaging": [pkg],
                }
            configs_by_element[el] = cfgs

            rows: list[dict[str, Any]] = []
            for sat in sorted(by_type.get("SATISFIED_BY", []), key=lambda r: str(r.props["row_key"])):
                if sat.to_key != el:
                    continue
                req_key = sat.from_key
                req_node = nodes[req_key]
                src_key = next(d.from_key for d in by_type.get("DEFINES", []) if d.to_key == req_key)
                rows.append(
                    {
                        "row": sat.props["row_key"],
                        "requirement": req_key,
                        "market": sat.props["market"],
                        "status_at_release": sat.props["verif_status_at_release"],
                        "source_status": req_node.props["source_status"],
                        "source": src_key,
                        "evidence_ref": sat.props["evidence_ref"],
                    }
                )
            trace_rows_by_element[el] = rows
        links_by_param[param] = links

    req_applies_in: dict[str, list[str]] = {}
    for rel in by_type.get("APPLIES_IN", []):
        req_applies_in.setdefault(rel.from_key, []).append(rel.to_key)
    for k in req_applies_in:
        req_applies_in[k] = sorted(set(req_applies_in[k]))

    return TraversalData(
        change_lines=change_lines,
        links_by_param=links_by_param,
        revisions_by_element=revisions_by_element,
        configs_by_element=configs_by_element,
        trace_rows_by_element=trace_rows_by_element,
        req_applies_in=req_applies_in,
        gap_context_by_key=gap_context_by_key,
    )


def _classify_link(
    effective_status: str,
    derivation_type: str,
    value_map_json: str | None,
    new_value: object,
) -> tuple[Classification, str | None, str | None]:
    """Apply rules IE-02..IE-06 (caller filters IE-01 REJECTED before calling)."""
    if effective_status == "UNVERIFIED":
        return "REVIEW_REQUIRED", None, None
    if derivation_type == "INDIRECT":
        return "REVIEW_REQUIRED", None, None
    if derivation_type == "DIRECT_VALUE":
        return "MUST_CHANGE", None, None
    # CONDITIONAL + VERIFIED
    proposed = _proposed_content(value_map_json, new_value)
    if proposed is None:
        key = ("true" if new_value else "false") if isinstance(new_value, bool) else str(new_value)
        raw_map = json.loads(value_map_json) if value_map_json else {}
        if key not in raw_map:
            return "REVIEW_REQUIRED", None, "MISSING_VALUE_MAP_ENTRY"
    return "MUST_CHANGE", proposed, None


def _gap_finding_from_runtime(
    gap: Finding,
    gap_context_by_key: dict[str, dict[str, list[str]]],
    idx: int,
) -> ImpactFinding:
    gid = gap.gap_id or f"GAP:{gap.rule}:{gap.subject}"
    revs: set[str] = set()
    cfgs: set[str] = set()
    mkts: set[str] = set()
    langs: set[str] = set()
    pkgs: set[str] = set()
    for sk in gap.subject_keys:
        ctx = gap_context_by_key.get(sk)
        if ctx:
            revs.update(ctx.get("label_revisions", []))
            cfgs.update(ctx.get("configurations", []))
            mkts.update(ctx.get("markets", []))
            langs.update(ctx.get("languages", []))
            pkgs.update(ctx.get("packaging", []))
    return ImpactFinding(
        finding_id=f"FND-{idx:03d}",
        classification="UNMAPPED_GAP",
        subject_key=gid,
        subject_label=gap.message,
        link_key=None,
        evidence_ref=gap.subject,
        label_revisions=sorted(revs),
        configurations=sorted(cfgs),
        markets=sorted(mkts),
        languages=sorted(langs),
        packaging=sorted(pkgs),
        evidence_path=[f"{gid} ({gap.subject})"],
    )


def classify_impact(
    *,
    run_id: str,
    event: ValidatedChangeEvent,
    manifest: Manifest,
    build_id: str,
    graph_checksum: str,
    docs: DocumentSet,
    snapshot: LinkReviewSnapshot,
    traversal: TraversalData,
    created_at: datetime | None = None,
) -> ImpactRun:
    """Pure deterministic Impact Engine classification (O-4, IMPACT-RULES 1.0.0)."""
    all_doc_links = collect_judgement_links(docs)
    effective_map, status_basis_entries = resolve_effective_statuses(all_doc_links, snapshot)

    change_summaries: list[ChangeLineSummary] = []
    preliminary_findings: list[ImpactFinding] = []
    ie06_gaps: list[Finding] = []
    excluded: list[ExcludedLink] = []
    scope: set[str] = set()

    for line in traversal.change_lines:
        change_summaries.append(
            ChangeLineSummary(
                change_line=line["change_line"],
                parameter=line["parameter"],
                old_value=line["old_value"],
                new_value=line["new_value"],
                resolved_variant_keys=list(line.get("resolved_variant_keys") or []),
                evidence_ref=line["evidence_ref"],
            )
        )
        scope.add(line["parameter"])
        scope.update(line.get("resolved_variant_keys") or [])

        for link in traversal.links_by_param.get(line["parameter"], []):
            ev_ref = link["evidence_ref"]
            eff: EffectiveStatus | None = effective_map.get(ev_ref)
            eff_status = eff.effective_status if eff else link["status_at_release"]
            basis = eff.basis if eff else "DOCUMENT"

            if eff_status == "REJECTED":
                excluded.append(
                    ExcludedLink(
                        link_key=link["link_key"],
                        element=link["element"],
                        evidence_ref=ev_ref,
                        status_at_release=link["status_at_release"],
                        effective_status=eff_status,
                        status_basis=basis,
                        origin=link["origin"],
                        rationale=link.get("rationale"),
                    )
                )
                continue

            classification, proposed, gap_reason = _classify_link(
                eff_status,
                link["derivation_type"],
                link.get("value_map_json"),
                line["new_value"],
            )
            if gap_reason == "MISSING_VALUE_MAP_ENTRY":
                ie06_gaps.append(
                    Finding(
                        "IE-06",
                        Severity.GAP,
                        ev_ref,
                        f"CONDITIONAL link {ev_ref} lacks value_map entry for {line['new_value']!r}",
                        (link["element"],),
                    )
                )

            el = link["element"]
            revs = traversal.revisions_by_element.get(el, [])
            rev_keys = sorted({r["revision"] for r in revs})
            artwork_refs = [
                ArtworkRef(
                    revision=r["revision"],
                    artwork_id=r["artwork_id"],
                    artwork_revision=r["artwork_revision"],
                )
                for r in sorted(revs, key=lambda x: x["revision"])
            ]
            cfgs = traversal.configs_by_element.get(el, [])
            cfg_keys = sorted({c["configuration"] for c in cfgs})
            cfg_markets = sorted({c["market"] for c in cfgs})
            langs = sorted({c["language"] for c in cfgs})
            pkgs = sorted({c["packaging"] for c in cfgs})

            trace_infos: list[TraceRowInfo] = []
            trace_warnings: set[str] = set()
            unconfigured_applicable: set[str] = set()
            non_applicable_config: set[str] = set()

            for row in traversal.trace_rows_by_element.get(el, []):
                r_ref = row["evidence_ref"]
                r_eff = effective_map.get(r_ref)
                r_status = r_eff.effective_status if r_eff else row["status_at_release"]
                r_basis = r_eff.basis if r_eff else "DOCUMENT"
                if r_status == "REJECTED":
                    continue
                if r_status == "UNVERIFIED":
                    trace_warnings.add("UNVERIFIED_TRACE_ROW")
                trace_infos.append(
                    TraceRowInfo(
                        row=row["row"],
                        requirement=row["requirement"],
                        market=row["market"],
                        status_at_release=row["status_at_release"],
                        effective_status=r_status,
                        status_basis=r_basis,
                        source_status=row["source_status"],
                        source=row["source"],
                        evidence_ref=r_ref,
                    )
                )
                scope.add(row["requirement"])

            # MA-15: compare Requirement.applies_in against configuration markets
            linked_reqs = {t.requirement for t in trace_infos}
            traced_by_req: dict[str, set[str]] = {}
            for t in trace_infos:
                traced_by_req.setdefault(t.requirement, set()).add(t.market)
            for req_key in sorted(linked_reqs):
                applies = set(traversal.req_applies_in.get(req_key, []))
                for mkt in applies:
                    if mkt in traced_by_req.get(req_key, set()) and mkt not in cfg_markets:
                        unconfigured_applicable.add(mkt)
                for mkt in cfg_markets:
                    if applies and mkt not in applies:
                        non_applicable_config.add(mkt)
            if unconfigured_applicable:
                trace_warnings.add("UNCONFIGURED_APPLICABLE_MARKET")
            if non_applicable_config:
                trace_warnings.add("NON_APPLICABLE_CONFIG_MARKET")

            scope.update([el, *rev_keys, *cfg_keys, *cfg_markets])
            evidence_path = [
                f"{line['evidence_ref']} -> PROPOSES_CHANGE_TO {line['parameter']}",
                f"{ev_ref} -> DERIVED_FROM ({eff_status}, {link['derivation_type']})",
                *(f"CONTAINS {rk}" for rk in rev_keys),
                *(f"USES_REVISION {ck}" for ck in cfg_keys),
            ]
            preliminary_findings.append(
                ImpactFinding(
                    finding_id="",  # assigned after deterministic sort
                    classification=classification,
                    subject_key=el,
                    subject_label=link["name"],
                    link_key=link["link_key"],
                    evidence_ref=ev_ref,
                    derivation_type=link["derivation_type"],
                    effective_status=eff_status,
                    status_basis=basis,
                    proposed_content=proposed,
                    label_revisions=rev_keys,
                    artwork_refs=artwork_refs,
                    configurations=cfg_keys,
                    markets=cfg_markets,
                    languages=langs,
                    packaging=pkgs,
                    trace_rows=trace_infos,
                    trace_warnings=sorted(trace_warnings),
                    unconfigured_applicable_markets=sorted(unconfigured_applicable),
                    non_applicable_config_markets=sorted(non_applicable_config),
                    evidence_path=evidence_path,
                )
            )

    freeze_gaps, runtime_gaps, info_notes = evaluate_runtime_gaps(docs, effective_map)
    all_runtime_gaps = runtime_gaps + ie06_gaps

    in_scope_gaps: list[Finding] = []
    out_of_scope_gap_ids: list[str] = []
    for g in all_runtime_gaps:
        if g.rule == "IE-06" or (set(g.subject_keys) & scope):
            in_scope_gaps.append(g)
        else:
            out_of_scope_gap_ids.append(g.gap_id or f"GAP:{g.rule}:{g.subject}")

    preliminary_findings.sort(key=lambda f: (_CLASSIFICATION_ORDER[f.classification], f.subject_key, f.link_key or ""))
    findings: list[ImpactFinding] = []
    for idx, f in enumerate(preliminary_findings, start=1):
        findings.append(f.model_copy(update={"finding_id": f"FND-{idx:03d}"}))
    next_idx = len(findings) + 1
    for g in sorted(in_scope_gaps, key=lambda x: x.gap_id or x.subject):
        findings.append(_gap_finding_from_runtime(g, traversal.gap_context_by_key, next_idx))
        next_idx += 1

    token = ids.product_token(docs.ps_model.product_ref)
    declared_elements = sorted(
        {
            ids.scoped_key(token, ids.EvidenceRef.parse(d.element_ref).locator or "")
            for d in docs.eco_model.declared_impacts
        }
    )
    computed_elements = sorted(
        {f.subject_key for f in findings if f.classification in {"MUST_CHANGE", "REVIEW_REQUIRED"}}
    )
    declared_set = set(declared_elements)
    computed_set = set(computed_elements)

    return ImpactRun(
        run_id=run_id,
        created_at=created_at or datetime.now(UTC),
        manifest_id=manifest.manifest_id,
        eco_ref=event.eco_ref,
        eco_content_hash=event.eco_content_hash,
        build_id=build_id,
        graph_checksum=graph_checksum,
        src_rules_version=manifest.ruleset_version,
        impact_rules_version=IMPACT_RULES_VERSION,
        status_high_water_mark=snapshot.high_water_mark,
        status_basis=status_basis_entries,
        change_lines=change_summaries,
        findings=findings,
        excluded_links=sorted(excluded, key=lambda e: e.link_key),
        declared_vs_computed=DeclaredVsComputed(
            declared_elements=declared_elements,
            computed_elements=computed_elements,
            matched=sorted(declared_set & computed_set),
            declared_only=sorted(declared_set - computed_set),
            computed_additional=sorted(computed_set - declared_set),
        ),
        validation_summary=ValidationSummary(
            freeze_gaps=sorted(g.gap_id or g.subject for g in freeze_gaps),
            runtime_gaps=sorted(g.gap_id or g.subject for g in all_runtime_gaps),
            in_scope_gaps=sorted(g.gap_id or g.subject for g in in_scope_gaps),
            out_of_scope_gaps=sorted(out_of_scope_gap_ids),
            info_notes=info_notes,
        ),
        scope_keys=sorted(scope),
        synthetic=True,
        disclaimer=DISCLAIMER,
    )
