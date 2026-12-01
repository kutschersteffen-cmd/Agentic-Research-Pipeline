from __future__ import annotations

import json
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from arp.api.auth import Principal, current_user
from arp.api.deps import get_llm_client, get_registry, get_run_store, get_taxonomy_store, settings_dep
from arp.api.review_endpoints import ReviewDecisionRequest, get_review_queue, submit_review
from arp.api.run_scheduling import schedule_llm_run
from arp.api.saved_universe import CATALOGUE_NOT_UPLOADED, load_saved_universe, saved_universe_file
from arp.company_graph import CompanyGraphError
from arp.config import Settings
from arp.db.fields import SchemaRegistry
from arp.discovery.site_finder import build_web_search_client
from arp.ingestion.registry import DocumentSourceRegistry
from arp.llm.factory import batch_settings
from arp.research.activity_generator import build_theme
from arp.research.company_exposure import load_run_exposure
from arp.research.exposure_layers import LayerSettingsError, load_run_layers, parse_as_of
from arp.research.indirect_exposure.factory import resolve_indirect_exposure_model
from arp.research.pipeline import create_theme_run, execute_theme_run
from arp.research.rd_exposure.resolver import RDResolverContext
from arp.research.revenue_exposure.catalogue import by_company as catalogue_by_company
from arp.research.revenue_exposure.catalogue import load_catalogue
from arp.research.revenue_exposure.resolver import RevenueResolverContext
from arp.research.risk_mode import build_risk_theme, create_risk_theme_run
from arp.research.taxonomy_schema import THEME_NOT_ALLOWED, ThemeRunRefused, released_run_schema
from arp.schemas.common import CompanyRef
from arp.schemas.revenue_exposure import ActivityCatalogueMapping, MetricExposure
from arp.schemas.thematic import RiskAssessment, ThemeDefinition
from arp.storage.run_store import RunStore
from arp.storage.taxonomy_store import TaxonomyStore
from arp.xbrl_pipeline.store import XbrlStore

router = APIRouter(prefix="/api/themes", tags=["themes"])


class DecomposeRequest(BaseModel):
    name: str
    description: str = ""


@router.post("/decompose", response_model=ThemeDefinition)
async def decompose_theme(req: DecomposeRequest) -> ThemeDefinition:
    """Drafts a ThemeDefinition (MECE activities with in/out-of-scope text)
    for the user to review and edit before any run uses it."""
    llm = get_llm_client()
    theme, _usage = await build_theme(req.name, req.description, llm)
    return theme


class RunRequest(BaseModel):
    batch: bool = Field(default=False, description="Run through the Message Batches API: 50% cheaper, slower.")
    theme: ThemeDefinition | None = Field(default=None, description="Refused: theme runs start from a taxonomy version.")
    taxonomy_id: str | None = Field(default=None, description="The saved taxonomy to run; its version's schema must be released.")
    taxonomy_version: int | None = Field(default=None, description="Defaults to the taxonomy's latest version.")
    companies: list[CompanyRef] | None = None
    universe_path: str | None = None
    use_sample_io: bool = Field(
        default=False,
        description=(
            "Enable the indirect (input-output) exposure tier using the bundled illustrative sample input-output "
            "model. For a real run, set ARP_VALUE_CHAIN_DIR to an `arp io build-full` output instead and leave "
            "this false."
        ),
    )
    revenue_catalogue_path: str | None = Field(
        default=None, description="Server-side path to a structured revenue/capex catalogue CSV (see POST /api/revenue-catalogue/suggest-mapping)."
    )
    catalogue_mapping: list[ActivityCatalogueMapping] | None = Field(
        default=None, description="The reviewed activity->catalogue-label mapping. Required alongside revenue_catalogue_path."
    )
    enable_rd_exposure: bool = Field(
        default=False,
        description=(
            "Enable Method C (R&D-spend-intensity + news-mention scoring, arp/research/rd_exposure/) for "
            "activities whose lifecycle_stage is ideation or innovation -- a supplementary signal for "
            "pre-revenue themes where revenue-percentage scoring doesn't apply. Never short-circuits the "
            "qualitative debate. Off by default."
        ),
    )


