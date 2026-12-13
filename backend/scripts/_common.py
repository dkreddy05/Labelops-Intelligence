"""Shared helpers for the command-line scripts (not part of the application API).

Importing this module first puts ``backend/`` on ``sys.path`` so the scripts
can ``import app`` when run as ``uv run python scripts/<name>.py``.
"""

from __future__ import annotations

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import DEFAULT_DATA_ROOT  # noqa: E402

SOURCE_DOCS = DEFAULT_DATA_ROOT / "source-docs"
DEFECTS = DEFAULT_DATA_ROOT / "fixtures" / "defects"
MANIFESTS = DEFAULT_DATA_ROOT / "manifests"

BANNER = "SYNTHETIC — NOT REAL DATA. Development database only."


def fixture_dir(defect_id: str | None) -> Path | None:
    if defect_id is None:
        return None
    path = DEFECTS / defect_id
    if not path.is_dir():
        raise SystemExit(f"unknown defect fixture {defect_id!r} (look in {DEFECTS})")
    return path
