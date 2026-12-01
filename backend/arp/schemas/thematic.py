from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from arp.schemas.arbitration import ArbitrationResult
from arp.schemas.authority_taxonomy import ActivityCriterion, Definition, SectorCode, SourceCitation, Technology, Threshold
from arp.schemas.common import Citation, new_id, now_iso
from arp.schemas.datapoints import FieldDefinition
from arp.schemas.exposure import IndirectExposureResult
from arp.schemas.rd_exposure import RDExposureResult
from arp.schemas.revenue_exposure import RevenueExposureResult
from arp.schemas.standards import ActivityStandardsMapping

_MIN_APPROVED_RATIONALE_WORDS = 15
OLD_FORMAT_MESSAGE = (
    "core_isic_codes (ICIO) is no longer supported; run arp io migrate-exiobase --file <theme.json> to convert it"
)


class ActivityTier(StrEnum):
    """Where an activity sits in the theme's value chain -- mirrors the
    core/enabling/critical-input tiering used by supply-chain-anchored
    taxonomy construction (see docs/METHODOLOGY.md's indirect-exposure
    discussion). Most activities are LLM-drafted directly from the theme
    description and are the theme's own core business, hence the CORE
    default; ENABLING/CRITICAL_INPUT are for activities surfaced by
    supply-chain analysis or an authority source rather than invented
    freeform.
    """

    CORE = "core"
    ENABLING = "enabling"
    CRITICAL_INPUT = "critical_input"


class LifecycleStage(StrEnum):
    """Where an activity sits on the technology/commercialization curve.
    Ideation/innovation-stage activities have little to no revenue yet and
    need R&D- or patent-based exposure scoring instead of revenue-percentage
    scoring; commercialization/mature activities are revenue-scoreable
    today. None (the field's default) means not yet classified.
    """

    IDEATION = "ideation"
    INNOVATION = "innovation"
    COMMERCIALIZATION = "commercialization"
    MATURE = "mature"


class ActivityDefinition(BaseModel):
    """A concrete, checkable business activity within a macro theme.

    Mirrors MSCI's plain-language in-scope/out-of-scope framing so the
    boundary of the theme is explicit and auditable rather than implicit
    in a keyword list.
    """

    activity_id: str = Field(default_factory=lambda: new_id("act"))
    name: str
    in_scope_description: str = Field(
        description="Plain-language description of what activity counts as in-scope."
    )
    out_of_scope_description: str = Field(
        description="Plain-language description of adjacent activities that do NOT count, to stop scope creep."
    )
    seed_keywords: list[str] = Field(
        default_factory=list, description="Seed keywords/bigrams for evidence-chunk retrieval (Sautner et al. style)."
    )
    contextual_keywords: list[str] = []
    exclusion_keywords: list[str] = []
    contextual_window_words: int = 50
    core_sectors: list[str] = Field(
        default_factory=list,
        description=(
            "EXIOBASE sector names that make up this activity's core value-chain sectors, used for "
            "input-output-based indirect exposure scoring. Empty means the indirect-exposure tier is skipped "
            "for this activity. Populate via `arp theme classify-sectors` or supply by hand."
        ),
    )
    source_citation: Citation | None = Field(
        default=None,
        description="Verbatim, grounding-checked quote this activity was extracted from, when derived from an authority source.",
    )
    standards_mapping: ActivityStandardsMapping | None = Field(
        default=None,
        description="Cross-reference into NACE/NAICS/SIC/GICS, populated by `arp taxonomy map-standards`. None means mapping hasn't been run for this activity.",
    )
    tier: ActivityTier = Field(
        default=ActivityTier.CORE,
        description="core (the theme's own activities), enabling (supports core activities without being the "
        "theme itself), or critical_input (a scarce/bottleneck input core activities depend on).",
    )
    lifecycle_stage: LifecycleStage | None = Field(
        default=None, description="ideation/innovation/commercialization/mature; None means not yet classified."
    )
    criticality_flag: bool = Field(
        default=False,
        description="Set when this activity represents a scarce or geopolitically concentrated input whose "
        "importance a pure input-output linkage-strength ranking would understate (e.g. a USGS/IEA-flagged "
        "critical mineral). Populated by the criticality overlay, not by hand.",
    )
    contrast_statements: list[str] = Field(
        default_factory=list,
        description="Extra negative statements for the theme funnel's NLI step (next to out_of_scope_description), "
        "e.g. 'The company buys or operates electrolysers made by another company'.",
    )
    human_approved: bool = Field(
        default=False,
        description="Per-activity curation sign-off, distinct from the taxonomy-level Taxonomy.status/"
        "ratified_by -- lets a reviewer approve individual activities within an otherwise-draft taxonomy. "
        "Requires a source_citation and a substantive in_scope_description; see the validator below.",
    )
    value_chain_role: Literal["core", "upstream", "enabling"] = "core"
    criteria: list[ActivityCriterion] = Field(default_factory=list)
    citations: list[SourceCitation] = Field(default_factory=list)
    out_of_scope_citations: list[SourceCitation] = Field(default_factory=list)
    sector_codes: list[SectorCode] = Field(default_factory=list)

    @model_validator(mode="before")
    @classmethod
    def _reject_old_format(cls, data):
        if isinstance(data, dict) and "core_isic_codes" in data:
            raise ValueError(OLD_FORMAT_MESSAGE)
        return data

    @model_validator(mode="after")
    def _approved_activities_must_be_sourced(self) -> ActivityDefinition:
        """An activity marked human_approved is asserting 'a person checked
        this and it's traceable to a specific disclosed fact' -- so it must
        actually carry a source and a real rationale, not just a label.
        Unapproved (draft) activities are unaffected, since most activities
        start life as an LLM's freeform or industry-anchored draft with no
        source_citation yet.
        """
        if not self.human_approved:
            return self
        if self.source_citation is None or not self.source_citation.quote.strip():
            raise ValueError(
                f"Activity '{self.name}' cannot be human_approved without a source_citation carrying a real quote."
            )
        if len(self.in_scope_description.split()) < _MIN_APPROVED_RATIONALE_WORDS:
            raise ValueError(
                f"Activity '{self.name}' cannot be human_approved with an in_scope_description under "
                f"{_MIN_APPROVED_RATIONALE_WORDS} words -- that isn't a real rationale, just a label."
            )
        return self


