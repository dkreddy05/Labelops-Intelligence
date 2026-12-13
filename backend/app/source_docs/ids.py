"""Identifier patterns, global keys and evidence references.

Implements docs/source-docs/README.md §4 (identifiers) and §5.1 (evidence
references), plus the key rules of ADR-0003 §1 and ADR-0004 §5.

Beginner note: a *local ID* (``LE-014``) is unique inside one scope. The graph
needs a *global key* that is unique across products, so it prefixes the scope:
``CF3018:LE-014``. An *evidence reference* (``LCS-CF3018@B#LE-014``) says
which document revision, and which item in it, states a fact.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Annotated

from pydantic import StringConstraints

# --- README §4.3 patterns -------------------------------------------------

PATTERNS: dict[str, str] = {
    "product_ref": r"^[A-Z]{2}-\d{4}$",
    "product_token": r"^[A-Z]{2}\d{4}$",
    "doc_product": r"^(PS|LCS|RTM|LCM)-[A-Z]{2}\d{4}$",
    "doc_eco": r"^ECO-\d{4}$",
    "doc_ref_data": r"^REF-[A-Z]+$",
    "doc_revision": r"^[A-Z]$",
    "approval": r"^APR-SYN-\d{4}$",
    "variant": r"^VAR-[A-Z]{2}\d{4}-\d+\.\dx\d+$",
    "parameter": r"^PARAM-[A-Z0-9]+(-[A-Z0-9]+)*$",
    "value": r"^VAL-\d{2}$",
    "change": r"^CHG-\d{2}$",
    "element": r"^LE-\d{3}$",
    "derivation_link": r"^DF-\d{2}$",
    "requirement": r"^REQ-SYN-\d{3}$",
    "trace_row": r"^ROW-\d{3}$",
    "label": r"^LBL-(CARTON|POUCH|IFU)-\d{3}$",
    "label_revision": r"^REV-[A-Z]$",
    "configuration": r"^CFG-\d{3}$",
    "artwork": r"^ART-SYN-\d{4}$",
    "artwork_revision": r"^[A-Z]$",
    "market": r"^MKT-[A-Z]{2}$",
    "language": r"^LANG-[a-z]{2}(-[A-Z]{2})?$",
    "packaging": r"^PKG-[A-Z]+$",
    "symbol": r"^SYM-SYN-[A-Z0-9]+(-[A-Z0-9]+)*$",
    "source": r"^SRC-SYN-\d{3}$",
    "role": r"^[A-Z]+(_[A-Z]+)*$",
    "user": r"^USR-SYN-\d{2}$",
}

DOC_ID_PATTERN = r"^((PS|LCS|RTM|LCM)-[A-Z]{2}\d{4}|ECO-\d{4}|REF-[A-Z]+)$"

#: Characters reserved by README §4.1. ``|`` is also reserved because it
#: separates the parts of a ``link_uid`` (ADR-0004 §5).
RESERVED_CHARACTERS = frozenset("@#:|")


def _pattern(name: str) -> type[str]:
    return Annotated[str, StringConstraints(pattern=PATTERNS[name])]  # type: ignore[return-value]


ProductRef = _pattern("product_ref")
DocRevision = _pattern("doc_revision")
ApprovalId = _pattern("approval")
VariantId = _pattern("variant")
ParameterId = _pattern("parameter")
ValueId = _pattern("value")
ChangeId = _pattern("change")
ElementId = _pattern("element")
DerivationLinkId = _pattern("derivation_link")
RequirementId = _pattern("requirement")
TraceRowId = _pattern("trace_row")
LabelId = _pattern("label")
LabelRevisionId = _pattern("label_revision")
ConfigurationId = _pattern("configuration")
ArtworkId = _pattern("artwork")
ArtworkRevision = _pattern("artwork_revision")
MarketId = _pattern("market")
LanguageId = _pattern("language")
PackagingId = _pattern("packaging")
SymbolId = _pattern("symbol")
SourceId = _pattern("source")
RoleId = _pattern("role")
UserId = _pattern("user")
DocId = Annotated[str, StringConstraints(pattern=DOC_ID_PATTERN)]

# --- Evidence references (README §5.1) ---------------------------------------

_DOC_REF_RE = re.compile(r"^(?P<doc_id>[A-Z]+-[A-Z0-9]+)@(?P<revision>[A-Z])$")
_ITEM_REF_RE = re.compile(
    r"^(?P<doc_id>[A-Z]+-[A-Z0-9]+)@(?P<revision>[A-Z])#(?P<locator>[A-Za-z0-9.\-]+(/[A-Za-z0-9.\-]+)*)$"
)

DocRefStr = Annotated[str, StringConstraints(pattern=_DOC_REF_RE.pattern)]
ItemRefStr = Annotated[str, StringConstraints(pattern=_ITEM_REF_RE.pattern)]


@dataclass(frozen=True, slots=True)
class EvidenceRef:
    """A parsed ``<doc_id>@<revision>[#<locator>]`` reference."""

    doc_id: str
    revision: str
    locator: str | None = None

    @property
    def doc_ref(self) -> str:
        return f"{self.doc_id}@{self.revision}"

    def __str__(self) -> str:
        return self.doc_ref if self.locator is None else f"{self.doc_ref}#{self.locator}"

    @classmethod
    def parse(cls, text: str) -> EvidenceRef:
        match = _ITEM_REF_RE.match(text) or _DOC_REF_RE.match(text)
        if match is None or not re.match(DOC_ID_PATTERN, match["doc_id"]):
            raise ValueError(f"not a valid evidence reference: {text!r}")
        return cls(match["doc_id"], match["revision"], match.groupdict().get("locator"))


def doc_ref(doc_id: str, revision: str) -> str:
    return f"{doc_id}@{revision}"


def item_ref(document_ref: str, locator: str) -> str:
    return f"{document_ref}#{locator}"


# --- Global keys (ADR-0003 §1, ADR-0004 §5) ----------------------------------

REF_SCOPE = "REF"


def product_token(product_reference: str) -> str:
    """``CF-3018`` → ``CF3018`` (README §4.1)."""
    if not re.match(PATTERNS["product_ref"], product_reference):
        raise ValueError(f"not a product reference: {product_reference!r}")
    return product_reference.replace("-", "")


def product_key(token: str) -> str:
    """The Product node's key is the product token itself (ADR-0004 §5)."""
    return token


def scoped_key(scope: str, local_path: str) -> str:
    """``scoped_key('CF3018', 'LE-014/DF-02')`` → ``CF3018:LE-014/DF-02``."""
    for part in local_path.split("/"):
        if RESERVED_CHARACTERS.intersection(part):
            raise ValueError(f"reserved character in ID part {part!r}")
    return f"{scope}:{local_path}"


def ref_key(local_id: str) -> str:
    return scoped_key(REF_SCOPE, local_id)


def eco_key(eco_doc_id: str) -> str:
    """ECO keys are global (ADR-0004 §5): ``ECO-1042``."""
    return eco_doc_id


def change_line_key(eco_doc_id: str, change_id: str) -> str:
    return f"{eco_doc_id}/{change_id}"


def link_uid(evidence_ref: str, rel_type: str, target_key: str) -> str:
    """Relationship identity (ADR-0003 §4): ``<evidence_ref>|<TYPE>|<target key>``."""
    return f"{evidence_ref}|{rel_type}|{target_key}"
