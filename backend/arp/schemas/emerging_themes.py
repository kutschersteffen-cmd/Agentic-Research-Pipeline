from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, Field, field_validator

from arp.schemas.common import iso_dates, new_id, now_iso


class MentionSourceType(StrEnum):
    EDGAR_FTS = "edgar_fts"  # SEC EDGAR full-text search API (efts.sec.gov)
    GDELT = "gdelt"  # GDELT DOC 2.0 API
    REGULATORY_RSS = "regulatory_rss"  # Fed/ECB/BoE/FCA press releases + SEC rule releases


SOURCE_CATEGORY = {
    MentionSourceType.GDELT: "news",
    MentionSourceType.EDGAR_FTS: "filings",
    MentionSourceType.REGULATORY_RSS: "regulators",
}


class RawMention(BaseModel):
    """One raw hit from an Ingest-layer source -- a GDELT article, an EDGAR
    full-text-search filing excerpt, or a regulatory RSS item. Deliberately
    not a `SourceDocument`: these are short, ephemeral snippets fetched for
    discovery, not full disclosure documents that go through the Extraction
    Engine's chunking/document-store machinery.
    """

    mention_id: str = Field(default_factory=lambda: new_id("mention"))
    source_type: MentionSourceType
    title: str
    text: str = Field(description="Snippet/summary text -- headline+snippet, filing excerpt, or RSS summary.")
    url: str
    raw_entity_names: list[str] = Field(
        default_factory=list, description="Company/issuer names as reported by the source itself, if any (e.g. GDELT entity tags, an EDGAR filer name)."
    )
    published_at: str | None = Field(
        default=None,
        description="True publish time when the source reports one (EDGAR filing date, RSS pubDate); None when "
        "it doesn't (GDELT's seendate is closer to crawl time). Callers needing a bucket to sort into should use "
        "fetched_at and the run's own period cadence rather than assume this is always populated.",
    )
    published_at_is_estimated: bool = Field(
        default=False,
        description="True when `published_at` is either None or a source-reported timestamp that isn't a genuine "
        "publish time (e.g. GDELT's seendate). Roadmap P0's availability-timestamp discipline: an honest, "
        "queryable flag instead of a silent None a caller could mistake for 'not yet known' rather than 'this "
        "source structurally can't tell us'.",
    )
    fetched_at: str = Field(default_factory=now_iso)


class SignalSourceType(StrEnum):
    NEWS = "news"
    FILINGS = "filings"
    REGULATORS = "regulators"
    RESEARCH = "research"
    JOBS = "jobs"


SIGNAL_SOURCE_TYPE = {  # MentionSourceType -> SignalSourceType
    MentionSourceType.GDELT: SignalSourceType.NEWS,
    MentionSourceType.EDGAR_FTS: SignalSourceType.FILINGS,
    MentionSourceType.REGULATORY_RSS: SignalSourceType.REGULATORS,
}


class SignalItem(BaseModel):
    """One fetched item kept in the signal store (`signal_items`), deduplicated by `content_hash`."""

    content_hash: str
    source: MentionSourceType
    source_type: SignalSourceType
    title: str
    text: str
    url: str
    raw_entity_names: list[str]
    published_at: str | None
    published_at_is_estimated: bool
    item_at: str  # published_at if set, else first_seen_at
    first_seen_at: str
    last_seen_at: str


class ActionType(StrEnum):
    """Roadmap P3's action-evidence taxonomy: classifies whether a claim
    describes something a company actually *did* (talk vs. walk) rather
    than just a topic it was mentioned in connection with. Rolled up into
    a per-cluster action_score by synthesis.py::compute_action_score."""

    CAPEX = "capex"
    HIRING = "hiring"
    ORDERS = "orders"
    CAPACITY = "capacity"
    PARTNERSHIP = "partnership"
    OTHER = "other"


