"""Deterministic graph checksum (ADR-0004 §4; scope per ADR-0005 §4).

The checksum is a SHA-256 over the canonically sorted nodes and relationships
of a build, content only: ``build_id``, the ``GraphBuild`` node and the
``INCLUDES`` relationships are left out. The same function runs on the
projection before loading and on what is read back from Neo4j after loading;
equal values prove the database holds exactly the projected graph (G-10).
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable, Mapping
from typing import Any

from app.graph_loader.projection import NodeSpec, RelSpec

EXCLUDED_NODE_LABELS = frozenset({"GraphBuild"})
EXCLUDED_REL_TYPES = frozenset({"INCLUDES"})
EXCLUDED_PROPS = frozenset({"build_id"})


def _canonical_props(props: Mapping[str, Any]) -> dict[str, Any]:
    return {k: (list(v) if isinstance(v, (list, tuple)) else v)
            for k, v in sorted(props.items()) if k not in EXCLUDED_PROPS}


def graph_checksum(nodes: Iterable[NodeSpec], rels: Iterable[RelSpec]) -> str:
    node_rows = sorted(
        [n.label, n.key, _canonical_props(n.props)] for n in nodes if n.label not in EXCLUDED_NODE_LABELS
    )
    rel_rows = sorted(
        [r.type, r.link_uid, r.from_key, r.to_key, _canonical_props(r.props)]
        for r in rels if r.type not in EXCLUDED_REL_TYPES
    )
    canonical = json.dumps({"nodes": node_rows, "rels": rel_rows}, sort_keys=True,
                           separators=(",", ":"), ensure_ascii=False)
    return "sha256:" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()