@router.post("/runs")
async def start_theme_run(
    req: RunRequest,
    settings: Settings = Depends(settings_dep),
    run_store: RunStore = Depends(get_run_store),
    registry: DocumentSourceRegistry = Depends(get_registry),
    taxonomy_store: TaxonomyStore = Depends(get_taxonomy_store),
) -> dict:
    settings = batch_settings(settings, req.batch)
    if req.theme is not None:
        raise HTTPException(400, THEME_NOT_ALLOWED)
    if req.taxonomy_id is None:
        raise HTTPException(400, "Provide `taxonomy_id`.")
    companies = req.companies or (load_saved_universe(req.universe_path, settings) if req.universe_path else None)
    if not companies:
        raise HTTPException(400, "Provide either `companies` or `universe_path`.")
    catalogue_path = None
    if req.revenue_catalogue_path:
        catalogue_path = saved_universe_file(req.revenue_catalogue_path, settings)
        if catalogue_path is None:
            raise HTTPException(400, CATALOGUE_NOT_UPLOADED)
    try:
        taxonomy, schema = released_run_schema(
            taxonomy_store, SchemaRegistry(settings.postgres_dsn), req.taxonomy_id, req.taxonomy_version
        )
    except ThemeRunRefused as exc:
        raise HTTPException(exc.status, str(exc)) from exc
    theme = taxonomy.theme

    if bool(req.revenue_catalogue_path) != bool(req.catalogue_mapping):
        raise HTTPException(400, "Provide both revenue_catalogue_path and catalogue_mapping together, or neither.")

    try:
        indirect_model = await run_in_threadpool(resolve_indirect_exposure_model, settings, use_sample=req.use_sample_io)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc

    revenue_resolver = None
    if catalogue_path is not None:
        catalogue = load_catalogue(catalogue_path)
        revenue_resolver = RevenueResolverContext(
            catalogue_by_company=catalogue_by_company(catalogue),
            mappings=req.catalogue_mapping or [],
            registry=registry,
            settings=settings,
            schema=schema,
            isic_model=indirect_model,
            xbrl_store=XbrlStore(settings.xbrl_dir) if settings.theme_revenue_share_enabled else None,
        )
    elif settings.theme_revenue_share_enabled:
        revenue_resolver = RevenueResolverContext(
            catalogue_by_company={}, mappings=[], registry=registry, settings=settings, schema=schema,
            isic_model=indirect_model, xbrl_store=XbrlStore(settings.xbrl_dir), extract_enabled=False,
        )

    rd_resolver = None
    if req.enable_rd_exposure:
        rd_resolver = RDResolverContext(
            registry=registry,
            settings=settings,
            schema=schema,
            isic_model=indirect_model,
            search_client=build_web_search_client(settings.discovery_user_agent),
        )

    def _create() -> str:
        return create_theme_run(
            theme, companies, settings, run_store,
            universe_path=req.universe_path,
            use_sample_io=req.use_sample_io,
            revenue_catalogue_path=req.revenue_catalogue_path,
            catalogue_mapping=req.catalogue_mapping,
            enable_rd_exposure=req.enable_rd_exposure,
            taxonomy_id=taxonomy.taxonomy_id,
            taxonomy_version=taxonomy.version,
            extraction_schema=schema,
        )

    async def _run(run_id: str, llm, verifier_llm) -> None:
        await execute_theme_run(
            run_id,
            theme,
            companies,
            llm=llm,
            verifier_llm=verifier_llm,
            registry=registry,
            settings=settings,
            run_store=run_store,
            indirect_model=indirect_model,
            revenue_resolver=revenue_resolver,
            rd_resolver=rd_resolver,
        )

    run_id = schedule_llm_run(
        create_fn=_create, run=_run, settings=settings if req.batch else None, run_store=run_store
    )
    return {
        "run_id": run_id,
        "company_count": len(companies),
        "indirect_exposure_enabled": indirect_model is not None,
        "revenue_exposure_enabled": revenue_resolver is not None,
        "rd_exposure_enabled": rd_resolver is not None,
    }



class RiskRunRequest(BaseModel):
    topic: str
    search_terms: list[str]
    companies: list[CompanyRef] | None = None
    universe_path: str | None = None
    batch: bool = False