class ThemeDefinition(BaseModel):
    theme_id: str = Field(default_factory=lambda: new_id("theme"))
    name: str
    description: str
    activities: list[ActivityDefinition] = Field(default_factory=list)
    kpis: list[FieldDefinition] = []
    scope: str = ""
    technologies: list[Technology] = Field(default_factory=list)
    definitions: list[Definition] = Field(default_factory=list)
    thresholds: list[Threshold] = Field(default_factory=list)
    checklist_report: dict[str, dict[str, Literal["found", "not_in_source"]]] = Field(default_factory=dict)
    created_at: str = Field(default_factory=now_iso)
    kind: Literal["activity", "risk"] = "activity"
    risk_terms: list[str] = Field(default_factory=list)


class RiskDisclosure(BaseModel):
    term: str
    quote: str
    doc_id: str
    page: int | None = None
    where: Literal["risk_section", "document"]


class RiskAssessment(BaseModel):
    company_id: str
    name: str
    label: Literal["exposed_disclosed", "exposed_undisclosed", "not_exposed", "not_assessed"]
    channels: list[str]
    disclosure: RiskDisclosure | None
    mitigation: Literal["stated", "none_stated"] | None
    mitigation_quotes: list[str] = Field(default_factory=list)


class ExposureEstimate(StrEnum):
    PURE_PLAY = "pure_play"          # activity is the company's primary business
    SIGNIFICANT = "significant"       # material but not primary revenue/strategic exposure
    MINOR = "minor"                   # mentioned, minor or emerging exposure
    NONE = "none"                     # no credible exposure found


class MatchVerdict(StrEnum):
    INCLUDE = "include"
    EXCLUDE = "exclude"
    UNCERTAIN = "uncertain"