class MaterialityCategory(StrEnum):
    """The Discovery Blueprint's materiality signal (Section 4.1):
    'evidence linked to revenue, margin, cash flow, assets or risk' --
    narrower than ActionType, which only asks whether a company did
    something concrete. NONE means the claim doesn't state or imply a
    link to any specific financial-statement line item or risk category.
    Rolled up into a per-cluster materiality score by
    scoring.py::compute_materiality."""

    REVENUE = "revenue"
    MARGIN = "margin"
    CASH_FLOW = "cash_flow"
    ASSETS = "assets"
    RISK = "risk"
    NONE = "none"


class ContradictionType(StrEnum):
    """The Discovery Blueprint's contradiction signal (Section 4.1):
    'delays, cancellations, impairments or target withdrawals' -- explicit
    counter-evidence that a thesis's transmission mechanism may not be
    holding. Per the Blueprint's governance rules, contradiction evidence
    is never discarded once found (see EmergingThemeCandidate.
    contradiction_evidence) and a strong/persistent signal can move a
    candidate to CandidateStatus.DISCONFIRMED. NONE means the claim
    doesn't describe any of these. Rolled up into a per-cluster
    contradiction score by scoring.py::compute_contradiction."""

    DELAY = "delay"
    CANCELLATION = "cancellation"
    IMPAIRMENT = "impairment"
    TARGET_WITHDRAWAL = "target_withdrawal"
    NONE = "none"


class ExtractedTag(BaseModel):
    """One Extract-layer output: a short topic label plus a claim, both
    traceable to a verbatim, grounding-checked quote from the mention that
    produced them -- same discipline as `portfolio/news/classifier.py`,
    generalized beyond climate/ESG controversy screening.
    """

    tag_id: str = Field(default_factory=lambda: new_id("tag"))
    mention_id: str
    label: str = Field(description="Short 2-5 word topic label, e.g. 'solid-state battery commercialization'.")
    claim: str = Field(description="The specific factual claim this mention makes, in one sentence.")
    entity_names: list[str] = Field(default_factory=list, description="Company/issuer names the LLM identified in the claim.")
    action_type: ActionType = Field(
        default=ActionType.OTHER,
        description="What kind of corporate action this claim evidences, if any -- OTHER means the claim is "
        "about a topic without describing a concrete action (an opinion, a forecast, a routine mention).",
    )
    materiality_category: MaterialityCategory = Field(
        default=MaterialityCategory.NONE,
        description="What financial-statement line item or risk category this claim links to, if any -- NONE "
        "means no such link is stated or implied.",
    )
    contradiction_type: ContradictionType = Field(
        default=ContradictionType.NONE,
        description="What kind of negative/counter-evidence this claim describes, if any -- NONE means it "
        "doesn't describe a delay, cancellation, impairment, or target withdrawal.",
    )
    quote: str = Field(description="Verbatim excerpt from the mention's own text backing label+claim.")
    grounded: bool = Field(default=False, description="Set by grounding.is_grounded, never the LLM's self-report.")


class LineageTransition(StrEnum):
    BIRTH = "birth"  # no lineage edge back to the prior period -- always eligible to become a candidate (growing themes too: radar.py)
    GROWTH = "growth"  # continues a prior-period cluster, larger
    SPLIT = "split"  # a prior-period cluster fragmented into this one plus others
    MERGE = "merge"  # multiple prior-period clusters converged into this one
    DEATH = "death"  # a prior-period cluster with no successor this period (recorded for the history, not emitted as a candidate)