@router.post("/risk-runs")
async def start_risk_run(
    req: RiskRunRequest,
    settings: Settings = Depends(settings_dep),
    run_store: RunStore = Depends(get_run_store),
    registry: DocumentSourceRegistry = Depends(get_registry),
) -> dict:
    """The stable entry point Theme Radar 21c calls (theme-risk-mode): keys change only through a spec naming 21c."""
    settings = batch_settings(settings, req.batch)
    companies = req.companies or (load_saved_universe(req.universe_path, settings) if req.universe_path else None)
    if not companies:
        raise HTTPException(400, "Provide either `companies` or `universe_path`.")
    try:
        build_risk_theme(req.topic, req.search_terms)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc

    async def _run(run_id: str, llm, verifier_llm) -> None:
        theme = ThemeDefinition.model_validate_json((run_store.run_dir(run_id) / "theme.json").read_text())
        await execute_theme_run(run_id, theme, companies, llm=llm, verifier_llm=verifier_llm, registry=registry,
                                settings=settings, run_store=run_store)

    run_id = schedule_llm_run(
        create_fn=lambda: create_risk_theme_run(req.topic, req.search_terms, companies, settings, run_store),
        run=_run, settings=settings if req.batch else None, run_store=run_store,
    )
    return {"run_id": run_id, "theme_id": run_store.load_manifest(run_id).params["theme_id"], "company_count": len(companies)}


@router.get("/runs/{run_id}/results")
def get_theme_results(
    run_id: str, offset: int = 0, limit: int = 200, run_store: RunStore = Depends(get_run_store)
) -> dict:
    rows = run_store.read_results(run_id)
    matches = [m for row in rows for m in row.get("company_matches", [])]
    for m in matches:  # rows stored before OpEx: the model default
        if (rev := m.get("revenue_exposure")) is not None and "opex" not in rev:
            rev["opex"] = MetricExposure().model_dump(mode="json")
    return {"total": len(matches), "results": matches[offset : offset + limit]}


class RunQuality(BaseModel):
    set_id: str
    taxonomy_id: str
    taxonomy_version: int
    created_at: str
    holdout_companies: int
    precision: float | None
    recall_core: float | None
    recall_peripheral: float | None
    quotes_found: float | None


@router.get("/runs/{run_id}/quality", response_model=RunQuality)
def get_theme_quality(
    run_id: str, run_store: RunStore = Depends(get_run_store), settings: Settings = Depends(settings_dep),
) -> RunQuality:
    """The stored holdout scorecard of the run's taxonomy version (written by `arp golden-set theme`)."""
    manifest = run_store.load_manifest(run_id)
    params = manifest.params if manifest else {}
    path = settings.scorecards_dir / f"{params.get('taxonomy_id')}_v{params.get('taxonomy_version')}.json"
    report = json.loads(path.read_text()) if "taxonomy_id" in params and "taxonomy_version" in params and path.is_file() else {}
    holdout = report.get("splits", {}).get("holdout")
    if holdout is None:
        raise HTTPException(404, "No holdout scorecard for this run.")
    return RunQuality(
        set_id=report["set_id"], taxonomy_id=params["taxonomy_id"], taxonomy_version=params["taxonomy_version"],
        created_at=report["created_at"],
        holdout_companies=holdout["companies"],
        **{k: holdout[k] for k in ("precision", "recall_core", "recall_peripheral", "quotes_found")},
    )


@router.get("/runs/{run_id}/review-queue")
def get_theme_review_queue(run_id: str, run_store: RunStore = Depends(get_run_store)) -> dict:
    q = get_review_queue(run_store, run_id)  # sector codes live in the review workbench, with their reviewers hidden
    return {
        "pending": [r for r in q["pending"] if not r["item_key"].startswith("isic:")],
        "decided": [d for d in q["decided"] if not d["item"]["item_key"].startswith("isic:")],
    }


@router.post("/runs/{run_id}/review")
def submit_theme_review(
    run_id: str, req: ReviewDecisionRequest, run_store: RunStore = Depends(get_run_store),
    principal: Principal = Depends(current_user),
) -> dict:
    if req.item_key.startswith("isic:"):
        raise HTTPException(400, "decide sector codes through the review workbench")
    return submit_review(
        run_store, run_id, item_key=req.item_key, decision=req.decision, principal=principal,
        edited_value=req.edited_value, comment=req.comment,
    )


class LayerWeights(BaseModel):
    w1: float
    w2: float
    w3: float


class ThemeLayerRow(BaseModel):
    issuer_key: str
    name: str
    in_run: bool
    l1: float | None
    l2: float | None
    l3: float | None
    score: float | None
    pure_play: bool
    status: str
    rank: int | None
    l2_via: list[str] | None


