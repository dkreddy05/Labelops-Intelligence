"""FastAPI application factory respecting Neo4j/PostgreSQL write separation (design §12)."""

from __future__ import annotations

import logging
import re
import threading
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal, cast

import anyio
from fastapi import FastAPI, HTTPException, Query, Request, WebSocket
from fastapi.responses import JSONResponse, Response
from neo4j import Driver
from sqlalchemy import Engine, text
from starlette.types import ASGIApp, Receive, Scope, Send

from app.api.schemas import (
    BuildGraphRequest,
    CcbDecisionRequest,
    EcoTransitionRequest,
    FindingDecisionRequest,
    FreezeManifestRequest,
    LinkReviewRequest,
)
from app.config import Settings
from app.db.engine import create_db_engine
from app.db.stores import (
    BuildConflictError,
    BuildFailedError,
    BuildInProgressError,
    BuildReconciliationError,
    IdempotencyConflictError,
    IdempotencyInProgressError,
    PostgresAuditStore,
    PostgresBuildStore,
    PostgresManifestStore,
    WorkflowTransitionError,
)
from app.governance import (
    CCB_DECISION_ROLES,
    ECO_TRANSITION_ROLES,
    FINDING_DECISION_ROLES,
    LINK_REVIEW_ROLES,
    MANIFEST_FREEZE_ROLES,
    ActorAuthorizationError,
    GovernanceConflictError,
    check_basic_human_actor,
    load_pinned_ref_model,
    parse_link_review_ref,
    resolve_pinned_link_status,
    verify_ref_actor,
)
from app.graph_loader import LOADER_VERSION
from app.graph_loader.loader import (
    _NEO4J_INFRA_ERRORS,
    BuildIntegrityError,
    IncompatibleBuildError,
    LoadRefusedError,
    Neo4jUnavailableError,
    build_id_for,
    load_build,
    reconcile_build_with_neo4j,
)
from app.graph_query.candidates import find_candidates
from app.graph_query.gaps import find_gaps
from app.graph_query.repository import GraphRepository
from app.impact_engine.models import ModuleName, ValidatedChangeEvent, project_view
from app.impact_engine.service import ImpactPreconditionError, run_impact_assessment
from app.source_docs.manifest import HashMismatchError, Manifest, ManifestError, ManifestFreezeError, freeze
from app.source_docs.models import ReferenceData
from app.source_docs.reader import parse_document, read_document_set
from app.source_docs.validation.rules import validate_document_set

_IDEMPOTENCY_KEY_RE = re.compile(r"^[\x21-\x7e]{1,128}$")
logger = logging.getLogger(__name__)


def _extract_idempotency_key(request: Request) -> str | None:
    values = request.headers.getlist("idempotency-key")
    if not values:
        return None
    if len(values) > 1:
        raise HTTPException(status_code=422, detail="duplicate Idempotency-Key header is not allowed")
    key = values[0]
    if not _IDEMPOTENCY_KEY_RE.fullmatch(key):
        raise HTTPException(
            status_code=422,
            detail="Idempotency-Key must be 1-128 printable ASCII characters without whitespace or control chars",
        )
    return key


@dataclass(frozen=True, slots=True)
class _AppDeps:
    db_engine: Engine
    neo4j_driver: Driver
    data_root: Path
    neo4j_database: str
    owns_db_engine: bool = False
    owns_neo4j_driver: bool = False


class AppShutdownError(RuntimeError):
    """Raised when dependencies are accessed while closing or after shutdown."""

    def __init__(self, message: str, *, shutdown_status: ShutdownStatus | None = None) -> None:
        super().__init__(message)
        self.shutdown_status = shutdown_status


class AppShutdownTimeoutError(TimeoutError):
    """Raised when shutdown grace expires before active requests or init finish draining."""


LifecycleState = Literal["UNINIT", "READY", "CLOSING", "CLOSED"]


@dataclass(frozen=True, slots=True)
class ShutdownStatus:
    timed_out: bool
    clean_drain: bool | None
    active_requests_at_timeout: int
    initializing_at_timeout: bool
    deferred_cleanup_pending: bool
    timed_out_at: datetime | None


@dataclass(frozen=True, slots=True)
class _CloseTarget:
    eng: Engine | None
    drv: Driver | None
    close_eng: bool
    close_drv: bool


