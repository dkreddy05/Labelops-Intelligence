"""Candidate dependencies of an ECO (design §8 steps 1, 2, 5, 6, 7 and the gap join).

This is **not** the Impact Engine. It follows the documented links and lists
what *could* be affected, with evidence. It does not classify anything as
``MUST_CHANGE``, ``REVIEW_REQUIRED`` or ``UNMAPPED_GAP``, and nothing it returns
is a regulatory determination or an approval. Classification rules are open
item O-4; humans authorize every decision (ADR-0002).

Statuses are the statuses at release (``status_basis: DOCUMENT``), because
there is no link-review store yet (ADR-0005).
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import Any

from app.graph_query.repository import GraphRepository

NOTICE = (
    "Candidate dependencies found by graph traversal of synthetic source documents. "
    "Not an impact classification, not a regulatory determination and not an approval. "
    "Only authorized humans approve changes and release labels."
)

Q_CHANGES = """
MATCH (eco:ECO {build_id: $build_id, key: $eco_key})-[h:HAS_CHANGE]->(line:ChangeLine)
      -[p:PROPOSES_CHANGE_TO]->(param:Parameter)
WHERE h.build_id = $build_id AND p.build_id = $build_id
RETURN line.key AS change_line, param.key AS parameter, p.old_value AS old_value,
       p.new_value AS new_value, p.resolved_variant_keys AS resolved_variant_keys,
       p.evidence_ref AS evidence_ref
ORDER BY change_line
"""

Q_LINKS = """
MATCH (el:LabelElement)-[d:DERIVED_FROM]->(param:Parameter {build_id: $build_id, key: $parameter})
WHERE d.build_id = $build_id
RETURN el.key AS element, el.name AS name, d.link_key AS link_key, d.evidence_ref AS evidence_ref,
       d.derivation_type AS derivation_type, d.verif_status_at_release AS status_at_release,
       d.verif_origin AS origin, d.verif_rationale AS rationale, d.value_map_json AS value_map_json
ORDER BY link_key
"""

Q_REVISIONS = """
MATCH (lbl:Label {build_id: $build_id, status: 'ACTIVE'})-[:HAS_REVISION]->
      (rev:LabelRevision {status: 'CURRENT'})-[c:CONTAINS]->(el:LabelElement {key: $element})
WHERE c.build_id = $build_id
RETURN rev.key AS revision, rev.artwork_id AS artwork_id, rev.artwork_revision AS artwork_revision
ORDER BY revision
"""

Q_CONFIGURATIONS = """
MATCH (cfg:LabelConfiguration {build_id: $build_id, status: 'ACTIVE'})-[:USES_REVISION]->
      (rev:LabelRevision {status: 'CURRENT'})-[:CONTAINS]->(el:LabelElement {key: $element}),
      (cfg)-[:CONFIGURES]->(v:ProductVariant),
      (cfg)-[:FOR_MARKET]->(m:Market),
      (cfg)-[:IN_LANGUAGE]->(lang:Language),
      (cfg)-[:USES_PACKAGING]->(pkg:Packaging)
WHERE v.key IN $variant_keys
RETURN cfg.key AS configuration, rev.key AS revision, m.key AS market, lang.key AS language,
       pkg.key AS packaging
ORDER BY configuration
"""

Q_TRACE_ROWS = """
MATCH (src:RegulatorySource)-[:DEFINES]->(req:Requirement)-[s:SATISFIED_BY]->
      (el:LabelElement {build_id: $build_id, key: $element})
WHERE s.build_id = $build_id
RETURN s.row_key AS row, req.key AS requirement, s.market AS market,
       s.verif_status_at_release AS status_at_release, req.source_status AS source_status,
       src.key AS source, s.evidence_ref AS evidence_ref
ORDER BY row
"""


@dataclass
class Candidate:
    element: str
    name: str
    link_key: str
    evidence_ref: str
    derivation_type: str
    status_at_release: str
    origin: str
    proposed_content: str | None
    label_revisions: list[str] = field(default_factory=list)
    configurations: list[str] = field(default_factory=list)
    markets: list[str] = field(default_factory=list)
    languages: list[str] = field(default_factory=list)
    packaging: list[str] = field(default_factory=list)
    trace_rows: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class CandidateReport:
    eco: str
    build_id: str
    notice: str
    status_basis: str
    change_lines: list[dict[str, Any]]
    candidates: list[Candidate]
    excluded_links: list[dict[str, Any]]
    gaps_in_scope: list[str]
    scope_keys: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _proposed_content(value_map_json: str | None, new_value: object) -> str | None:
    """New content already defined by the LCS for the proposed value, if any."""
    if not value_map_json:
        return None
    key = ("true" if new_value else "false") if isinstance(new_value, bool) else str(new_value)
    return json.loads(value_map_json).get(key)


def find_candidates(
    repo: GraphRepository,
    eco_key: str,
    validation_gaps: list[tuple[str, tuple[str, ...]]] | None = None,
) -> CandidateReport:
    """Traverse from an ECO to its candidate dependencies.

    ``validation_gaps`` is a list of (gap_id, subject_keys) from the validator
    (or from ``gaps.find_gaps``). A gap whose subject keys intersect the
    traversed scope is listed in ``gaps_in_scope``. Deciding what that means is
    the Impact Engine's job (O-4), not this function's.
    """
    change_lines = repo.run(Q_CHANGES, eco_key=eco_key)
    candidates: list[Candidate] = []
    excluded: list[dict[str, Any]] = []
    scope: set[str] = set()

    for line in change_lines:
        variant_keys = list(line["resolved_variant_keys"] or [])
        for link in repo.run(Q_LINKS, parameter=line["parameter"]):
            if link["status_at_release"] == "REJECTED":
                # Not traversed; reported so a reviewer can see what was left out and why.
                excluded.append({k: link[k] for k in ("link_key", "element", "evidence_ref",
                                                      "status_at_release", "origin", "rationale")})
                continue
            cand = Candidate(
                element=link["element"], name=link["name"], link_key=link["link_key"],
                evidence_ref=link["evidence_ref"], derivation_type=link["derivation_type"],
                status_at_release=link["status_at_release"], origin=link["origin"],
                proposed_content=_proposed_content(link["value_map_json"], line["new_value"]),
            )
            cand.label_revisions = [r["revision"] for r in repo.run(Q_REVISIONS, element=cand.element)]
            configs = repo.run(Q_CONFIGURATIONS, element=cand.element, variant_keys=variant_keys)
            cand.configurations = sorted({c["configuration"] for c in configs})
            cand.markets = sorted({c["market"] for c in configs})
            cand.languages = sorted({c["language"] for c in configs})
            cand.packaging = sorted({c["packaging"] for c in configs})
            rows = repo.run(Q_TRACE_ROWS, element=cand.element)
            cand.trace_rows = [r for r in rows if r["status_at_release"] != "REJECTED"]
            candidates.append(cand)
            scope.update([cand.element, *cand.label_revisions, *cand.configurations],
                         [r["requirement"] for r in cand.trace_rows])

    gaps_in_scope = sorted(
        gap_id for gap_id, keys in (validation_gaps or []) if scope.intersection(keys)
    )
    return CandidateReport(
        eco=eco_key, build_id=repo.build_id, notice=NOTICE, status_basis="DOCUMENT",
        change_lines=change_lines, candidates=sorted(candidates, key=lambda c: c.link_key),
        excluded_links=excluded, gaps_in_scope=gaps_in_scope, scope_keys=sorted(scope),
    )
