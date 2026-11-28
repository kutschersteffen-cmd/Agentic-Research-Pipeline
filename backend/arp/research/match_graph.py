from __future__ import annotations

import asyncio
import json
import logging
from typing import TypedDict

from langgraph.graph import END, StateGraph

from arp.config import Settings
from arp.extraction.field_graph import field_evidence
from arp.grounding import _page_for_offset, ground_citations
from arp.llm.base import LLMClient, LLMUsage
from arp.research.arbitration import compute_arbitration
from arp.research.company_role import derive_company_role
from arp.research.funnel import FunnelQuery, score_pair
from arp.research.indirect_exposure.exposure import compute_indirect_exposure
from arp.research.indirect_exposure.leontief import LeontiefModel
from arp.research.matcher_agents import run_adjudicator, run_advocate, run_opposing
from arp.research.rd_exposure.resolver import RDResolverContext, resolve_company_activity_rd_exposure
from arp.research.revenue_exposure.resolver import RevenueResolverContext, band_exposure, resolve_company_activity_exposure
from arp.research.value_chain.links import company_nace
from arp.schemas.common import CompanyRef, DocumentChunk, SourceDocument
from arp.schemas.datapoints import FieldDataType, FieldDefinition
from arp.schemas.exposure import IndirectExposureResult
from arp.schemas.rd_exposure import RDExposureResult
from arp.schemas.revenue_exposure import RevenueExposureResult
from arp.schemas.thematic import (
    ActivityDefinition,
    AgentOpinion,
    CompanyMatch,
    EvidenceRef,
    ExposureEstimate,
    FunnelRecord,
    MatchVerdict,
)
from arp.walkthrough import trace

logger = logging.getLogger(__name__)


def _no_evidence_opinion() -> AgentOpinion:
    return AgentOpinion(
        stance="No evidence found",
        rationale="No document chunks matched this activity's seed keywords in the available disclosures.",
        citations=[],
        exposure_estimate=ExposureEstimate.NONE,
    )


class MatchState(TypedDict):
    """State threaded through one (company, activity) pair's matching
    graph. `usages` accumulates every LLM call's usage across whichever
    branch actually runs; `match` is the only required output."""

    company: CompanyRef
    activity: ActivityDefinition
    documents: list[SourceDocument]
    documents_by_id: dict[str, SourceDocument]
    llm: LLMClient
    verifier_llm: LLMClient | None
    settings: Settings
    indirect_model: LeontiefModel | None
    revenue_resolver: RevenueResolverContext | None
    rd_resolver: RDResolverContext | None
    company_isic: str | None
    indirect: IndirectExposureResult | None
    revenue_exposure: RevenueExposureResult | None
    rd_exposure: RDExposureResult | None
    evidence: list[DocumentChunk]
    evidence_explain: dict
    funnel_thresholds: dict[str, float] | None
    funnel_query: FunnelQuery | None
    funnel: FunnelRecord | None
    advocate: AgentOpinion | None
    opposing: AgentOpinion | None
    usages: list[LLMUsage]
    match: CompanyMatch | None


async def _compute_indirect(state: MatchState) -> dict:
    indirect_model = state["indirect_model"]
    company_isic = state["company_isic"]
    activity = state["activity"]
    indirect = None
    nace = company_nace(state["company"])
    if indirect_model is not None and (company_isic or nace) and activity.core_isic_codes:
        indirect = compute_indirect_exposure(
            state["company"].company_id, company_isic or "", indirect_model, set(activity.core_isic_codes), indirect_model.edition_label,
            country=state["company"].country, nace=nace,
        )
    return {"indirect": indirect}


async def _resolve_revenue(state: MatchState) -> dict:
    revenue_resolver = state["revenue_resolver"]
    if revenue_resolver is None:
        return {"revenue_exposure": None}
    revenue_exposure, usage = await resolve_company_activity_exposure(
        state["company"],
        state["activity"],
        state["company_isic"],
        documents=state["documents"],
        ctx=revenue_resolver,
        llm=state["llm"],
        verifier_llm=state["verifier_llm"],
    )
    return {"revenue_exposure": revenue_exposure, "usages": state["usages"] + [usage]}