class _LifecycleCoordinator:
    """Thread-safe lifecycle state machine with ownership and active-request draining."""

    def __init__(
        self,
        *,
        db_engine: Engine | None,
        neo4j_driver: Driver | None,
        data_root: Path | None,
        neo4j_database: str | None,
        owns_db_engine: bool | None,
        owns_neo4j_driver: bool | None,
        shutdown_grace_seconds: float,
    ) -> None:
        if shutdown_grace_seconds < 0:
            raise ValueError("shutdown_grace_seconds must be non-negative")
        if db_engine is None and owns_db_engine is False:
            raise ValueError("owns_db_engine=False is invalid when db_engine is None")
        if neo4j_driver is None and owns_neo4j_driver is False:
            raise ValueError("owns_neo4j_driver=False is invalid when neo4j_driver is None")
        self._injected_engine = db_engine
        self._injected_driver = neo4j_driver
        self._injected_data_root = data_root
        self._injected_database = neo4j_database
        self._owns_engine = (db_engine is None) if owns_db_engine is None else owns_db_engine
        self._owns_driver = (neo4j_driver is None) if owns_neo4j_driver is None else owns_neo4j_driver
        self._injected_engine_disposed = False
        self._injected_driver_disposed = False
        self._shutdown_grace_seconds = shutdown_grace_seconds
        self._lock = threading.Lock()
        self._cond = threading.Condition(self._lock)
        self._state: LifecycleState = "UNINIT"
        self._initializing = False
        self._disposing = False
        self._shutdown_in_progress = False
        self._deps: _AppDeps | None = None
        self._active_requests = 0
        self._shutdown_timed_out = False
        self._clean_drain: bool | None = None
        self._timeout_remaining_requests = 0
        self._timeout_initializing = False
        self._timed_out_at: datetime | None = None

    @property
    def state(self) -> LifecycleState:
        with self._lock:
            return self._state

    @property
    def shutdown_status(self) -> ShutdownStatus:
        with self._lock:
            return self._build_shutdown_status_locked()

    def _build_shutdown_status_locked(self) -> ShutdownStatus:
        return ShutdownStatus(
            timed_out=self._shutdown_timed_out,
            clean_drain=self._clean_drain,
            active_requests_at_timeout=self._timeout_remaining_requests,
            initializing_at_timeout=self._timeout_initializing,
            deferred_cleanup_pending=(
                self._state == "CLOSING" and not self._shutdown_in_progress and self._shutdown_timed_out
            ),
            timed_out_at=self._timed_out_at,
        )

    def readiness_snapshot(self) -> tuple[LifecycleState, ShutdownStatus]:
        with self._lock:
            return self._state, self._build_shutdown_status_locked()

    def wait_for_state(self, target: LifecycleState, *, timeout: float = 5.0) -> bool:
        with self._cond:
            return self._cond.wait_for(lambda: self._state == target, timeout=timeout)

    def begin_request(self) -> None:
        with self._cond:
            if self._state in ("CLOSING", "CLOSED"):
                raise AppShutdownError(
                    "application is shutting down",
                    shutdown_status=self._build_shutdown_status_locked(),
                )
            self._active_requests += 1

    def _should_finalize_locked(self) -> bool:
        return (
            self._state == "CLOSING"
            and not self._shutdown_in_progress
            and not self._disposing
            and not self._initializing
            and self._active_requests == 0
        )

    def _has_disposed_owned_injected_locked(self) -> bool:
        return (
            (self._injected_engine is not None and self._owns_engine and self._injected_engine_disposed)
            or (self._injected_driver is not None and self._owns_driver and self._injected_driver_disposed)
        )

    def _collect_owned_for_close_locked(self, deps: _AppDeps | None) -> _CloseTarget:
        eng: Engine | None
        drv: Driver | None
        if deps is not None:
            eng = deps.db_engine
            drv = deps.neo4j_driver
            close_eng = deps.owns_db_engine and not (
                self._injected_engine is not None and eng is self._injected_engine and self._injected_engine_disposed
            )
            close_drv = deps.owns_neo4j_driver and not (
                self._injected_driver is not None and drv is self._injected_driver and self._injected_driver_disposed
            )
        else:
            eng = self._injected_engine if (self._owns_engine and not self._injected_engine_disposed) else None
            drv = self._injected_driver if (self._owns_driver and not self._injected_driver_disposed) else None
            close_eng = eng is not None
            close_drv = drv is not None

        if close_eng and eng is self._injected_engine and self._owns_engine:
            self._injected_engine_disposed = True
        if close_drv and drv is self._injected_driver and self._owns_driver:
            self._injected_driver_disposed = True
        return _CloseTarget(eng=eng, drv=drv, close_eng=close_eng, close_drv=close_drv)

    def _finish_closing(
        self,
        target: _CloseTarget,
        *,
        suppress_base_exceptions: bool = False,
    ) -> None:
        try:
            self._close_owned(
                eng=target.eng,
                drv=target.drv,
                close_eng=target.close_eng,
                close_drv=target.close_drv,
                suppress_base_exceptions=suppress_base_exceptions,
            )
        finally:
            with self._cond:
                self._disposing = False
                self._state = "CLOSED"
                self._cond.notify_all()

    def release_request(self) -> _CloseTarget | None:
        target: _CloseTarget | None = None
        underflow = False
        with self._cond:
            if self._active_requests > 0:
                self._active_requests -= 1
            else:
                underflow = True
            if self._should_finalize_locked():
                deps_to_close = self._deps
                self._deps = None
                target = self._collect_owned_for_close_locked(deps_to_close)
                self._disposing = True
            if self._active_requests == 0:
                self._cond.notify_all()
        if underflow:
            logger.error("LifecycleCoordinator release_request() called with active_requests == 0")
        return target

    def end_request(self) -> None:
        target = self.release_request()
        if target is not None:
            self._finish_closing(target)

    @staticmethod
    def _close_one(
        resource: object | None,
        attr_name: str,
        label: str,
        *,
        suppress_base_exceptions: bool,
    ) -> BaseException | None:
        if resource is None:
            return None
        try:
            fn = getattr(resource, attr_name, None)
            if callable(fn):
                fn()
        except Exception as exc:
            logger.warning("Failed closing owned %s (%s)", label, type(exc).__name__)
        except BaseException as exc:
            logger.warning("Failed closing owned %s (%s)", label, type(exc).__name__)
            if not suppress_base_exceptions:
                return exc
        return None

    @classmethod
    def _close_owned(
        cls,
        *,
        eng: Engine | None,
        drv: Driver | None,
        close_eng: bool,
        close_drv: bool,
        suppress_base_exceptions: bool = False,
    ) -> None:
        drv_base_exc = (
            cls._close_one(
                drv,
                "close",
                "Neo4j driver",
                suppress_base_exceptions=suppress_base_exceptions,
            )
            if close_drv
            else None
        )
        eng_base_exc = (
            cls._close_one(
                eng,
                "dispose",
                "SQLAlchemy engine",
                suppress_base_exceptions=suppress_base_exceptions,
            )
            if close_eng
            else None
        )
        if drv_base_exc is not None:
            raise drv_base_exc
        if eng_base_exc is not None:
            raise eng_base_exc

    def _acquire_deps(self, *, allow_reinit_from_closed: bool) -> _AppDeps:
        with self._cond:
            while True:
                if allow_reinit_from_closed and self._state == "CLOSING" and self._disposing:
                    self._cond.wait_for(lambda: not self._disposing)
                    continue
                if self._state == "CLOSED" and allow_reinit_from_closed:
                    if self._has_disposed_owned_injected_locked():
                        raise AppShutdownError(
                            "application cannot reinitialize after owned injected resources were disposed",
                            shutdown_status=self._build_shutdown_status_locked(),
                        )
                    if not self._disposing and self._deps is None and self._active_requests == 0:
                        self._state = "UNINIT"
                        self._shutdown_timed_out = False
                        self._clean_drain = None
                        self._timeout_remaining_requests = 0
                        self._timeout_initializing = False
                        self._timed_out_at = None
                        self._cond.notify_all()
                        continue
                if self._state in ("CLOSING", "CLOSED"):
                    raise AppShutdownError(
                        "application is shutting down",
                        shutdown_status=self._build_shutdown_status_locked(),
                    )
                if self._state == "READY" and self._deps is not None:
                    return self._deps
                if not self._initializing:
                    self._initializing = True
                    break
                self._cond.wait()

        created_eng: Engine | None = None
        created_drv: Driver | None = None
        try:
            need_settings = (
                self._injected_engine is None
                or self._injected_driver is None
                or self._injected_data_root is None
                or self._injected_database is None
            )
            settings = Settings.from_env() if need_settings else None

            if self._injected_engine is not None:
                eng = self._injected_engine
            else:
                assert settings is not None
                created_eng = create_db_engine(settings.require_database_url())
                eng = created_eng
                with eng.connect() as conn:
                    conn.execute(text("SELECT 1"))

            if self._injected_driver is not None:
                drv = self._injected_driver
            else:
                assert settings is not None
                created_drv = settings.driver()
                drv = created_drv
                verify_fn = getattr(drv, "verify_connectivity", None)
                if callable(verify_fn):
                    verify_fn()

            resolved_root = self._injected_data_root or (settings.data_root if settings is not None else Path("."))
            resolved_db = self._injected_database or (settings.neo4j_database if settings is not None else "neo4j")
            built = _AppDeps(
                db_engine=eng,
                neo4j_driver=drv,
                data_root=resolved_root,
                neo4j_database=resolved_db,
                owns_db_engine=self._owns_engine,
                owns_neo4j_driver=self._owns_driver,
            )
        except BaseException:
            prior_target: _CloseTarget | None = None
            try:
                # Suppress secondary BaseExceptions during rollback/finalization so the original
                # initialization BaseException is never replaced.
                self._close_owned(
                    eng=created_eng,
                    drv=created_drv,
                    close_eng=created_eng is not None,
                    close_drv=created_drv is not None,
                    suppress_base_exceptions=True,
                )
            finally:
                with self._cond:
                    self._initializing = False
                    if self._should_finalize_locked():
                        prior_deps = self._deps
                        self._deps = None
                        prior_target = self._collect_owned_for_close_locked(prior_deps)
                        self._disposing = True
                    elif self._state not in ("CLOSING", "CLOSED"):
                        self._deps = None
                        self._state = "UNINIT"
                    self._cond.notify_all()
                if prior_target is not None:
                    self._finish_closing(prior_target, suppress_base_exceptions=True)
            raise

        shutting_down_status: ShutdownStatus | None = None
        with self._cond:
            if self._state in ("CLOSING", "CLOSED"):
                shutting_down_status = self._build_shutdown_status_locked()
            else:
                self._initializing = False
                self._deps = built
                self._state = "READY"
                self._cond.notify_all()
                return built

        prior_target = None
        close_raised_base_exc = False
        try:
            self._close_owned(
                eng=created_eng,
                drv=created_drv,
                close_eng=created_eng is not None,
                close_drv=created_drv is not None,
            )
        except BaseException:
            close_raised_base_exc = True
            raise
        finally:
            with self._cond:
                self._initializing = False
                if self._should_finalize_locked():
                    prior_deps = self._deps
                    self._deps = None
                    prior_target = self._collect_owned_for_close_locked(prior_deps)
                    self._disposing = True
                self._cond.notify_all()
            if prior_target is not None:
                self._finish_closing(
                    prior_target,
                    suppress_base_exceptions=close_raised_base_exc,
                )
        raise AppShutdownError(
            "application shut down during dependency initialization",
            shutdown_status=shutting_down_status,
        )

    def get_deps(self) -> _AppDeps:
        return self._acquire_deps(allow_reinit_from_closed=False)

    def startup(self) -> _AppDeps:
        return self._acquire_deps(allow_reinit_from_closed=True)

    def shutdown(self) -> None:
        timeout_msg: tuple[float, int, bool] | None = None
        target: _CloseTarget | None = None
        with self._cond:
            while True:
                if self._state == "CLOSED":
                    return
                if self._shutdown_in_progress or self._disposing:
                    self._cond.wait_for(lambda: not self._shutdown_in_progress and not self._disposing)
                    if self._state == "CLOSED":
                        return
                    if self._shutdown_timed_out:
                        raise AppShutdownTimeoutError(
                            "shutdown grace period expired before active requests or init finished draining"
                        )
                    continue
                break

            self._state = "CLOSING"
            self._shutdown_in_progress = True
            self._cond.notify_all()
            try:
                drained = self._cond.wait_for(
                    lambda: (not self._initializing) and self._active_requests == 0,
                    timeout=self._shutdown_grace_seconds,
                )
            finally:
                self._shutdown_in_progress = False
                self._cond.notify_all()

            if not drained:
                self._shutdown_timed_out = True
                self._clean_drain = False
                self._timeout_remaining_requests = self._active_requests
                self._timeout_initializing = self._initializing
                self._timed_out_at = datetime.now(UTC)
                rem = self._active_requests
                init_active = self._initializing
                timeout_msg = (self._shutdown_grace_seconds, rem, init_active)
            else:
                deps = self._deps
                self._deps = None
                target = self._collect_owned_for_close_locked(deps)
                self._disposing = True
                if self._clean_drain is None:
                    self._clean_drain = True
                self._cond.notify_all()

        if timeout_msg is not None:
            grace_s, rem, init_active = timeout_msg
            logger.warning(
                "Shutdown grace period (%.3fs) expired with %d active request(s) "
                "(initializing=%s); deferring owned resource disposal until drain completes",
                grace_s,
                rem,
                init_active,
            )
            raise AppShutdownTimeoutError(
                f"shutdown grace period expired with {rem} active request(s)"
            )

        assert target is not None
        self._finish_closing(target)


