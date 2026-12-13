"""Document-set manifests (ADR-0001 §2; interim file storage per ADR-0005).

Beginner note: a *manifest* pins exactly which file revisions an operation used,
with a SHA-256 hash of each file. Anything later (graph load, queries) works from
the manifest, never from "whatever files are in the folder", so a result can
always be reproduced and a changed file is detected.
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.source_docs.models import DOC_TYPE_ORDER, SYNTHETIC_NOTICE
from app.source_docs.reader import DocumentSet, read_document_set, sha256_of
from app.source_docs.validation.result import ValidationReport
from app.source_docs.validation.rules import RULESET_VERSION, validate_document_set


class ManifestError(Exception):
    """Base class for manifest problems."""


class ManifestFreezeError(ManifestError):
    """The document set has ERROR findings and cannot be frozen (README §7.2)."""

    def __init__(self, report: ValidationReport) -> None:
        self.report = report
        rules = ", ".join(sorted({f"{f.rule} {f.subject}" for f in report.errors}))
        super().__init__(f"cannot freeze: {len(report.errors)} ERROR finding(s): {rules}")


class HashMismatchError(ManifestError):
    """A file no longer matches the hash recorded in its manifest."""


class ManifestEntry(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    doc_ref: str
    doc_id: str
    revision: str
    doc_type: str
    path: str = Field(description="POSIX path relative to the data root")
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    status_at_freeze: str


class Manifest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    manifest_id: str = Field(pattern=r"^MAN-[0-9a-f]{16}$")
    ruleset_version: str
    entries: tuple[ManifestEntry, ...]
    frozen_at: datetime
    frozen_by: str
    synthetic: Literal[True] = True
    synthetic_notice: Literal["SYNTHETIC — NOT REAL DATA"] = SYNTHETIC_NOTICE

    def entry(self, doc_type: str) -> ManifestEntry:
        return next(e for e in self.entries if e.doc_type == doc_type)

    @property
    def doc_refs(self) -> tuple[str, ...]:
        return tuple(e.doc_ref for e in self.entries)


def compute_manifest_id(entries: tuple[ManifestEntry, ...], ruleset_version: str) -> str:
    """Content-derived ID: same files + same ruleset → same ID (ADR-0005 §1)."""
    canonical = json.dumps(
        {"ruleset": ruleset_version, "docs": sorted([e.doc_ref, e.sha256] for e in entries)},
        sort_keys=True,
        separators=(",", ":"),
    )
    return "MAN-" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


def _relative(path: Path, data_root: Path) -> str:
    return path.resolve().relative_to(data_root.resolve()).as_posix()


def freeze(
    docs: DocumentSet,
    data_root: Path,
    frozen_by: str,
    frozen_at: datetime | None = None,
) -> tuple[Manifest, ValidationReport]:
    """Validate the set and, if it has no ERROR, return its frozen manifest."""
    report = validate_document_set(docs)
    if report.has_errors:
        raise ManifestFreezeError(report)
    order = {t: i for i, t in enumerate(DOC_TYPE_ORDER)}
    entries = tuple(
        ManifestEntry(
            doc_ref=d.doc_ref,
            doc_id=d.model.doc_id,
            revision=d.model.revision,
            doc_type=d.doc_type,
            path=_relative(d.path, data_root),
            sha256=d.sha256,
            status_at_freeze=d.model.status,
        )
        for d in sorted(docs.documents, key=lambda d: order[d.doc_type])
    )
    manifest = Manifest(
        manifest_id=compute_manifest_id(entries, RULESET_VERSION),
        ruleset_version=RULESET_VERSION,
        entries=entries,
        frozen_at=frozen_at or datetime.now(UTC),
        frozen_by=frozen_by,
    )
    return manifest, report


def write_manifest(manifest: Manifest, directory: Path) -> Path:
    """Write ``<manifest_id>.json``. An existing manifest file is never overwritten."""
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / f"{manifest.manifest_id}.json"
    if target.exists():
        existing = read_manifest(target)
        if existing.entries != manifest.entries or existing.ruleset_version != manifest.ruleset_version:
            raise ManifestError(f"{target} exists with different content; manifests are immutable")
        return target
    target.write_text(manifest.model_dump_json(indent=2) + "\n", encoding="utf-8")
    return target


def read_manifest(path: Path) -> Manifest:
    manifest = Manifest.model_validate_json(path.read_text(encoding="utf-8"))
    expected = compute_manifest_id(manifest.entries, manifest.ruleset_version)
    if manifest.manifest_id != expected:
        raise ManifestError(f"{path}: manifest_id {manifest.manifest_id} does not match its content ({expected})")
    return manifest


def load_document_set(manifest: Manifest, data_root: Path) -> DocumentSet:
    """Re-read the files a manifest pins, refusing any file whose hash changed."""
    paths = []
    for entry in manifest.entries:
        path = data_root / entry.path
        actual = sha256_of(path)
        if actual != entry.sha256:
            raise HashMismatchError(f"{entry.doc_ref}: {path} hash {actual[:12]}… ≠ manifest {entry.sha256[:12]}…")
        paths.append(path)
    docs, findings = read_document_set(paths)
    if docs is None:
        raise ManifestError("pinned files no longer parse: " + "; ".join(str(f) for f in findings))
    return docs
