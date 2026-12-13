"""Reading YAML source-document files into models.

Beginner note: PyYAML normally keeps the *last* value when a key appears twice
in a mapping, which would silently hide a data error. ``_UniqueKeyLoader``
rejects duplicate keys instead. Parse problems are returned as ``ERROR``
findings (rule ``SCHEMA``, or the rule ID named in the model's message), so a
broken file is reported like any other validation problem.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from pydantic import TypeAdapter, ValidationError

from app.source_docs.models import (
    DOC_TYPE_ORDER,
    EngineeringChangeOrder,
    LabelConfigurationMatrix,
    LabelContentSpecification,
    ProductSpecification,
    ReferenceData,
    RegulatoryTraceabilityMatrix,
    SourceDocument,
)
from app.source_docs.validation.result import Finding, Severity

_ADAPTER: TypeAdapter[Any] = TypeAdapter(SourceDocument)
_RULE_PREFIX = re.compile(r"\b((?:V|PS|ECO|LCS|RTM|LCM|REF)-\d{2}): ")


class _UniqueKeyLoader(yaml.SafeLoader):
    """A safe YAML loader that refuses duplicate mapping keys."""


def _construct_unique_mapping(loader: _UniqueKeyLoader, node: yaml.MappingNode, deep: bool = False) -> dict:
    mapping: dict[Any, Any] = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if key in mapping:
            raise yaml.constructor.ConstructorError(
                None, None, f"duplicate key {key!r}", key_node.start_mark
            )
        mapping[key] = loader.construct_object(value_node, deep=deep)
    return mapping


_UniqueKeyLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _construct_unique_mapping
)


@dataclass(frozen=True, slots=True)
class ParsedDocument:
    path: Path
    sha256: str
    model: Any  # one of the SourceDocument models

    @property
    def doc_ref(self) -> str:
        return self.model.doc_ref

    @property
    def doc_type(self) -> str:
        return self.model.doc_type


@dataclass(frozen=True, slots=True)
class DocumentSet:
    """Exactly one parsed revision of each of the six document types."""

    ps: ParsedDocument
    eco: ParsedDocument
    lcs: ParsedDocument
    rtm: ParsedDocument
    lcm: ParsedDocument
    ref: ParsedDocument

    @property
    def documents(self) -> tuple[ParsedDocument, ...]:
        return (self.ps, self.eco, self.lcs, self.rtm, self.lcm, self.ref)

    @property
    def doc_refs(self) -> frozenset[str]:
        return frozenset(d.doc_ref for d in self.documents)

    # Typed accessors keep the rest of the code readable.
    @property
    def ps_model(self) -> ProductSpecification:
        return self.ps.model

    @property
    def eco_model(self) -> EngineeringChangeOrder:
        return self.eco.model

    @property
    def lcs_model(self) -> LabelContentSpecification:
        return self.lcs.model

    @property
    def rtm_model(self) -> RegulatoryTraceabilityMatrix:
        return self.rtm.model

    @property
    def lcm_model(self) -> LabelConfigurationMatrix:
        return self.lcm.model

    @property
    def ref_model(self) -> ReferenceData:
        return self.ref.model


_FIELD_FOR_TYPE = {
    "PRODUCT_SPEC": "ps",
    "ECO": "eco",
    "LABEL_CONTENT_SPEC": "lcs",
    "REG_TRACE_MATRIX": "rtm",
    "LABEL_CONFIG_MATRIX": "lcm",
    "REFERENCE_DATA": "ref",
}


def sha256_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _subject_for(path: Path, raw: Any) -> str:
    if isinstance(raw, dict) and isinstance(raw.get("doc_id"), str) and isinstance(raw.get("revision"), str):
        return f"{raw['doc_id']}@{raw['revision']}"
    return path.name


def _locate(raw: Any, loc: tuple[Any, ...]) -> str:
    """Turn a pydantic error location into a readable path, naming list items by their ID."""
    parts: list[str] = []
    node = raw
    for step in loc:
        if isinstance(node, list) and isinstance(step, int) and step < len(node):
            node = node[step]
            item_id = next(
                (node.get(k) for k in ("config_id", "element_id", "row_id", "req_id", "label_id",
                                        "change_id", "link_id", "param_id", "variant_id",
                                        "source_id", "symbol_id", "user_id", "role_id",
                                        "market_id", "language_id", "packaging_id")
                 if isinstance(node, dict) and k in node),
                None,
            )
            parts.append(str(item_id) if item_id else f"[{step}]")
        elif isinstance(node, dict) and step in node:
            node = node[step]
            parts.append(str(step))
        else:
            node = None
            parts.append(str(step))
    return "/".join(parts)


def parse_document(path: Path) -> tuple[ParsedDocument | None, list[Finding]]:
    """Parse one YAML file. Returns the document, or ``None`` with ERROR findings."""
    try:
        raw = yaml.load(path.read_text(encoding="utf-8"), Loader=_UniqueKeyLoader)  # noqa: S506 (safe loader subclass)
    except yaml.YAMLError as exc:
        return None, [Finding("SCHEMA", Severity.ERROR, path.name, f"YAML error: {exc}")]
    try:
        model = _ADAPTER.validate_python(raw)
    except ValidationError as exc:
        subject = _subject_for(path, raw)
        findings = []
        for error in exc.errors():
            message = str(error["msg"]).removeprefix("Value error, ")
            match = _RULE_PREFIX.search(message)
            rule = match.group(1) if match else "SCHEMA"
            loc = tuple(error["loc"])
            if loc and isinstance(raw, dict) and loc[0] == raw.get("doc_type"):
                loc = loc[1:]  # drop the discriminated-union tag
            where = _locate(raw, loc)
            findings.append(Finding(rule, Severity.ERROR, subject, f"{where}: {message}"))
        return None, findings
    return ParsedDocument(path=path, sha256=sha256_of(path), model=model), []


def collect_document_paths(base_dir: Path, overlay_dir: Path | None = None) -> list[Path]:
    """Source-document files of a set: ``base_dir/*.yaml``, with any same-named
    file in ``overlay_dir`` replacing the base file (used by defect fixtures)."""
    files = {p.name: p for p in sorted(base_dir.glob("*@*.yaml"))}
    if overlay_dir is not None:
        files.update({p.name: p for p in sorted(overlay_dir.glob("*@*.yaml"))})
    return [files[name] for name in sorted(files)]


def read_document_set(paths: list[Path]) -> tuple[DocumentSet | None, list[Finding]]:
    """Parse files into a ``DocumentSet``; requires exactly one file per document type."""
    findings: list[Finding] = []
    by_type: dict[str, list[ParsedDocument]] = {}
    for path in paths:
        parsed, problems = parse_document(path)
        findings.extend(problems)
        if parsed is not None:
            by_type.setdefault(parsed.doc_type, []).append(parsed)
    for doc_type in DOC_TYPE_ORDER:
        found = by_type.get(doc_type, [])
        if len(found) > 1:
            refs = ", ".join(d.doc_ref for d in found)
            findings.append(Finding("V-18", Severity.ERROR, doc_type, f"more than one revision in the set: {refs}"))
        elif not found and not any(f.severity is Severity.ERROR for f in findings):
            findings.append(Finding("V-01", Severity.ERROR, doc_type, "document type missing from the set"))
    if findings and any(f.severity is Severity.ERROR for f in findings):
        return None, findings
    kwargs = {_FIELD_FOR_TYPE[t]: by_type[t][0] for t in DOC_TYPE_ORDER}
    return DocumentSet(**kwargs), findings