def _check_basic_actor(actor_id: str, actor_role: str | None = None) -> None:
    try:
        check_basic_human_actor(actor_id, actor_role)
    except ActorAuthorizationError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


def _resolve_pinned_ref(
    manifest_store: PostgresManifestStore,
    data_root: Path,
    *,
    manifest_id: str | None = None,
    doc_ref: str | None = None,
    doc_type: str | None = None,
) -> ReferenceData:
    """Resolve the authoritative ``ReferenceData`` revision from a frozen manifest.

    Never arbitrarily selects among multiple ``REF-*.yaml`` files on disk via ``glob()``.
    """
    candidates: list[Manifest]
    if manifest_id is not None:
        pinned = manifest_store.get_manifest(manifest_id)
        if pinned is None:
            raise HTTPException(status_code=404, detail=f"manifest {manifest_id} not found")
        candidates = [pinned]
    else:
        candidates = manifest_store.list_manifests_for_doc(doc_ref, doc_type=doc_type) if doc_ref else []
        if not candidates:
            candidates = manifest_store.list_manifests()

    if candidates:
        try:
            ref_pins = {
                (m.entry("REFERENCE_DATA").doc_ref, m.entry("REFERENCE_DATA").sha256)
                for m in candidates
            }
        except StopIteration as exc:
            raise HTTPException(status_code=409, detail="manifest is missing REFERENCE_DATA entry") from exc
        if len(ref_pins) > 1:
            raise HTTPException(
                status_code=409,
                detail="multiple REF revisions are pinned across frozen manifests; specify manifest_id",
            )
        try:
            return load_pinned_ref_model(candidates[0], data_root)
        except GovernanceConflictError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    ref_files = sorted((data_root / "source-docs").glob("REF-*.yaml"))
    if len(ref_files) != 1:
        raise HTTPException(
            status_code=409,
            detail="cannot resolve unambiguous REF revision without a frozen manifest",
        )
    parsed, problems = parse_document(ref_files[0])
    if parsed is None or parsed.doc_type != "REFERENCE_DATA":
        msg = "; ".join(str(f) for f in problems) or "invalid REF document"
        raise HTTPException(status_code=422, detail=msg)
    ref_model = cast(ReferenceData, parsed.model)
    if ref_model.status != "RELEASED":
        raise HTTPException(status_code=409, detail=f"{ref_model.doc_ref} is {ref_model.status}, expected RELEASED")
    return ref_model


