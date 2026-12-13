"""Manifest freeze, immutability and hash verification (ADR-0001, ADR-0005)."""

import json
from pathlib import Path

import pytest

from app.source_docs.manifest import (
    HashMismatchError,
    ManifestError,
    freeze,
    load_document_set,
    read_manifest,
    write_manifest,
)
from app.source_docs.reader import collect_document_paths, read_document_set
from tests.support import MANIFESTS, copy_data_root, frozen

BASELINE_ID = "MAN-ce8cb2aedaa7c8fa"


def test_baseline_manifest_id_is_content_derived_and_stable() -> None:
    first, _ = frozen()
    second, _ = frozen()
    assert first.manifest_id == second.manifest_id == BASELINE_ID
    assert first.frozen_by == second.frozen_by  # same inputs; frozen_at may differ and is not part of the ID


def test_committed_baseline_manifest_matches_the_files() -> None:
    manifest = read_manifest(MANIFESTS / f"{BASELINE_ID}.json")
    assert manifest.manifest_id == BASELINE_ID
    assert manifest.synthetic is True
    load_document_set(manifest, MANIFESTS.parent)  # raises on any hash mismatch


def test_manifest_paths_are_relative_posix() -> None:
    manifest, _ = frozen()
    assert sorted(e.path for e in manifest.entries)[0] == "source-docs/ECO-1042@A.yaml"
    assert all(not e.path.startswith("/") and "\\" not in e.path for e in manifest.entries)


def test_write_never_overwrites_with_different_content(tmp_path: Path) -> None:
    manifest, _ = frozen()
    path = write_manifest(manifest, tmp_path)
    assert write_manifest(manifest, tmp_path) == path  # identical content: allowed no-op
    # Same content, different metadata: the same manifest, so the file is kept as is.
    assert write_manifest(manifest.model_copy(update={"frozen_by": "SYSTEM:other"}), tmp_path) == path
    assert read_manifest(path).frozen_by == manifest.frozen_by
    # Same ID, different content: refused.
    changed = manifest.model_copy(update={"entries": manifest.entries[1:]})
    with pytest.raises(ManifestError, match="immutable"):
        write_manifest(changed, tmp_path)


def test_tampered_manifest_id_is_rejected(tmp_path: Path) -> None:
    manifest, _ = frozen()
    path = write_manifest(manifest, tmp_path)
    data = json.loads(path.read_text(encoding="utf-8"))
    data["entries"][0]["sha256"] = "0" * 64
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ManifestError, match="does not match its content"):
        read_manifest(path)


def test_changed_source_file_fails_hash_check(tmp_path: Path) -> None:
    data_root = copy_data_root(tmp_path)
    docs, _ = read_document_set(collect_document_paths(data_root / "source-docs"))
    assert docs is not None
    manifest, _ = freeze(docs, data_root, "SYSTEM:pytest")
    target = data_root / "source-docs" / "PS-CF3018@B.yaml"
    target.write_text(target.read_text(encoding="utf-8") + "\n# edited after freeze\n", encoding="utf-8")
    with pytest.raises(HashMismatchError, match="PS-CF3018@B"):
        load_document_set(manifest, data_root)
