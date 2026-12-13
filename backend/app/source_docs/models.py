"""Pydantic models for the six synthetic source documents.

One model per document type (docs/source-docs/01–06). The models check the
*shape* of a single document: required fields, ID patterns, enumerations and
conditional fields. Rules that compare items with each other or across
documents (uniqueness, references, coverage) live in ``validation.rules``,
so that each problem is reported with its own rule ID instead of a generic
parse error.

Beginner note: ``frozen=True`` makes a parsed document read-only, matching the
rule that released documents never change. ``extra="forbid"`` rejects unknown
fields, so a typo in a YAML key is reported instead of being silently ignored.
Model-level errors start with a rule ID (e.g. ``V-08: ...``) so the reader can
report them under that rule.
"""

from __future__ import annotations

from datetime import date as Date
from typing import Annotated, Literal, Union

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictFloat,
    StrictInt,
    StrictStr,
    StringConstraints,
    field_validator,
    model_validator,
)

from app.source_docs.ids import (
    ApprovalId,
    ArtworkId,
    ArtworkRevision,
    ChangeId,
    ConfigurationId,
    DerivationLinkId,
    DocId,
    DocRefStr,
    DocRevision,
    ElementId,
    ItemRefStr,
    LabelId,
    LabelRevisionId,
    LanguageId,
    MarketId,
    PackagingId,
    ParameterId,
    ProductRef,
    RequirementId,
    RoleId,
    SourceId,
    SymbolId,
    TraceRowId,
    UserId,
    ValueId,
    VariantId,
)

SYNTHETIC_NOTICE = "SYNTHETIC — NOT REAL DATA"
OMIT = "OMIT"  # value_map target meaning "element not printed" (03 §2.2)

#: A parameter value. Strict types keep YAML ``true`` from becoming ``1``.
Scalar = Union[StrictBool, StrictInt, StrictFloat, StrictStr]

NonEmptyStr = Annotated[str, StringConstraints(min_length=1)]
ExternalSystem = Annotated[str, StringConstraints(pattern=r"^[A-Z0-9]+(-[A-Z0-9]+)*$")]
ExternalRecordId = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9._-]+$")]
LabelRevisionLocator = Annotated[
    str, StringConstraints(pattern=r"^LBL-(CARTON|POUCH|IFU)-\d{3}/REV-[A-Z]$")
]

DocStatus = Literal["DRAFT", "IN_REVIEW", "RELEASED", "SUPERSEDED"]
ActiveStatus = Literal["ACTIVE", "INACTIVE"]


def canonical_value(value: object) -> str:
    """Text form used to compare parameter values with ``value_map`` keys.

    YAML reads ``true:`` as a boolean key, so booleans become ``"true"`` /
    ``"false"``; everything else uses ``str``.
    """
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def value_matches(data_type: str, allowed_values: tuple[str, ...] | None, value: object) -> bool:
    """PS-04: does ``value`` fit the parameter's ``data_type``?"""
    if data_type == "BOOLEAN":
        return isinstance(value, bool)
    if data_type == "NUMBER":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if data_type == "TEXT":
        return isinstance(value, str)
    if data_type == "ENUM":
        return isinstance(value, str) and allowed_values is not None and value in allowed_values
    return False