def _authorize_actor(
    ref_model: ReferenceData,
    *,
    actor_id: str,
    actor_role: str | None,
    allowed_roles: frozenset[str],
) -> None:
    try:
        verify_ref_actor(
            ref_model,
            actor_id=actor_id,
            actor_role=actor_role,
            allowed_roles=allowed_roles,
        )
    except ActorAuthorizationError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


_LIFECYCLE_LIMITER_VAR: anyio.lowlevel.RunVar[anyio.CapacityLimiter] = anyio.lowlevel.RunVar(
    "labelops_lifecycle_limiter"
)


def _get_lifecycle_limiter() -> anyio.CapacityLimiter:
    limiter = _LIFECYCLE_LIMITER_VAR.get(None)
    if limiter is None:
        limiter = anyio.CapacityLimiter(4)
        _LIFECYCLE_LIMITER_VAR.set(limiter)
    return limiter


def _shutting_down_ready_response(shut_status: ShutdownStatus) -> JSONResponse:
    body: dict[str, Any] = {"status": "shutting_down", "ready": False}
    if shut_status.timed_out:
        body["shutdown_timed_out"] = True
    return JSONResponse(status_code=503, content=body)


async def _release_and_finalize(
    coordinator: _LifecycleCoordinator,
    *,
    active_exc: BaseException | None,
) -> None:
    target = coordinator.release_request()
    if target is None:
        return
    claim_lock = threading.Lock()
    claimed = False

    def _claim_cleanup() -> bool:
        nonlocal claimed
        with claim_lock:
            if claimed:
                return False
            claimed = True
            return True

    def _finish() -> None:
        if not _claim_cleanup():
            return
        coordinator._finish_closing(target)

    try:
        with anyio.CancelScope(shield=True):
            await anyio.to_thread.run_sync(
                _finish,
                limiter=_get_lifecycle_limiter(),
            )
    except BaseException as exc:
        ran_fallback = False
        if _claim_cleanup():
            ran_fallback = True
            try:
                coordinator._finish_closing(target)
            except BaseException as fallback_exc:
                logger.warning(
                    "Deferred lifecycle cleanup fallback failed (%s)",
                    type(fallback_exc).__name__,
                )
                if active_exc is None:
                    raise
        else:
            logger.warning(
                "Deferred lifecycle cleanup await failed (%s)",
                type(exc).__name__,
            )
        if active_exc is not None:
            return
        if (
            not ran_fallback
            or isinstance(exc, anyio.get_cancelled_exc_class())
            or not isinstance(exc, Exception)
        ):
            raise
        logger.warning(
            "Deferred lifecycle cleanup worker dispatch failed (%s); completed synchronously",
            type(exc).__name__,
        )


def _http_scope_path(scope: Scope) -> str:
    raw_path = str(scope.get("path", ""))
    root_path = str(scope.get("root_path", "")).rstrip("/")
    if not root_path:
        return raw_path
    if raw_path == root_path:
        return "/"
    if raw_path.startswith(f"{root_path}/"):
        return raw_path[len(root_path) :]
    return raw_path


