from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from arp.api.auth import Principal, current_user
from arp.api.deps import (
    get_emerging_themes_scheduler,
    get_llm_client,
    get_run_store,
    get_signal_store,
    get_taxonomy_store,
    get_topic_store,
    get_xbrl_source,
    settings_dep,
)
from arp.api.run_scheduling import keep_task
from arp.api.saved_universe import check_schedule_universe, load_saved_universe
from arp.config import Settings
from arp.emerging_themes.pipeline import (
    create_emerging_themes_run,
    disconfirm_candidate,
    execute_emerging_themes_run,
    load_candidates_with_status,
    promote_candidate,
    reject_candidate,
)
from arp.emerging_themes.radar import build_radar
from arp.emerging_themes.scheduler import EmergingThemesScheduler, default_sources
from arp.emerging_themes.signal_store import SignalStore
from arp.ingestion.xbrl import XbrlFactSource
from arp.llm.base import LLMClient
from arp.schemas.common import CompanyRef
from arp.schemas.emerging_themes import EmergingThemesScheduleConfig, RadarResponse
from arp.storage.run_store import RunStore
from arp.storage.taxonomy_store import TaxonomyStore
from arp.storage.topic_store import TopicStateStore
from arp.themes.dossiers import DossierStore, TaxonomyTaken, get_dossier_store

router = APIRouter(prefix="/api/emerging-themes", tags=["emerging-themes"])


class EmergingThemesRunRequest(BaseModel):
    companies: list[CompanyRef] | None = None
    universe_path: str | None = None
    fetch: bool = True


@router.post("/runs")
async def start_emerging_themes_run(
    req: EmergingThemesRunRequest,
    settings: Settings = Depends(settings_dep),
    run_store: RunStore = Depends(get_run_store),
    topic_store: TopicStateStore = Depends(get_topic_store),
    llm: LLMClient = Depends(get_llm_client),
    xbrl_source: XbrlFactSource = Depends(get_xbrl_source),
    signal_store: SignalStore = Depends(get_signal_store),
) -> dict:
    """Manual trigger: scan public news/filings/regulatory flow across the
    given (or referenced) universe for emerging themes. Uses the exact
    same pipeline the automatic schedule uses."""
    companies = req.companies or (load_saved_universe(req.universe_path, settings) if req.universe_path else None)
    if not companies:
        raise HTTPException(400, "Provide either `companies` or `universe_path`.")

    run_id = create_emerging_themes_run(run_store, companies, "manual")

    async def _background() -> None:
        await execute_emerging_themes_run(
            run_id, companies, llm=llm, sources=default_sources(settings), settings=settings,
            run_store=run_store, topic_store=topic_store,
            xbrl_source=xbrl_source if settings.xbrl_facts_enabled else None,
            signal_store=signal_store, fetch=req.fetch,
        )

    keep_task(_background())
    return {"run_id": run_id, "company_count": len(companies)}


@router.get("/radar", response_model=RadarResponse)
def radar(run_store: RunStore = Depends(get_run_store), topic_store: TopicStateStore = Depends(get_topic_store)) -> dict:
    """Theme Radar: every theme of the last six scans with its flag, history, status and source mix."""
    return build_radar(topic_store, run_store)


@router.get("/runs/{run_id}/candidates")
def list_candidates(run_id: str, run_store: RunStore = Depends(get_run_store)) -> dict:
    candidates = load_candidates_with_status(run_store, run_id)
    return {"total": len(candidates), "candidates": [c.model_dump(mode="json") for c in candidates]}


class PromoteRequest(BaseModel):
    reason: str
    taxonomy_id: str | None = None


@router.post("/runs/{run_id}/candidates/{theme_id}/promote")
async def promote(
    run_id: str,
    theme_id: str,
    req: PromoteRequest,
    run_store: RunStore = Depends(get_run_store),
    taxonomy_store: TaxonomyStore = Depends(get_taxonomy_store),
    llm: LLMClient = Depends(get_llm_client),
    dossier_store: DossierStore = Depends(get_dossier_store),
    principal: Principal = Depends(current_user),
) -> dict:
    """The human review gate's action -- no candidate reaches the taxonomy
    library without this explicit call. `reason` is required (roadmap
    P0). Opens the theme's dossier, or reuses the one its taxonomy already has."""
    try:
        candidate = await promote_candidate(run_store, taxonomy_store, llm, run_id, theme_id, req.reason, taxonomy_id=req.taxonomy_id)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    tid = candidate.promoted_to_taxonomy_id
    try:
        dossier = dossier_store.owner_of(tid) or dossier_store.create(
            candidate.theme_name, principal.name, taxonomy_id=tid, run_id=run_id, theme_id=theme_id)
    except TaxonomyTaken:  # a concurrent promote into the same taxonomy got there first
        dossier = dossier_store.owner_of(tid)
    # The promote body keeps its pre-brief keys (dossier spec AC-15); the brief is read from the candidates list.
    return {**candidate.model_dump(mode="json", exclude={"context_brief"}), "dossier_id": dossier.dossier_id}


class RejectRequest(BaseModel):
    reason: str


@router.post("/runs/{run_id}/candidates/{theme_id}/reject")
def reject(run_id: str, theme_id: str, req: RejectRequest, run_store: RunStore = Depends(get_run_store)) -> dict:
    try:
        reject_candidate(run_store, run_id, theme_id, req.reason)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"theme_id": theme_id, "status": "rejected"}


class DisconfirmRequest(BaseModel):
    reason: str


@router.post("/runs/{run_id}/candidates/{theme_id}/disconfirm")
def disconfirm(run_id: str, theme_id: str, req: DisconfirmRequest, run_store: RunStore = Depends(get_run_store)) -> dict:
    """Distinct from reject -- see disconfirm_candidate's docstring: this
    is for when specific contradiction evidence invalidates the
    transmission mechanism, not just an analyst judgment call."""
    try:
        disconfirm_candidate(run_store, run_id, theme_id, req.reason)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"theme_id": theme_id, "status": "disconfirmed"}


@router.get("/schedule", response_model=EmergingThemesScheduleConfig)
def get_schedule(scheduler: EmergingThemesScheduler = Depends(get_emerging_themes_scheduler)) -> EmergingThemesScheduleConfig:
    return scheduler.load_config()


@router.put("/schedule", response_model=EmergingThemesScheduleConfig)
def update_schedule(
    config: EmergingThemesScheduleConfig,
    scheduler: EmergingThemesScheduler = Depends(get_emerging_themes_scheduler),
    settings: Settings = Depends(settings_dep),
) -> EmergingThemesScheduleConfig:
    """Enable/disable and configure the automatic recurring scan (interval
    + universe file path). Takes effect immediately."""
    if config.interval_hours <= 0:  # checked here, not on the stored model, so an older file holding 0 still loads
        raise HTTPException(422, "Interval must be greater than 0 hours.")
    check_schedule_universe(config.universe_path, lambda: scheduler.load_config().universe_path, settings)
    scheduler.save_config(config)
    return config
