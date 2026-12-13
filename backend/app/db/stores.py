"""PostgreSQL stores for manifests, builds, link reviews, ECO lifecycle, and impact runs."""

from __future__ import annotations

import hashlib
import json
import re
import threading
import uuid
import weakref
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, cast

from sqlalchemy import Engine, delete, func, or_, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.db.models import (
    AuditEventRow,
    CcbDecisionRow,
    EcoLifecycleRow,
    FindingDecisionRow,
    GraphBuildRow,
    ImpactFindingRow,
    ImpactRunIdempotencyRow,
    ImpactRunRow,
    LinkReviewRow,
    ManifestEntryRow,
    ManifestRow,
    ValidationReportRow,
)
from app.governance import GovernanceConflictError, parse_link_review_ref, verify_w05_implementation
from app.graph_loader import LOADER_VERSION
from app.source_docs.manifest import Manifest, ManifestEntry, read_manifest
from app.source_docs.validation.result import ValidationReport

VALID_ECO_TRANSITIONS: dict[str | None, frozenset[str]] = {
    None: frozenset({"PROPOSED"}),
    "PROPOSED": frozenset({"UNDER_IMPACT_ASSESSMENT", "CANCELLED"}),
    "UNDER_IMPACT_ASSESSMENT": frozenset({"APPROVED", "REJECTED", "CANCELLED"}),
    "APPROVED": frozenset({"IMPLEMENTED"}),
    "REJECTED": frozenset(),
    "IMPLEMENTED": frozenset(),
    "CANCELLED": frozenset(),
}


class WorkflowTransitionError(ValueError):
    """Raised when an ECO lifecycle transition violates W-01..W-05."""


class IdempotencyConflictError(WorkflowTransitionError):
    """Raised when an Idempotency-Key conflicts on payload, active lease, or fencing token."""


class IdempotencyInProgressError(IdempotencyConflictError):
    """Raised when another request holds an active in-progress lease for this Idempotency-Key."""


class BuildReconciliationError(RuntimeError):
    """Base error raised when PostgreSQL/Neo4j build state cannot be reconciled cleanly."""


class BuildInProgressError(BuildReconciliationError):
    """Build is actively LOADING and must not be marked FAILED or modified."""


class BuildFailedError(BuildReconciliationError):
    """Build is FAILED and cannot be served or promoted during reconciliation."""


class BuildConflictError(BuildReconciliationError):
    """Build metadata, checksum, or historical COMPLETE invariant conflicts with Neo4j."""


@dataclass(frozen=True, slots=True)
class VerifiedBuildEvidence:
    """Manifest-verified graph proof required before promoting LOADING to COMPLETE."""

    build_id: str
    manifest_id: str
    loader_version: str
    checksum: str
    node_count: int
    rel_count: int


_SHA256_CHECKSUM_RE = re.compile(r"^sha256:[0-9a-f]{64}$")


def _as_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


@dataclass(frozen=True, slots=True)
class ImpactRunIdempotencyClaim:
    """Fenced execution claim returned before neo4j traversal."""

    scope: str
    idempotency_key: str
    request_hash: str
    claim_token: str
    lease_expires_at: datetime
    expires_at: datetime


_LINK_REVIEWS_HWM_LOCK_KEY = 1  # Strictly positive domain reserved for link-review HWM serialization.
_SQLITE_LOCKS_GUARD = threading.Lock()
_SQLITE_FILE_LOCKS: dict[str, threading.Lock] = {}
_SQLITE_MEM_LOCKS: weakref.WeakKeyDictionary[Engine, threading.Lock] = weakref.WeakKeyDictionary()


def eco_advisory_lock_key(eco_ref: str) -> int:
    """Return a deterministic, negative 63-bit signed integer lock key scoped to ``eco_ref``.

    Using strictly negative values ``[-(2**62), -1]`` guarantees zero collision
    with positive global lock keys (such as ``_LINK_REVIEWS_HWM_LOCK_KEY``) while
    staying within PostgreSQL's signed 64-bit ``bigint`` advisory-lock space.
    """
    digest = hashlib.blake2b(f"eco:{eco_ref}".encode(), digest_size=8).digest()
    unsigned_62 = int.from_bytes(digest, "big", signed=False) & ((1 << 62) - 1)
    return -(unsigned_62 + 1)


def build_advisory_lock_key(build_id: str) -> int:
    """Return a deterministic advisory lock key scoped to ``build_id``.

    Uses range ``[-(2**62) - 2**61, -(2**62) - 1]``, strictly disjoint from both
    ``_LINK_REVIEWS_HWM_LOCK_KEY`` (> 0) and ``eco_advisory_lock_key`` (``[-(2**62), -1]``).
    """
    digest = hashlib.blake2b(f"build:{build_id}".encode(), digest_size=8).digest()
    unsigned_61 = int.from_bytes(digest, "big", signed=False) & ((1 << 61) - 1)
    return -(1 << 62) - 1 - unsigned_61


@contextmanager
def _locked_session_for_engine(engine: Engine, lock_key: int) -> Iterator[Session]:
    """Open a Session serialized by PG ``pg_advisory_xact_lock`` (or SQLite lock)."""
    if engine.dialect.name == "postgresql":
        with Session(engine) as session:
            session.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": lock_key})
            yield session
    else:
        with _sqlite_lock_for_engine(engine):
            with Session(engine) as session:
                yield session