class _LifecycleGuardMiddleware:
    """Pure ASGI lifecycle guard tracking HTTP and WebSocket request lifetimes."""

    def __init__(self, app: ASGIApp, *, coordinator: _LifecycleCoordinator) -> None:
        self.app = app
        self.coordinator = coordinator

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        scope_type = scope["type"]
        if scope_type == "http":
            path = _http_scope_path(scope)
            if path == "/health":
                await self.app(scope, receive, send)
                return
            try:
                self.coordinator.begin_request()
            except AppShutdownError as exc:
                if path == "/health/ready":
                    status = (
                        exc.shutdown_status
                        if exc.shutdown_status is not None
                        else self.coordinator.shutdown_status
                    )
                    resp = _shutting_down_ready_response(status)
                else:
                    resp = JSONResponse(
                        status_code=503,
                        content={"detail": "application is shutting down"},
                    )
                await resp(scope, receive, send)
                return
        elif scope_type == "websocket":
            try:
                self.coordinator.begin_request()
            except AppShutdownError:
                await send({"type": "websocket.close", "code": 1013})
                return
        else:
            # Lifespan and unrelated custom ASGI scopes pass through without request accounting
            await self.app(scope, receive, send)
            return

        active_exc: BaseException | None = None
        try:
            await self.app(scope, receive, send)
        except BaseException as exc:
            active_exc = exc
            raise
        finally:
            await _release_and_finalize(self.coordinator, active_exc=active_exc)