class TopicCluster(BaseModel):
    """One Detect-layer output for a single run/period: a group of
    `ExtractedTag`s judged to be about the same underlying topic by
    embedding similarity, stable across reseeded clustering reruns.
    """

    cluster_id: str = Field(default_factory=lambda: new_id("cluster"))
    period: str = Field(description="The run's period key (e.g. the run's ISO week), for lineage linking across runs.")
    representative_label: str = Field(description="Top c-TF-IDF term(s) for this cluster, used for labeling and lineage matching.")
    member_tag_ids: list[str] = Field(default_factory=list)
    member_labels: list[str] = Field(default_factory=list)
    company_ids: list[str] = Field(default_factory=list, description="Distinct companies resolved from this cluster's member mentions.")
    mention_count: int = 0
    source_types: list[MentionSourceType] = Field(default_factory=list)
    source_counts: dict[str, int] = Field(default_factory=dict, description="Mentions per source category (news, filings, regulators, research, jobs); {} for clusters saved before it existed.")
    centroid: list[float] = Field(default_factory=list, description="Mean embedding vector of member tags, for lineage/centroid-similarity linking.")
    stability_score: float = Field(default=0.0, ge=0.0, le=1.0, description="Fraction of reseeded clustering reruns in which this cluster's membership held together -- the pre-LLM stability gate (clustering.py), distinct from novelty below.")

    # Discovery-scoring depth (roadmap P2) -- named, inspectable metrics per
    # the Emerging Theme Discovery Blueprint's Section 4.1, computed by
    # arp/emerging_themes/scoring.py once lineage classification has run.
    # Defaults are the "no history available yet" values a first-ever scan
    # produces, not placeholders.
    velocity: float = Field(
        default=1.0,
        description="A real growth ratio (this period's mention_count / the linked prior cluster's) for "
        "GROWTH/SPLIT/MERGE clusters; for a BIRTH (no prior self to compare against) this period's mention_count "
        "relative to the average cluster size across recent baseline periods instead -- a 'how much of an outlier "
        "in scale' measure, not a same-entity rate. See scoring.py::compute_velocity.",
    )
    breadth: float = Field(
        default=0.0, ge=0.0, le=1.0,
        description="Distinct companies in this cluster as a share of the universe scanned this run.",
    )
    persistence: int = Field(
        default=0,
        description="Length of the unbroken GROWTH chain ending at this cluster, walked back through saved "
        "lineage history. Always 0 for a BIRTH (or a SPLIT/MERGE, which breaks the chain by convention) -- a "
        "candidate has not yet persisted by definition of being new; this grows in later periods if the same "
        "cluster continues.",
    )
    novelty: float = Field(
        default=1.0, ge=0.0, le=1.0,
        description="1 minus the highest centroid similarity to any prior-period cluster (the Blueprint's own "
        "definition), maximal (1.0) when there is no prior period to compare against at all.",
    )
    materiality: float = Field(
        default=0.0, ge=0.0, le=1.0,
        description="Share of this cluster's member tags whose materiality_category is not NONE -- see "
        "scoring.py::compute_materiality. Scored and displayed like the metrics above, not a promotion gate.",
    )
    contradiction: float = Field(
        default=0.0, ge=0.0, le=1.0,
        description="Share of this cluster's member tags whose contradiction_type is not NONE -- see "
        "scoring.py::compute_contradiction. Never used to silently drop a candidate; see "
        "EmergingThemeCandidate.contradiction_evidence for the governance rule this exists to serve.",
    )


class LineageEvent(BaseModel):
    cluster_id: str
    period: str
    transition: LineageTransition
    prior_cluster_ids: list[str] = Field(default_factory=list, description="Empty for BIRTH and (trivially) DEATH.")
    overlap_score: float = Field(default=0.0, description="Member-overlap/centroid-similarity score driving the classification.")


class MentionCitation(BaseModel):
    """A corroborating-source citation for an EmergingThemeCandidate --
    lighter than `schemas/common.py::Citation` deliberately: that type is
    bound to a `SourceDocument` resolved through the document store's
    grounding.ground_citations, which these ephemeral, non-stored mentions
    never go through. Grounding here is the same `grounding.is_grounded`
    check, just applied directly against the mention's own text.
    """

    mention_id: str
    source_type: MentionSourceType
    url: str
    quote: str
    grounded: bool = False


