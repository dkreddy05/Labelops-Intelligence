"""Loading one frozen manifest into Neo4j as one immutable build (ADR-0004 §1).

Procedure (design §10, adapted to ADR-0005):

1. Re-read the files the manifest pins and refuse any hash mismatch.
2. Re-validate; refuse the load if there is any ERROR (defence in depth: a
   manifest with errors cannot be frozen in the first place).
3. Project to nodes and relationships and compute the content checksum.
4. If the build already exists and is COMPLETE, verify its checksum against the
   database and return without writing (a completed build is never modified).
   A LOADING or FAILED build is deleted and loaded again.
5. Write ``GraphBuild{state: LOADING}``, then nodes with ``MERGE`` on
   (build_id, key) and relationships with ``MERGE`` on (build_id, link_uid).
   Relationship endpoints are ``MATCH``-ed, never created, and every batch's
   written count is compared with its size, so nothing is dropped silently.
6. Read the build back, recompute the checksum and compare counts.
7. Mark the build COMPLETE.

Beginner note: ``MERGE`` means "find this exact pattern, or create it". Because
each node is matched on (build_id, key), running the loader twice cannot
create a second copy of anything.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any

from neo4j import Driver
from neo4j.exceptions import AuthError, DriverError, ServiceUnavailable, SessionExpired

if TYPE_CHECKING:
    from app.db.models import GraphBuildRow
    from app.db.stores import PostgresBuildStore, PostgresManifestStore

from app.graph_loader import LOADER_VERSION
from app.graph_loader.checksum import graph_checksum
from app.graph_loader.projection import NODE_LABELS, REL_TYPES, GraphModel, NodeSpec, RelSpec, project
from app.source_docs.manifest import HashMismatchError, Manifest, ManifestError, load_document_set
from app.source_docs.models import SYNTHETIC_NOTICE
from app.source_docs.validation.result import ValidationReport
from app.source_docs.validation.rules import validate_document_set

BATCH_SIZE = 500


class LoadRefusedError(Exception):
    """The manifest's documents have ERROR findings; nothing was written."""

    def __init__(self, report: ValidationReport) -> None:
        self.report = report
        super().__init__("load refused: " + "; ".join(f"{f.rule} {f.subject}" for f in report.errors))


class BuildIntegrityError(Exception):
    """The database content does not match the projected build."""


class IncompatibleBuildError(Exception):
    """The build's loader_version is missing, malformed, or incompatible with LOADER_VERSION."""


class Neo4jUnavailableError(RuntimeError):
    """Raised when Neo4j cannot be reached, timed out, or failed authentication."""


_NEO4J_INFRA_ERRORS = (ServiceUnavailable, SessionExpired, AuthError, DriverError, TimeoutError, OSError)
_LOADER_VERSION_RE = re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+([+-][A-Za-z0-9._-]+)?$")
_SHA256_CHECKSUM_RE = re.compile(r"^sha256:[0-9a-f]{64}$")


def check_loader_version_compatible(
    stored_version: Any,
    *,
    expected_version: str = LOADER_VERSION,
    context: str = "build",
) -> str:
    """Validate that ``stored_version`` is well-formed and matches ``expected_version``."""
    if not isinstance(expected_version, str) or not _LOADER_VERSION_RE.fullmatch(expected_version):
        raise IncompatibleBuildError(f"unsupported expected loader_version {expected_version!r}")
    if not isinstance(stored_version, str) or not _LOADER_VERSION_RE.fullmatch(stored_version):
        raise IncompatibleBuildError(
            f"{context} has missing or invalid loader_version {stored_version!r}; expected {expected_version!r}"
        )
    if stored_version != expected_version:
        raise IncompatibleBuildError(
            f"{context} loader_version {stored_version!r} is incompatible with supported {expected_version!r}"
        )
    return stored_version