async def _resolve_rd(state: MatchState) -> dict:
    rd_resolver = state["rd_resolver"]
    if rd_resolver is None:
        return {"rd_exposure": None}
    rd_exposure, usage = await resolve_company_activity_rd_exposure(
        state["company"],
        state["activity"],
        state["company_isic"],
        documents=state["documents"],
        ctx=rd_resolver,
        llm=state["llm"],
    )
    return {"rd_exposure": rd_exposure, "usages": state["usages"] + [usage]}


def _route_after_revenue(state: MatchState) -> str:
    revenue_exposure = state["revenue_exposure"]
    if revenue_exposure is not None and revenue_exposure.revenue.value_pct is not None:
        # Path 1 (catalogue) or path 2 (extraction) resolved a hard
        # number -- the qualitative debate (path 3) is skipped entirely,
        # both for cost and because a real disclosed/extracted figure
        # shouldn't be second-guessed by a categorical LLM judgment over
        # the same question.
        return "finalize_from_revenue"
    return "gather_evidence"


async def _finalize_from_revenue(state: MatchState) -> dict:
    company, activity, settings = state["company"], state["activity"], state["settings"]
    indirect, revenue_exposure = state["indirect"], state["revenue_exposure"]
    revenue = revenue_exposure.revenue
    banded = band_exposure(revenue.value_pct, settings)
    verdict = MatchVerdict.EXCLUDE if banded == ExposureEstimate.NONE else MatchVerdict.INCLUDE
    source_desc = "structured revenue catalogue" if revenue.source == "catalogue" else "an extracted, grounded disclosure figure"
    rationale = f"Resolved via {source_desc}: {revenue.value_pct:.1%} of revenue attributed to this activity. {revenue.notes}".strip()
    citations = [revenue.citation] if revenue.citation else []
    ungrounded = revenue.citation is not None and not revenue.citation.grounded
    flagged = revenue.source == "extracted" and (revenue.confidence < settings.confidence_review_threshold or ungrounded)
    arbitration = compute_arbitration(
        # exposure_estimate here IS band_exposure(revenue.value_pct) -- don't double-count the same fact.
        qualitative_estimate=None,
        revenue_exposure=revenue_exposure,
        indirect_exposure=indirect,
        rd_exposure=state["rd_exposure"],
        settings=settings,
    )
    company_role = derive_company_role(
        verdict=verdict, exposure_estimate=banded, revenue_exposure=revenue_exposure, rd_exposure=state["rd_exposure"], settings=settings
    )
    match = CompanyMatch(
        company_id=company.company_id,
        ticker=company.ticker,
        name=company.name,
        activity_id=activity.activity_id,
        activity_name=activity.name,
        verdict=verdict,
        exposure_estimate=banded,
        confidence=revenue.confidence,
        adjudicator_rationale=rationale,
        citations=citations,
        indirect_exposure=indirect,
        revenue_exposure=revenue_exposure,
        rd_exposure=state["rd_exposure"],
        arbitration=arbitration,
        company_role=company_role,
        flagged_for_review=flagged or arbitration.methods_disagree or arbitration.mid_band,
    )
    return {"match": match}


async def _gather_evidence(state: MatchState) -> dict:
    # Chunking and ranking are CPU-bound and wait on the embedding lock: on the event loop they froze the whole API.
    evidence, explain = await asyncio.to_thread(_select_evidence, state)
    return {"evidence": evidence, "evidence_explain": explain}


def _select_evidence(state: MatchState) -> tuple[list[DocumentChunk], dict]:
    activity = state["activity"]
    # With the funnel on, its wider keyword list (schema fields, stage words) chooses the evidence (spec amendment B).
    keywords = state["funnel_query"].keywords if state["funnel_query"] else activity.seed_keywords
    field = FieldDefinition(
        name=activity.name, description=activity.in_scope_description, data_type=FieldDataType.STRING,
        extraction_instructions="", seed_keywords=keywords,
    )
    explain: dict = {}
    return field_evidence(field, state["documents"], state["settings"], explain=explain), explain