def _sqlite_lock_for_engine(engine: Engine) -> threading.Lock:
    db_name = engine.url.database
    with _SQLITE_LOCKS_GUARD:
        if db_name is None or db_name in ("", ":memory:") or db_name.startswith("file::memory:"):
            lock = _SQLITE_MEM_LOCKS.get(engine)
            if lock is None:
                lock = threading.Lock()
                _SQLITE_MEM_LOCKS[engine] = lock
            return lock
        key = str(Path(db_name).resolve()) if not db_name.startswith("file:") else db_name
        lock = _SQLITE_FILE_LOCKS.get(key)
        if lock is None:
            lock = threading.Lock()
            _SQLITE_FILE_LOCKS[key] = lock
        return lock


def _current_eco_state_in_session(session: Session, eco_ref: str) -> str | None:
    return session.scalar(
        select(EcoLifecycleRow.to_state)
        .where(EcoLifecycleRow.eco_ref == eco_ref)
        .order_by(EcoLifecycleRow.transition_id.desc())
        .limit(1)
    )


def _require_eco_state_in_session(
    session: Session,
    eco_ref: str,
    expected: str,
    *,
    action: str | None = None,
) -> None:
    current = _current_eco_state_in_session(session, eco_ref)
    if current != expected:
        prefix = f"cannot {action} while " if action else ""
        raise WorkflowTransitionError(
            f"{prefix}ECO {eco_ref} workflow state is {current!r}; expected {expected!r}"
        )


@dataclass(frozen=True, slots=True)
class LinkReviewSnapshot:
    """Point-in-time snapshot of link reviews in a REPEATABLE READ transaction."""

    high_water_mark: int
    reviews_by_ref: dict[str, LinkReviewRow]