class CandidateStatus(StrEnum):
    CANDIDATE = "candidate"
    UNDER_REVIEW = "under_review"
    PROMOTED = "promoted"
    REJECTED = "rejected"
    DISCONFIRMED = "disconfirmed"  # material contradiction evidence invalidates the transmission mechanism -- distinct from REJECTED (analyst judged it uninteresting/not real); see pipeline.py::disconfirm_candidate


class CompanyActionEvidence(BaseModel):
    """Roadmap P3's structured-financials cross-check: one company's SEC
    XBRL-disclosed CapEx/R&D year-over-year movement, attached to a
    candidate as supporting evidence -- not a promotion gate, since most
    companies in a universe (non-US filers, thin disclosers) will
    legitimately have no XBRL data at all. See
    emerging_themes/action_evidence.py::check_company_action_evidence.
    """

    company_id: str
    cik: str
    capex_pct_change: float | None = Field(default=None, description="None if CapEx wasn't disclosed in both of the two most recent annual filings.")
    rnd_pct_change: float | None = Field(default=None, description="None if R&D wasn't disclosed in both of the two most recent annual filings.")
    as_of: str = Field(default_factory=now_iso)


class CompanyRole(StrEnum):
    """Roadmap G4's company-role taxonomy (Discovery Blueprint Section 5.3):
    how a company relates to a candidate theme, distinct from whether it
    is merely mentioned alongside it. Classified per company by
    company_role.py::classify_company_role."""

    BENEFICIARY = "beneficiary"
    ENABLER = "enabler"
    ADOPTER = "adopter"
    TRANSITION_CANDIDATE = "transition_candidate"
    BOTTLENECK_OWNER = "bottleneck_owner"
    NEGATIVELY_EXPOSED = "negatively_exposed"
    AMBIGUOUS = "ambiguous"


class CompanyExposure(BaseModel):
    """Roadmap G4's pre-promotion, Tool-0-native exposure signals for one
    company in a candidate -- cheap and computed on every candidate to
    help an analyst decide whether it's worth promoting at all.
    Deliberately does not carry Revenue/Capex/Purity/Demand/Enablement
    fields: those five of the Blueprint's nine exposure dimensions are
    already covered by Tool 1's existing, tested engines
    (`research/revenue_exposure/`, `research/indirect_exposure/`), reached
    by re-running the theme-run pipeline (`POST /api/theme/runs`) against
    the taxonomy a candidate is promoted into -- see the roadmap plan for
    why duplicating that engine here isn't worth it. Innovation (the
    ninth dimension) has no field here at all: it requires patent/
    citation ingestion this codebase doesn't have yet.
    """

    company_id: str
    role: CompanyRole
    role_rationale: str = Field(description="Grounded one-sentence explanation referencing this company's own evidence.")
    risk: float = Field(default=0.0, ge=0.0, le=1.0, description="Share of this company's own tags whose materiality_category is RISK. See company_exposure.py::compute_company_risk.")
    momentum: float = Field(default=1.0, description="This candidate's cluster velocity, attributed to every member company alike -- see scoring.py::compute_velocity.")
    evidence_quality: float = Field(
        default=0.0, ge=0.0, le=1.0,
        description="This company's own independent-source count normalized against emerging_themes_min_independent_sources -- "
        "not 'share grounded', since every surviving ExtractedTag is already grounded by construction. See "
        "company_exposure.py::compute_company_evidence_quality.",
    )
    as_of: str = Field(default_factory=now_iso)


class BriefQuoteEvidence(BaseModel):
    """A `quote` or `counter` item of a context brief's evidence pool."""

    evidence_id: str
    kind: Literal["quote", "counter"]
    mention_id: str
    source_type: MentionSourceType
    title: str
    url: str
    published_at: str | None = None
    quote: str
    action_type: ActionType
    company_ids: list[str] = Field(default_factory=list)