class ThemeLayers(BaseModel):
    run_id: str
    as_of: date
    weights: LayerWeights
    decay: float
    max_hops: int
    pure_play_threshold: float
    rows: list[ThemeLayerRow]


def _r4(x: float | None) -> float | None:
    return None if x is None else round(x, 4)


@router.get("/runs/{run_id}/layers", response_model=ThemeLayers)
def get_theme_layers(
    run_id: str, as_of: str | None = None, run_store: RunStore = Depends(get_run_store),
) -> ThemeLayers:
    """Layer 1 (direct revenue share), Layer 2 (value chain, from the company graph's supply edges
    known at `as_of`), Layer 3 (no data yet) and score S per company; computed on read."""
    settings = Settings()  # the layer and graph settings as they are now, not as first cached
    try:
        day = parse_as_of(as_of)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    try:
        params, rows = load_run_layers(settings, run_store, run_id, day)
    except LookupError as exc:
        raise HTTPException(404, exc.args[0]) from exc
    except (LayerSettingsError, CompanyGraphError) as exc:
        raise HTTPException(503, str(exc)) from exc
    return ThemeLayers(
        run_id=run_id, as_of=day, weights=LayerWeights(w1=params.w1, w2=params.w2, w3=params.w3),
        decay=params.decay, max_hops=params.max_hops, pure_play_threshold=params.pure_play_threshold,
        rows=[ThemeLayerRow(**{**vars(r), "l1": _r4(r.l1), "l2": _r4(r.l2), "score": _r4(r.score)}) for r in rows],
    )


class ExposureThresholds(BaseModel):
    pure_play: float
    majority: float
    partial: float


class MomentumSignals(BaseModel):
    rd: float | None
    capex: float | None
    mentions: float | None


class CompanyExposureActivity(BaseModel):
    activity_id: str
    activity_name: str
    verdict: str
    share: float | None
    share_low: float | None
    share_high: float | None
    basis: str | None
    relation: str | None
    role: str | None


class CompanyExposureRow(BaseModel):
    company_id: str
    name: str
    tier: str
    share: float | None
    share_low: float | None
    share_high: float | None
    share_basis: str | None
    momentum: float | None
    momentum_band: str | None
    momentum_signals: MomentumSignals
    role: str | None
    needs_check: bool
    activities: list[CompanyExposureActivity]


class CompanyExposure(BaseModel):
    run_id: str
    thresholds: ExposureThresholds
    rows: list[CompanyExposureRow]


@router.get("/runs/{run_id}/exposure", response_model=CompanyExposure)
def get_company_exposure(run_id: str, run_store: RunStore = Depends(get_run_store)) -> CompanyExposure:
    """One row per company of a theme run: revenue share, momentum, tier and role; computed on read."""
    try:
        thresholds, rows = load_run_exposure(Settings(), run_store, run_id)
    except LookupError as exc:
        raise HTTPException(404, exc.args[0]) from exc
    except ValueError as exc:
        raise HTTPException(503, str(exc)) from exc
    keys = ("share", "share_low", "share_high")
    return CompanyExposure(run_id=run_id, thresholds=ExposureThresholds(**thresholds), rows=[
        CompanyExposureRow(**{
            **r, **{k: _r4(r[k]) for k in (*keys, "momentum")},
            "momentum_signals": {k: _r4(v) for k, v in r["momentum_signals"].items()},
            "activities": [{**a, **{k: _r4(a[k]) for k in keys}} for a in r["activities"]],
        }) for r in rows
    ])


class ThemeRisk(BaseModel):
    topic: str
    counts: dict[str, int]
    results: list[RiskAssessment]


@router.get("/runs/{run_id}/risk", response_model=ThemeRisk)
def get_theme_risk(run_id: str, run_store: RunStore = Depends(get_run_store)) -> ThemeRisk:
    manifest = run_store.load_manifest(run_id)
    if manifest is None or manifest.run_type != "theme" or manifest.params.get("mode") != "risk":
        raise HTTPException(404, "Not a risk run.")
    results = [RiskAssessment.model_validate(row["risk"]) for row in run_store.read_results(run_id) if "risk" in row]
    counts = dict.fromkeys(("exposed_disclosed", "exposed_undisclosed", "not_exposed", "not_assessed"), 0)
    for r in results:
        counts[r.label] += 1
    return ThemeRisk(topic=manifest.params.get("topic", ""), counts=counts, results=results)