class PostgresManifestStore:
    """Authoritative manifest & validation report store (ADR-0001 §2)."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def save_manifest(self, manifest: Manifest, report: ValidationReport | None = None) -> None:
        with Session(self._engine) as session:
            existing = session.get(ManifestRow, manifest.manifest_id)
            if existing is not None:
                return
            row = ManifestRow(
                manifest_id=manifest.manifest_id,
                ruleset_version=manifest.ruleset_version,
                frozen_at=manifest.frozen_at,
                frozen_by=manifest.frozen_by,
                synthetic=manifest.synthetic,
                synthetic_notice=manifest.synthetic_notice,
            )
            for entry in manifest.entries:
                row.entries.append(
                    ManifestEntryRow(
                        doc_ref=entry.doc_ref,
                        doc_id=entry.doc_id,
                        revision=entry.revision,
                        doc_type=entry.doc_type,
                        path=entry.path,
                        sha256=entry.sha256,
                        status_at_freeze=entry.status_at_freeze,
                    )
                )
            session.add(row)
            if report is not None:
                session.add(
                    ValidationReportRow(
                        manifest_id=manifest.manifest_id,
                        ruleset_version=report.ruleset_version,
                        error_count=len(report.errors),
                        gap_count=len(report.gaps),
                        info_count=len(report.infos),
                        findings_json=[
                            {
                                "rule": f.rule,
                                "severity": f.severity.value,
                                "subject": f.subject,
                                "message": f.message,
                                "subject_keys": list(f.subject_keys),
                                "gap_id": f.gap_id,
                            }
                            for f in report.findings
                        ],
                    )
                )
            session.commit()

    def get_manifest(self, manifest_id: str) -> Manifest | None:
        with Session(self._engine) as session:
            row = session.get(ManifestRow, manifest_id)
            return self._row_to_manifest(row) if row is not None else None

    def list_manifests(self) -> list[Manifest]:
        with Session(self._engine) as session:
            rows = list(session.scalars(select(ManifestRow).order_by(ManifestRow.frozen_at.desc())))
            return [self._row_to_manifest(row) for row in rows]

    def list_manifests_for_doc(self, doc_ref: str, *, doc_type: str | None = None) -> list[Manifest]:
        with Session(self._engine) as session:
            stmt = (
                select(ManifestRow)
                .join(ManifestEntryRow, ManifestEntryRow.manifest_id == ManifestRow.manifest_id)
                .where(ManifestEntryRow.doc_ref == doc_ref)
            )
            if doc_type is not None:
                stmt = stmt.where(ManifestEntryRow.doc_type == doc_type)
            stmt = stmt.order_by(ManifestRow.frozen_at.desc())
            rows = list(session.scalars(stmt).unique())
            return [self._row_to_manifest(row) for row in rows]

    @staticmethod
    def _row_to_manifest(row: ManifestRow) -> Manifest:
        return Manifest(
            manifest_id=row.manifest_id,
            ruleset_version=row.ruleset_version,
            entries=tuple(
                ManifestEntry(
                    doc_ref=e.doc_ref,
                    doc_id=e.doc_id,
                    revision=e.revision,
                    doc_type=e.doc_type,
                    path=e.path,
                    sha256=e.sha256,
                    status_at_freeze=e.status_at_freeze,
                )
                for e in row.entries
            ),
            frozen_at=row.frozen_at.replace(tzinfo=UTC) if row.frozen_at.tzinfo is None else row.frozen_at,
            frozen_by=row.frozen_by,
            synthetic=True,
            synthetic_notice="SYNTHETIC — NOT REAL DATA",
        )

    def get_validation_findings(self, manifest_id: str) -> list[dict[str, Any]]:
        with Session(self._engine) as session:
            row = session.scalars(
                select(ValidationReportRow)
                .where(ValidationReportRow.manifest_id == manifest_id)
                .order_by(ValidationReportRow.id.desc())
                .limit(1)
            ).first()
            return list(row.findings_json) if row is not None else []

    def import_manifest_file(self, path: Path, report: ValidationReport | None = None) -> Manifest:
        manifest = read_manifest(path)
        self.save_manifest(manifest, report=report)
        return manifest


class PostgresBuildStore:
    """Authoritative build-record store and Neo4j reconciler (ADR-0004 §3, design §10)."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def _get_build_for_update(self, session: Session, build_id: str) -> GraphBuildRow | None:
        stmt = select(GraphBuildRow).where(GraphBuildRow.build_id == build_id)
        if self._engine.dialect.name == "postgresql":
            stmt = stmt.with_for_update()
        return session.scalars(stmt).first()

    def start_build(self, build_id: str, manifest_id: str, loader_version: str) -> GraphBuildRow:
        with _locked_session_for_engine(self._engine, build_advisory_lock_key(build_id)) as session:
            existing = self._get_build_for_update(session, build_id)
            if existing is not None:
                if existing.manifest_id != manifest_id or existing.loader_version != loader_version:
                    raise BuildConflictError(
                        f"build {build_id} belongs to ({existing.manifest_id}, {existing.loader_version}), "
                        f"not ({manifest_id}, {loader_version})"
                    )
                if existing.state == "COMPLETE":
                    return existing
                existing.state = "LOADING"
                existing.checksum = None
                existing.node_count = None
                existing.rel_count = None
                existing.completed_at = None
                existing.started_at = datetime.now(UTC)
                session.commit()
                session.refresh(existing)
                return existing
            row = GraphBuildRow(
                build_id=build_id,
                manifest_id=manifest_id,
                loader_version=loader_version,
                state="LOADING",
            )
            session.add(row)
            session.commit()
            session.refresh(row)
            return row

    def complete_build(self, build_id: str, checksum: str, node_count: int, rel_count: int) -> GraphBuildRow:
        with _locked_session_for_engine(self._engine, build_advisory_lock_key(build_id)) as session:
            row = self._get_build_for_update(session, build_id)
            if row is None:
                raise KeyError(f"build {build_id} not found")
            if row.state == "COMPLETE":
                if row.checksum == checksum and row.node_count == node_count and row.rel_count == rel_count:
                    return row
                raise BuildConflictError(f"historical COMPLETE build {build_id} cannot be overwritten")
            if row.state == "FAILED":
                raise BuildConflictError(f"FAILED build {build_id} cannot be promoted to COMPLETE without restart")
            row.state = "COMPLETE"
            row.checksum = checksum
            row.node_count = node_count
            row.rel_count = rel_count
            row.completed_at = datetime.now(UTC)
            session.commit()
            session.refresh(row)
            return row

    def fail_build(self, build_id: str) -> GraphBuildRow | None:
        with _locked_session_for_engine(self._engine, build_advisory_lock_key(build_id)) as session:
            row = self._get_build_for_update(session, build_id)
            if row is None:
                return None
            if row.state == "COMPLETE":
                raise BuildConflictError(f"historical COMPLETE build {build_id} cannot be marked FAILED")
            row.state = "FAILED"
            row.completed_at = datetime.now(UTC)
            session.commit()
            session.refresh(row)
            return row

    def get_build(self, build_id: str) -> GraphBuildRow | None:
        with Session(self._engine) as session:
            return session.get(GraphBuildRow, build_id)

    def get_complete_build_for_manifest(
        self,
        manifest_id: str,
        *,
        loader_version: str = LOADER_VERSION,
    ) -> GraphBuildRow | None:
        expected_build_id = f"{manifest_id}/{loader_version}"
        with Session(self._engine) as session:
            return session.scalars(
                select(GraphBuildRow)
                .where(
                    GraphBuildRow.manifest_id == manifest_id,
                    GraphBuildRow.loader_version == loader_version,
                    GraphBuildRow.build_id == expected_build_id,
                    GraphBuildRow.state == "COMPLETE",
                )
                .order_by(GraphBuildRow.completed_at.desc())
                .limit(1)
            ).first()

    def get_build_for_manifest_and_loader(
        self,
        manifest_id: str,
        *,
        loader_version: str = LOADER_VERSION,
    ) -> GraphBuildRow | None:
        expected_build_id = f"{manifest_id}/{loader_version}"
        with Session(self._engine) as session:
            return session.scalars(
                select(GraphBuildRow)
                .where(
                    GraphBuildRow.manifest_id == manifest_id,
                    GraphBuildRow.loader_version == loader_version,
                    GraphBuildRow.build_id == expected_build_id,
                )
                .limit(1)
            ).first()

    def list_builds_for_manifest(self, manifest_id: str) -> list[GraphBuildRow]:
        with Session(self._engine) as session:
            rows = list(
                session.scalars(
                    select(GraphBuildRow)
                    .where(GraphBuildRow.manifest_id == manifest_id)
                    .order_by(GraphBuildRow.started_at.desc())
                )
            )
            for row in rows:
                session.expunge(row)
            return rows

    def get_latest_build_for_manifest(
        self,
        manifest_id: str,
        *,
        loader_version: str | None = None,
    ) -> GraphBuildRow | None:
        with Session(self._engine) as session:
            stmt = select(GraphBuildRow).where(GraphBuildRow.manifest_id == manifest_id)
            if loader_version is not None:
                stmt = stmt.where(
                    GraphBuildRow.loader_version == loader_version,
                    GraphBuildRow.build_id == f"{manifest_id}/{loader_version}",
                )
            return session.scalars(stmt.order_by(GraphBuildRow.started_at.desc()).limit(1)).first()

    def reconcile_build(
        self,
        build_id: str,
        neo4j_props: dict[str, Any] | None,
        *,
        verified_evidence: VerifiedBuildEvidence | None = None,
        stale_after: timedelta | None = None,
        now: datetime | None = None,
    ) -> str:
        """Reconcile PostgreSQL and Neo4j build states atomically under per-build lock.

        Invariants enforced:
        - Historical ``COMPLETE`` builds are never downgraded, overwritten, or marked ``FAILED``.
        - Active ``LOADING`` builds stay ``LOADING`` unless Neo4j explicitly failed or ``stale_after`` elapsed.
        - ``FAILED`` builds are never promoted to ``COMPLETE``.
        - ``LOADING -> COMPLETE`` requires valid matching metadata AND ``verified_evidence``.
        """
        ref_now = _as_utc(now) if now is not None else datetime.now(UTC)
        with _locked_session_for_engine(self._engine, build_advisory_lock_key(build_id)) as session:
            pg_row = self._get_build_for_update(session, build_id)
            if pg_row is None:
                return "MISSING_PG"

            if pg_row.state == "COMPLETE":
                if neo4j_props is None:
                    raise BuildConflictError(f"historical COMPLETE build {build_id} is missing in Neo4j")
                if not isinstance(neo4j_props, dict):
                    raise BuildConflictError(f"malformed Neo4j GraphBuild metadata for {build_id}")
                neo_state = neo4j_props.get("state")
                neo_checksum = neo4j_props.get("checksum")
                if (
                    neo_state != "COMPLETE"
                    or not isinstance(neo_checksum, str)
                    or not _SHA256_CHECKSUM_RE.fullmatch(neo_checksum)
                    or pg_row.checksum != neo_checksum
                    or neo4j_props.get("build_id") != pg_row.build_id
                    or neo4j_props.get("manifest_id") != pg_row.manifest_id
                    or neo4j_props.get("loader_version") != pg_row.loader_version
                ):
                    raise BuildConflictError(
                        f"historical COMPLETE build {build_id} conflicts with Neo4j metadata"
                    )
                if verified_evidence is not None and (
                    verified_evidence.build_id != pg_row.build_id
                    or verified_evidence.manifest_id != pg_row.manifest_id
                    or verified_evidence.loader_version != pg_row.loader_version
                    or verified_evidence.checksum != pg_row.checksum
                    or (pg_row.node_count is not None and verified_evidence.node_count != pg_row.node_count)
                    or (pg_row.rel_count is not None and verified_evidence.rel_count != pg_row.rel_count)
                ):
                    raise BuildConflictError(
                        f"historical COMPLETE build {build_id} failed verified graph consistency check"
                    )
                return "CONSISTENT"

            if pg_row.state == "FAILED":
                raise BuildFailedError(f"build {build_id} is FAILED and cannot be promoted or used")

            if pg_row.state != "LOADING":
                raise BuildConflictError(f"build {build_id} has unrecognized state {pg_row.state!r}")

            if neo4j_props is not None and not isinstance(neo4j_props, dict):
                pg_row.state = "FAILED"
                pg_row.completed_at = ref_now
                session.commit()
                raise BuildConflictError(f"malformed Neo4j GraphBuild metadata for {build_id}")

            neo_state = neo4j_props.get("state") if neo4j_props is not None else None
            if neo4j_props is None or neo_state == "LOADING":
                if neo4j_props is not None:
                    neo_manifest = neo4j_props.get("manifest_id")
                    neo_loader = neo4j_props.get("loader_version")
                    if (neo_manifest is not None and neo_manifest != pg_row.manifest_id) or (
                        neo_loader is not None and neo_loader != pg_row.loader_version
                    ):
                        pg_row.state = "FAILED"
                        pg_row.completed_at = ref_now
                        session.commit()
                        raise BuildConflictError(
                            f"Neo4j LOADING build {build_id} metadata does not match PostgreSQL"
                        )
                if stale_after is not None and (ref_now - _as_utc(pg_row.started_at)) >= stale_after:
                    pg_row.state = "FAILED"
                    pg_row.completed_at = ref_now
                    session.commit()
                    return "STALE_MARKED_FAILED"
                return "ACTIVE_LOADING"

            if neo_state == "FAILED":
                pg_row.state = "FAILED"
                pg_row.completed_at = ref_now
                session.commit()
                return "DRIFT_MARKED_FAILED"

            if neo_state != "COMPLETE":
                pg_row.state = "FAILED"
                pg_row.completed_at = ref_now
                session.commit()
                raise BuildConflictError(f"Neo4j build {build_id} has invalid state {neo_state!r}")

            neo_checksum = neo4j_props.get("checksum")
            neo_nodes = neo4j_props.get("node_count")
            neo_rels = neo4j_props.get("rel_count")
            if (
                neo4j_props.get("build_id") != pg_row.build_id
                or neo4j_props.get("manifest_id") != pg_row.manifest_id
                or neo4j_props.get("loader_version") != pg_row.loader_version
                or not isinstance(neo_checksum, str)
                or not _SHA256_CHECKSUM_RE.fullmatch(neo_checksum)
                or not isinstance(neo_nodes, int)
                or isinstance(neo_nodes, bool)
                or neo_nodes <= 0
                or not isinstance(neo_rels, int)
                or isinstance(neo_rels, bool)
                or neo_rels <= 0
            ):
                pg_row.state = "FAILED"
                pg_row.completed_at = ref_now
                session.commit()
                raise BuildConflictError(
                    f"Neo4j COMPLETE build {build_id} has malformed or mismatched metadata"
                )

            if verified_evidence is None:
                raise BuildConflictError(
                    f"refusing to promote LOADING build {build_id} to COMPLETE without verified graph evidence"
                )

            if (
                verified_evidence.build_id != pg_row.build_id
                or verified_evidence.manifest_id != pg_row.manifest_id
                or verified_evidence.loader_version != pg_row.loader_version
                or verified_evidence.checksum != neo_checksum
                or verified_evidence.node_count != neo_nodes
                or verified_evidence.rel_count != neo_rels
            ):
                pg_row.state = "FAILED"
                pg_row.completed_at = ref_now
                session.commit()
                raise BuildConflictError(
                    f"verified graph evidence for {build_id} conflicts with Neo4j GraphBuild metadata"
                )

            pg_row.state = "COMPLETE"
            pg_row.checksum = verified_evidence.checksum
            pg_row.node_count = verified_evidence.node_count
            pg_row.rel_count = verified_evidence.rel_count
            pg_row.completed_at = ref_now
            session.commit()
            return "REPAIRED_PG_COMPLETE"