def verify_build_metadata(
    props: dict[str, Any] | None,
    *,
    expected_build_id: str,
    expected_manifest_id: str | None = None,
    expected_loader_version: str = LOADER_VERSION,
    expected_ruleset_version: str | None = None,
    expected_state: str = "COMPLETE",
    expected_checksum: str | None = None,
    expected_node_count: int | None = None,
    expected_rel_count: int | None = None,
    pg_row: GraphBuildRow | None = None,
) -> dict[str, Any]:
    """Validate Neo4j GraphBuild metadata against expected manifest, loader version, and PG record."""
    if props is None:
        raise BuildIntegrityError(f"GraphBuild node {expected_build_id} is missing in Neo4j")
    if not isinstance(props, dict):
        raise BuildIntegrityError(f"malformed GraphBuild properties for {expected_build_id}")

    check_loader_version_compatible(
        props.get("loader_version"),
        expected_version=expected_loader_version,
        context=f"Neo4j build {expected_build_id}",
    )

    if pg_row is not None:
        check_loader_version_compatible(
            pg_row.loader_version,
            expected_version=expected_loader_version,
            context=f"PostgreSQL build {expected_build_id}",
        )
        if pg_row.build_id != expected_build_id:
            raise BuildIntegrityError(
                f"PostgreSQL build_id {pg_row.build_id!r} != expected {expected_build_id!r}"
            )
        if expected_manifest_id is not None and pg_row.manifest_id != expected_manifest_id:
            raise BuildIntegrityError(
                f"PostgreSQL manifest_id {pg_row.manifest_id!r} != expected {expected_manifest_id!r}"
            )
        if expected_state == "COMPLETE" and pg_row.state == "COMPLETE":
            if expected_checksum is not None and pg_row.checksum != expected_checksum:
                raise BuildIntegrityError(
                    f"PostgreSQL checksum {pg_row.checksum!r} != expected {expected_checksum!r}"
                )
            if expected_node_count is not None and pg_row.node_count != expected_node_count:
                raise BuildIntegrityError(
                    f"PostgreSQL node_count {pg_row.node_count!r} != expected {expected_node_count!r}"
                )
            if expected_rel_count is not None and pg_row.rel_count != expected_rel_count:
                raise BuildIntegrityError(
                    f"PostgreSQL rel_count {pg_row.rel_count!r} != expected {expected_rel_count!r}"
                )

    if props.get("build_id") != expected_build_id:
        raise BuildIntegrityError(f"Neo4j build_id {props.get('build_id')!r} != expected {expected_build_id!r}")
    if expected_manifest_id is not None and props.get("manifest_id") != expected_manifest_id:
        raise BuildIntegrityError(
            f"Neo4j manifest_id {props.get('manifest_id')!r} != expected {expected_manifest_id!r}"
        )
    ruleset_ver = props.get("ruleset_version")
    if not isinstance(ruleset_ver, str) or not ruleset_ver.strip():
        raise BuildIntegrityError(f"Neo4j build {expected_build_id} is missing ruleset_version")
    if expected_ruleset_version is not None and ruleset_ver != expected_ruleset_version:
        raise BuildIntegrityError(
            f"Neo4j ruleset_version {ruleset_ver!r} != expected {expected_ruleset_version!r}"
        )
    if props.get("state") != expected_state:
        raise BuildIntegrityError(
            f"Neo4j build {expected_build_id} state is {props.get('state')!r}, expected {expected_state!r}"
        )

    if expected_state == "COMPLETE":
        checksum = props.get("checksum")
        if not isinstance(checksum, str) or not _SHA256_CHECKSUM_RE.fullmatch(checksum):
            raise BuildIntegrityError(f"Neo4j build {expected_build_id} has invalid checksum {checksum!r}")
        if expected_checksum is not None and checksum != expected_checksum:
            raise BuildIntegrityError(f"Neo4j checksum {checksum!r} != expected {expected_checksum!r}")
        node_count = props.get("node_count")
        rel_count = props.get("rel_count")
        if not isinstance(node_count, int) or isinstance(node_count, bool) or node_count <= 0:
            raise BuildIntegrityError(f"Neo4j build {expected_build_id} has invalid node_count {node_count!r}")
        if expected_node_count is not None and node_count != expected_node_count:
            raise BuildIntegrityError(f"Neo4j node_count {node_count} != expected {expected_node_count}")
        if not isinstance(rel_count, int) or isinstance(rel_count, bool) or rel_count <= 0:
            raise BuildIntegrityError(f"Neo4j build {expected_build_id} has invalid rel_count {rel_count!r}")
        if expected_rel_count is not None and rel_count != expected_rel_count:
            raise BuildIntegrityError(f"Neo4j rel_count {rel_count} != expected {expected_rel_count}")
    return props


@dataclass(frozen=True, slots=True)
class BuildResult:
    build_id: str
    manifest_id: str
    checksum: str
    node_count: int
    rel_count: int
    outcome: str  # "LOADED" or "ALREADY_COMPLETE"