class CompanyRole(StrEnum):
    """A company's structural role within a theme, derived deterministically
    (arp/research/company_role.py, no LLM call) from fields already computed
    elsewhere on CompanyMatch -- not a new judgment, a rules layer over
    existing ones."""

    PURE_PLAYER = "pure_player"    # the theme IS (or dominates) this company's business
    DIVERSIFIED = "diversified"    # meaningful, verdict=INCLUDE exposure, but not concentrated
    INNOVATOR = "innovator"        # R&D/momentum signal (Method C) present with little/no revenue exposure yet


class AgentOpinion(BaseModel):
    """Structured output of one side of the advocate/opposing debate."""

    stance: str
    rationale: str
    citations: list[Citation] = Field(default_factory=list)
    exposure_estimate: ExposureEstimate = ExposureEstimate.NONE


class FunnelRecord(BaseModel):
    """Why the theme funnel passed or screened out one company x activity pair (arp/research/funnel.py)."""

    passed: bool
    rerank_max: float | None = Field(description="Best cross-encoder score; None when the rerank service failed.")
    entail_positive: float
    entail_negatives: dict[str, float] = Field(default_factory=dict)
    best_passage: str
    best_doc_id: str
    passages_scored: int
    thresholds: dict[str, float]
    models: list[dict] = Field(default_factory=list)
    query: str = Field(default="", description="The embedding query built from the taxonomy version.")
    rerank_query: str = Field(default="", description="The embedding query plus the activity's schema field names.")
    positive: str = Field(default="", description="The positive statement that decided (see positives).")
    positives: list[str] = Field(default_factory=list)


class CompanyMatch(BaseModel):
    company_id: str
    ticker: str | None = None
    name: str
    activity_id: str
    activity_name: str
    verdict: MatchVerdict
    exposure_estimate: ExposureEstimate
    confidence: float = Field(ge=0.0, le=1.0)
    calibrated_confidence: float | None = Field(
        default=None, description="How often adjudicated calls at this raw confidence were right (calibration file); None without one."
    )
    advocate: AgentOpinion | None = Field(
        default=None, description="None when a hard revenue number (catalogue or extracted) resolved the match and the debate was skipped."
    )
    opposing: AgentOpinion | None = None
    adjudicator_rationale: str
    citations: list[Citation] = Field(default_factory=list, description="Adjudicator's final, grounding-checked citation set.")
    indirect_exposure: IndirectExposureResult | None = Field(
        default=None,
        description=(
            "Structural supply-chain exposure via input-output propagation, kept separate from exposure_estimate "
            "since it is a purely quantitative signal, not part of the Advocate/Opposing/Adjudicator judgment."
        ),
    )
    revenue_exposure: RevenueExposureResult | None = Field(
        default=None,
        description=(
            "Revenue/capex-based exposure resolved via the catalogue -> extraction -> qualitative-debate cascade "
            "(arp/research/revenue_exposure/). None when no revenue catalogue/mapping was supplied for this run."
        ),
    )
    rd_exposure: RDExposureResult | None = Field(
        default=None,
        description=(
            "R&D-spend-intensity + news-mention exposure (Method C, arp/research/rd_exposure/), computed only "
            "for pre-revenue/emerging activities (lifecycle_stage ideation/innovation) when the tier is enabled "
            "for this run. None otherwise -- kept separate from revenue_exposure/indirect_exposure, never "
            "blended into exposure_estimate."
        ),
    )
    arbitration: ArbitrationResult | None = Field(
        default=None,
        description=(
            "Weighted cross-method composite score (Step 4, arp/research/arbitration.py), combining whichever "
            "of exposure_estimate/revenue_exposure/indirect_exposure/rd_exposure were actually computed. An "
            "ADDITIONAL ranking signal -- never blended into or overwriting those fields. Always populated by "
            "match_graph.py (no opt-in flag; it's free, no LLM call)."
        ),
    )
    company_role: CompanyRole | None = Field(
        default=None,
        description=(
            "Pure-player/diversified/innovator tag (arp/research/company_role.py, deterministic, no LLM call). "
            "None for an excluded (verdict=EXCLUDE) match -- the tag only applies to companies actually in "
            "scope for this activity."
        ),
    )
    funnel: FunnelRecord | None = Field(default=None, description="Theme-funnel scores, when the funnel ran.")
    flagged_for_review: bool = False
    generated_at: str = Field(default_factory=now_iso)