class PostgresAuditStore:
    """Append-only store for link reviews, ECO lifecycle, CCB/finding decisions, and impact runs."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    @contextmanager
    def _locked_session(self, lock_key: int) -> Iterator[Session]:
        """Open a Session serialized by PG ``pg_advisory_xact_lock`` (or SQLite file lock)."""
        with _locked_session_for_engine(self._engine, lock_key) as session:
            yield session

    def record_link_review(
        self,
        *,
        evidence_ref: str,
        doc_ref: str,
        previous_status: str,
        new_status: str,
        reviewer_id: str,
        reviewer_role: str,
        rationale: str,
        expected_initial_status: str | None = None,
    ) -> LinkReviewRow:
        try:
            parse_link_review_ref(evidence_ref=evidence_ref, doc_ref=doc_ref)
        except ValueError as exc:
            raise WorkflowTransitionError(str(exc)) from exc
        if previous_status == new_status:
            raise WorkflowTransitionError(
                f"link review requires a status change (got {previous_status!r} -> {new_status!r})"
            )

        with self._locked_session(_LINK_REVIEWS_HWM_LOCK_KEY) as session:
            latest_status = session.scalar(
                select(LinkReviewRow.new_status)
                .where(LinkReviewRow.evidence_ref == evidence_ref)
                .order_by(LinkReviewRow.review_id.desc())
                .limit(1)
            )
            current_status = latest_status if latest_status is not None else expected_initial_status
            if current_status is not None and previous_status != current_status:
                raise WorkflowTransitionError(
                    f"link {evidence_ref} current status is {current_status!r}, not {previous_status!r}"
                )
            row = LinkReviewRow(
                evidence_ref=evidence_ref,
                doc_ref=doc_ref,
                previous_status=previous_status,
                new_status=new_status,
                reviewer_id=reviewer_id,
                reviewer_role=reviewer_role,
                rationale=rationale,
            )
            session.add(row)
            session.commit()
            session.refresh(row)
            return row

    def snapshot_link_reviews(self, evidence_refs: Iterable[str] | None = None) -> LinkReviewSnapshot:
        """Snapshot latest review per evidence_ref under REPEATABLE READ (design §9.3)."""
        refs = set(evidence_refs) if evidence_refs is not None else None
        eng = self._engine
        if eng.dialect.name == "postgresql":
            eng = eng.execution_options(isolation_level="REPEATABLE READ")
        with Session(eng) as session:
            hwm = int(session.scalar(select(func.coalesce(func.max(LinkReviewRow.review_id), 0))) or 0)
            stmt = select(LinkReviewRow).where(LinkReviewRow.review_id <= hwm).order_by(LinkReviewRow.review_id.asc())
            if refs is not None:
                if not refs:
                    return LinkReviewSnapshot(high_water_mark=hwm, reviews_by_ref={})
                stmt = stmt.where(LinkReviewRow.evidence_ref.in_(refs))
            latest: dict[str, LinkReviewRow] = {}
            for row in session.scalars(stmt):
                session.expunge(row)
                latest[row.evidence_ref] = row
            return LinkReviewSnapshot(high_water_mark=hwm, reviews_by_ref=latest)

    def current_eco_state(self, eco_ref: str) -> str | None:
        with Session(self._engine) as session:
            return _current_eco_state_in_session(session, eco_ref)

    def record_eco_transition(
        self,
        *,
        eco_ref: str,
        to_state: str,
        actor_id: str,
        actor_role: str,
        rationale: str,
        ccb_decision_id: int | None = None,
        run_id: str | None = None,
        implemented_ps_ref: str | None = None,
        manifest_id: str | None = None,
        data_root: Path | None = None,
    ) -> EcoLifecycleRow:
        with self._locked_session(eco_advisory_lock_key(eco_ref)) as session:
            current = _current_eco_state_in_session(session, eco_ref)
            allowed = VALID_ECO_TRANSITIONS.get(current, frozenset())
            if to_state not in allowed:
                raise WorkflowTransitionError(
                    f"invalid transition {current!r} -> {to_state!r} for {eco_ref} (W-01)"
                )
            if current == "UNDER_IMPACT_ASSESSMENT" and to_state == "APPROVED":
                if ccb_decision_id is None or run_id is None:
                    raise WorkflowTransitionError(
                        "W-02 requires a CCB decision and an impact run for APPROVED"
                    )
                run_row = session.get(ImpactRunRow, run_id)
                if run_row is None or run_row.eco_ref != eco_ref:
                    raise WorkflowTransitionError(f"W-03: run {run_id} is not for {eco_ref}")
                ccb_row = session.get(CcbDecisionRow, ccb_decision_id)
                if (
                    ccb_row is None
                    or ccb_row.eco_ref != eco_ref
                    or ccb_row.run_id != run_id
                    or ccb_row.decision != "APPROVED"
                ):
                    raise WorkflowTransitionError("W-02 requires an APPROVED CCB decision for this run")
                finding_ids = set(
                    session.scalars(select(ImpactFindingRow.finding_id).where(ImpactFindingRow.run_id == run_id))
                )
                decided_ids = set(
                    session.scalars(select(FindingDecisionRow.finding_id).where(FindingDecisionRow.run_id == run_id))
                )
                missing = sorted(finding_ids - decided_ids)
                if missing:
                    raise WorkflowTransitionError(
                        f"W-02/D9 requires human decisions on every finding; missing: {', '.join(missing)}"
                    )
            if current == "APPROVED" and to_state == "IMPLEMENTED":
                if data_root is None:
                    raise WorkflowTransitionError(
                        "W-05 requires data_root and a RELEASED implementing Product Specification revision"
                    )
                manifest = self._resolve_eco_manifest_in_session(session, eco_ref=eco_ref, manifest_id=manifest_id)
                try:
                    verify_w05_implementation(
                        eco_ref=eco_ref,
                        manifest=manifest,
                        data_root=data_root,
                        implemented_ps_ref=implemented_ps_ref,
                    )
                except GovernanceConflictError as exc:
                    raise WorkflowTransitionError(str(exc)) from exc
            row = EcoLifecycleRow(
                eco_ref=eco_ref,
                from_state=current,
                to_state=to_state,
                actor_id=actor_id,
                actor_role=actor_role,
                rationale=rationale,
            )
            session.add(row)
            session.commit()
            session.refresh(row)
            return row

    @staticmethod
    def _resolve_eco_manifest_in_session(
        session: Session, *, eco_ref: str, manifest_id: str | None
    ) -> Manifest:
        if manifest_id is not None:
            row = session.get(ManifestRow, manifest_id)
            if row is None:
                raise WorkflowTransitionError(f"W-05: manifest {manifest_id} not found")
            return PostgresManifestStore._row_to_manifest(row)
        stmt = (
            select(ManifestRow)
            .join(ManifestEntryRow, ManifestEntryRow.manifest_id == ManifestRow.manifest_id)
            .where(ManifestEntryRow.doc_type == "ECO", ManifestEntryRow.doc_ref == eco_ref)
            .order_by(ManifestRow.frozen_at.desc())
        )
        rows = list(session.scalars(stmt).unique())
        if not rows:
            raise WorkflowTransitionError(f"W-05 requires a frozen manifest pinning {eco_ref}")
        manifests = [PostgresManifestStore._row_to_manifest(r) for r in rows]
        distinct_pins = {
            (m.entry("ECO").sha256, m.entry("PRODUCT_SPEC").doc_ref, m.entry("PRODUCT_SPEC").sha256)
            for m in manifests
        }
        if len(distinct_pins) > 1:
            raise WorkflowTransitionError(
                f"W-05: multiple manifests pin different revisions/hashes for {eco_ref}; specify manifest_id"
            )
        return manifests[0]

    @contextmanager
    def _idempotency_session(self) -> Iterator[Session]:
        if self._engine.dialect.name == "sqlite":
            with _sqlite_lock_for_engine(self._engine):
                with Session(self._engine) as session:
                    yield session
        else:
            with Session(self._engine) as session:
                yield session

    def acquire_impact_run_idempotency(
        self,
        *,
        scope: str,
        idempotency_key: str,
        request_hash: str,
        lease_seconds: int = 120,
        retention_seconds: int = 86400,
    ) -> tuple[ImpactRunIdempotencyClaim | None, dict[str, Any] | None]:
        """Acquire a fenced idempotency claim or replay an existing immutable ImpactRun."""
        now = datetime.now(UTC)
        lease_exp = now + timedelta(seconds=lease_seconds)
        ret_exp = now + timedelta(seconds=retention_seconds)
        new_token = uuid.uuid4().hex
        values = {
            "scope": scope,
            "idempotency_key": idempotency_key,
            "request_hash": request_hash,
            "state": "IN_PROGRESS",
            "claim_token": new_token,
            "run_id": None,
            "created_at": now,
            "updated_at": now,
            "lease_expires_at": lease_exp,
            "completed_at": None,
            "expires_at": ret_exp,
        }

        with self._idempotency_session() as session:
            stmt: Any = None
            if self._engine.dialect.name == "postgresql":
                stmt = (
                    pg_insert(ImpactRunIdempotencyRow)
                    .values(**values)
                    .on_conflict_do_nothing(index_elements=["scope", "idempotency_key"])
                    .returning(ImpactRunIdempotencyRow.claim_token)
                )
            elif self._engine.dialect.name == "sqlite":
                stmt = (
                    sqlite_insert(ImpactRunIdempotencyRow)
                    .values(**values)
                    .on_conflict_do_nothing(index_elements=["scope", "idempotency_key"])
                    .returning(ImpactRunIdempotencyRow.claim_token)
                )

            if stmt is not None:
                inserted_token = session.execute(stmt).scalar_one_or_none()
                if inserted_token == new_token:
                    session.commit()
                    return (
                        ImpactRunIdempotencyClaim(
                            scope=scope,
                            idempotency_key=idempotency_key,
                            request_hash=request_hash,
                            claim_token=new_token,
                            lease_expires_at=lease_exp,
                            expires_at=ret_exp,
                        ),
                        None,
                    )

            row_stmt = select(ImpactRunIdempotencyRow).where(
                ImpactRunIdempotencyRow.scope == scope,
                ImpactRunIdempotencyRow.idempotency_key == idempotency_key,
            )
            if self._engine.dialect.name == "postgresql":
                row_stmt = row_stmt.with_for_update()
            existing = session.scalars(row_stmt).first()
            if existing is None:
                # Fallback insert when conflict disappeared due to concurrent rollback/release
                row = ImpactRunIdempotencyRow(**values)
                session.add(row)
                session.commit()
                return (
                    ImpactRunIdempotencyClaim(
                        scope=scope,
                        idempotency_key=idempotency_key,
                        request_hash=request_hash,
                        claim_token=new_token,
                        lease_expires_at=lease_exp,
                        expires_at=ret_exp,
                    ),
                    None,
                )

            if existing.state == "COMPLETED":
                if _as_utc(existing.expires_at) > now:
                    if existing.request_hash != request_hash:
                        raise IdempotencyConflictError(
                            f"Idempotency-Key {idempotency_key!r} reused with a different request payload"
                        )
                    assert existing.run_id is not None
                    run_row = session.get(ImpactRunRow, existing.run_id)
                    if run_row is None:
                        raise IdempotencyConflictError(
                            f"Idempotency-Key {idempotency_key!r} references missing run {existing.run_id}"
                        )
                    return None, cast(dict[str, Any], json.loads(json.dumps(run_row.payload_json)))

                # Retention window elapsed -> replace operational claim while leaving impact_runs untouched
                upd = session.execute(
                    update(ImpactRunIdempotencyRow)
                    .where(
                        ImpactRunIdempotencyRow.scope == scope,
                        ImpactRunIdempotencyRow.idempotency_key == idempotency_key,
                        ImpactRunIdempotencyRow.state == "COMPLETED",
                        ImpactRunIdempotencyRow.claim_token == existing.claim_token,
                    )
                    .values(
                        request_hash=request_hash,
                        state="IN_PROGRESS",
                        claim_token=new_token,
                        run_id=None,
                        updated_at=now,
                        lease_expires_at=lease_exp,
                        completed_at=None,
                        expires_at=ret_exp,
                    )
                )
                if getattr(upd, "rowcount", 0) != 1:
                    raise IdempotencyInProgressError(
                        f"concurrent takeover on Idempotency-Key {idempotency_key!r}"
                    )
                session.commit()
                return (
                    ImpactRunIdempotencyClaim(
                        scope=scope,
                        idempotency_key=idempotency_key,
                        request_hash=request_hash,
                        claim_token=new_token,
                        lease_expires_at=lease_exp,
                        expires_at=ret_exp,
                    ),
                    None,
                )

            # existing.state == "IN_PROGRESS"
            if existing.request_hash != request_hash:
                raise IdempotencyConflictError(
                    f"Idempotency-Key {idempotency_key!r} reused with a different request payload"
                )
            if _as_utc(existing.lease_expires_at) > now:
                raise IdempotencyInProgressError(
                    f"request with Idempotency-Key {idempotency_key!r} is already in progress"
                )

            upd = session.execute(
                update(ImpactRunIdempotencyRow)
                .where(
                    ImpactRunIdempotencyRow.scope == scope,
                    ImpactRunIdempotencyRow.idempotency_key == idempotency_key,
                    ImpactRunIdempotencyRow.state == "IN_PROGRESS",
                    ImpactRunIdempotencyRow.claim_token == existing.claim_token,
                )
                .values(
                    claim_token=new_token,
                    updated_at=now,
                    lease_expires_at=lease_exp,
                    expires_at=ret_exp,
                )
            )
            if getattr(upd, "rowcount", 0) != 1:
                raise IdempotencyInProgressError(
                    f"concurrent takeover on Idempotency-Key {idempotency_key!r}"
                )
            session.commit()
            return (
                ImpactRunIdempotencyClaim(
                    scope=scope,
                    idempotency_key=idempotency_key,
                    request_hash=request_hash,
                    claim_token=new_token,
                    lease_expires_at=lease_exp,
                    expires_at=ret_exp,
                ),
                None,
            )

    def release_impact_run_idempotency(self, claim: ImpactRunIdempotencyClaim) -> bool:
        """Release an unfinished IN_PROGRESS claim only if our claim_token still owns it."""
        with self._idempotency_session() as session:
            res = session.execute(
                delete(ImpactRunIdempotencyRow).where(
                    ImpactRunIdempotencyRow.scope == claim.scope,
                    ImpactRunIdempotencyRow.idempotency_key == claim.idempotency_key,
                    ImpactRunIdempotencyRow.claim_token == claim.claim_token,
                    ImpactRunIdempotencyRow.state == "IN_PROGRESS",
                )
            )
            session.commit()
            return getattr(res, "rowcount", 0) == 1

    def purge_expired_idempotency_keys(self, *, now: datetime | None = None) -> int:
        """Delete expired idempotency metadata rows without touching immutable impact_runs."""
        cutoff = _as_utc(now) if now is not None else datetime.now(UTC)
        with self._idempotency_session() as session:
            res = session.execute(
                delete(ImpactRunIdempotencyRow).where(
                    or_(
                        (ImpactRunIdempotencyRow.state == "COMPLETED")
                        & (ImpactRunIdempotencyRow.expires_at <= cutoff),
                        (ImpactRunIdempotencyRow.state == "IN_PROGRESS")
                        & (ImpactRunIdempotencyRow.lease_expires_at <= cutoff),
                    )
                )
            )
            session.commit()
            return int(getattr(res, "rowcount", 0) or 0)

    def save_impact_run(
        self,
        payload: dict[str, Any],
        *,
        require_eco_state: str | None = None,
        idempotency_claim: ImpactRunIdempotencyClaim | None = None,
    ) -> ImpactRunRow:
        eco_ref = str(payload["eco_ref"])
        with self._locked_session(eco_advisory_lock_key(eco_ref)) as session:
            if require_eco_state is not None:
                _require_eco_state_in_session(session, eco_ref, require_eco_state)
            run_row = ImpactRunRow(
                run_id=payload["run_id"],
                manifest_id=payload["manifest_id"],
                eco_ref=eco_ref,
                eco_content_hash=payload["eco_content_hash"],
                build_id=payload["build_id"],
                graph_checksum=payload["graph_checksum"],
                src_rules_version=payload["src_rules_version"],
                impact_rules_version=payload["impact_rules_version"],
                status_high_water_mark=payload["status_high_water_mark"],
                payload_json=payload,
                synthetic=bool(payload.get("synthetic", True)),
                disclaimer=payload["disclaimer"],
            )
            session.add(run_row)
            session.flush()
            if idempotency_claim is not None:
                now = datetime.now(UTC)
                retention = idempotency_claim.expires_at
                if _as_utc(retention) <= now:
                    retention = now + timedelta(seconds=86400)
                upd = session.execute(
                    update(ImpactRunIdempotencyRow)
                    .where(
                        ImpactRunIdempotencyRow.scope == idempotency_claim.scope,
                        ImpactRunIdempotencyRow.idempotency_key == idempotency_claim.idempotency_key,
                        ImpactRunIdempotencyRow.claim_token == idempotency_claim.claim_token,
                        ImpactRunIdempotencyRow.state == "IN_PROGRESS",
                        ImpactRunIdempotencyRow.request_hash == idempotency_claim.request_hash,
                    )
                    .values(
                        state="COMPLETED",
                        run_id=payload["run_id"],
                        completed_at=now,
                        updated_at=now,
                        expires_at=retention,
                    )
                )
                if getattr(upd, "rowcount", 0) != 1:
                    session.rollback()
                    raise IdempotencyConflictError(
                        f"stale or superseded claim for Idempotency-Key {idempotency_claim.idempotency_key!r}"
                    )
            for finding in payload.get("findings") or []:
                session.add(
                    ImpactFindingRow(
                        run_id=payload["run_id"],
                        finding_id=finding["finding_id"],
                        classification=finding["classification"],
                        subject_key=finding["subject_key"],
                        link_key=finding.get("link_key"),
                        evidence_ref=finding["evidence_ref"],
                        payload_json=finding,
                    )
                )
            session.commit()
            session.refresh(run_row)
            return run_row

    def get_impact_run(self, run_id: str) -> dict[str, Any] | None:
        with Session(self._engine) as session:
            row = session.get(ImpactRunRow, run_id)
            if row is None:
                return None
            return cast(dict[str, Any], json.loads(json.dumps(row.payload_json)))

    def record_finding_decision(
        self,
        *,
        run_id: str,
        finding_id: str,
        decision: str,
        decided_by_id: str,
        decided_by_role: str,
        rationale: str,
    ) -> FindingDecisionRow:
        with Session(self._engine) as lookup_session:
            eco_ref = lookup_session.scalar(select(ImpactRunRow.eco_ref).where(ImpactRunRow.run_id == run_id))
        if eco_ref is None:
            raise WorkflowTransitionError(f"impact run {run_id} not found")
        with self._locked_session(eco_advisory_lock_key(eco_ref)) as session:
            _require_eco_state_in_session(
                session,
                eco_ref,
                "UNDER_IMPACT_ASSESSMENT",
                action="record finding decision",
            )
            finding_exists = session.scalar(
                select(ImpactFindingRow.id)
                .where(ImpactFindingRow.run_id == run_id, ImpactFindingRow.finding_id == finding_id)
                .limit(1)
            )
            if finding_exists is None:
                raise WorkflowTransitionError(f"finding {finding_id} not in run {run_id}")
            row = FindingDecisionRow(
                run_id=run_id,
                finding_id=finding_id,
                decision=decision,
                decided_by_id=decided_by_id,
                decided_by_role=decided_by_role,
                rationale=rationale,
            )
            session.add(row)
            session.commit()
            session.refresh(row)
            return row

    def list_finding_decisions(self, run_id: str) -> list[FindingDecisionRow]:
        with Session(self._engine) as session:
            rows = list(
                session.scalars(
                    select(FindingDecisionRow)
                    .where(FindingDecisionRow.run_id == run_id)
                    .order_by(FindingDecisionRow.decision_id.asc())
                )
            )
            for r in rows:
                session.expunge(r)
            return rows

    def record_ccb_decision(
        self,
        *,
        eco_ref: str,
        run_id: str,
        decision: str,
        decided_by_id: str,
        decided_by_role: str,
        rationale: str,
    ) -> CcbDecisionRow:
        with self._locked_session(eco_advisory_lock_key(eco_ref)) as session:
            _require_eco_state_in_session(
                session,
                eco_ref,
                "UNDER_IMPACT_ASSESSMENT",
                action="record CCB decision",
            )
            run_row = session.get(ImpactRunRow, run_id)
            if run_row is None or run_row.eco_ref != eco_ref:
                raise WorkflowTransitionError(f"W-03: run {run_id} is not for {eco_ref}")
            row = CcbDecisionRow(
                eco_ref=eco_ref,
                run_id=run_id,
                decision=decision,
                decided_by_id=decided_by_id,
                decided_by_role=decided_by_role,
                rationale=rationale,
            )
            session.add(row)
            session.commit()
            session.refresh(row)
            return row

    def record_audit_event(
        self,
        *,
        event_type: str,
        actor_id: str,
        actor_role: str,
        subject: str,
        details: dict[str, Any],
    ) -> AuditEventRow:
        with Session(self._engine) as session:
            row = AuditEventRow(
                event_type=event_type,
                actor_id=actor_id,
                actor_role=actor_role,
                subject=subject,
                details_json=details,
            )
            session.add(row)
            session.commit()
            session.refresh(row)
            return row