def _evidence_refs(state: MatchState) -> list[EvidenceRef]:
    scores = state["evidence_explain"].get("scores", {})
    ranks = state["evidence_explain"].get("ranks", {})
    return [
        EvidenceRef(
            **trace.passage(c, scores.get(c.chunk_id, {})), chunk_id=c.chunk_id, rank=i,
            page=_page_for_offset(state["documents_by_id"][c.doc_id].page_breaks, c.char_start),
            ranks=ranks.get(c.chunk_id, {}),
        )
        for i, c in enumerate(state["evidence"], start=1)
    ]


def _route_after_evidence(state: MatchState) -> str:
    if not state["evidence"]:
        return "finalize_no_evidence"
    return "run_advocate" if state["funnel_thresholds"] is None else "funnel"


def _funnel_content_store(settings: Settings):
    """The chunk-embeddings store the funnel reads precomputed vectors from (None without Postgres)."""
    if not settings.postgres_dsn:
        return None
    from arp.retrieval.content_store_factory import build_hybrid_content_store

    return build_hybrid_content_store(settings)


async def _funnel(state: MatchState) -> dict:
    try:
        record = await asyncio.to_thread(  # sync model inference must not block the batch runner's event loop
            score_pair, state["documents"], state["activity"], state["funnel_thresholds"],
            _funnel_content_store(state["settings"]), state["funnel_query"],
        )
    except Exception as exc:  # a model failure never ends the match: the pair goes to the debate
        logger.warning("Funnel could not run for %s / %s: %s; sent to the debate.",
                       state["company"].company_id, state["activity"].activity_id, exc)
        return {"funnel": None}
    return {"funnel": record}


def _route_after_funnel(state: MatchState) -> str:
    return "run_advocate" if state["funnel"] is None or state["funnel"].passed else "finalize_screened_out"


async def _finalize_screened_out(state: MatchState) -> dict:
    match = (await _finalize_no_evidence(state))["match"]
    return {"match": match.model_copy(update={
        "adjudicator_rationale": "screened out by funnel", "advocate": None, "opposing": None, "funnel": state["funnel"],
        "evidence_status": "selected", "evidence": _evidence_refs(state),
    })}


async def _finalize_no_evidence(state: MatchState) -> dict:
    company, activity, settings = state["company"], state["activity"], state["settings"]
    indirect, revenue_exposure = state["indirect"], state["revenue_exposure"]
    structural_flag = bool(
        indirect
        and max(indirect.upstream_exposure, indirect.downstream_exposure) >= settings.indirect_exposure_review_threshold
    )
    # No document at all (a filer the sources don't cover, a blocked search) is "not assessed", not a confident "no".
    undocumented = not state["documents"]
    rationale = (
        "No documents were found for this company, so this activity could not be assessed." if undocumented
        else "No evidence of this activity was found in the available documents."
    )
    if structural_flag:
        rationale += (
            " However, input-output propagation shows structural exposure to this activity's core "
            "sectors above the review threshold -- routed for a second look rather than excluded outright."
        )
    arbitration = compute_arbitration(
        qualitative_estimate=ExposureEstimate.NONE,
        revenue_exposure=revenue_exposure,
        indirect_exposure=indirect,
        rd_exposure=state["rd_exposure"],
        settings=settings,
    )
    match = CompanyMatch(
        company_id=company.company_id,
        ticker=company.ticker,
        name=company.name,
        activity_id=activity.activity_id,
        activity_name=activity.name,
        verdict=MatchVerdict.UNCERTAIN if undocumented else MatchVerdict.EXCLUDE,
        exposure_estimate=ExposureEstimate.NONE,
        confidence=0.0 if undocumented else 0.5 if structural_flag else 1.0,
        advocate=_no_evidence_opinion(),
        opposing=_no_evidence_opinion(),
        adjudicator_rationale=rationale,
        citations=[],
        indirect_exposure=indirect,
        revenue_exposure=revenue_exposure,
        rd_exposure=state["rd_exposure"],
        arbitration=arbitration,
        flagged_for_review=undocumented or structural_flag or arbitration.methods_disagree or arbitration.mid_band,
        evidence_status="no_documents" if undocumented else "no_matching_chunks",
    )
    return {"match": match}


