"""Neo4j integration tests 1–10 (design §11). Require a running Neo4j 5.26.

Run:  uv run pytest -m neo4j
These tests are deselected by default and are reported as NOT RUN.
"""

from __future__ import annotations

import json
from collections import Counter
from typing import Any

import pytest
from neo4j import Driver

from app.graph_loader.loader import BuildResult, LoadRefusedError, load_build
from app.graph_loader.schema import list_constraints
from app.graph_query.candidates import CandidateReport, find_candidates
from app.graph_query.gaps import find_gaps
from app.graph_query.repository import GraphRepository
from app.source_docs.manifest import ManifestError, load_document_set
from app.source_docs.validation.rules import validate_document_set
from tests.support import DATA_ROOT, DEFECTS, ORACLE, SOURCE_DOCS, frozen, unchecked_manifest

pytestmark = pytest.mark.neo4j


def q(driver: Driver, database: str, query: str, **params: Any) -> list[dict[str, Any]]:
    records, _, _ = driver.execute_query(query, params, database_=database)
    return [r.data() for r in records]


@pytest.fixture(scope="module")
def baseline_build(driver: Driver, database: str, loader_version: str) -> BuildResult:
    manifest, _ = frozen()
    return load_build(driver, manifest, DATA_ROOT, database=database, loader_version=loader_version)


@pytest.fixture(scope="module")
def repo(driver: Driver, database: str, baseline_build: BuildResult) -> GraphRepository:
    return GraphRepository(driver, baseline_build.build_id, database=database)


def test_schema_constraints_exist(driver: Driver, database: str) -> None:
    names = {c["name"] for c in list_constraints(driver, database)}
    assert "c1_label_element_build_key" in names
    assert "c2_satisfied_by_build_link" in names
    assert "c3_graph_build_id" in names


def test_baseline_loads_completely(baseline_build: BuildResult) -> None:
    assert baseline_build.outcome == "LOADED"
    assert (baseline_build.node_count, baseline_build.rel_count) == (58, 137)


# -- Tests 1–7: the documented chain exists in the database ------------------

def test_1_product_variant_parameter(repo: GraphRepository) -> None:
    rows = repo.run("""
        MATCH (p:Product {build_id: $build_id, key: 'CF3018'})-[:HAS_VARIANT]->(v)-[h:HAS_PARAMETER]->
              (param {key: 'CF3018:PARAM-STERIL-METHOD'})
        RETURN v.key AS variant, h.value AS value""")
    assert rows == [{"variant": "CF3018:VAR-CF3018-3.0x18", "value": "EO"}]


def test_2_eco_change_line(repo: GraphRepository) -> None:
    rows = repo.run("""
        MATCH (:ECO {build_id: $build_id, key: 'ECO-1042'})-[:HAS_CHANGE]->(l)-[p:PROPOSES_CHANGE_TO]->(param)
        RETURN l.key AS line, param.key AS param, p.old_value AS old, p.new_value AS new""")
    assert rows == [{"line": "ECO-1042/CHG-01", "param": "CF3018:PARAM-STERIL-METHOD", "old": "EO", "new": "RADIATION"}]


def test_3_derived_from_with_statuses(repo: GraphRepository) -> None:
    rows = repo.run("""
        MATCH (el)-[d:DERIVED_FROM]->(:Parameter {build_id: $build_id, key: 'CF3018:PARAM-STERIL-METHOD'})
        RETURN d.link_key AS link, d.verif_status_at_release AS status ORDER BY link""")
    assert {r["link"]: r["status"] for r in rows} == {
        "CF3018:LE-010/DF-01": "VERIFIED", "CF3018:LE-011/DF-01": "VERIFIED",
        "CF3018:LE-014/DF-02": "UNVERIFIED", "CF3018:LE-015/DF-02": "REJECTED"}


def test_4_satisfied_by_per_market(repo: GraphRepository) -> None:
    rows = repo.run("""
        MATCH (r:Requirement {build_id: $build_id})-[s:SATISFIED_BY]->(el)
        RETURN count(s) AS n, collect(DISTINCT s.market) AS markets""")
    assert rows[0]["n"] == 12 and sorted(rows[0]["markets"]) == ["REF:MKT-EU", "REF:MKT-US"]


def test_5_current_revisions_and_supersession(repo: GraphRepository) -> None:
    rows = repo.run("""
        MATCH (new:LabelRevision {build_id: $build_id})-[:SUPERSEDES]->(old)
        RETURN new.key AS new, old.key AS old, old.status AS status""")
    assert rows == [{"new": "CF3018:LBL-CARTON-001/REV-C", "old": "CF3018:LBL-CARTON-001/REV-B", "status": "SUPERSEDED"}]


def test_6_configurations_fully_linked(repo: GraphRepository) -> None:
    rows = repo.run("""
        MATCH (c:LabelConfiguration {build_id: $build_id})
        RETURN c.key AS cfg, COUNT { (c)-[:CONFIGURES|FOR_MARKET|IN_LANGUAGE|USES_PACKAGING|USES_REVISION]->() } AS links""")
    assert len(rows) == 9 and all(r["links"] == 5 for r in rows)


def test_7_no_node_or_relationship_without_evidence(repo: GraphRepository) -> None:
    rows = repo.run("""
        MATCH (n {build_id: $build_id}) WHERE n.evidence_ref IS NULL OR n.synthetic IS NULL
        RETURN count(n) AS nodes""")
    assert rows == [{"nodes": 0}]
    rows = repo.run("""
        MATCH ()-[r]->() WHERE r.build_id = $build_id AND (r.evidence_ref IS NULL OR r.link_uid IS NULL)
        RETURN count(r) AS rels""")
    assert rows == [{"rels": 0}]


