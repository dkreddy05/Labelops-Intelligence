"""Graph-side recomputation of the coverage gap rules V-10 to V-14 (design §11 G-06).

Gaps are not stored in the graph (ADR-0004 §6, §10): a missing link has no
evidence and cannot be a relationship. These queries *find* missing links by
their absence and return them in the same ``GAP:<rule>:<subject>`` form as the
validator, so the two independent implementations can be compared.

Statuses are the statuses at release (``verif_status_at_release``); there is no
link-review store yet (ADR-0005). V-15 needs ``non_label_parameters``, which is
not in the graph (design G5), so it is checked by the validator only.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.graph_query.repository import GraphRepository

_QUERIES: dict[str, str] = {
    "V-10": """
        MATCH (el:LabelElement {build_id: $build_id})
        WHERE el.no_requirement_json IS NULL
          AND NOT EXISTS {
            MATCH (:Requirement)-[s:SATISFIED_BY]->(el)
            WHERE s.build_id = $build_id AND s.verif_status_at_release <> 'REJECTED' }
        RETURN el.evidence_ref AS subject, [el.key] AS keys
    """,
    "V-11": """
        MATCH (req:Requirement {build_id: $build_id})-[a:APPLIES_IN]->(m:Market)
        WHERE a.build_id = $build_id
          AND NOT EXISTS {
            MATCH (req)-[s:SATISFIED_BY]->(:LabelElement)
            WHERE s.build_id = $build_id AND s.market = m.key AND s.verif_status_at_release <> 'REJECTED' }
        RETURN req.evidence_ref + '/' + m.local_id AS subject, [req.key, m.key] AS keys
    """,
    "V-12": """
        MATCH (el:LabelElement {build_id: $build_id})
        WHERE NOT EXISTS {
            MATCH (lbl:Label {status: 'ACTIVE'})-[:HAS_REVISION]->(rev:LabelRevision {status: 'CURRENT'})-[c:CONTAINS]->(el)
            WHERE c.build_id = $build_id }
        RETURN el.evidence_ref AS subject, [el.key] AS keys
    """,
    "V-13": """
        MATCH (cfg:LabelConfiguration {build_id: $build_id, status: 'ACTIVE'})-[:FOR_MARKET]->(m:Market),
              (cfg)-[:IN_LANGUAGE]->(lang:Language)
        WHERE NOT EXISTS {
            MATCH (m)-[t:TRACES_LANGUAGE]->(lang) WHERE t.build_id = $build_id }
        RETURN cfg.evidence_ref AS subject, [cfg.key] AS keys
    """,
    "V-14": """
        MATCH (v:ProductVariant {build_id: $build_id, status: 'ACTIVE'})
        WHERE NOT EXISTS {
            MATCH (cfg:LabelConfiguration {status: 'ACTIVE'})-[c:CONFIGURES]->(v) WHERE c.build_id = $build_id }
        RETURN v.evidence_ref AS subject, [v.key] AS keys
    """,
}

GRAPH_GAP_RULES = tuple(_QUERIES)


@dataclass(frozen=True, slots=True, order=True)
class GraphGap:
    rule: str
    subject: str
    subject_keys: tuple[str, ...]

    @property
    def gap_id(self) -> str:
        return f"GAP:{self.rule}:{self.subject}"


def find_gaps(repo: GraphRepository) -> list[GraphGap]:
    gaps = [
        GraphGap(rule, row["subject"], tuple(row["keys"]))
        for rule, query in _QUERIES.items()
        for row in repo.run(query)
    ]
    return sorted(gaps)