class Strict(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


# --- Common header (README §6) -------------------------------------------------


class ExternalRef(Strict):
    source_system: ExternalSystem
    source_record_id: ExternalRecordId


class Approval(Strict):
    approval_id: ApprovalId
    role: RoleId
    approver_id: UserId
    date: Date


class ChangeHistoryEntry(Strict):
    revision: DocRevision
    date: Date
    summary: NonEmptyStr
    eco_ref: DocRefStr | None = None


class Header(Strict):
    doc_id: DocId
    title: NonEmptyStr
    revision: DocRevision
    status: DocStatus
    effective_date: Date | None = None
    supersedes: DocRefStr | None = None
    owner_role: RoleId
    synthetic: Literal[True]
    synthetic_notice: Literal["SYNTHETIC — NOT REAL DATA"]
    approvals: tuple[Approval, ...] = ()
    change_history: tuple[ChangeHistoryEntry, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _released_needs_date_and_approvals(self) -> Header:
        if self.status == "RELEASED":
            if self.effective_date is None:
                raise ValueError("V-01: a RELEASED document needs effective_date")
            if not self.approvals:
                raise ValueError("V-01: a RELEASED document needs approvals")
        return self

    @property
    def doc_ref(self) -> str:
        return f"{self.doc_id}@{self.revision}"


class ProductHeader(Header):
    product_ref: ProductRef


# --- Verification and assessment blocks (README §5.2, §5.3) -------------------


class Verification(Strict):
    status: Literal["VERIFIED", "UNVERIFIED", "REJECTED"]
    origin: Literal["HUMAN", "AI_SUGGESTED", "LEGACY_IMPORT"]
    reviewer_role: RoleId | None = None
    reviewer_id: UserId | None = None
    reviewed_on: Date | None = None
    rationale: NonEmptyStr | None = None
    suggested_by: NonEmptyStr | None = None
    suggested_on: Date | None = None

    @model_validator(mode="after")
    def _complete(self) -> Verification:
        reviewer = (self.reviewer_role, self.reviewer_id, self.reviewed_on)
        if self.status == "UNVERIFIED":
            if any(field is not None for field in reviewer):
                raise ValueError("V-08: an UNVERIFIED link must not carry reviewer fields")
        elif any(field is None for field in reviewer):
            raise ValueError(f"V-08: a {self.status} link needs reviewer_role, reviewer_id and reviewed_on")
        if self.status == "REJECTED" and self.rationale is None:
            raise ValueError("V-08: a REJECTED link needs a rationale")
        suggested = (self.suggested_by, self.suggested_on)
        if self.origin == "AI_SUGGESTED":
            if any(field is None for field in suggested):
                raise ValueError("V-08: an AI_SUGGESTED link needs suggested_by and suggested_on")
        elif any(field is not None for field in suggested):
            raise ValueError("V-08: suggested_by/suggested_on are only allowed for AI_SUGGESTED links")
        return self


class Assessment(Strict):
    rationale: NonEmptyStr
    assessed_by_role: RoleId
    assessed_by_id: UserId
    assessed_on: Date


# --- 01 Product Specification -----------------------------------------------


class Product(Strict):
    product_ref: ProductRef
    name: NonEmptyStr
    description: NonEmptyStr | None = None


class Variant(Strict):
    variant_id: VariantId
    diameter_mm: float = Field(gt=0)
    length_mm: StrictInt = Field(gt=0)
    status: ActiveStatus
    external_refs: tuple[ExternalRef, ...] = ()

    @model_validator(mode="after")
    def _id_matches_dimensions(self) -> Variant:
        suffix = f"-{self.diameter_mm:.1f}x{self.length_mm}"
        if not self.variant_id.endswith(suffix):
            raise ValueError(f"PS-02: variant_id {self.variant_id} does not match dimensions {suffix[1:]}")
        return self


class ParameterValue(Strict):
    value_id: ValueId
    variant: VariantId
    value: Scalar


class Parameter(Strict):
    param_id: ParameterId
    name: NonEmptyStr
    category: Literal["STERILIZATION", "MATERIAL", "STORAGE", "SHELF_LIFE", "USAGE", "OTHER"]
    data_type: Literal["ENUM", "NUMBER", "TEXT", "BOOLEAN"]
    allowed_values: tuple[NonEmptyStr, ...] | None = None
    unit: NonEmptyStr | None = None
    external_refs: tuple[ExternalRef, ...] = ()
    values: tuple[ParameterValue, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _typed(self) -> Parameter:
        if self.data_type == "ENUM" and not self.allowed_values:
            raise ValueError("PS-04: an ENUM parameter needs allowed_values")
        if self.data_type != "ENUM" and self.allowed_values is not None:
            raise ValueError("PS-04: allowed_values is only allowed for ENUM parameters")
        if self.data_type == "NUMBER" and self.unit is None:
            raise ValueError("PS-05: a NUMBER parameter needs a unit")
        for entry in self.values:
            if not value_matches(self.data_type, self.allowed_values, entry.value):
                raise ValueError(
                    f"PS-04: value {entry.value!r} ({entry.value_id}) does not match data_type {self.data_type}"
                )
        return self


class ProductSpecification(ProductHeader):
    doc_type: Literal["PRODUCT_SPEC"]
    product: Product
    variants: tuple[Variant, ...] = Field(min_length=1)
    parameters: tuple[Parameter, ...] = Field(min_length=1)


# --- 02 Engineering Change Order ---------------------------------------------


class ChangeRequest(Strict):
    reason_for_change: NonEmptyStr
    requested_by_role: RoleId
    requested_by_id: UserId
    date_raised: Date


class Baseline(Strict):
    product_spec: DocRefStr


class ChangeLine(Strict):
    change_id: ChangeId
    parameter: ItemRefStr
    variant_scope: Literal["ALL_ACTIVE", "LISTED"]
    variants: tuple[VariantId, ...] | None = None
    old_value: Scalar
    new_value: Scalar
    rationale: NonEmptyStr

    @model_validator(mode="after")
    def _scope(self) -> ChangeLine:
        if self.variant_scope == "LISTED" and not self.variants:
            raise ValueError("ECO-04: LISTED scope needs a non-empty variants list")
        if self.variant_scope == "ALL_ACTIVE" and self.variants is not None:
            raise ValueError("ECO-04: ALL_ACTIVE scope must not list variants")
        return self


class DeclaredImpact(Strict):
    element_ref: ItemRefStr
    label_ref: LabelId | None = None
    note: NonEmptyStr | None = None


class Effectivity(Strict):
    type: Literal["FIRST_LOT_AFTER_IMPLEMENTATION", "FIXED_DATE"]
    date: Date | None = None

    @model_validator(mode="after")
    def _date(self) -> Effectivity:
        if (self.type == "FIXED_DATE") != (self.date is not None):
            raise ValueError("V-01: effectivity.date is required for FIXED_DATE and only then")
        return self


class EngineeringChangeOrder(ProductHeader):
    doc_type: Literal["ECO"]
    request: ChangeRequest
    baseline: Baseline
    changes: tuple[ChangeLine, ...] = Field(min_length=1)  # ECO-07
    declared_impacts: tuple[DeclaredImpact, ...] = ()
    effectivity: Effectivity


# --- 03 Label Content Specification ------------------------------------------


class DerivedFrom(Strict):
    link_id: DerivationLinkId
    parameter: ItemRefStr
    derivation_type: Literal["DIRECT_VALUE", "CONDITIONAL", "INDIRECT"]
    value_map: dict[str, NonEmptyStr] | None = None
    verification: Verification

    @field_validator("value_map", mode="before")
    @classmethod
    def _canonical_keys(cls, raw: object) -> object:
        if isinstance(raw, dict):
            return {canonical_value(key): value for key, value in raw.items()}
        return raw

    @model_validator(mode="after")
    def _value_map_only_for_conditional(self) -> DerivedFrom:
        if self.derivation_type == "CONDITIONAL" and not self.value_map:
            raise ValueError("LCS-03: a CONDITIONAL link needs a non-empty value_map")
        if self.derivation_type != "CONDITIONAL" and self.value_map is not None:
            raise ValueError("LCS-03: value_map is only allowed on CONDITIONAL links")
        return self


class LabelElement(Strict):
    element_id: ElementId
    name: NonEmptyStr
    element_type: Literal["TEXT", "SYMBOL", "DATA_FIELD"]
    master_text: NonEmptyStr | None = None
    data_source: NonEmptyStr | None = None
    translatable: StrictBool
    derived_from: tuple[DerivedFrom, ...] = ()
    no_requirement: Assessment | None = None

    @model_validator(mode="after")
    def _type_specific_content(self) -> LabelElement:
        if self.element_type == "DATA_FIELD" and self.data_source is None:
            raise ValueError("LCS-03: a DATA_FIELD element needs data_source")
        if self.element_type == "SYMBOL" and not any(
            link.derivation_type == "CONDITIONAL" for link in self.derived_from
        ):
            raise ValueError("LCS-03: a SYMBOL element needs a CONDITIONAL link with a value_map")
        return self


class NonLabelParameter(Strict):
    parameter: ItemRefStr
    assessment: Assessment


class LabelContentSpecification(ProductHeader):
    doc_type: Literal["LABEL_CONTENT_SPEC"]
    product_spec: DocRefStr
    label_elements: tuple[LabelElement, ...] = Field(min_length=1)
    non_label_parameters: tuple[NonLabelParameter, ...] = ()


# --- 04 Regulatory Traceability Matrix ---------------------------------------


class TraceSources(Strict):
    label_content: DocRefStr
    reference_data: DocRefStr


class MarketLanguageScope(Strict):
    market: MarketId
    languages: tuple[LanguageId, ...] = Field(min_length=1)


class Requirement(Strict):
    req_id: RequirementId
    requirement_version: StrictInt = Field(ge=1)
    text: NonEmptyStr
    topic: Literal["STERILITY", "SINGLE_USE", "EXPIRY", "STORAGE", "IDENTIFICATION", "OTHER"]
    applies_in: tuple[MarketId, ...] = Field(min_length=1)
    source_ref: SourceId
    source_status: Literal["SYNTHETIC_PLACEHOLDER", "CONFIRMED"]
    assumed_source: NonEmptyStr | None = None
    confirmed_by_role: RoleId | None = None
    confirmed_by_id: UserId | None = None
    confirmed_on: Date | None = None
    effective_date: Date

    @model_validator(mode="after")
    def _status_fields(self) -> Requirement:
        confirmed = (self.confirmed_by_role, self.confirmed_by_id, self.confirmed_on)
        if self.source_status == "SYNTHETIC_PLACEHOLDER":
            if self.assumed_source is None or any(field is not None for field in confirmed):
                raise ValueError(
                    "RTM-03: a SYNTHETIC_PLACEHOLDER requirement needs assumed_source and no confirmation fields"
                )
        elif any(field is None for field in confirmed):
            raise ValueError("RTM-03: a CONFIRMED requirement needs confirmed_by_role, confirmed_by_id, confirmed_on")
        return self


class TraceRow(Strict):
    row_id: TraceRowId
    req_id: RequirementId
    market: MarketId
    element: ItemRefStr
    verification: Verification


class RegulatoryTraceabilityMatrix(ProductHeader):
    doc_type: Literal["REG_TRACE_MATRIX"]
    sources: TraceSources
    market_language_scope: tuple[MarketLanguageScope, ...] = Field(min_length=1)
    requirements: tuple[Requirement, ...] = Field(min_length=1)
    trace_rows: tuple[TraceRow, ...] = ()


# --- 05 Label Configuration Matrix --------------------------------------------


class ConfigSources(Strict):
    product_spec: DocRefStr
    label_content: DocRefStr
    traceability: DocRefStr
    reference_data: DocRefStr


class Label(Strict):
    label_id: LabelId
    name: NonEmptyStr
    document_kind: Literal["LABEL", "IFU"]
    status: ActiveStatus


class LabelRevision(Strict):
    label_id: LabelId
    revision_id: LabelRevisionId
    status: Literal["CURRENT", "SUPERSEDED"]
    supersedes: LabelRevisionId | None = None
    artwork_id: ArtworkId  # LCM-07
    artwork_revision: ArtworkRevision  # LCM-07
    renders_content_of: DocRefStr
    elements: tuple[ItemRefStr, ...] = Field(min_length=1)
    effective_date: Date

    @property
    def locator(self) -> str:
        return f"{self.label_id}/{self.revision_id}"


class Configuration(Strict):
    config_id: ConfigurationId
    variant: VariantId
    market: MarketId
    language: LanguageId
    packaging: PackagingId
    label_revision: LabelRevisionLocator
    status: ActiveStatus


class LabelConfigurationMatrix(ProductHeader):
    doc_type: Literal["LABEL_CONFIG_MATRIX"]
    sources: ConfigSources
    labels: tuple[Label, ...] = Field(min_length=1)
    label_revisions: tuple[LabelRevision, ...] = Field(min_length=1)
    configurations: tuple[Configuration, ...] = ()


# --- 06 Reference Data ---------------------------------------------------------


class Market(Strict):
    market_id: MarketId
    name: NonEmptyStr


class Language(Strict):
    language_id: LanguageId
    name: NonEmptyStr


class Packaging(Strict):
    packaging_id: PackagingId
    name: NonEmptyStr
    description: NonEmptyStr | None = None


class Symbol(Strict):
    symbol_id: SymbolId
    description: NonEmptyStr
    synthetic: Literal[True]  # REF-02
    confirmation_status: NonEmptyStr


class RegulatorySource(Strict):
    source_id: SourceId
    title: NonEmptyStr
    source_status: Literal["SYNTHETIC_PLACEHOLDER", "CONFIRMED"]
    synthetic: Literal[True]  # REF-02


class Role(Strict):
    role_id: RoleId
    name: NonEmptyStr
    human_only: Literal[True]  # REF-03


class User(Strict):
    user_id: UserId
    display_name: NonEmptyStr
    roles: tuple[RoleId, ...] = Field(min_length=1)
    synthetic: Literal[True]  # REF-02


class ReferenceData(Header):
    doc_type: Literal["REFERENCE_DATA"]
    markets: tuple[Market, ...] = Field(min_length=1)
    languages: tuple[Language, ...] = Field(min_length=1)
    packaging: tuple[Packaging, ...] = Field(min_length=1)
    symbols: tuple[Symbol, ...] = ()
    regulatory_sources: tuple[RegulatorySource, ...] = ()
    roles: tuple[Role, ...] = Field(min_length=1)
    users: tuple[User, ...] = Field(min_length=1)


SourceDocument = Annotated[
    Union[
        ProductSpecification,
        EngineeringChangeOrder,
        LabelContentSpecification,
        RegulatoryTraceabilityMatrix,
        LabelConfigurationMatrix,
        ReferenceData,
    ],
    Field(discriminator="doc_type"),
]

#: Manifest order: one revision of each document type (ADR-0001 §2).
DOC_TYPE_ORDER: tuple[str, ...] = (
    "PRODUCT_SPEC",
    "ECO",
    "LABEL_CONTENT_SPEC",
    "REG_TRACE_MATRIX",
    "LABEL_CONFIG_MATRIX",
    "REFERENCE_DATA",
)
