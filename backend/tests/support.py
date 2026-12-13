"""Shared test helpers: paths to the synthetic data, document sets and manifests."""

from __future__ import annotations

import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

import yaml

from app.config import DEFAULT_DATA_ROOT
from app.source_docs.manifest import Manifest, ManifestEntry, compute_manifest_id, freeze
from app.source_docs.reader import DocumentSet, collect_document_paths, read_document_set, sha256_of
from app.source_docs.validation.result import Finding, ValidationReport
from app.source_docs.validation.rules import RULESET_VERSION

DATA_ROOT = DEFAULT_DATA_ROOT
SOURCE_DOCS = DATA_ROOT / "source-docs"
DEFECTS = DATA_ROOT / "fixtures" / "defects"
MANIFESTS = DATA_ROOT / "manifests"
ORACLE = DATA_ROOT / "oracle" / "eco-1042-candidates.json"


def defect_ids() -> list[str]:
    return sorted(p.name for p in DEFECTS.iterdir() if p.is_dir())


def defect_spec(defect_id: str) -> dict:
    return yaml.safe_load((DEFECTS / defect_id / "defect.yaml").read_text(encoding="utf-8"))


def read_set(overlay: Path | None = None) -> tuple[DocumentSet | None, list[Finding]]:
    return read_document_set(collect_document_paths(SOURCE_DOCS, overlay))


def baseline() -> DocumentSet:
    docs, findings = read_set()
    assert docs is not None, findings
    return docs


def report_for(overlay: Path | None = None) -> ValidationReport:
    """Validation report of the baseline with an optional overlay (parse errors included)."""
    from app.source_docs.validation.rules import validate_document_set

    docs, findings = read_set(overlay)
    if docs is None:
        return ValidationReport.from_findings(RULESET_VERSION, findings)
    return validate_document_set(docs)


def frozen(overlay: Path | None = None, data_root: Path = DATA_ROOT) -> tuple[Manifest, ValidationReport]:
    docs, findings = read_set(overlay)
    assert docs is not None, findings
    return freeze(docs, data_root, "SYSTEM:pytest")


def overlay_with(tmp_path: Path, filename: str, transform: Callable[[str], str]) -> Path:
    """Write a modified copy of one baseline file into a fresh overlay directory."""
    overlay = tmp_path / "overlay"
    overlay.mkdir(exist_ok=True)
    original = (SOURCE_DOCS / filename).read_text(encoding="utf-8")
    changed = transform(original)
    assert changed != original, f"transform did not change {filename}"
    (overlay / filename).write_text(changed, encoding="utf-8")
    return overlay


def copy_data_root(tmp_path: Path) -> Path:
    target = tmp_path / "data"
    shutil.copytree(SOURCE_DOCS, target / "source-docs")
    return target


def unchecked_manifest(paths: list[Path], data_root: Path = DATA_ROOT) -> Manifest:
    """Build a manifest WITHOUT validation. Tests only: proves the loader re-checks."""
    entries = []
    for path in paths:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
        entries.append(ManifestEntry(
            doc_ref=f"{raw['doc_id']}@{raw['revision']}", doc_id=raw["doc_id"], revision=raw["revision"],
            doc_type=raw["doc_type"], path=path.resolve().relative_to(data_root.resolve()).as_posix(),
            sha256=sha256_of(path), status_at_freeze=raw["status"],
        ))
    entries_t = tuple(entries)
    from datetime import UTC, datetime

    return Manifest(manifest_id=compute_manifest_id(entries_t, RULESET_VERSION), ruleset_version=RULESET_VERSION,
                    entries=entries_t, frozen_at=datetime.now(UTC), frozen_by="TEST:unchecked")


def ps_c_payload(
    *,
    status: str = "RELEASED",
    doc_id: str = "PS-CF3018",
    revision: str = "C",
    product_ref: str = "CF-3018",
    history_rev: str = "C",
    history_eco_ref: str | None = "ECO-1042@A",
    steril_value: object = "RADIATION",
    extra_variant: bool = False,
    other_param_value: object | None = None,
) -> dict[str, Any]:
    raw: dict[str, Any] = yaml.safe_load((SOURCE_DOCS / "PS-CF3018@B.yaml").read_text(encoding="utf-8"))
    raw["doc_id"] = doc_id
    raw["revision"] = revision
    raw["status"] = status
    raw["supersedes"] = "PS-CF3018@B"
    raw["product_ref"] = product_ref
    raw["product"]["product_ref"] = product_ref
    raw["change_history"] = [
        *raw["change_history"],
        {
            "revision": history_rev,
            "date": "2026-12-01",
            "summary": "Implemented ECO-1042 sterilization change",
            **({"eco_ref": history_eco_ref} if history_eco_ref is not None else {}),
        },
    ]
    for param in raw["parameters"]:
        if param["param_id"] == "PARAM-STERIL-METHOD":
            param["values"][0]["value"] = steril_value
            if extra_variant:
                param["values"].append(
                    {"value_id": "VAL-02", "variant": "VAR-CF3018-4.0x20", "value": "RADIATION"}
                )
        elif other_param_value is not None and param["param_id"] == "PARAM-STORAGE-COND":
            param["values"][0]["value"] = other_param_value
    if extra_variant:
        raw["variants"].append(
            {
                "variant_id": "VAR-CF3018-4.0x20",
                "diameter_mm": 4.0,
                "length_mm": 20,
                "status": "ACTIVE",
            }
        )
        for param in raw["parameters"]:
            if param["param_id"] != "PARAM-STERIL-METHOD":
                v0 = dict(param["values"][0])
                v0["value_id"] = "VAL-02"
                v0["variant"] = "VAR-CF3018-4.0x20"
                param["values"].append(v0)
    return raw
