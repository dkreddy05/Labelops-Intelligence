"""Impact Engine orchestration service enforcing preconditions and immutable persistence."""

from __future__ import annotations

import uuid
from pathlib import Path

from neo4j import Driver
from sqlalchemy import Engine

from app.db.stores import (
    BuildFailedError,
    BuildInProgressError,
    IdempotencyConflictError,
    ImpactRunIdempotencyClaim,
    PostgresAuditStore,
    PostgresBuildStore,
    PostgresManifestStore,
    WorkflowTransitionError,
)
from app.graph_loader import LOADER_VERSION
from app.graph_loader.loader import (
    _NEO4J_INFRA_ERRORS,
    BuildIntegrityError,
    IncompatibleBuildError,
    Neo4jUnavailableError,
    check_loader_version_compatible,
    reconcile_build_with_neo4j,
)
from app.graph_query.repository import BuildNotCompleteError, GraphRepository
from app.impact_engine.classifier import classify_impact, fetch_traversal_data
from app.impact_engine.gap_eval import collect_judgement_links
from app.impact_engine.models import ImpactRun, ValidatedChangeEvent
from app.source_docs.manifest import HashMismatchError, ManifestError, load_document_set
from app.source_docs.validation.rules import validate_document_set

IMPACT_RUN_IDEMPOTENCY_SCOPE = "POST:/impact-runs"


class ImpactEngineError(RuntimeError):
    """Base error for Impact Engine runs."""


class ImpactPreconditionError(ImpactEngineError):
    """A change-event, workflow, manifest, or build precondition failed."""


def run_impact_assessment(
    *,
    event: ValidatedChangeEvent,
    db_engine: Engine,
    neo4j_driver: Driver,
    data_root: Path,
    neo4j_database: str = "neo4j",
    loader_version: str = LOADER_VERSION,
    run_id: str | None = None,
    idempotency_key: str | None = None,
    idempotency_scope: str = IMPACT_RUN_IDEMPOTENCY_SCOPE,
    idempotency_lease_seconds: int = 120,
    idempotency_retention_seconds: int = 86400,
) -> ImpactRun:
    """Execute one immutable Impact Engine run and persist it in PostgreSQL."""
    check_loader_version_compatible(loader_version, expected_version=loader_version, context="runtime")
    manifest_store = PostgresManifestStore(db_engine)
    build_store = PostgresBuildStore(db_engine)
    audit_store = PostgresAuditStore(db_engine)

    claim: ImpactRunIdempotencyClaim | None = None
    if idempotency_key is not None:
        claim, replay_payload = audit_store.acquire_impact_run_idempotency(
            scope=idempotency_scope,
            idempotency_key=idempotency_key,
            request_hash=event.canonical_request_hash(),
            lease_seconds=idempotency_lease_seconds,
            retention_seconds=idempotency_retention_seconds,
        )
        if replay_payload is not None:
            return ImpactRun.model_validate(replay_payload)

    try:
        manifest = manifest_store.get_manifest(event.manifest_id)
        if manifest is None:
            raise ImpactPreconditionError(f"manifest {event.manifest_id} not found in PostgreSQL")

        eco_entry = manifest.entry("ECO")
        if eco_entry.doc_ref != event.eco_ref:
            raise ImpactPreconditionError(
                f"manifest {event.manifest_id} pins ECO {eco_entry.doc_ref}, not {event.eco_ref}"
            )
        if eco_entry.status_at_freeze != "RELEASED":
            raise ImpactPreconditionError(
                f"ECO {event.eco_ref} was {eco_entry.status_at_freeze} at freeze, not RELEASED"
            )
        if eco_entry.sha256 != event.eco_content_hash:
            raise ImpactPreconditionError("eco_content_hash does not match manifest hash")

        eco_state = audit_store.current_eco_state(event.eco_ref)
        if eco_state != "UNDER_IMPACT_ASSESSMENT":
            raise ImpactPreconditionError(
                f"ECO {event.eco_ref} workflow state is {eco_state!r}; expected UNDER_IMPACT_ASSESSMENT"
            )

        try:
            docs = load_document_set(manifest, data_root)
        except (ManifestError, HashMismatchError) as exc:
            raise ImpactPreconditionError(str(exc)) from exc
        report = validate_document_set(docs)
        if report.has_errors:
            raise ImpactPreconditionError(f"manifest {event.manifest_id} has validation ERRORs")

        build_row = build_store.get_build_for_manifest_and_loader(
            event.manifest_id,
            loader_version=loader_version,
        )
        if build_row is None:
            existing_other = build_store.list_builds_for_manifest(event.manifest_id)
            if existing_other:
                versions = sorted({b.loader_version for b in existing_other})
                raise IncompatibleBuildError(
                    f"no graph build for {event.manifest_id} matches loader_version {loader_version!r} "
                    f"(found incompatible versions: {versions})"
                )
            raise ImpactPreconditionError(f"no COMPLETE graph build in PostgreSQL for {event.manifest_id}")

        reconciled_row, _neo_props, outcome = reconcile_build_with_neo4j(
            neo4j_driver,
            neo4j_database,
            build_store,
            manifest_store,
            data_root,
            build_row.build_id,
            expected_loader_version=loader_version,
        )
        if outcome == "ACTIVE_LOADING":
            raise BuildInProgressError(f"graph build {build_row.build_id} is currently LOADING")
        if outcome in ("DRIFT_MARKED_FAILED", "STALE_MARKED_FAILED") or reconciled_row is None:
            raise BuildFailedError(f"graph build {build_row.build_id} is FAILED after reconciliation ({outcome})")
        if reconciled_row.state != "COMPLETE" or not reconciled_row.checksum:
            raise BuildIntegrityError(f"graph build {build_row.build_id} is in state {reconciled_row.state!r}")

        try:
            repo = GraphRepository(neo4j_driver, reconciled_row.build_id, database=neo4j_database, verify=False)
        except BuildNotCompleteError as exc:
            raise ImpactPreconditionError(str(exc)) from exc
        eco_key = str(docs.eco_model.doc_id)
        try:
            traversal = fetch_traversal_data(repo, eco_key)
        except _NEO4J_INFRA_ERRORS as exc:
            raise Neo4jUnavailableError(
                f"Neo4j unavailable during impact traversal for {reconciled_row.build_id}: {exc}"
            ) from exc

        refs = [ref for ref, _ in collect_judgement_links(docs)]
        snapshot = audit_store.snapshot_link_reviews(refs)

        assigned_run_id = run_id or f"RUN-{uuid.uuid4().hex[:16]}"
        run = classify_impact(
            run_id=assigned_run_id,
            event=event,
            manifest=manifest,
            build_id=reconciled_row.build_id,
            graph_checksum=reconciled_row.checksum,
            docs=docs,
            snapshot=snapshot,
            traversal=traversal,
        )
        try:
            audit_store.save_impact_run(
                run.model_dump(mode="json"),
                require_eco_state="UNDER_IMPACT_ASSESSMENT",
                idempotency_claim=claim,
            )
        except IdempotencyConflictError:
            # Our claim was invalidated/taken over; do not delete replacement claim.
            claim = None
            raise
        except WorkflowTransitionError as exc:
            raise ImpactPreconditionError(str(exc)) from exc
        return run
    except BaseException:
        if claim is not None:
            try:
                audit_store.release_impact_run_idempotency(claim)
            except Exception:
                pass
        raise