class BriefFinancialsEvidence(BaseModel):
    """A `financials` item of a context brief's evidence pool: one SEC CapEx/R&D cross-check."""

    evidence_id: str
    kind: Literal["financials"] = "financials"
    company_id: str
    capex_pct_change: float | None = None
    rnd_pct_change: float | None = None


BriefEvidence = Annotated[BriefQuoteEvidence | BriefFinancialsEvidence, Field(discriminator="kind")]


class BriefFacts(BaseModel):
    first_seen: str | None = None
    last_seen: str | None = None
    independent_sources: int
    company_count: int
    velocity: float
    breadth: float
    persistence: int
    novelty: float
    materiality: float
    contradiction: float
    action_counts: dict[str, int]


class BriefCompany(BaseModel):
    company_id: str
    name: str
    isic_division: str | None = None


class BriefStatement(BaseModel):
    text: str
    evidence_ids: list[str] = Field(default_factory=list)


class BriefSector(BaseModel):
    isic_division: str
    label: str
    company_ids: list[str]
    evidence_ids: list[str]


class CompanyActivity(BaseModel):
    company_id: str
    activity: str
    evidence_ids: list[str] = Field(default_factory=list)


class ActivityGroup(BaseModel):
    activity: str
    company_ids: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)


class BriefActivities(BaseModel):
    by_company: list[CompanyActivity] = Field(default_factory=list)
    groups: list[ActivityGroup] = Field(default_factory=list)
    unclassified_company_ids: list[str] = Field(default_factory=list)


class ContextBrief(BaseModel):
    """Step 1's context brief (spec theme-context-brief): why now, early evidence, affected sectors.
    Facts, evidence and sectors are computed in code; the sentences and activities come from one model
    call and keep only what cites the candidate's own evidence. See emerging_themes/context_brief.py."""

    status: Literal["written", "failed"]
    error: str | None = None
    written_at: str = Field(default_factory=now_iso)
    facts: BriefFacts
    evidence: list[BriefEvidence]
    companies: list[BriefCompany]
    why_now: list[BriefStatement] = Field(default_factory=list)
    early_evidence: list[BriefStatement] = Field(default_factory=list)
    sectors: list[BriefSector]
    activities: BriefActivities
    dropped_statements: int = 0