async def _run_advocate_node(state: MatchState) -> dict:
    advocate, usage = await run_advocate(state["company"].name, state["activity"], state["evidence"], state["llm"])
    return {"advocate": advocate, "usages": state["usages"] + [usage]}


async def _run_opposing_node(state: MatchState) -> dict:
    opposing, usage = await run_opposing(
        state["company"].name, state["activity"], state["evidence"], state["advocate"], state["llm"]
    )
    return {"opposing": opposing, "usages": state["usages"] + [usage]}


def _calibrated_confidence(settings: Settings, confidence: float) -> float | None:
    """The calibration file's rate for the bin of this raw confidence (spec theme-precision-scorecard, slice 2)."""
    path = settings.confidence_calibration_path or settings.scorecards_dir / "confidence_calibration.json"
    if not path.exists():
        return None
    try:
        bins = json.loads(path.read_text())["bins"]
        return next(b for b in bins if confidence >= b["low"])["rate"]
    except (OSError, ValueError, KeyError, TypeError, StopIteration):
        logger.warning("Confidence calibration file %s is unreadable; raw confidence kept.", path)
        return None


async def _run_adjudicator_node(state: MatchState) -> dict:
    adjudication, usage = await run_adjudicator(
        state["company"].name, state["activity"], state["evidence"], state["advocate"], state["opposing"], state["llm"]
    )
    settings = state["settings"]
    calibrated = _calibrated_confidence(settings, adjudication.confidence)
    passages = {c.chunk_id: c for c in state["evidence"]}
    threshold = settings.grounding_fuzzy_threshold
    grounded_citations = ground_citations(adjudication.citations, state["documents_by_id"], threshold, passages=passages)
    advocate, opposing = state["advocate"], state["opposing"]
    advocate = advocate.model_copy(update={"citations": ground_citations(advocate.citations, state["documents_by_id"], threshold, passages=passages)})
    opposing = opposing.model_copy(update={"citations": ground_citations(opposing.citations, state["documents_by_id"], threshold, passages=passages)})
    all_grounded = all(c.grounded for c in grounded_citations) if grounded_citations else False
    flagged = (
        adjudication.verdict == MatchVerdict.UNCERTAIN
        or (adjudication.confidence if calibrated is None else calibrated) < settings.confidence_review_threshold
        or (adjudication.verdict == MatchVerdict.INCLUDE and not all_grounded)
    )
    company, activity = state["company"], state["activity"]
    arbitration = compute_arbitration(
        qualitative_estimate=adjudication.exposure_estimate,
        revenue_exposure=state["revenue_exposure"],
        indirect_exposure=state["indirect"],
        rd_exposure=state["rd_exposure"],
        settings=settings,
    )
    company_role = derive_company_role(
        verdict=adjudication.verdict, exposure_estimate=adjudication.exposure_estimate,
        revenue_exposure=state["revenue_exposure"], rd_exposure=state["rd_exposure"], settings=settings,
    )
    match = CompanyMatch(
        company_id=company.company_id,
        ticker=company.ticker,
        name=company.name,
        activity_id=activity.activity_id,
        activity_name=activity.name,
        verdict=adjudication.verdict,
        exposure_estimate=adjudication.exposure_estimate,
        confidence=adjudication.confidence,
        calibrated_confidence=calibrated,
        advocate=advocate,
        opposing=opposing,
        adjudicator_rationale=adjudication.adjudicator_rationale,
        citations=grounded_citations,
        indirect_exposure=state["indirect"],
        revenue_exposure=state["revenue_exposure"],
        rd_exposure=state["rd_exposure"],
        arbitration=arbitration,
        company_role=company_role,
        flagged_for_review=flagged or arbitration.methods_disagree or arbitration.mid_band,
        funnel=state["funnel"],
        evidence_status="selected",
        evidence=_evidence_refs(state),
    )
    return {"match": match, "usages": state["usages"] + [usage]}


