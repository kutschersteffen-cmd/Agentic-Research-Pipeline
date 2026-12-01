import logging
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import AliasChoices, Field, IPvAnyNetwork, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Central runtime configuration, loaded from environment / .env."""

    model_config = SettingsConfigDict(env_prefix="ARP_", env_file=".env", extra="ignore", populate_by_name=True)

    # LLM
    anthropic_api_key: str | None = Field(default=None)
    gemini_api_key: str | None = Field(default=None, description="Google Gemini API key, needed only when a run uses a gemini-* model.")
    frontend_dist: Path | None = Field(
        default=None,
        description="Directory of the built frontend (frontend/dist). When set, the API serves it at / so the app "
        "runs on one port, e.g. behind Jupyter Server Proxy. Build it with VITE_API_BASE=. for a path prefix.",
    )
    preflight_fetch_url: str = Field(
        default="https://www.sec.gov/robots.txt",
        description="URL `arp preflight` downloads to prove outbound document fetches work from this machine.",
    )
    gemini_use_vertex: bool = Field(
        default=False,
        description="Call Gemini through Vertex AI with Google application default credentials instead of "
        "ARP_GEMINI_API_KEY (which is then ignored). Needs ARP_GCP_PROJECT.",
    )
    gcp_project: str | None = Field(default=None, description="Google Cloud project for Vertex AI calls.")
    gcp_location: str = Field(default="global", description="Vertex AI location.")
    standins_dir: Path | None = Field(
        default=None,
        description="Test stand-ins: web search, source fetches and model calls answered from fixture files in this "
        "folder (arp/standins.py). For tests only; refused together with a model API key.",
    )
    llm_model: str = Field(default="claude-sonnet-5-5")
    llm_verifier_model: str = Field(
        default="claude-opus-5-5",
        description="Model used for every independent Verifier/Kritiker call (extraction, financials), "
        "deliberately different from llm_model. An extractor and a verifier that run on the same model can "
        "repeat the same failure mode instead of catching it -- correlated errors the Advocate/Opposing/"
        "Adjudicator debate's differing prompts don't fix, because the underlying weights are identical. "
        "Set equal to llm_model to opt back into the old single-model behavior.",
    )
    gemini_fallback_model: str = Field(
        default="gemini-3.8-flash",
        description="Gemini model that replaces a Claude model built by build_llm_client when there is no Anthropic key "
        "or Anthropic rejects a call for credit or auth. Needs ARP_GEMINI_API_KEY.",
    )
    gemini_fallback_verifier_model: str = Field(
        default="gemini-3.8-flash",
        description="Gemini model that replaces llm_verifier_model in the same cases. Equal to gemini_fallback_model "
        "means the verifier is not independent of the extractor; that is logged.",
    )
    llm_cache_enabled: bool = Field(default=True)
    # The optional steps before extraction (arp/extraction/pre_steps.py),
    # switched on per run from the Extraction screen's node editor.
    pre_identity_enabled: bool = Field(default=False, description="Resolve each company's website/CIK before extraction.")
    pre_content_search_enabled: bool = Field(default=False, description="Find the homepage and crawl it for report links.")
    pre_document_mgmt_enabled: bool = Field(default=False, description="Download found documents and take stock of each company's documents.")
    pre_parse_index_enabled: bool = Field(default=False, description="Parse and chunk every document once before the per-item steps.")
    llm_cache_refresh: bool = Field(
        default=False,
        description="Skip reading the LLM disk cache but keep writing it. Set per run by a restart from the Extract step.",
    )
    llm_verifier_cache_refresh: bool = Field(
        default=False, description="The same for the verifier client only. Set per run by a restart from the Verify step."
    )
    llm_prompt_cache_enabled: bool = Field(
        default=True,
        description="Anthropic server-side prompt caching (distinct from llm_cache_enabled's disk cache). "
        "Tags the system prompt + tool schema as a 5-minute-TTL cache breakpoint on every call -- safe to enable "
        "broadly since every agent's system prompt is a fixed constant per call site; below the model's "
        "cacheable-prefix minimum it's a documented no-op, not a wasted write.",
    )

    chromium_path: str | None = Field(
        default=None, description="Chromium binary for the HTML deck renderer; unset = Playwright's own browser (python -m playwright install chromium)."
    )

    # Paths (all file-based storage lives under these)
    auth_mode: Literal["local", "dev"] = Field(default="dev", description="'local': bearer token looked up in users_file. 'dev' (default for now): requests from loopback or dev_trusted_networks are signed in as dev_user (approver); everyone else still needs a token.")
    users_file: Path = Field(default=REPO_ROOT / "config" / "users.json", description="JSON file mapping bearer tokens to users and roles; see config/users.example.json.")
    dev_user: str = Field(default="dev", description="user_id/name used for the loopback dev bypass when auth_mode is 'dev'.")
    dev_trusted_networks: list[IPvAnyNetwork] = Field(
        default=[],
        description="Extra CIDRs the dev bypass trusts besides loopback, e.g. the Docker bridge (172.16.0.0/12) when the published port is bound to 127.0.0.1. Ignored in 'local' mode.",
    )
    allowed_origins: list[str] = Field(default=["http://localhost:5173", "http://127.0.0.1:5173"], description="CORS allow-list for the browser frontend. In dev mode, a request with any other Origin gets no bypass.")
    trusted_hosts: list[str] = Field(
        default=["localhost", "127.0.0.1", "[::1]", "backend", "testserver"],
        description="Host headers the API answers (TrustedHostMiddleware; blocks DNS rebinding). 'testserver' is FastAPI's TestClient.",
    )
    runs_dir: Path = Field(default=REPO_ROOT / "runs")
    schema_registry_dir: Path = REPO_ROOT / "schemas"
    identifier_map_path: Path = REPO_ROOT / "data" / "identifier_map.jsonl"
    taxonomies_dir: Path = Field(default=REPO_ROOT / "taxonomies")
    scorecards_dir: Path = Field(default=REPO_ROOT / "scorecards", description="Holdout reports of `arp golden-set theme`.")
    confidence_calibration_path: Path | None = Field(
        default=None, description="Written by `arp golden-set calibrate`; defaults to scorecards_dir/confidence_calibration.json."
    )
    portfolios_dir: Path = Field(default=REPO_ROOT / "portfolios")
    qa_audit_path: Path | None = Field(default=None, description="Q&A audit log; defaults to portfolios_dir/qa_audit.jsonl.")
    projects_dir: Path = Field(default=REPO_ROOT / "projects")
    documents_dir: Path = Field(default=REPO_ROOT / "data" / "documents")
    xbrl_dir: Path = Field(default=REPO_ROOT / "data" / "xbrl")
    training_cutoffs_path: Path = Field(default=REPO_ROOT / "data" / "training_cutoffs.json")
    snapshot_store_dir: Path = REPO_ROOT / "data" / "snapshot_store"
    snapshot_pull_dir: Path = REPO_ROOT / "data" / "snapshots"  # where `arp snapshots pull` writes
    holdings_api_url: str | None = None  # base URL of the ARP instance snapshots are pulled from
    holdings_api_token: str | None = None
    esg_api_base_url: str | None = Field(  # corporate ESG provider; ARP_ESG_API_URL (or ARP_ESG_API_BASE_URL)
        default=None,
        validation_alias=AliasChoices("ARP_ESG_API_URL", "ARP_ESG_API_BASE_URL"),
    )
    esg_api_token: str | None = None  # Bearer token, ARP_ESG_API_TOKEN: never logged or stored in a load detail
    news_api_url: str = "https://api.refinitiv.com"  # Refinitiv Data Platform; ARP_NEWS_API_URL (portfolio/news/api_source.py)
    news_api_client_id: str | None = None  # RDP service account, ARP_NEWS_API_CLIENT_ID
    news_api_client_secret: str | None = None  # ARP_NEWS_API_CLIENT_SECRET: never logged or stored in a load detail
    holdings_pull_day: int = Field(default=2, ge=1, le=28)
    publishing_schedule_enabled: bool = Field(default=False)  # daily re-ground sample, pull, snapshot, corrections
    publish_state_dir: Path = REPO_ROOT / "data" / "publish"
    reground_sample_size: int = Field(default=20, ge=0)
    snapshot_day: int = Field(default=1, ge=1, le=10)  # n-th business day of the month the snapshot is built
    max_upload_bytes: int = Field(default=100_000_000, description="Largest manual document upload accepted, in bytes.")
    max_request_bytes: int = Field(default=250_000_000, description="Largest multipart/form-data request accepted, in bytes (whole body).")
    max_body_bytes: int = Field(default=20_000_000, description="Largest request of any other kind accepted, in bytes (whole body).")
    cache_dir: Path = Field(default=REPO_ROOT / "backend" / ".cache")
    document_store_dir: Path = Field(
        default=REPO_ROOT / "backend" / ".document_store",
        description="SQLite content-addressed cache of parsed document text; see arp.storage.document_store.",
    )
    discovery_state_dir: Path = Field(default=REPO_ROOT / "backend" / ".discovery_state")
    engagements_dir: Path = Field(default=REPO_ROOT / "engagements")
    engagement_store: Literal["file", "postgres"] = Field(default="file", description="Where engagement records live: JSON files under engagements_dir, or Postgres (needs postgres_dsn).")
    vote_monitoring_window_days: int = Field(default=365, description="Days a vote stays in the monitoring window.")
    stewardship_streams_dir: Path = Field(default=REPO_ROOT / "stewardship_streams", description="Stewardship process page: one JSON file per client stream (envisioned policy, review decisions, built policy).")
    indices_dir: Path = Field(
        default=REPO_ROOT / "indices",
        description="Index construction calibrations (versioned, effective-dated) and the reviews run from them; see arp/storage/index_store.py.",
    )
    holdings_dir: Path = Field(default=REPO_ROOT / "data" / "holdings", description="Holdings files Index Construction offers as starting universes.")
    simulated_esg_path: Path = Field(
        default=REPO_ROOT / "data" / "simulated" / "esg_simulated.csv",
        description="Simulated ESG dataset joined onto loaded starting universes, when the file exists.",
    )
    ballots_dir: Path = Field(default=REPO_ROOT / "ballots", description="Where the manual-instruction ballot platform writes vote instruction files, absent a real custodian/proxy-platform integration.")
    reports_dir: Path = Field(default=REPO_ROOT / "reports", description="Presentation/Reporting Tool: one directory per generated report (manifest, request, plan, rendered output file).")
    report_templates_dir: Path = Field(default=REPO_ROOT / "report_templates", description="Presentation/Reporting Tool: ingested .pptx template style profiles + the original template file each is cloned from.")
    report_images_dir: Path = Field(default=REPO_ROOT / "report_images", description="House deck: uploaded images staged until a report request names them (POST /api/reports/images).")
    frameworks_dir: Path = Field(default=REPO_ROOT / "frameworks", description="Decision Mechanism: versioned scoring/tiering frameworks and the tables they are applied to; see arp.storage.decision_store.")

    # Batch / concurrency
    max_concurrent_llm_calls: int = Field(default=8)
    llm_batch: bool = Field(
        default=False,
        description="Send LLM calls through the Message Batches API (50% cheaper, slower). Set per run (arp.llm.factory.batch_settings), never globally: ARP_LLM_BATCH=true is rejected.",
    )
    batch_concurrency: int = Field(default=1000, description="max_concurrent_llm_calls for a batch run.")
    batch_scheduled_run_types: list[str] = Field(
        default=[], description="Scheduled run types that run in batch mode (opt-in; emerging_themes is the only one wired)."
    )
    max_concurrent_downloads: int = Field(default=4)
    max_concurrent_parses: int = Field(
        default=4, description="Bounds concurrent off-loop document parses; the default executor allows 32."
    )

    document_cache_enabled: bool = Field(default=True)
    vision_fallback_enabled: bool = Field(
        default=False,
        description="When an extracted value's citation fails the text grounding check, render the cited PDF page "
        "and have the verifier model read the figure off the image (arp/extraction/vision_check.py). A match clears "
        "the not-grounded review reason on fields that are not high-risk. Off by default: one image call per such value.",
    )
    hybrid_retrieval_enabled: bool = Field(
        default=True,
        description="Adds a local-embedding vector ranking, fused with BM25 via reciprocal rank fusion, to "
        "select_relevant_chunks in the theme-matching and extraction/financials pipelines. On by default: BM25 "
        "alone misses vocabulary gaps between a field's seed keywords and how a company actually phrases a "
        "disclosure (e.g. 'e-mobility transition' vs. seed keyword 'electrification'), and the embedding model is "
        "multilingual (see arp/retrieval/embeddings.py) so this also covers DE-language disclosures the old "
        "English-only default couldn't meaningfully rank. Set false to fall back to pure BM25 (the old default), "
        "e.g. to reproduce prior runs exactly.",
    )
    section_chunking_enabled: bool = Field(
        default=False,
        description="Split a document at its markdown headings before the sentence-aware split, so no chunk "
        "crosses a heading (arp/ingestion/parsing.py). Off until the retrieval recall gate shows it helps.",
    )
    section_min_chars: int = Field(
        default=800, description="With section_chunking_enabled: a shorter section is joined with the ones that follow it."
    )
    small_to_big_enabled: bool = Field(
        default=True,
        description="Extraction fields rank small pieces (small_chunk_chars) and hand the extractor each winning piece's "
        "parent: its 800-3,500-character section, else today's chunk (arp/ingestion/parsing.py). BM25 backend only.",
    )
    small_chunk_chars: int = Field(default=800, description="With small_to_big_enabled: the most characters in a ranked piece.")
    context_headers_enabled: bool = Field(
        default=True,
        description="BM25 and embeddings index each chunk with a header line (title, fiscal period, heading path; "
        "plus a table line for table passages). Evidence, grounding and citations still use the chunk text "
        "(arp/retrieval/index_text.py).",
    )
    doc_tree_enabled: bool = Field(
        default=False,
        description="Build and store each fetched document's section tree with model-written summaries and key "
        "terms (arp/ingestion/doc_tree.py). Never used as evidence.",
    )
    tree_context_enabled: bool = Field(
        default=False,
        description="With context_headers_enabled: BM25 and embeddings also index each chunk with its document-tree "
        "node's summary and key terms, read from the stored tree (never built at retrieval). Evidence, grounding and "
        "citations still use the chunk text (arp/retrieval/index_text.py).",
    )
    tree_summary_model: str = Field(default="claude-haiku-5-5", description="Model for the document tree's summaries (the Haiku model priced in arp/orchestration/cost_tracker.py).")
    tree_leaf_chars: int = Field(default=6000, description="Characters of a leaf's text sent for its summary.")
    rerank_enabled: bool = Field(
        default=False,
        description="Reorders the top rerank_candidates retrieved chunks per extraction field with a local "
        "multilingual cross-encoder (arp/retrieval/rerank.py) before the best evidence_max_chunks go to the "
        "extractor. Opt-in (ARP_RERANK_ENABLED=true): the model downloads on first use "
        "(~0.57 GB) and scoring 40 chunks took ~47 s on a 4-core CPU; if it can't load, retrieval order is kept.",
    )
    rerank_candidates: int = Field(default=40, description="How many top-ranked chunks the reranker rescoring sees.")
    retrieval_field_query_enabled: bool = Field(
        default=False,
        description="Extraction fields rank embeddings and the reranker against the field's name, description and "
        "instructions instead of the keywords; BM25 keeps the keywords (arp/extraction/field_graph.py).",
    )
    rerank_small_pieces_enabled: bool = Field(
        default=False,
        description="With small_to_big_enabled: the reranker scores each parent's best piece (at most "
        "small_chunk_chars characters) instead of the whole parent; the parents are still returned.",
    )
    evidence_overlap_removal_enabled: bool = Field(
        default=False,
        description="A passage is not sent when a better-ranked sent passage of the same document covers at least "
        "80 % of its characters (arp/retrieval/select_evidence.py).",
    )
    embed_model: Literal["minilm", "e5-large", "bge-m3"] = Field(
        default="minilm",
        description="Embedder of hybrid retrieval's vector ranking. e5-large and bge-m3 run only on arp-models "
        "(compute_models_url); without it, or when it fails, a field is ranked with minilm (arp/retrieval/select_evidence.py).",
    )
    rerank_model: Literal["cross-encoder", "colbert"] = Field(
        default="cross-encoder",
        description="Which reranker runs when rerank_enabled: the bge-reranker cross-encoder (arp-models, else local "
        "CPU) or mLateOn ColBERT (arp-models only; without it retrieval order is kept).",
    )
    # Cloud Run GPU services (arp/compute/). Empty = compute locally.
    compute_parse_url: str | None = Field(default=None, description="arp-parse service URL: PDF parsing on a GPU.")
    model_device: str = Field(
        default="auto",
        description="Device for the models the backend loads itself: auto (GPU when visible, else CPU), cpu, "
        "or cuda (fail if no GPU)",
    )
    compute_models_url: str | None = Field(default=None, description="arp-models service URL: rerank and embeddings.")
    models_universe_funnel_enabled: bool | None = Field(
        default=None,
        description="Theme runs: score each company x activity pair with embeddings -> cross-encoder -> NLI "
        "(arp/research/funnel.py) after evidence is gathered, and skip the LLM debate for pairs it screens out. "
        "Unset: only for themes with a tuned entry in the thresholds file; true: every theme; false: none. "
        "With compute_models_url unset the models run in the backend process (NLI needs the `models` extra); "
        "when they fail, the pair goes to the debate.",
    )
    funnel_thresholds_path: Path | None = Field(
        default=None, description="Theme funnel thresholds JSON; unset means the packaged funnel_thresholds.json."
    )
    compute_bucket: str | None = Field(default=None, description="Cloud Storage bucket PDFs are uploaded to for parsing.")
    # str, not Path: an empty env value must stay empty (Path("") is ".").
    compute_credentials_file: str | None = Field(
        default=None, description="Absolute path to the arp-client service-account JSON key."
    )
    evidence_max_chunks: int = Field(default=12, description="Chunks of evidence handed to the extractor per field.")
    evidence_gate_enabled: bool = Field(
        default=False,
        description="Evidence gate (arp/extraction/evidence_gate.py): a cheap model drops retrieved passages that cannot "
        "help answer a field before extraction. Turn on only after `arp golden-set run --gate on` passes.",
    )
    evidence_gate_model: str = Field(default="claude-haiku-5-5", description="Model the evidence gate asks.")
    evidence_gate_min_keep: int = Field(default=3, ge=0, description="Top-ranked passages the gate always keeps.")
    evidence_gate_breaker: int = Field(default=3, ge=1, description="Gate failures in a row that switch it off for the run.")
    evidence_gate_timeout_s: float = Field(default=20.0, gt=0, description="Seconds before a gate call counts as failed.")
    extraction_group_size: int = Field(
        default=0, ge=0,
        description="Opt-in: extract this many non-high-risk fields per model call, over their merged evidence (at most "
        "2 x evidence_max_chunks), in schema order. Each field is still verified, adjudicated and grounded on its own; "
        "a field the group call leaves out, or a failed group call, falls back to its own call. 0 or 1: one call per field.",
    )

    # Precision controls
    grounding_fuzzy_threshold: float = Field(
        default=0.92, description="Min normalized similarity for a citation quote to count as grounded."
    )
    confidence_review_threshold: float = Field(
        default=0.6, description="Extractions/matches below this confidence are routed to the review queue."
    )
    second_review_sample_rate: float = Field(
        default=0.1, ge=0.0, le=1.0, description="Share of approvals, chosen per item key, that also get a second review."
    )
    bulk_accept_sample_rate: float = Field(
        default=0.2, ge=0.0, le=1.0, description="Share of bulk-accepted items, chosen per item key, re-checked by a second reviewer."
    )
    review_quality_dir: Path = Field(
        default=REPO_ROOT / "data" / "review_quality",
        description="Reviewer quality loop: known.jsonl (which items are known answers) and extraction_cases.json "
        "(gold cases grown from second-confirmed corrections). Never shown to reviewers.",
    )
    review_analytics_dir: Path = Field(
        default=REPO_ROOT / "data" / "review_analytics",
        description="Monthly reviewer error analytics: one {YYYY-MM}.json of correction reasons by field, model and document type.",
    )
    review_analytics_state_dir: Path = Field(default=REPO_ROOT / "backend" / ".review_analytics_state")
    review_analytics_schedule_enabled: bool = Field(default=False)  # daily; writes the previous month once it has ended
    plan_worker_seconds: float = Field(default=5.0, ge=0, description="How often the API's plan worker scans for plans to run; 0 turns it off (`arp plan worker` still runs them).")
    sandbox_url: str = Field(default="http://127.0.0.1:8790", description="The `sandbox/` service that runs exploration code.")
    sandbox_token_seconds: float = Field(default=60.0, gt=0, description="Lifetime of an exploration's tool token.")
    known_answer_rate: float = Field(
        default=0.05, ge=0.0, le=1.0,
        description="Known-answer items seeded per open review item when `golden-set seed-known-answers` gets no --count.",
    )
    require_ratified_taxonomy: bool = Field(
        default=False,
        description="No longer has any effect: theme runs always need a ratified taxonomy version with a released "
        "schema (arp.research.taxonomy_schema.released_run_schema), whatever this says.",
    )

    # Engagement & voting stewardship module
    engagement_sla_days: int = Field(
        default=45, description="An open engagement issue with no recorded activity for this many days is flagged stalled."
    )
    fund_name: str | None = Field(
        default=None, description="Used by the Policy Application Agent to detect the fund's own co-filed shareholder resolutions."
    )

    # SEC EDGAR requires a descriptive User-Agent identifying the requester.
    edgar_user_agent: str = Field(default="Agentic Research Pipeline research@example.com")
    edgar_submissions_ttl_hours: float = Field(
        default=24.0, description="Filings list changes over time, so this cache (unlike the accession-keyed filing-document cache) expires."
    )
    xbrl_facts_enabled: bool = Field(
        default=True,
        description="Resolve CapEx/R&D totals for EDGAR filers directly from SEC's structured XBRL companyfacts API "
        "before running the LLM extractor on those figures -- what's already machine-readable is never estimated "
        "by an LLM. On by default: it's a free, no-key SEC endpoint with no configuration required, unlike the "
        "revenue/CapEx catalogue cascade (which needs a user-supplied file). Segment-level figures and CapEx/R&D "
        "descriptions still always go through the LLM pipeline -- XBRL tagging isn't standardized enough for those.",
    )
    xbrl_facts_ttl_hours: float = Field(default=24.0 * 7, description="companyfacts cache TTL -- lower churn than the filings-list cache.")
    esef_enabled: bool = Field(
        default=True,
        description="Fetch the latest ESEF (European iXBRL) annual report of each company with an LEI from esef_index_url. "
        "On by default; ARP_ESEF_ENABLED=false turns it off. ESEF files already on disk (.xhtml, .zip) are read either way.",
    )
    esef_index_url: str = Field(default="https://filings.xbrl.org", description="filings.xbrl.org-style ESEF filing index.")

    # Indirect (input-output) exposure tier. Off unless value_chain_dir is set
    # (or a run asks for the bundled sample); see docs/METHODOLOGY.md.
    indirect_exposure_review_threshold: float = Field(
        default=0.3, description="Structural exposure share above which a no-direct-evidence company is flagged."
    )
    value_chain_dir: Path | None = Field(
        default=None, description="Directory written by arp io build-full; unset disables the Value Chain Explorer and the indirect-exposure tier."
    )
    value_chain_recipes_dir: Path = Field(
        default=REPO_ROOT / "data" / "value_chain_recipes",
        description="Product recipes of the revenue-routes screen, one JSON file each; read on every request.",
    )

    # Standards mapping (NACE/NAICS/SIC/GICS). Each resolves independently
    # to a real, configured file; falls back to the bundled illustrative
    # sample only when --use-sample-standards is passed explicitly. NACE/
    # NAICS/SIC paths point at an official ISIC correspondence CSV
    # (isic_code,target_code,target_label); the GICS path points at a
    # sector/industry reference CSV (code,label,level) -- GICS structure
    # below sector level is MSCI/S&P-licensed, so it isn't bundled.
    nace_crosswalk_path: Path | None = Field(default=None, description="ISIC Rev.4 -> NACE Rev.2 correspondence CSV.")
    naics_crosswalk_path: Path | None = Field(default=None, description="ISIC Rev.4 -> NAICS correspondence CSV.")
    sic_crosswalk_path: Path | None = Field(default=None, description="ISIC Rev.4 -> SIC correspondence CSV.")
    gics_reference_path: Path | None = Field(default=None, description="GICS code/label/level reference CSV (requires a GICS license for the full structure).")
    company_gics_path: Path | None = Field(default=None, description="User-supplied company_id,gics_code CSV mapping each company to its 8-digit GICS sub-industry code.")

    # Revenue/CapEx exposure resolution (catalogue -> extraction -> qualitative
    # debate cascade). Thresholds mirror MSCI's published revenue-share bands.
    revenue_exposure_pure_play_threshold: float = Field(default=0.5)
    revenue_exposure_significant_threshold: float = Field(default=0.2)
    revenue_exposure_minor_threshold: float = Field(default=0.05)
    theme_revenue_share_enabled: bool = Field(default=False, description="Theme runs read XBRL segment revenue as reported/modelled shares.")
    revenue_share_modelled_low_factor: float = Field(default=0.3)
    revenue_share_modelled_high_factor: float = Field(default=0.5)

    # Company exposure tiers (arp/research/company_exposure.py), checked per request, not at app start.
    theme_tier_pure_play: float = Field(default=0.70)
    theme_tier_majority: float = Field(default=0.50)
    theme_tier_partial: float = Field(default=0.05)

    # Theme exposure layers (arp/research/exposure_layers.py): S = w1*L1 + w2*L2 + w3*L3.
    # Checked by layer_params, not here, so a bad value fails only the layers, never app start.
    theme_layer_w1: float = Field(default=0.45)
    theme_layer_w2: float = Field(default=0.35)
    theme_layer_w3: float = Field(default=0.20)
    theme_layer_decay: float = Field(default=0.85)
    theme_layer_max_hops: int = Field(default=2)

    # Cross-method arbitration (Step 4): a weighted composite ranking score
    # layered on top of exposure_estimate/revenue_exposure/indirect_exposure/
    # rd_exposure, never blending into or overwriting them -- see
    # arp.research.arbitration and docs/METHODOLOGY.md. Defaults are
    # documented, reasonable starting points, not empirically tuned against
    # a labeled eval set.
    arbitration_disagreement_threshold: float = Field(
        default=0.4, description="Included signals spanning more than this (0-1) are flagged as disagreeing rather than silently averaged."
    )
    arbitration_mid_band_low: float = Field(default=0.3, description="Composite scores in [low, high] are routed for review.")
    arbitration_mid_band_high: float = Field(default=0.7)
    arbitration_weight_qualitative_debate: float = Field(default=0.6, description="Weight for the Advocate/Opposing/Adjudicator debate's exposure_estimate.")
    arbitration_weight_revenue_catalogue: float = Field(default=1.0, description="Weight for a deterministic, user-supplied revenue-catalogue hit.")
    arbitration_weight_revenue_extracted: float = Field(default=0.8, description="Weight for an LLM-extracted, grounded revenue percentage.")
    arbitration_weight_revenue_reported: float = Field(default=1.0, description="Weight for a reported XBRL segment revenue share.")
    arbitration_weight_revenue_modelled: float = Field(default=0.4, description="Weight for a modelled (segment-description) revenue share.")
    arbitration_weight_indirect: float = Field(default=0.3, description="Weight for the sector-level input-output structural exposure signal.")
    arbitration_weight_rd_intensity: float = Field(default=0.5, description="Weight for Method C's extracted R&D-intensity signal.")
    arbitration_weight_news_mentions: float = Field(default=0.2, description="Weight for Method C's web-search news-mention signal (the weakest/noisiest).")

    # Web discovery
    discovery_user_agent: str = Field(default="ARP-DiscoveryBot/0.1 (+research use; respects robots.txt)")
    discovery_webhook_url: str | None = Field(default=None)
    discovery_max_crawl_depth: int = Field(default=2)
    discovery_max_pages_per_company: int = Field(default=40)
    discovery_request_delay_seconds: float = Field(default=1.0)
    discovery_schedule_enabled: bool = Field(default=False)
    discovery_schedule_interval_hours: float = Field(default=24.0)
    discovery_schedule_universe_path: Path | None = Field(default=None)
    # Event-driven refresh (E20): a new or updated filing starts an extraction run per configured schema.
    event_refresh_enabled: bool = Field(default=False, description="Start extraction runs when discovery records a new or updated document.")
    event_refresh_schema_ids: list[str] = Field(default=[], description="Released schemas each new filing is extracted with.")
    event_refresh_max_runs_per_day: int = Field(default=20, description="Cap on refresh runs started per UTC day.")
    event_refresh_state_dir: Path = Field(default=REPO_ROOT / "backend" / ".event_refresh_state")
    watch_check_on_new_documents: bool = Field(
        default=True,
        description="Check a company's open objectives, commitments and watch topics against each new or updated document discovery records (Postgres engagement store only).",
    )

    # Emerging Themes Scanner ("Tool 0" -- arp/emerging_themes/). Ingests
    # public news/filings/regulatory flow across a universe, clusters it
    # with lineage tracking, and proposes bottom-up candidate themes into
    # the taxonomy DRAFT/ratify workflow. Requires the `emerging_themes`
    # extra (pip install -e ".[emerging_themes]").
    emerging_themes_state_dir: Path = Field(default=REPO_ROOT / "backend" / ".emerging_themes_state")
    emerging_themes_schedule_enabled: bool = Field(default=False)
    emerging_themes_schedule_interval_hours: float = Field(
        default=168.0, description="Weekly by default -- matches the lineage-tracking window the Detect layer links periods across."
    )
    emerging_themes_schedule_universe_path: Path | None = Field(default=None)
    emerging_themes_lookback_days: int = Field(default=14, description="How far back each Ingest pass looks for new mentions.")
    emerging_themes_min_independent_sources: int = Field(
        default=2, description="A cluster needs at least this many distinct source URLs before it can become a candidate."
    )
    emerging_themes_min_action_score: float = Field(
        default=0.34,
        description="Roadmap P3: a cluster needs at least this share of member evidence describing a concrete "
        "corporate action (capex/hiring/orders/capacity/partnership), not just a mention, before it can become a "
        "candidate -- the 'talk vs. walk' gate.",
    )
    emerging_themes_cluster_stability_reruns: int = Field(
        default=3, description="Reseeded UMAP/HDBSCAN reruns for the pre-LLM cluster-stability gate; a cluster must survive most of them."
    )
    emerging_themes_min_cluster_size: int = Field(default=3, description="HDBSCAN min_cluster_size.")
    emerging_themes_gdelt_max_records: int = Field(default=75, description="Per-query cap on GDELT DOC 2.0 API results.")
    emerging_themes_company_exposure_enabled: bool = Field(
        default=True,
        description="Roadmap G4: classify each candidate's companies by role (beneficiary/enabler/adopter/"
        "transition_candidate/bottleneck_owner/negatively_exposed/ambiguous) and score Risk/Momentum/"
        "Evidence-quality -- one extra LLM call per company per candidate. On by default like every other "
        "optional Tool 0 signal; the heavier Revenue/Capex/Demand/Enablement dimensions are resolved separately, "
        "post-promotion, by re-running Tool 1's existing theme-run pipeline against the new taxonomy.",
    )

    # Standing background agents (arp/agents/) -- both clone
    # discovery/scheduler.py's AsyncIOScheduler + JSON-persisted-config
    # pattern exactly. Never auto-apply anything: Taxonomy Researcher only
    # ever writes a new DRAFT taxonomy version (ratification stays a
    # separate, human-only step); Calibration Agent only ever logs flags
    # for a human to act on.
    taxonomy_researcher_state_dir: Path = Field(default=REPO_ROOT / "backend" / ".taxonomy_researcher_state")
    taxonomy_researcher_schedule_enabled: bool = Field(default=False)
    taxonomy_researcher_schedule_interval_hours: float = Field(default=168.0, description="Weekly by default -- taxonomies don't need daily rescanning.")
    taxonomy_researcher_min_authority_score: float = Field(
        default=0.6, description="Minimum LLM-assessed authority_score for a discovered source to feed a proposal."
    )
    taxonomy_researcher_max_sources: int = Field(
        default=3, description="Top-N ranked authority-source candidates used per taxonomy scanned."
    )

    calibration_agent_state_dir: Path = Field(default=REPO_ROOT / "backend" / ".calibration_state")
    calibration_agent_schedule_enabled: bool = Field(default=False)
    calibration_agent_schedule_interval_hours: float = Field(default=24.0)

    # Agentic company identity resolution (arp/discovery/identity_*.py) --
    # a separate enrichment run, not part of the discovery crawl above.
    identity_resolution_confidence_threshold: float = Field(
        default=0.7,
        description="Stricter than the general confidence_review_threshold: a wrong identity match is coherently "
        "wrong (well-cited documents about the wrong company) with no downstream mechanical check, unlike a "
        "citation grounding.py can catch.",
    )
    identity_resolution_max_search_results: int = Field(default=5)

    # Portfolio risk & exposure monitoring

    # Continuous monitoring & alerting (arp/portfolio/monitoring/). Clones
    # discovery/scheduler.py's AsyncIOScheduler + JSON-persisted-config
    # pattern -- see CalibrationAgentScheduler for the closer analog: this
    # agent also only ever raises alerts for a human to act on, never
    # auto-resolves anything.
    portfolio_monitoring_state_dir: Path = Field(default=REPO_ROOT / "backend" / ".portfolio_monitoring_state")
    portfolio_monitoring_schedule_enabled: bool = Field(default=False)
    portfolio_monitoring_schedule_interval_hours: float = Field(default=6.0)
    portfolio_monitoring_news_min_severity: str = Field(
        default="medium", description="Minimum NewsRiskFlag.severity that opens a news_controversy alert."
    )

    # Transition Barrier Assessment (arp/transition_barrier/). The 105-cell
    # matrix itself is bundled static data and always readable; only the
    # source-refresh pipeline is gated, since it makes live outbound requests.
    transition_barrier_refresh_enabled: bool = Field(
        default=False,
        description="Enables the EUR-Lex source-refresh pipeline, which makes live outbound requests. Off by default; "
        "the bundled matrix is queryable regardless. A refresh never rewrites an H/M/L rating -- it queues "
        "candidates for human review.",
    )
    transition_barrier_staleness_days: int = Field(
        default=548,
        description="Days after which a matrix cell counts as stale (default 18 months). Tracked separately from "
        "confidence: a high-confidence rating that has not been re-checked in 18 months is stale, not "
        "low-confidence.",
    )
    transition_barrier_data_dir: Path = Field(
        default=REPO_ROOT / "backend" / "arp" / "transition_barrier" / "data",
        description="Directory holding criteria_schema.json, assessment_scores.json and source_registry.json.",
    )
    transition_alignment_data_dir: Path = Field(
        default=REPO_ROOT / "backend" / "arp" / "transition_alignment" / "data",
        description="Directory holding benchmarks.json (capex benchmarks, R&D tests, redlines, ACT levers, assumptions).",
    )

    skip_cutover_check: bool = Field(
        default=False,
        description="Start the API and CLI even when the schema is not current or file-era runs are not imported.",
    )
    # Postgres with pgvector: the system of record (arp/db/models.py,
    # arp/storage/postgres_models.py; see docs/METHODOLOGY.md "Storage").
    postgres_dsn: str | None = Field(
        default=None,
        description="SQLAlchemy DSN, e.g. postgresql+psycopg://user:pass@host:5432/arp. Required: Postgres is the "
        "system of record (companies, runs, review, facts, documents, embeddings, holdings), so the app and CLI "
        "refuse to start without it. Create or upgrade the schema with `arp db init-postgres`.",
    )
    # Neo4j company graph (arp/company_graph.py): supply edges for theme exposure layers.
    # Optional: unset (or empty), only the layers and `arp theme edges import` report it.
    neo4j_uri: str | None = Field(default=None, description="Bolt URI, e.g. bolt://localhost:7687.")
    neo4j_user: str = Field(default="neo4j")
    neo4j_password: str | None = Field(default=None)
    postgres_pool_size: int = Field(
        default=10,
        description="Connections each process keeps pooled: a batch writes up to max_concurrent_llm_calls (8) "
        "companies at once, plus a few API requests.",
    )
    postgres_max_overflow: int = Field(
        default=30,
        description="Extra connections beyond postgres_pool_size under load (to_thread's worker threads, the API's "
        "thread pool). pool_size + max_overflow per process must fit the server's max_connections.",
    )
    # Apache Superset BI integration (arp/bi/). Needs postgres_dsn: Superset
    # reads only the read-only 'bi' views, never base tables.
    superset_url: str = Field(
        default="http://127.0.0.1:8088",
        description="Base URL of the Superset instance the BI designer talks to.",
    )
    superset_user: str = Field(
        default="arp_designer",
        description="Superset account used by bootstrap and the BI designer at runtime.",
    )
    superset_password: str | None = Field(
        default=None,
        description="Password for superset_user. None (default) leaves BI features unconfigured; no built-in default.",
    )
    bi_reader_password: str | None = Field(
        default=None,
        description="Password of the bi_reader Postgres role (SELECT on schema 'bi' only) that Superset connects "
        "with. None (default) means the role is not provisioned; no built-in default.",
    )
    # Optional OpenSearch store (arp/storage/opensearch_client.py, requires
    # the `opensearch` extra: pip install -e ".[opensearch]"). Additive:
    # powers a new user-facing search feature (arp/api/routers/search.py)
    # and, opt-in, an alternate BM25 backend for select_relevant_chunks.
    # Never authoritative for anything -- OpenSearch holds retrieval-only
    # evidence/embeddings, never approved facts (see company_facts_* below).
    opensearch_url: str | None = Field(
        default=None,
        description="OpenSearch endpoint, e.g. http://localhost:9200. None (default) disables the user-facing "
        "search feature and the 'opensearch' retrieval_backend option; BM25/hybrid retrieval and every other "
        "feature are unaffected.",
    )
    search_live_indexing_enabled: bool = Field(
        default=False,
        description="When true (and opensearch_url is set), index each newly registered document into OpenSearch "
        "at ingestion time (arp/ingestion/local_files.py, edgar.py), best-effort -- an indexing failure is logged, "
        "never fails ingestion. Off by default so opting into OpenSearch never changes ingestion behavior; run "
        "'arp db reindex opensearch' for a one-time backfill regardless of this flag.",
    )
    retrieval_backend: Literal["bm25", "opensearch"] = Field(
        default="bm25",
        description="'bm25' (default, in-memory LlamaIndex BM25Retriever, see arp/retrieval/index_cache.py) or "
        "'opensearch' (requires opensearch_url) for select_relevant_chunks' keyword-ranking component. Either way "
        "the hybrid_retrieval_enabled local-embedding fusion is unaffected -- this only changes who computes the "
        "BM25 half.",
    )

    # Optional S3-compatible object store (arp/storage/object_store_client.py,
    # requires the `object_storage` extra: pip install -e ".[object_storage]").
    # Additive: holds an immutable copy of each source document's original
    # bytes (MinIO locally, any S3-compatible endpoint in production),
    # keyed by the same content hash DocumentContentStore already computes.
    # Never a replacement for the parsed-text cache or for any queryable/
    # searchable store -- it exists purely so an original source file is
    # always retrievable even if the local working copy is gone.
    object_store_endpoint_url: str | None = Field(
        default=None,
        description="S3-compatible endpoint, e.g. http://localhost:9000 (MinIO). None (default) disables object "
        "storage entirely -- documents stay only in the local documents_dir, exactly as today.",
    )
    object_store_access_key: str | None = Field(default=None, description="Access key for object_store_endpoint_url.")
    object_store_secret_key: str | None = Field(default=None, description="Secret key for object_store_endpoint_url.")
    object_store_bucket: str = Field(default="arp-documents", description="Bucket for immutable source-document copies.")
    object_store_live_upload_enabled: bool = Field(
        default=False,
        description="When true (and object_store_endpoint_url is set), the object store is used instead of the "
        "local blob store (blob_store_dir) for each document's raw original bytes. A failed or unverified "
        "upload now fails the document -- it is not collected. Run 'arp db reindex object-store' to backfill.",
    )
    blob_store_dir: Path = Field(
        default=REPO_ROOT / "data" / "blobs",
        description="Local store for each captured document's original bytes (<dir>/<key[:2]>/<key>). Used "
        "unless the object store is enabled.",
    )
    retention_runs_days: int = Field(
        default=3650, ge=365, description="Run files are deleted only once the newest of them is this old."
    )
    retention_decision_logs_days: int = Field(
        default=3650, ge=365, description="Review decision/co-sign logs and snapshots/ files, each by its own age."
    )
    retention_originals_days: int = Field(
        default=3650, ge=365, description="Stored originals in blob_store_dir, by file age."
    )

    # Each entry: the setting, the value that needs a connection, the
    # setting that must then be set, and what to do instead.
    _BACKEND_REQUIREMENTS = (
        ("retrieval_backend", "opensearch", "opensearch_url", "ARP_OPENSEARCH_URL", "ARP_RETRIEVAL_BACKEND=bm25"),
    )

    @field_validator("model_device", mode="before")
    @classmethod
    def _model_device_known(cls, value: object) -> str:
        text = str(value).strip().lower()
        if text in ("auto", "cpu", "cuda"):
            return text
        if text:
            logging.getLogger(__name__).warning(
                "ARP_MODEL_DEVICE=%r is not auto, cpu or cuda; using auto", str(value))
        return "auto"

    @field_validator("llm_batch")
    @classmethod
    def _llm_batch_per_run_only(cls, value: bool) -> bool:
        # batch_settings sets it via model_copy, which skips validators.
        if value:
            raise ValueError(
                "llm_batch is set per run (the batch switch / batch_settings), never globally: unset ARP_LLM_BATCH"
            )
        return value

    @model_validator(mode="after")
    def _selected_backends_have_their_connection(self) -> "Settings":
        """Refuses to start when a backend is selected without the
        connection it needs.

        Checked here, once, at startup -- not in the factories that build
        those stores: the retrieval store is built per field per company
        inside the retrieval graph, so raising there would fail runs
        mid-flight over a configuration mistake. Failing at construction
        makes it loud before any work starts, in the API and the CLI alike.
        """
        for setting, needs_connection, connection_setting, env_var, alternative in self._BACKEND_REQUIREMENTS:
            if getattr(self, setting) == needs_connection and not getattr(self, connection_setting):
                raise ValueError(
                    f"{setting} is '{needs_connection}' but {connection_setting} is not set. "
                    f"Set {env_var}, or use {alternative}."
                )
        return self

    @field_validator("frontend_dist", mode="before")
    @classmethod
    def _frontend_dist_is_a_build(cls, value: object) -> object:
        if value in (None, ""):
            return None
        if not (Path(str(value)) / "index.html").is_file():
            raise ValueError(f"ARP_FRONTEND_DIST {value} is not a directory with an index.html.")
        return value

    @property
    def gemini_available(self) -> bool:
        return self.gemini_use_vertex or bool(self.gemini_api_key)

    @model_validator(mode="after")
    def _vertex_needs_project(self) -> "Settings":
        if self.gemini_use_vertex and not self.gcp_project:
            raise ValueError("ARP_GEMINI_USE_VERTEX is true but ARP_GCP_PROJECT is not set.")
        return self

    @model_validator(mode="after")
    def _standins_only_without_model_key(self) -> "Settings":
        if self.standins_dir is None:
            return self
        if self.anthropic_api_key or self.gemini_api_key:
            raise ValueError(
                "ARP_STANDINS_DIR is set together with a model API key; stand-ins are for tests only. Unset one of them."
            )
        if self.gemini_use_vertex:
            raise ValueError("ARP_STANDINS_DIR is set together with ARP_GEMINI_USE_VERTEX; stand-ins are for tests only. Unset one of them.")
        if not self.standins_dir.is_dir():
            raise ValueError(f"ARP_STANDINS_DIR {self.standins_dir} is not a directory.")
        return self

    def ensure_dirs(self) -> None:
        for d in (
            self.runs_dir,
            self.taxonomies_dir,
            self.portfolios_dir,
            self.projects_dir,
            self.documents_dir,
            self.xbrl_dir,
            self.cache_dir,
            self.document_store_dir,
            self.discovery_state_dir,
            self.event_refresh_state_dir,
            self.engagements_dir,
            self.stewardship_streams_dir,
            self.ballots_dir,
            self.reports_dir,
            self.report_templates_dir,
            self.report_images_dir,
            self.emerging_themes_state_dir,
            self.taxonomy_researcher_state_dir,
            self.calibration_agent_state_dir,
            self.portfolio_monitoring_state_dir,
            self.frameworks_dir,
            self.indices_dir,
            self.review_analytics_state_dir,
        ):
            d.mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.ensure_dirs()
    return settings