class EmergingThemeCandidate(BaseModel):
    """The Output-layer schema -- the fixed handoff contract into Tool 1
    (the Thematic Universe Builder), field-for-field per the source
    development plan's Section "A fixed schema is the handoff contract
    with Tool 1"."""

    theme_id: str = Field(default_factory=lambda: new_id("emergtheme"))
    theme_name: str
    description: str = ""
    first_detected_date: str = Field(description="Scan date of the cluster this candidate was synthesized from (a BIRTH, or a growing theme's cluster).")
    signal_velocity: float = Field(description="Copied from TopicCluster.velocity -- see scoring.py::compute_velocity for what this ratio means.")
    breadth: float = Field(default=0.0, ge=0.0, le=1.0, description="Copied from TopicCluster.breadth.")
    persistence: int = Field(default=0, description="Copied from TopicCluster.persistence -- always 0 at first promotion; see TopicCluster's docstring.")
    novelty: float = Field(default=1.0, ge=0.0, le=1.0, description="Copied from TopicCluster.novelty.")
    corroborating_sources: list[MentionCitation] = Field(default_factory=list)
    candidate_sectors_companies: list[str] = Field(default_factory=list, description="Resolved company_ids, for analyst orientation -- not a substitute for Tool 1's universe construction.")
    rationale: str = Field(default="", description="Grounded narrative explanation, source-linked.")
    economic_rationale: str = Field(
        default="", description="Why this pattern would move markets, not just that mention volume is rising -- required, not optional, per the source plan's Safeguards section."
    )
    confidence_score: float = Field(
        default=0.0, ge=0.0, le=1.0,
        description="Equal to novelty (see above) -- kept as a separate field for backward compatibility with "
        "UI/CLI surfaces expecting a generic confidence score. Superseded by a real Bayesian "
        "(Isolation-Forest-prior, Beta-Bernoulli-updated) posterior in a later phase -- see the roadmap.",
    )
    action_score: float = Field(
        default=0.0, ge=0.0, le=1.0,
        description="Share of this cluster's member tags classified with a real ActionType (not OTHER) -- the "
        "roadmap P3 hard gate distinguishing measurable corporate action ('walk') from mere mention volume "
        "('talk'). See synthesis.py::compute_action_score.",
    )
    xbrl_corroboration: list[CompanyActionEvidence] = Field(
        default_factory=list,
        description="SEC XBRL-disclosed CapEx/R&D movement for this candidate's companies, where resolvable -- "
        "supporting evidence shown to the analyst, not a hard gate (see CompanyActionEvidence's docstring for why).",
    )
    materiality: float = Field(default=0.0, ge=0.0, le=1.0, description="Copied from TopicCluster.materiality.")
    contradiction: float = Field(default=0.0, ge=0.0, le=1.0, description="Copied from TopicCluster.contradiction.")
    contradiction_evidence: list[MentionCitation] = Field(
        default_factory=list,
        description="Grounded quotes backing this candidate's contradiction score (delays, cancellations, "
        "impairments, target withdrawals). Always populated and always shown regardless of status -- per the "
        "Blueprint's governance rule that negative/contradictory evidence is retained, never hidden once a "
        "candidate is promoted.",
    )
    company_exposure: list[CompanyExposure] = Field(
        default_factory=list,
        description="Roadmap G4: per-company role + Risk/Momentum/Evidence-quality signals, computed pre-promotion. "
        "See CompanyExposure's docstring for why Revenue/Capex/Purity/Demand/Enablement/Innovation aren't here.",
    )
    context_brief: ContextBrief | None = Field(default=None, description="None for candidates written before briefs existed.")
    status: CandidateStatus = CandidateStatus.CANDIDATE
    promoted_to_taxonomy_id: str | None = None
    promoted_to_taxonomy_version: int | None = None
    decision_reason: str | None = Field(default=None, description="The analyst's reason for the promote/reject decision -- required at decision time, see pipeline.py.")
    cluster_id: str
    run_id: str
    created_at: str = Field(default_factory=now_iso)


class RadarCandidateRef(BaseModel):
    run_id: str
    theme_id: str


class RadarHistoryEntry(BaseModel):
    period: str
    mention_count: int
    share: float
    burst: float


class RadarTheme(BaseModel):
    """One theme on the Theme Radar (spec theme-radar-screen); built by emerging_themes/radar.py::build_radar."""

    radar_id: str
    label: str
    flag: Literal["accelerating", "rising", "new", "steady", "cooling"]
    burst: float
    share: float
    baseline_share: float
    first_period: str
    last_period: str
    status: Literal["none", "candidate", "under_review", "promoted", "rejected", "disconfirmed"]
    candidate: RadarCandidateRef | None
    source_mix: dict[str, int]
    company_count: int
    labels: list[str]
    history: list[RadarHistoryEntry]


class RadarResponse(BaseModel):
    periods: list[str]
    themes: list[RadarTheme]
    companies: list[dict] = Field(default_factory=list)


class EmergingThemesScheduleConfig(BaseModel):
    """Mirrors `schemas/discovery.py::DiscoveryScheduleConfig`."""

    enabled: bool = False
    interval_hours: float = 168.0
    universe_path: str | None = None
    last_run_id: str | None = None
    next_run_at: str | None = None
    calendar_dates: list[str] = Field(default_factory=list)  # ISO dates; non-empty or a rule switches to calendar mode
    calendar_rule: Literal["month_end", "quarter_end"] | None = None
    last_calendar_fire: str | None = None

    _iso_dates = field_validator("calendar_dates")(iso_dates)