def build_id_for(manifest_id: str, loader_version: str = LOADER_VERSION) -> str:
    """Graph version = manifest ID + loader version (ADR-0001 §6)."""
    return f"{manifest_id}/{loader_version}"


def _batches(rows: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    return [rows[i:i + BATCH_SIZE] for i in range(0, len(rows), BATCH_SIZE)]


def _check_label(label: str) -> str:
    if label not in NODE_LABELS:  # labels cannot be query parameters; allow-list only
        raise ValueError(f"unknown node label {label!r}")
    return label


def _check_type(rel_type: str) -> str:
    if rel_type not in REL_TYPES:
        raise ValueError(f"unknown relationship type {rel_type!r}")
    return rel_type


def get_build(driver: Driver, database: str, build_id: str) -> dict[str, Any] | None:
    records, _, _ = driver.execute_query(
        "MATCH (b:GraphBuild {build_id: $build_id}) RETURN properties(b) AS props",
        build_id=build_id, database_=database,
    )
    return records[0]["props"] if records else None


def get_build_checked(driver: Driver, database: str, build_id: str) -> dict[str, Any] | None:
    """Query Neo4j GraphBuild metadata, preserving availability errors instead of returning None."""
    try:
        props = get_build(driver, database, build_id)
    except _NEO4J_INFRA_ERRORS as exc:
        raise Neo4jUnavailableError(f"Neo4j unavailable while querying build {build_id}: {exc}") from exc
    if props is not None and not isinstance(props, dict):
        raise BuildIntegrityError(f"malformed GraphBuild properties returned for {build_id}")
    return props


def list_builds(driver: Driver, database: str) -> list[dict[str, Any]]:
    records, _, _ = driver.execute_query(
        "MATCH (b:GraphBuild) RETURN properties(b) AS props ORDER BY b.started_at", database_=database,
    )
    return [r["props"] for r in records]


def delete_build(driver: Driver, database: str, build_id: str) -> int:
    """Delete every node (and its relationships) of one build partition."""
    deleted = 0
    for label in NODE_LABELS:
        _, summary, _ = driver.execute_query(
            f"MATCH (n:{_check_label(label)} {{build_id: $build_id}}) DETACH DELETE n",
            build_id=build_id, database_=database,
        )
        deleted += summary.counters.nodes_deleted
    return deleted


def _write_nodes(tx: Any, build_id: str, label: str, rows: list[dict[str, Any]]) -> int:
    result = tx.run(
        f"UNWIND $rows AS row "
        f"MERGE (n:{_check_label(label)} {{build_id: $build_id, key: row.key}}) "
        f"SET n += row.props "
        f"RETURN count(n) AS written",
        rows=rows, build_id=build_id,
    )
    return result.single()["written"]


def _write_rels(tx: Any, build_id: str, rel_type: str, rows: list[dict[str, Any]]) -> int:
    from_label, to_label = REL_TYPES[_check_type(rel_type)]
    result = tx.run(
        f"UNWIND $rows AS row "
        f"MATCH (a:{_check_label(from_label)} {{build_id: $build_id, key: row.from_key}}) "
        f"MATCH (b:{_check_label(to_label)} {{build_id: $build_id, key: row.to_key}}) "
        f"MERGE (a)-[r:{rel_type} {{build_id: $build_id, link_uid: row.link_uid}}]->(b) "
        f"SET r += row.props "
        f"RETURN count(r) AS written",
        rows=rows, build_id=build_id,
    )
    return result.single()["written"]


def _write_model(driver: Driver, database: str, build_id: str, model: GraphModel, manifest: Manifest) -> None:
    nodes_by_label: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for node in model.nodes:
        nodes_by_label[node.label].append({"key": node.key, "props": dict(node.props)})
    rels_by_type: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for rel in model.rels:
        rels_by_type[rel.type].append({"link_uid": rel.link_uid, "from_key": rel.from_key,
                                       "to_key": rel.to_key, "props": dict(rel.props)})
    for doc_ref in manifest.doc_refs:  # INCLUDES: build metadata (ADR-0005 §4)
        rels_by_type["INCLUDES"].append({
            "link_uid": f"{manifest.manifest_id}|INCLUDES|{doc_ref}", "from_key": build_id, "to_key": doc_ref,
            "props": {"link_uid": f"{manifest.manifest_id}|INCLUDES|{doc_ref}", "evidence_ref": manifest.manifest_id,
                      "declared_in": manifest.manifest_id, "link_class": "STRUCTURAL"},
        })

    with driver.session(database=database) as session:
        for label in sorted(nodes_by_label):
            for batch in _batches(nodes_by_label[label]):
                written = session.execute_write(_write_nodes, build_id, label, batch)
                if written != len(batch):
                    raise BuildIntegrityError(f"{label}: wrote {written} of {len(batch)} nodes")
        for rel_type in sorted(rels_by_type):
            for batch in _batches(rels_by_type[rel_type]):
                written = session.execute_write(_write_rels, build_id, rel_type, batch)
                if written != len(batch):
                    raise BuildIntegrityError(
                        f"{rel_type}: wrote {written} of {len(batch)} relationships (missing endpoint?)"
                    )


def read_back(
    driver: Driver,
    database: str,
    build_id: str,
    *,
    expected_doc_refs: Iterable[str] | None = None,
) -> tuple[list[NodeSpec], list[RelSpec]]:
    """Export and strictly audit a build's nodes, targets, labels, types, and INCLUDES edges."""
    cross_records, _, _ = driver.execute_query(
        "MATCH (a)-[r]->(b) "
        "WHERE (a.build_id = $build_id OR b.build_id = $build_id OR r.build_id = $build_id) "
        "AND NOT (a.build_id = $build_id AND b.build_id = $build_id AND r.build_id = $build_id) "
        "RETURN count(r) AS cross_build_count",
        build_id=build_id,
        database_=database,
    )
    cross_count = int(cross_records[0]["cross_build_count"]) if cross_records else 0
    if cross_count > 0:
        raise BuildIntegrityError(f"build {build_id} contains {cross_count} cross-build relationship(s)")

    rogue_node_records, _, _ = driver.execute_query(
        "MATCH (n {build_id: $build_id}) "
        "WHERE ANY(l IN labels(n) WHERE NOT l IN $allowed_labels) OR size(labels(n)) <> 1 "
        "RETURN count(n) AS rogue_count",
        build_id=build_id,
        allowed_labels=list(NODE_LABELS),
        database_=database,
    )
    rogue_nodes = int(rogue_node_records[0]["rogue_count"]) if rogue_node_records else 0
    if rogue_nodes > 0:
        raise BuildIntegrityError(f"build {build_id} contains {rogue_nodes} node(s) with rogue labels")

    rogue_rel_records, _, _ = driver.execute_query(
        "MATCH (a {build_id: $build_id})-[r {build_id: $build_id}]->(b {build_id: $build_id}) "
        "WHERE NOT type(r) IN $allowed_types "
        "RETURN count(r) AS rogue_rel_count",
        build_id=build_id,
        allowed_types=list(REL_TYPES),
        database_=database,
    )
    rogue_rels = int(rogue_rel_records[0]["rogue_rel_count"]) if rogue_rel_records else 0
    if rogue_rels > 0:
        raise BuildIntegrityError(f"build {build_id} contains {rogue_rels} relationship(s) with rogue type")

    nodes: list[NodeSpec] = []
    for label in NODE_LABELS:
        records, _, _ = driver.execute_query(
            f"MATCH (n:{_check_label(label)} {{build_id: $build_id}}) RETURN n.key AS key, properties(n) AS props",
            build_id=build_id, database_=database,
        )
        for r in records:
            props = r["props"]
            if not isinstance(props, dict) or props.get("build_id") != build_id:
                raise BuildIntegrityError(f"node {label}:{r['key']} does not belong to build {build_id}")
            nodes.append(NodeSpec(label, r["key"], props))

    total_node_records, _, _ = driver.execute_query(
        "MATCH (n {build_id: $build_id}) RETURN count(n) AS total_nodes",
        build_id=build_id,
        database_=database,
    )
    if total_node_records and int(total_node_records[0]["total_nodes"]) != len(nodes):
        raise BuildIntegrityError(
            f"node count mismatch in {build_id}: total {total_node_records[0]['total_nodes']} vs allowlisted {len(nodes)}"
        )

    rels: list[RelSpec] = []
    for rel_type, (from_label, to_label) in REL_TYPES.items():
        records, _, _ = driver.execute_query(
            f"MATCH (a:{from_label} {{build_id: $build_id}})-[r:{rel_type}]->(b:{to_label} {{build_id: $build_id}}) "
            f"WHERE r.build_id = $build_id "
            f"RETURN r.link_uid AS uid, a.key AS from_key, b.key AS to_key, properties(r) AS props",
            build_id=build_id, database_=database,
        )
        for r in records:
            props = r["props"]
            if not isinstance(props, dict) or props.get("build_id") != build_id:
                raise BuildIntegrityError(f"relationship {rel_type}:{r['uid']} does not belong to build {build_id}")
            rels.append(RelSpec(rel_type, r["uid"], r["from_key"], r["to_key"], props))

    total_rel_records, _, _ = driver.execute_query(
        "MATCH ()-[r {build_id: $build_id}]->() RETURN count(r) AS total_rels",
        build_id=build_id,
        database_=database,
    )
    if total_rel_records and int(total_rel_records[0]["total_rels"]) != len(rels):
        raise BuildIntegrityError(
            f"relationship count mismatch in {build_id}: total {total_rel_records[0]['total_rels']} "
            f"vs allowlisted {len(rels)} (unexpected endpoint labels or rogue relationship?)"
        )

    if expected_doc_refs is not None:
        expected_counter = Counter(expected_doc_refs)
        includes = [r for r in rels if r.type == "INCLUDES"]
        if any(r.from_key != build_id for r in includes):
            raise BuildIntegrityError(f"INCLUDES relationship in {build_id} has invalid GraphBuild source key")
        actual_counter = Counter(r.to_key for r in includes)
        if actual_counter != expected_counter:
            missing = sorted((expected_counter - actual_counter).elements())
            unexpected = sorted((actual_counter - expected_counter).elements())
            raise BuildIntegrityError(
                f"INCLUDES document relationships mismatch in {build_id}: missing={missing}, unexpected={unexpected}"
            )
    return nodes, rels


def verify_build(
    driver: Driver,
    database: str,
    build_id: str,
    expected_checksum: str,
    expected_nodes: Counter[str],
    expected_rels: Counter[str],
    *,
    expected_manifest_id: str | None = None,
    expected_loader_version: str = LOADER_VERSION,
    expected_ruleset_version: str | None = None,
    expected_state: str = "COMPLETE",
    expected_doc_refs: Iterable[str] | None = None,
    neo_props: dict[str, Any] | None = None,
    pg_row: GraphBuildRow | None = None,
) -> dict[str, Any]:
    try:
        props = neo_props if neo_props is not None else get_build_checked(driver, database, build_id)
        tot_nodes = sum(expected_nodes.values())
        tot_rels = sum(expected_rels.values())
        verified_props = verify_build_metadata(
            props,
            expected_build_id=build_id,
            expected_manifest_id=expected_manifest_id,
            expected_loader_version=expected_loader_version,
            expected_ruleset_version=expected_ruleset_version,
            expected_state=expected_state,
            expected_checksum=expected_checksum if expected_state == "COMPLETE" else None,
            expected_node_count=tot_nodes if expected_state == "COMPLETE" else None,
            expected_rel_count=tot_rels if expected_state == "COMPLETE" else None,
            pg_row=pg_row,
        )
        nodes, rels = read_back(driver, database, build_id, expected_doc_refs=expected_doc_refs)
    except _NEO4J_INFRA_ERRORS as exc:
        raise Neo4jUnavailableError(f"Neo4j unavailable while verifying build {build_id}: {exc}") from exc
    actual_nodes = Counter(n.label for n in nodes)
    actual_rels = Counter(r.type for r in rels)
    if actual_nodes.get("GraphBuild", 0) != 1:
        raise BuildIntegrityError(f"expected exactly 1 GraphBuild node for {build_id}, found {actual_nodes.get('GraphBuild', 0)}")
    if actual_nodes != expected_nodes:
        raise BuildIntegrityError(f"node counts differ: database {dict(actual_nodes)} vs expected {dict(expected_nodes)}")
    if actual_rels != expected_rels:
        raise BuildIntegrityError(f"relationship counts differ: database {dict(actual_rels)} vs expected {dict(expected_rels)}")
    actual_checksum = graph_checksum(nodes, rels)
    if actual_checksum != expected_checksum:
        raise BuildIntegrityError(f"checksum differs: database {actual_checksum} vs projection {expected_checksum}")
    return verified_props


def reconcile_build_with_neo4j(
    driver: Driver,
    database: str,
    build_store: PostgresBuildStore,
    manifest_store: PostgresManifestStore,
    data_root: Path,
    build_id: str,
    *,
    expected_loader_version: str = LOADER_VERSION,
    stale_after: timedelta | None = None,
) -> tuple[GraphBuildRow | None, dict[str, Any] | None, str]:
    """Reconcile PostgreSQL and Neo4j build states without holding PG locks during Neo4j I/O."""
    from app.db.stores import BuildConflictError, BuildFailedError, VerifiedBuildEvidence

    pg_row = build_store.get_build(build_id)
    if pg_row is None:
        return None, None, "MISSING_PG"
    check_loader_version_compatible(
        pg_row.loader_version,
        expected_version=expected_loader_version,
        context=f"PostgreSQL build {build_id}",
    )
    expected_pg_build_id = build_id_for(pg_row.manifest_id, expected_loader_version)
    if pg_row.build_id != expected_pg_build_id:
        raise BuildIntegrityError(
            f"build {pg_row.build_id} does not match canonical ID {expected_pg_build_id}"
        )
    if pg_row.state == "FAILED":
        raise BuildFailedError(f"build {build_id} is FAILED in PostgreSQL")

    neo_props = get_build_checked(driver, database, build_id)
    verified_evidence: VerifiedBuildEvidence | None = None
    if neo_props is not None and neo_props.get("state") == "COMPLETE":
        manifest = manifest_store.get_manifest(pg_row.manifest_id)
        if manifest is None:
            raise BuildIntegrityError(f"manifest {pg_row.manifest_id} for build {build_id} not found in PostgreSQL")
        try:
            docs = load_document_set(manifest, data_root)
        except (ManifestError, HashMismatchError) as exc:
            raise BuildIntegrityError(str(exc)) from exc
        report = validate_document_set(docs)
        if report.has_errors:
            raise BuildIntegrityError(f"manifest {manifest.manifest_id} has validation ERRORs during build verification")
        model = project(docs, manifest)
        expected_checksum = graph_checksum(model.nodes, model.rels)
        expected_nodes = model.node_counts() + Counter({"GraphBuild": 1})
        expected_rels = model.rel_counts() + Counter({"INCLUDES": len(manifest.entries)})
        try:
            verify_build(
                driver,
                database,
                build_id,
                expected_checksum,
                expected_nodes,
                expected_rels,
                expected_manifest_id=manifest.manifest_id,
                expected_loader_version=expected_loader_version,
                expected_ruleset_version=manifest.ruleset_version,
                expected_state="COMPLETE",
                expected_doc_refs=manifest.doc_refs,
                neo_props=neo_props,
                pg_row=pg_row,
            )
        except (IncompatibleBuildError, Neo4jUnavailableError):
            raise
        except BuildIntegrityError as exc:
            # For LOADING builds whose Neo4j GraphBuild claims COMPLETE but verification fails,
            # allow reconcile_build to mark LOADING -> FAILED cleanly unless PG was already COMPLETE.
            if pg_row.state == "COMPLETE":
                raise
            build_store.fail_build(build_id)
            raise BuildIntegrityError(str(exc)) from exc
        verified_evidence = VerifiedBuildEvidence(
            build_id=build_id,
            manifest_id=manifest.manifest_id,
            loader_version=pg_row.loader_version,
            checksum=expected_checksum,
            node_count=sum(expected_nodes.values()),
            rel_count=sum(expected_rels.values()),
        )

    try:
        outcome = build_store.reconcile_build(
            build_id,
            neo_props,
            verified_evidence=verified_evidence,
            stale_after=stale_after,
        )
    except BuildConflictError as exc:
        raise BuildIntegrityError(str(exc)) from exc

    return build_store.get_build(build_id), neo_props, outcome


def load_build(
    driver: Driver,
    manifest: Manifest,
    data_root: Path,
    *,
    database: str = "neo4j",
    loader_version: str = LOADER_VERSION,
    build_store: PostgresBuildStore | None = None,
) -> BuildResult:
    docs = load_document_set(manifest, data_root)  # raises HashMismatchError
    report = validate_document_set(docs)
    if report.has_errors:
        raise LoadRefusedError(report)

    model = project(docs, manifest)
    checksum = graph_checksum(model.nodes, model.rels)
    build_id = build_id_for(manifest.manifest_id, loader_version)
    expected_nodes = model.node_counts() + Counter({"GraphBuild": 1})
    expected_rels = model.rel_counts() + Counter({"INCLUDES": len(manifest.entries)})
    totals = (sum(expected_nodes.values()), sum(expected_rels.values()))

    existing = get_build_checked(driver, database, build_id)
    if existing is not None and existing.get("state") == "COMPLETE":
        if existing.get("checksum") != checksum:
            raise BuildIntegrityError(f"{build_id} is COMPLETE with checksum {existing.get('checksum')}, "
                                      f"but the manifest projects {checksum}")
        verify_build(
            driver,
            database,
            build_id,
            checksum,
            expected_nodes,
            expected_rels,
            expected_manifest_id=manifest.manifest_id,
            expected_loader_version=loader_version,
            expected_ruleset_version=manifest.ruleset_version,
            expected_state="COMPLETE",
            expected_doc_refs=manifest.doc_refs,
            neo_props=existing,
        )
        if build_store is not None:
            from app.db.stores import VerifiedBuildEvidence

            existing_pg = build_store.get_build(build_id)
            if existing_pg is None:
                build_store.start_build(build_id, manifest.manifest_id, loader_version)
            build_store.reconcile_build(
                build_id,
                existing,
                verified_evidence=VerifiedBuildEvidence(
                    build_id=build_id,
                    manifest_id=manifest.manifest_id,
                    loader_version=loader_version,
                    checksum=checksum,
                    node_count=totals[0],
                    rel_count=totals[1],
                ),
            )
        return BuildResult(build_id, manifest.manifest_id, checksum, *totals, outcome="ALREADY_COMPLETE")
    if existing is not None:  # LOADING or FAILED: an interrupted earlier attempt
        try:
            delete_build(driver, database, build_id)
        except _NEO4J_INFRA_ERRORS as exc:
            raise Neo4jUnavailableError(f"Neo4j unavailable while resetting build {build_id}: {exc}") from exc

    if build_store is not None:
        build_store.start_build(build_id, manifest.manifest_id, loader_version)

    try:
        driver.execute_query(
            "CREATE (b:GraphBuild {build_id: $build_id, key: $build_id, manifest_id: $manifest_id, "
            "loader_version: $loader_version, ruleset_version: $ruleset_version, state: 'LOADING', "
            "started_at: $now, synthetic: true, synthetic_notice: $notice, declared_in: $manifest_id, "
            "evidence_ref: $manifest_id, local_id: $build_id})",
            build_id=build_id, manifest_id=manifest.manifest_id, loader_version=loader_version,
            ruleset_version=manifest.ruleset_version, now=datetime.now(UTC).isoformat(),
            notice=SYNTHETIC_NOTICE, database_=database,
        )
        _write_model(driver, database, build_id, model, manifest)
        verify_build(
            driver,
            database,
            build_id,
            checksum,
            expected_nodes,
            expected_rels,
            expected_manifest_id=manifest.manifest_id,
            expected_loader_version=loader_version,
            expected_ruleset_version=manifest.ruleset_version,
            expected_state="LOADING",
            expected_doc_refs=manifest.doc_refs,
        )
        driver.execute_query(
            "MATCH (b:GraphBuild {build_id: $build_id}) "
            "SET b.state = 'COMPLETE', b.checksum = $checksum, b.completed_at = $now, "
            "b.node_count = $nodes, b.rel_count = $rels",
            build_id=build_id, checksum=checksum, now=datetime.now(UTC).isoformat(),
            nodes=totals[0], rels=totals[1], database_=database,
        )
    except Exception as exc:
        try:
            driver.execute_query(
                "MATCH (b:GraphBuild {build_id: $build_id}) SET b.state = 'FAILED', b.failed_at = $now",
                build_id=build_id, now=datetime.now(UTC).isoformat(), database_=database,
            )
        except Exception:
            pass
        if build_store is not None:
            build_store.fail_build(build_id)
        if isinstance(exc, _NEO4J_INFRA_ERRORS):
            raise Neo4jUnavailableError(f"Neo4j unavailable while loading build {build_id}: {exc}") from exc
        raise
    if build_store is not None:
        build_store.complete_build(build_id, checksum, *totals)
    return BuildResult(build_id, manifest.manifest_id, checksum, *totals, outcome="LOADED")