def create_app(
    *,
    db_engine: Engine | None = None,
    neo4j_driver: Driver | None = None,
    data_root: Path | None = None,
    neo4j_database: str | None = None,
    owns_db_engine: bool | None = None,
    owns_neo4j_driver: bool | None = None,
    shutdown_grace_seconds: float = 5.0,
) -> FastAPI:
    """Create the LabelOps FastAPI application with synchronized lifecycle & optional injected deps."""
    coordinator = _LifecycleCoordinator(
        db_engine=db_engine,
        neo4j_driver=neo4j_driver,
        data_root=data_root,
        neo4j_database=neo4j_database,
        owns_db_engine=owns_db_engine,
        owns_neo4j_driver=owns_neo4j_driver,
        shutdown_grace_seconds=shutdown_grace_seconds,
    )

    def get_deps() -> _AppDeps:
        return coordinator.get_deps()

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        startup_gate_lock = threading.Lock()
        startup_cancelled = False
        startup_running = False
        startup_finished = threading.Event()

        def _run_startup() -> None:
            nonlocal startup_running
            with startup_gate_lock:
                if startup_cancelled:
                    return
                startup_running = True
            try:
                coordinator.startup()
            finally:
                startup_finished.set()

        def _shutdown_after_startup() -> None:
            nonlocal startup_cancelled
            with startup_gate_lock:
                startup_cancelled = True
                must_wait = startup_running
            if must_wait:
                startup_finished.wait()
            if coordinator.state != "UNINIT":
                coordinator.shutdown()

        shutdown_claim_lock = threading.Lock()
        shutdown_claimed = False

        def _claim_shutdown() -> bool:
            nonlocal shutdown_claimed
            with shutdown_claim_lock:
                if shutdown_claimed:
                    return False
                shutdown_claimed = True
                return True

        def _run_shutdown_once() -> None:
            if not _claim_shutdown():
                return
            _shutdown_after_startup()

        started = False
        startup_dispatched = False
        active_exc: BaseException | None = None
        try:
            startup_dispatched = True
            await anyio.to_thread.run_sync(
                _run_startup,
                limiter=_get_lifecycle_limiter(),
            )
            await anyio.lowlevel.checkpoint_if_cancelled()
            started = True
            yield
        except BaseException as exc:
            active_exc = exc
            raise
        finally:
            if startup_dispatched and not (
                not started and startup_finished.is_set() and coordinator.state == "UNINIT"
            ):
                try:
                    with anyio.CancelScope(shield=True):
                        await anyio.to_thread.run_sync(
                            _run_shutdown_once,
                            limiter=_get_lifecycle_limiter(),
                        )
                except AppShutdownTimeoutError:
                    if active_exc is None:
                        raise
                except BaseException as shut_exc:
                    ran_fallback = False
                    if _claim_shutdown():
                        ran_fallback = True
                        try:
                            _shutdown_after_startup()
                        except AppShutdownTimeoutError:
                            if active_exc is None:
                                raise
                        except BaseException as fallback_exc:
                            logger.warning(
                                "Lifecycle shutdown fallback failed during teardown (%s)",
                                type(fallback_exc).__name__,
                            )
                            if active_exc is None:
                                raise
                    else:
                        logger.warning(
                            "Lifecycle shutdown await failed (%s)",
                            type(shut_exc).__name__,
                        )
                    if active_exc is None:
                        if (
                            not ran_fallback
                            or isinstance(shut_exc, anyio.get_cancelled_exc_class())
                            or not isinstance(shut_exc, Exception)
                        ):
                            raise
                        logger.warning(
                            "Lifecycle shutdown worker dispatch failed (%s); completed synchronously",
                            type(shut_exc).__name__,
                        )

    app = FastAPI(title="LabelOps Intelligence API", version="0.1.0", lifespan=lifespan)
    app.state.get_deps = get_deps
    app.state.lifecycle = coordinator

    @app.exception_handler(AppShutdownError)
    async def _handle_shutdown_error(
        conn: Request | WebSocket,
        _exc: AppShutdownError,
    ) -> Response | None:
        if isinstance(conn, WebSocket):
            await conn.close(code=1013)
            return None
        return JSONResponse(status_code=503, content={"detail": "application is shutting down"})

    app.add_middleware(_LifecycleGuardMiddleware, coordinator=coordinator)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/health/ready")
    def health_ready() -> JSONResponse:
        cur_state, shut_status = coordinator.readiness_snapshot()
        if cur_state in ("CLOSING", "CLOSED"):
            return _shutting_down_ready_response(shut_status)
        try:
            deps = get_deps()
        except AppShutdownError as exc:
            status = exc.shutdown_status if exc.shutdown_status is not None else coordinator.shutdown_status
            return _shutting_down_ready_response(status)
        except Exception:
            cur_state, shut_status = coordinator.readiness_snapshot()
            if cur_state in ("CLOSING", "CLOSED"):
                return _shutting_down_ready_response(shut_status)
            return JSONResponse(
                status_code=503,
                content={"status": "unavailable", "ready": False},
            )

        cur_state, shut_status = coordinator.readiness_snapshot()
        if cur_state in ("CLOSING", "CLOSED"):
            return _shutting_down_ready_response(shut_status)

        checks = {"postgres": "ok", "neo4j": "ok"}
        try:
            with deps.db_engine.connect() as conn:
                conn.execute(text("SELECT 1"))
        except Exception:
            checks["postgres"] = "unavailable"
        try:
            verify_fn = getattr(deps.neo4j_driver, "verify_connectivity", None)
            if callable(verify_fn):
                verify_fn()
            else:
                deps.neo4j_driver.execute_query("RETURN 1 AS ok", database_=deps.neo4j_database)
        except Exception:
            checks["neo4j"] = "unavailable"

        cur_state, shut_status = coordinator.readiness_snapshot()
        if cur_state in ("CLOSING", "CLOSED"):
            return _shutting_down_ready_response(shut_status)

        if any(v != "ok" for v in checks.values()):
            return JSONResponse(
                status_code=503,
                content={"status": "unavailable", "ready": False, "checks": checks},
            )
        return JSONResponse(
            status_code=200,
            content={"status": "ready", "ready": True, "checks": checks},
        )

    @app.post("/source-docs/validate")
    def validate_source_docs() -> dict[str, Any]:
        deps = get_deps()
        paths = sorted((deps.data_root / "source-docs").glob("*.yaml"))
        docs, parse_findings = read_document_set(paths)
        if docs is None:
            return {
                "valid": False,
                "parse_findings": [
                    {"rule": f.rule, "severity": f.severity.value, "subject": f.subject, "message": f.message}
                    for f in parse_findings
                ],
            }
        report = validate_document_set(docs)
        return {
            "valid": not report.has_errors,
            "ruleset_version": report.ruleset_version,
            "errors": len(report.errors),
            "gaps": len(report.gaps),
            "infos": len(report.infos),
            "findings": [
                {
                    "rule": f.rule,
                    "severity": f.severity.value,
                    "subject": f.subject,
                    "message": f.message,
                    "gap_id": f.gap_id,
                }
                for f in report.findings
            ],
        }

    @app.post("/manifests/freeze")
    def freeze_manifest(body: FreezeManifestRequest) -> dict[str, Any]:
        _check_basic_actor(body.frozen_by, body.frozen_by_role)
        deps = get_deps()
        paths = sorted((deps.data_root / "source-docs").glob("*.yaml"))
        docs, parse_findings = read_document_set(paths)
        if docs is None:
            raise HTTPException(status_code=422, detail=[f.message for f in parse_findings])
        _authorize_actor(
            docs.ref_model,
            actor_id=body.frozen_by,
            actor_role=body.frozen_by_role,
            allowed_roles=MANIFEST_FREEZE_ROLES,
        )
        try:
            manifest, report = freeze(docs, deps.data_root, body.frozen_by)
        except ManifestFreezeError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        PostgresManifestStore(deps.db_engine).save_manifest(manifest, report=report)
        return manifest.model_dump(mode="json")

    @app.post("/graph/builds")
    def build_graph(body: BuildGraphRequest) -> dict[str, Any]:
        deps = get_deps()
        manifest_store = PostgresManifestStore(deps.db_engine)
        manifest = manifest_store.get_manifest(body.manifest_id)
        if manifest is None:
            raise HTTPException(status_code=404, detail=f"manifest {body.manifest_id} not found")
        build_store = PostgresBuildStore(deps.db_engine)
        target_build_id = build_id_for(manifest.manifest_id, LOADER_VERSION)
        if build_store.get_build(target_build_id) is not None:
            try:
                reconciled_row, _neo_props, outcome = reconcile_build_with_neo4j(
                    deps.neo4j_driver,
                    deps.neo4j_database,
                    build_store,
                    manifest_store,
                    deps.data_root,
                    target_build_id,
                )
            except Neo4jUnavailableError as exc:
                raise HTTPException(status_code=503, detail=str(exc)) from exc
            except BuildInProgressError as exc:
                raise HTTPException(status_code=409, detail=str(exc), headers={"Retry-After": "5"}) from exc
            except (BuildIntegrityError, BuildConflictError, IncompatibleBuildError) as exc:
                raise HTTPException(status_code=409, detail=str(exc)) from exc
            except BuildFailedError:
                outcome = "DRIFT_MARKED_FAILED"
                reconciled_row = None

            if outcome == "ACTIVE_LOADING":
                raise HTTPException(
                    status_code=409,
                    detail=f"graph build {target_build_id} is currently LOADING",
                    headers={"Retry-After": "5"},
                )
            if (
                outcome in ("CONSISTENT", "REPAIRED_PG_COMPLETE")
                and reconciled_row is not None
                and reconciled_row.state == "COMPLETE"
            ):
                return {
                    "build_id": reconciled_row.build_id,
                    "manifest_id": reconciled_row.manifest_id,
                    "checksum": reconciled_row.checksum,
                    "node_count": reconciled_row.node_count,
                    "rel_count": reconciled_row.rel_count,
                    "outcome": "ALREADY_COMPLETE",
                }

        try:
            result = load_build(
                deps.neo4j_driver,
                manifest,
                deps.data_root,
                database=deps.neo4j_database,
                build_store=build_store,
            )
        except Neo4jUnavailableError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except (BuildInProgressError, BuildConflictError, IncompatibleBuildError) as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except (LoadRefusedError, BuildIntegrityError, ManifestError, HashMismatchError) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return {
            "build_id": result.build_id,
            "manifest_id": result.manifest_id,
            "checksum": result.checksum,
            "node_count": result.node_count,
            "rel_count": result.rel_count,
            "outcome": result.outcome,
        }

    @app.post("/impact-runs")
    def create_impact_run(request: Request, event: ValidatedChangeEvent) -> dict[str, Any]:
        idempotency_key = _extract_idempotency_key(request)
        deps = get_deps()
        try:
            run = run_impact_assessment(
                event=event,
                db_engine=deps.db_engine,
                neo4j_driver=deps.neo4j_driver,
                data_root=deps.data_root,
                neo4j_database=deps.neo4j_database,
                idempotency_key=idempotency_key,
            )
        except Neo4jUnavailableError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except (IdempotencyInProgressError, BuildInProgressError) as exc:
            raise HTTPException(status_code=409, detail=str(exc), headers={"Retry-After": "5"}) from exc
        except (
            IdempotencyConflictError,
            ImpactPreconditionError,
            BuildReconciliationError,
            BuildIntegrityError,
            IncompatibleBuildError,
        ) as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return run.model_dump(mode="json")

    @app.get("/impact-runs/{run_id}")
    def get_impact_run(run_id: str) -> dict[str, Any]:
        deps = get_deps()
        payload = PostgresAuditStore(deps.db_engine).get_impact_run(run_id)
        if payload is None:
            raise HTTPException(status_code=404, detail=f"impact run {run_id} not found")
        return payload

    @app.get("/impact-runs/{run_id}/views/{module}")
    def get_impact_run_view(run_id: str, module: ModuleName) -> dict[str, Any]:
        deps = get_deps()
        audit = PostgresAuditStore(deps.db_engine)
        payload = audit.get_impact_run(run_id)
        if payload is None:
            raise HTTPException(status_code=404, detail=f"impact run {run_id} not found")
        decided = {d.finding_id for d in audit.list_finding_decisions(run_id)}
        return project_view(payload, module, decided_finding_ids=decided)

    @app.post("/reviews/links")
    def create_link_review(body: LinkReviewRequest) -> dict[str, Any]:
        _check_basic_actor(body.reviewer_id, body.reviewer_role)
        deps = get_deps()
        manifest_store = PostgresManifestStore(deps.db_engine)
        ref_model = _resolve_pinned_ref(
            manifest_store,
            deps.data_root,
            manifest_id=body.manifest_id,
            doc_ref=body.doc_ref,
        )
        _authorize_actor(
            ref_model,
            actor_id=body.reviewer_id,
            actor_role=body.reviewer_role,
            allowed_roles=LINK_REVIEW_ROLES,
        )
        try:
            parse_link_review_ref(evidence_ref=body.evidence_ref, doc_ref=body.doc_ref)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if body.previous_status == body.new_status:
            raise HTTPException(
                status_code=422,
                detail=f"previous_status and new_status must differ (got {body.new_status!r})",
            )

        if body.manifest_id is not None:
            pinned_manifest = manifest_store.get_manifest(body.manifest_id)
            if pinned_manifest is None:
                raise HTTPException(status_code=404, detail=f"manifest {body.manifest_id} not found")
        else:
            doc_manifests = manifest_store.list_manifests_for_doc(body.doc_ref)
            if not doc_manifests:
                raise HTTPException(
                    status_code=404,
                    detail=f"document {body.doc_ref} not found in any frozen manifest",
                )
            doc_pins = {
                next(e.sha256 for e in m.entries if e.doc_ref == body.doc_ref)
                for m in doc_manifests
            }
            if len(doc_pins) > 1:
                raise HTTPException(
                    status_code=409,
                    detail=f"multiple manifests pin different hashes for {body.doc_ref}; specify manifest_id",
                )
            pinned_manifest = doc_manifests[0]

        try:
            initial_status = resolve_pinned_link_status(
                manifest=pinned_manifest,
                data_root=deps.data_root,
                evidence_ref=body.evidence_ref,
                doc_ref=body.doc_ref,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except GovernanceConflictError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

        try:
            row = PostgresAuditStore(deps.db_engine).record_link_review(
                evidence_ref=body.evidence_ref,
                doc_ref=body.doc_ref,
                previous_status=body.previous_status,
                new_status=body.new_status,
                reviewer_id=body.reviewer_id,
                reviewer_role=body.reviewer_role,
                rationale=body.rationale,
                expected_initial_status=initial_status,
            )
        except WorkflowTransitionError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return {"review_id": row.review_id, "evidence_ref": row.evidence_ref, "new_status": row.new_status}

    @app.post("/impact-runs/{run_id}/decisions")
    def create_finding_decision(run_id: str, body: FindingDecisionRequest) -> dict[str, Any]:
        _check_basic_actor(body.decided_by_id, body.decided_by_role)
        deps = get_deps()
        audit = PostgresAuditStore(deps.db_engine)
        run = audit.get_impact_run(run_id)
        if run is None:
            raise HTTPException(status_code=404, detail=f"impact run {run_id} not found")
        ref_model = _resolve_pinned_ref(
            PostgresManifestStore(deps.db_engine),
            deps.data_root,
            manifest_id=run["manifest_id"],
        )
        _authorize_actor(
            ref_model,
            actor_id=body.decided_by_id,
            actor_role=body.decided_by_role,
            allowed_roles=FINDING_DECISION_ROLES,
        )
        valid_ids = {f["finding_id"] for f in run.get("findings", [])}
        if body.finding_id not in valid_ids:
            raise HTTPException(status_code=404, detail=f"finding {body.finding_id} not in run {run_id}")
        try:
            row = audit.record_finding_decision(
                run_id=run_id,
                finding_id=body.finding_id,
                decision=body.decision,
                decided_by_id=body.decided_by_id,
                decided_by_role=body.decided_by_role,
                rationale=body.rationale,
            )
        except WorkflowTransitionError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return {"decision_id": row.decision_id, "run_id": row.run_id, "finding_id": row.finding_id}

    @app.post("/ecos/{eco_ref}/ccb-decisions")
    def create_ccb_decision(eco_ref: str, body: CcbDecisionRequest) -> dict[str, Any]:
        _check_basic_actor(body.decided_by_id, body.decided_by_role)
        deps = get_deps()
        audit = PostgresAuditStore(deps.db_engine)
        run = audit.get_impact_run(body.run_id)
        if run is None or run["eco_ref"] != eco_ref:
            raise HTTPException(status_code=404, detail=f"impact run {body.run_id} for {eco_ref} not found")
        ref_model = _resolve_pinned_ref(
            PostgresManifestStore(deps.db_engine),
            deps.data_root,
            manifest_id=run["manifest_id"],
        )
        _authorize_actor(
            ref_model,
            actor_id=body.decided_by_id,
            actor_role=body.decided_by_role,
            allowed_roles=CCB_DECISION_ROLES,
        )
        try:
            row = audit.record_ccb_decision(
                eco_ref=eco_ref,
                run_id=body.run_id,
                decision=body.decision,
                decided_by_id=body.decided_by_id,
                decided_by_role=body.decided_by_role,
                rationale=body.rationale,
            )
        except WorkflowTransitionError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return {"decision_id": row.decision_id, "eco_ref": row.eco_ref, "decision": row.decision}

    @app.post("/ecos/{eco_ref}/transitions")
    def transition_eco(eco_ref: str, body: EcoTransitionRequest) -> dict[str, Any]:
        _check_basic_actor(body.actor_id, body.actor_role)
        deps = get_deps()
        audit = PostgresAuditStore(deps.db_engine)
        manifest_store = PostgresManifestStore(deps.db_engine)
        run_manifest_id: str | None = None
        if body.run_id is not None:
            run_payload = audit.get_impact_run(body.run_id)
            if run_payload is not None:
                if run_payload["eco_ref"] != eco_ref:
                    raise HTTPException(status_code=409, detail=f"W-03: run {body.run_id} is not for {eco_ref}")
                run_manifest_id = str(run_payload["manifest_id"])
                if body.manifest_id is not None and body.manifest_id != run_manifest_id:
                    raise HTTPException(
                        status_code=409,
                        detail=f"manifest_id {body.manifest_id} disagrees with run manifest {run_manifest_id}",
                    )
        pinned_manifest_id = body.manifest_id or run_manifest_id
        ref_model = _resolve_pinned_ref(
            manifest_store,
            deps.data_root,
            manifest_id=pinned_manifest_id,
            doc_ref=eco_ref,
            doc_type="ECO",
        )
        _authorize_actor(
            ref_model,
            actor_id=body.actor_id,
            actor_role=body.actor_role,
            allowed_roles=ECO_TRANSITION_ROLES[body.to_state],
        )
        try:
            row = audit.record_eco_transition(
                eco_ref=eco_ref,
                to_state=body.to_state,
                actor_id=body.actor_id,
                actor_role=body.actor_role,
                rationale=body.rationale,
                ccb_decision_id=body.ccb_decision_id,
                run_id=body.run_id,
                implemented_ps_ref=body.implemented_ps_ref,
                manifest_id=pinned_manifest_id,
                data_root=deps.data_root,
            )
        except WorkflowTransitionError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return {"transition_id": row.transition_id, "eco_ref": row.eco_ref, "to_state": row.to_state}

    def _prepare_verified_repo(deps: _AppDeps, build_id: str) -> GraphRepository:
        if not build_id or not build_id.strip():
            raise HTTPException(status_code=400, detail="a build_id is required for every graph query")
        try:
            reconciled_row, _neo_props, outcome = reconcile_build_with_neo4j(
                deps.neo4j_driver,
                deps.neo4j_database,
                PostgresBuildStore(deps.db_engine),
                PostgresManifestStore(deps.db_engine),
                deps.data_root,
                build_id,
                expected_loader_version=LOADER_VERSION,
            )
        except Neo4jUnavailableError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except BuildInProgressError as exc:
            raise HTTPException(status_code=409, detail=str(exc), headers={"Retry-After": "5"}) from exc
        except (BuildReconciliationError, BuildIntegrityError, IncompatibleBuildError) as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

        if outcome == "MISSING_PG":
            raise HTTPException(status_code=404, detail=f"graph build {build_id} not found in PostgreSQL")
        if outcome == "ACTIVE_LOADING":
            raise HTTPException(
                status_code=409,
                detail=f"graph build {build_id} is currently LOADING",
                headers={"Retry-After": "5"},
            )
        if reconciled_row is None or reconciled_row.state != "COMPLETE":
            raise HTTPException(
                status_code=409,
                detail=f"graph build {build_id} is not COMPLETE (outcome={outcome})",
            )
        return GraphRepository(deps.neo4j_driver, build_id, database=deps.neo4j_database, verify=False)

    @app.get("/graph/builds/{build_id:path}/candidates")
    def get_build_candidates(build_id: str, eco_key: str = Query(min_length=1)) -> dict[str, Any]:
        deps = get_deps()
        repo = _prepare_verified_repo(deps, build_id)
        try:
            return find_candidates(repo, eco_key).to_dict()
        except _NEO4J_INFRA_ERRORS as exc:
            raise HTTPException(status_code=503, detail=f"Neo4j unavailable: {exc}") from exc

    @app.get("/graph/builds/{build_id:path}/gaps")
    def get_build_gaps(build_id: str) -> dict[str, Any]:
        deps = get_deps()
        repo = _prepare_verified_repo(deps, build_id)
        try:
            gaps = find_gaps(repo)
        except _NEO4J_INFRA_ERRORS as exc:
            raise HTTPException(status_code=503, detail=f"Neo4j unavailable: {exc}") from exc
        return {
            "build_id": build_id,
            "gaps": [
                {"gap_id": g.gap_id, "rule": g.rule, "subject": g.subject, "subject_keys": list(g.subject_keys)}
                for g in gaps
            ],
        }

    return app