def _build_graph():
    graph = StateGraph(MatchState)
    graph.add_node("compute_indirect", _compute_indirect)
    graph.add_node("resolve_revenue", _resolve_revenue)
    graph.add_node("resolve_rd", _resolve_rd)
    graph.add_node("finalize_from_revenue", _finalize_from_revenue)
    graph.add_node("gather_evidence", _gather_evidence)
    graph.add_node("finalize_no_evidence", _finalize_no_evidence)
    graph.add_node("funnel", _funnel)
    graph.add_node("finalize_screened_out", _finalize_screened_out)
    graph.add_node("run_advocate", _run_advocate_node)
    graph.add_node("run_opposing", _run_opposing_node)
    graph.add_node("run_adjudicator", _run_adjudicator_node)

    graph.set_entry_point("compute_indirect")
    graph.add_edge("compute_indirect", "resolve_revenue")
    graph.add_edge("resolve_revenue", "resolve_rd")
    graph.add_conditional_edges(
        "resolve_rd", _route_after_revenue, {"finalize_from_revenue": "finalize_from_revenue", "gather_evidence": "gather_evidence"}
    )
    graph.add_edge("finalize_from_revenue", END)
    graph.add_conditional_edges(
        "gather_evidence", _route_after_evidence,
        {"run_advocate": "run_advocate", "finalize_no_evidence": "finalize_no_evidence", "funnel": "funnel"},
    )
    graph.add_edge("finalize_no_evidence", END)
    graph.add_conditional_edges(
        "funnel", _route_after_funnel, {"run_advocate": "run_advocate", "finalize_screened_out": "finalize_screened_out"}
    )
    graph.add_edge("finalize_screened_out", END)
    graph.add_edge("run_advocate", "run_opposing")
    graph.add_edge("run_opposing", "run_adjudicator")
    graph.add_edge("run_adjudicator", END)
    return graph.compile()


# Compiled once at import time and reused across every (company, activity)
# invocation -- construction is not free, and this graph is invoked at
# companies x activities scale per run.
_COMPILED_GRAPH = _build_graph()


async def match_company_activity(
    company: CompanyRef,
    activity: ActivityDefinition,
    *,
    documents: list[SourceDocument],
    documents_by_id: dict[str, SourceDocument],
    llm: LLMClient,
    verifier_llm: LLMClient | None = None,
    settings: Settings,
    indirect_model: LeontiefModel | None = None,
    revenue_resolver: RevenueResolverContext | None = None,
    rd_resolver: RDResolverContext | None = None,
    company_isic: str | None = None,
    funnel_thresholds: dict[str, float] | None = None,
    funnel_query: FunnelQuery | None = None,
) -> tuple[CompanyMatch, list[LLMUsage]]:
    """Runs the full per-(company, activity) matching decision as a
    LangGraph graph: the zero-LLM indirect-exposure computation, the
    revenue-exposure resolver's catalogue/extraction cascade, the R&D/news
    resolver (Method C -- only actually does anything for a pre-revenue/
    emerging activity when rd_resolver is supplied), and -- only if
    revenue resolution didn't short-circuit with a hard number or the
    evidence set is empty -- the Advocate/Opposing/Adjudicator debate,
    followed by the programmatic grounding check. rd_exposure never
    short-circuits the debate the way a resolved revenue number does --
    it's a supplementary signal, always attached to the final match
    regardless of which branch produced it. With `funnel_thresholds` set
    (the theme funnel is on), a pair with evidence is scored by
    arp/research/funnel.py first and only goes to the debate if it passes.
    Returns the final CompanyMatch
    plus every LLMUsage collected along the way.
    """
    initial: MatchState = {
        "company": company,
        "activity": activity,
        "documents": documents,
        "documents_by_id": documents_by_id,
        "llm": llm,
        "verifier_llm": verifier_llm or llm,
        "settings": settings,
        "indirect_model": indirect_model,
        "revenue_resolver": revenue_resolver,
        "rd_resolver": rd_resolver,
        "company_isic": company_isic,
        "indirect": None,
        "revenue_exposure": None,
        "rd_exposure": None,
        "evidence": [],
        "evidence_explain": {},
        "funnel_thresholds": funnel_thresholds,
        "funnel_query": funnel_query,
        "funnel": None,
        "advocate": None,
        "opposing": None,
        "usages": [],
        "match": None,
    }
    final_state = await _COMPILED_GRAPH.ainvoke(initial)
    return final_state["match"], final_state["usages"]