# -- Test 8: validation gap in candidate scope -------------------------------

def test_8_graph_gaps_match_validator_and_fall_in_candidate_scope(repo: GraphRepository) -> None:
    manifest, report = frozen()
    graph_gaps = find_gaps(repo)
    validator_gaps = {f.gap_id for f in report.gaps if f.rule != "V-15"}
    assert {g.gap_id for g in graph_gaps} == validator_gaps == {"GAP:V-13:LCM-CF3018@A#CFG-008"}
    result = find_candidates(repo, "ECO-1042", [(g.gap_id, g.subject_keys) for g in graph_gaps])
    assert result.gaps_in_scope == ["GAP:V-13:LCM-CF3018@A#CFG-008"]


# -- Test 9: idempotency -----------------------------------------------------

def test_9_reload_is_a_verified_no_op(driver: Driver, database: str, loader_version: str,
                                      baseline_build: BuildResult) -> None:
    manifest, _ = frozen()
    before = q(driver, database, "MATCH (n {build_id: $b}) RETURN count(n) AS n", b=baseline_build.build_id)
    again = load_build(driver, manifest, DATA_ROOT, database=database, loader_version=loader_version)
    after = q(driver, database, "MATCH (n {build_id: $b}) RETURN count(n) AS n", b=baseline_build.build_id)
    assert again.outcome == "ALREADY_COMPLETE"
    assert again.checksum == baseline_build.checksum
    assert before == after == [{"n": 58}]


# -- Test 10: candidate dependencies of ECO-1042 match the oracle ------------

def test_10_candidates_match_oracle(repo: GraphRepository) -> None:
    oracle = json.loads(ORACLE.read_text(encoding="utf-8"))
    manifest, report = frozen()
    result: CandidateReport = find_candidates(repo, "ECO-1042", [(f.gap_id, f.subject_keys) for f in report.gaps])

    assert result.status_basis == oracle["status_basis"]
    assert "not an impact classification" in result.notice.lower()
    assert [{k: line[k] for k in oracle["change_lines"][0]} for line in result.change_lines] == oracle["change_lines"]

    actual = {c.link_key: c for c in result.candidates}
    assert set(actual) == set(oracle["candidates"])
    for link_key, exp in oracle["candidates"].items():
        cand = actual[link_key]
        for field in ("element", "status_at_release", "derivation_type", "proposed_content",
                      "label_revisions", "configurations", "markets", "languages", "packaging"):
            assert getattr(cand, field) == exp[field], f"{link_key}.{field}"
        assert sorted(r["row"] for r in cand.trace_rows) == exp["trace_rows"]
        assert sorted({r["requirement"] for r in cand.trace_rows}) == exp["requirements"]

    assert [(e["link_key"], e["status_at_release"]) for e in result.excluded_links] == [
        (e["link_key"], e["status_at_release"]) for e in oracle["excluded_links"]]
    assert not {c.element for c in result.candidates} & set(oracle["not_candidates"])
    for rev in oracle["never_traversed_revisions"]:
        assert rev not in result.scope_keys
    assert result.gaps_in_scope == oracle["gaps_in_scope"]


# -- Loader refusals and the DEF-01 load -------------------------------------

@pytest.mark.parametrize("defect_id", ["DEF-02", "DEF-03"])
def test_loader_refuses_documents_with_errors(driver: Driver, database: str, loader_version: str, defect_id: str) -> None:
    overlay = {p.name: p for p in (DEFECTS / defect_id).glob("*@*.yaml")}
    paths = [overlay.get(p.name, p) for p in sorted(SOURCE_DOCS.glob("*.yaml"))]
    manifest = unchecked_manifest(paths)  # bypasses the freeze check on purpose
    with pytest.raises(LoadRefusedError):
        load_build(driver, manifest, DATA_ROOT, database=database, loader_version=loader_version)
    assert q(driver, database, "MATCH (b:GraphBuild {manifest_id: $m}) RETURN count(b) AS n",
             m=manifest.manifest_id) == [{"n": 0}]


def test_loader_refuses_unparseable_documents(driver: Driver, database: str, loader_version: str) -> None:
    overlay = {p.name: p for p in (DEFECTS / "DEF-04").glob("*@*.yaml")}
    paths = [overlay.get(p.name, p) for p in sorted(SOURCE_DOCS.glob("*.yaml"))]
    manifest = unchecked_manifest(paths)
    with pytest.raises(ManifestError, match="no longer parse"):
        load_build(driver, manifest, DATA_ROOT, database=database, loader_version=loader_version)


def test_def01_loads_and_graph_reports_the_missing_link(driver: Driver, database: str, loader_version: str) -> None:
    manifest, _ = frozen(DEFECTS / "DEF-01")
    result = load_build(driver, manifest, DATA_ROOT, database=database, loader_version=loader_version)
    repo = GraphRepository(driver, result.build_id, database=database)
    gap_ids = {g.gap_id for g in find_gaps(repo)}
    assert "GAP:V-11:RTM-CF3018@A#REQ-SYN-004/MKT-EU" in gap_ids
    validator = validate_document_set(load_document_set(manifest, DATA_ROOT))
    assert gap_ids == {f.gap_id for f in validator.gaps if f.rule != "V-15"}
    counts = Counter(r["t"] for r in repo.run("MATCH ()-[r]->() WHERE r.build_id = $build_id RETURN type(r) AS t"))
    assert counts["SATISFIED_BY"] == 11
