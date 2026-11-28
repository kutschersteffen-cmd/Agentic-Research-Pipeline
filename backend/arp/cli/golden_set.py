from __future__ import annotations

import asyncio
import json
from pathlib import Path

import typer
from pydantic import ValidationError

from arp.api.auth import Principal
from arp.bi.eval import load_bi_cases, run_bi_set
from arp.cli._shared import _run_store
from arp.config import get_settings
from arp.extraction.evidence_gate import gate_run
from arp.extraction.pipeline import load_run_schema
from arp.golden_set.export import export_cases
from arp.golden_set.precision import load_record_cases, run_precision
from arp.golden_set.retrieval import run_cases_retrieval_eval, run_retrieval_eval
from arp.golden_set.role_runner import load_role_cases as load_role_golden_set_cases
from arp.golden_set.role_runner import run_role_golden_set
from arp.golden_set.runner import load_cases as load_golden_set_cases
from arp.golden_set.runner import run_golden_set
from arp.llm.factory import build_llm_client, build_verifier_llm_client
from arp.presets.registry import PRESETS
from arp.review.items import list_open_items
from arp.review.quality import seed_known_answers
from arp.schemas.datapoints import DataPointSchema
from arp.schemas.review import ReviewDecision

golden_set_app = typer.Typer(help="Golden-set regression testing for the extraction pipeline -- run before every prompt/model change reaches a real batch.")

exposure_app = typer.Typer(help="Exposure golden sets (activity / risk labels) under tests/golden/exposure/<set_id>/.")
golden_set_app.add_typer(exposure_app, name="exposure")


@exposure_app.command("validate")
def exposure_validate(set_dir: Path = typer.Option(..., "--set", help="Set directory holding cases.json.")) -> None:
    """Checks cases.json against the exposure-set schema; prints each problem and exits 1 if any."""
    from arp.golden_set.exposure import validate_set

    problems = validate_set(set_dir)
    for problem in problems:
        typer.echo(problem)
    if problems:
        raise typer.Exit(1)
    typer.echo("OK")


@exposure_app.command("split")
def exposure_split(set_dir: Path = typer.Option(..., "--set", help="Set directory holding cases.json.")) -> None:
    """Assigns tune/holdout to cases without a split (alternating per label by case_id); keeps existing ones."""
    from arp.golden_set.exposure import assign_splits, load_set, validate_set
    from arp.storage.atomic_io import atomic_write_text

    problems = validate_set(set_dir)
    for problem in problems:
        typer.echo(problem)
    if problems:
        raise typer.Exit(1)
    assigned = {c.case_id: c.split for c in assign_splits(load_set(set_dir)).cases}
    path = set_dir / "cases.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    for case in data["cases"]:
        case.setdefault("split", assigned[case["case_id"]])  # raw edit keeps unknown keys and order
    atomic_write_text(path, json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    typer.echo("OK")


@exposure_app.command("universe")
def exposure_universe(
    set_dir: Path = typer.Option(..., "--set", help="Set directory holding cases.json."),
    split: str = typer.Option("all", "--split", help="tune, holdout or all."),
    out: Path = typer.Option(..., "--out", help="Where to write the universe JSON (company_id = case_id)."),
) -> None:
    """The set's companies as a universe, for `arp universe narrow --cases`."""
    from arp.golden_set.exposure import load_set

    s = load_set(set_dir)
    rows = [{"company_id": c.case_id, "name": c.company, "isin": c.isin, "nace_code": c.nace_code}
            for c in s.cases if split == "all" or c.split == split]
    out.write_text(json.dumps(rows, indent=2))
    typer.echo(f"Wrote {len(rows)} companies to {out}")


@exposure_app.command("stats")
def exposure_stats(set_dir: Path = typer.Option(..., "--set", help="Set directory holding cases.json.")) -> None:
    """Prints tune/holdout counts per label."""
    from arp.golden_set.exposure import load_set, stats_lines, validate_set

    problems = validate_set(set_dir)
    for problem in problems:
        typer.echo(problem)
    if problems:
        raise typer.Exit(1)
    for line in stats_lines(load_set(set_dir)):
        typer.echo(line)


@golden_set_app.command("authority-taxonomy")
def golden_set_authority_taxonomy(
    case: str = typer.Option(..., "--case", help="Case folder name under tests/golden/authority_taxonomy/."),
    cases_dir: Path = typer.Option(
        Path(__file__).resolve().parents[2] / "tests" / "golden" / "authority_taxonomy", "--cases-dir", hidden=True
    ),
) -> None:
    """Extracts and consolidates the case's stored source text with the real model (nothing saved) and prints
    every activity name, FOUND/MISSED per expected activity (via match_activities), then
    grounded_rate (activities with a citation / activities) and recall.
    Exits 1 unless grounded_rate is 1.0 and recall reaches the case's min_recall."""
    from arp.research.authority_taxonomy.consolidate import consolidate
    from arp.research.authority_taxonomy.extract import extract_source
    from arp.research.authority_taxonomy.matching import match_activities
    from arp.schemas.thematic import ActivityDefinition

    folder = cases_dir / case
    spec = json.loads((folder / "case.json").read_text(encoding="utf-8"))
    if spec.get("source_note"):
        typer.echo(f"WARNING: {spec['source_note']}")
    text = (folder / "source.txt").read_text(encoding="utf-8")
    settings = get_settings()
    llm = build_llm_client(settings)

    async def run():
        ext = await extract_source(
            spec["source_url"], text, theme_name=spec["theme_name"], scope=spec["scope"], value_chain=False, llm=llm
        )
        theme, _notes = await consolidate(
            [ext], theme_name=spec["theme_name"], scope=spec["scope"], value_chain=False,
            settings=settings, llm=llm, value_chain_model=None,
        )
        wanted = [ActivityDefinition(name=n, in_scope_description="", out_of_scope_description="") for n in expected]
        return theme, await match_activities(wanted, theme.activities, scope=spec["scope"], llm=llm, cover=True)

    expected = spec["expected_activities"]
    theme, matches = asyncio.run(run())
    acts = theme.activities
    grounded_rate = sum(bool(a.citations) for a in acts) / len(acts) if acts else 0.0
    for a in acts:
        typer.echo(a.name)
    found = {m.left: m for m in matches}
    for i, name in enumerate(expected):
        m = found.get(i)
        typer.echo(f"FOUND {name} = {acts[m.right].name} ({m.method}: {m.reason})" if m else f"MISSED {name}")
    recall = len(found) / len(expected)
    typer.echo(f"grounded_rate={grounded_rate:.2f} recall={recall:.2f}")
    if grounded_rate != 1.0 or round(recall, 2) < spec["min_recall"]:  # 2/3 must pass 0.67
        raise typer.Exit(1)


@golden_set_app.command("run")
def golden_set_run(
    cases_file: Path = typer.Option(
        None, "--cases", help="Custom golden-set JSON file (same shape as the bundled set). Defaults to the bundled set."
    ),
    fail_on_regression: bool = typer.Option(
        True, help="Exit with a non-zero status if any case fails -- for wiring into CI before a prompt/model change ships."
    ),
    long: bool = typer.Option(False, "--long", help="Run the long-document cases (real filing excerpts with distractors)."),
    gate: str = typer.Option(
        None, "--gate", help="on|off: run with the evidence gate forced on or off, and print the extractor input tokens.",
    ),
) -> None:
    """Runs the golden set (manually verified extractions) through the real
    extractor -> independent-verifier -> programmatic-grounding pipeline
    and reports pass/fail per case. Run this before any change to an
    extraction prompt or to llm_model/llm_verifier_model reaches a real
    batch -- a regression caught here is far cheaper than one discovered
    downstream in a 4000-company review queue."""
    settings = get_settings()
    llm = build_llm_client(settings)
    verifier_llm = build_verifier_llm_client(settings)
    cases = load_golden_set_cases(cases_file, long=long)
    typer.echo(f"Running {len(cases)} golden-set case(s) against {settings.llm_model} / verifier {settings.llm_verifier_model}...")
    if gate not in (None, "on", "off"):
        raise typer.BadParameter("--gate takes on or off")

    async def run():
        with gate_run(settings, "golden-set", enabled=gate == "on" if gate else None):
            return await run_golden_set(
                cases,
                llm=llm,
                verifier_llm=verifier_llm,
                fuzzy_threshold=settings.grounding_fuzzy_threshold,
                confidence_review_threshold=settings.confidence_review_threshold,
            )

    report = asyncio.run(run())
    if gate:  # the evidence-gate comparison reads these lines: one per case, the token total last
        for result in report.results:
            typer.echo(f"{result.case_id}: {'pass' if result.passed else 'fail'}")
        typer.echo(f"extractor input tokens: {report.extractor_input_tokens}")
        if fail_on_regression and not report.all_passed:
            raise typer.Exit(1)
        return
    for result in report.results:
        status = "PASS" if result.passed else "FAIL"
        typer.echo(f"[{status}] {result.case_id}: {result.description}")
        if not result.passed:
            typer.echo(f"       {result.detail}")
    typer.echo(f"\n{report.passed}/{report.total} passed (extractor={report.extractor_model}, verifier={report.verifier_model}).")
    if fail_on_regression and not report.all_passed:
        raise typer.Exit(1)


@golden_set_app.command("refine")
def golden_set_refine(
    cases: Path = typer.Option(..., exists=True, dir_okay=False, help="Refine cases (JSON); fixtures sit in a `fixtures/` folder beside it."),
    min_accuracy: float = typer.Option(..., "--min-accuracy", help="Exit 1 below this share of passing cases."),
) -> None:
    """Runs each instruction through the Refine turn with the real model and checks the ops it returns."""
    from arp.golden_set.refine import run_refine_golden

    passed, total = asyncio.run(run_refine_golden(cases, build_llm_client(get_settings())))
    accuracy = passed / total if total else 0.0
    typer.echo(f"accuracy {accuracy:.3f} ({passed}/{total})")
    if accuracy < min_accuracy:
        raise typer.Exit(1)


@golden_set_app.command("bi")
def golden_set_bi(
    cases_file: Path = typer.Option(None, "--cases", help="Custom BI-case JSON file (same shape as the bundled set)."),
    fail_on_regression: bool = typer.Option(True, help="Exit non-zero if any case fails."),
) -> None:
    """Runs the Superset chart planner against briefs with known-correct
    shapes (datasets, viz types, metrics, or a refusal). Needs no Superset:
    metas are built offline from the catalog. Requires ARP_ANTHROPIC_API_KEY;
    not run in CI."""
    llm = build_llm_client(get_settings())
    cases = load_bi_cases(cases_file)
    typer.echo(f"Running {len(cases)} BI case(s) against {get_settings().llm_model}...")
    results = asyncio.run(run_bi_set(cases, llm=llm))
    for r in results:
        typer.echo(f"[{'PASS' if r.passed else 'FAIL'}] {r.brief}")
        for f in r.failures:
            typer.echo(f"       ! {f}")
    passed = sum(r.passed for r in results)
    typer.echo(f"\n{passed}/{len(results)} passed.")
    if fail_on_regression and passed != len(results):
        raise typer.Exit(1)


@golden_set_app.command("run-roles")
def golden_set_run_roles(
    cases_file: Path = typer.Option(
        None, "--cases", help="Custom role golden-set JSON file (same shape as the bundled set). Defaults to the bundled set."
    ),
    fail_on_regression: bool = typer.Option(
        True, help="Exit with a non-zero status if any case fails -- for wiring into CI before a role-classification prompt/model change ships."
    ),
) -> None:
    """Runs roadmap G4's company-role golden set through the real
    `classify_company_role` function and reports pass/fail per case. Run
    this before any change to the role-classification prompt or model
    reaches a real scan, mirroring `arp golden-set run` for the extraction
    pipeline."""
    settings = get_settings()
    llm = build_llm_client(settings)
    cases = load_role_golden_set_cases(cases_file)
    typer.echo(f"Running {len(cases)} role golden-set case(s) against {settings.llm_model}...")
    report = asyncio.run(run_role_golden_set(cases, llm=llm))
    for result in report.results:
        status = "PASS" if result.passed else "FAIL"
        typer.echo(f"[{status}] {result.case_id}: {result.description}")
        if not result.passed:
            typer.echo(f"       {result.detail}")
    typer.echo(f"\n{report.passed}/{report.total} passed.")
    if fail_on_regression and not report.all_passed:
        raise typer.Exit(1)


@golden_set_app.command("seed-known-answers")
def golden_set_seed_known_answers(
    count: int = typer.Option(
        None, "--count", min=1, help="Items to seed. Defaults to known_answer_rate times the open review items (at least 1)."
    ),
    seed: int = typer.Option(None, "--seed", help="Random seed, for a repeatable choice of cases."),
) -> None:
    """Seeds known-answer items into the review queue as one trial extraction run: half carry
    the gold value, half a wrong copy. Which items they are is kept in review_quality_dir only;
    reviewers see ordinary items. Accuracy shows per reviewer in GET /api/review/quality."""
    settings = get_settings()
    run_store = _run_store()
    if count is None:
        system = Principal(user_id="system", name="system", role="approver")
        count = max(1, round(settings.known_answer_rate * len(list_open_items(run_store, system))))
    run_id = seed_known_answers(run_store, settings, count=count, seed=seed)
    typer.echo(f"Seeded {count} known-answer item(s) in trial run {run_id}.")


@golden_set_app.command("precision")
def golden_set_precision(
    schema_id: str = typer.Option(None, "--schema", help="Preset id of the schema to extract."),
    schema_file: Path = typer.Option(None, "--schema-file", help="A DataPointSchema JSON file instead of a preset (e.g. a generated taxonomy schema)."),
    cases_file: Path = typer.Option(..., "--cases", help="JSON array of RecordGoldenCase objects (hand-checked answers per company)."),
    documents_dir: Path = typer.Option(..., "--documents-dir", help="Directory holding <company_id>/ document folders."),
    min_precision: float = typer.Option(0.97, help="Exit non-zero if the precision of auto-accepted values falls below this."),
) -> None:
    """Extracts whole records for hand-checked companies and reports how many auto-accepted
    values are right -- routed as if every field were released and audited."""
    if (schema_id is None) == (schema_file is None):
        typer.echo("Pass exactly one of --schema or --schema-file.", err=True)
        raise typer.Exit(1)
    if schema_file is not None:
        schema = DataPointSchema.model_validate_json(schema_file.read_text(encoding="utf-8"))
    elif schema_id in PRESETS:
        schema = PRESETS[schema_id]()
    else:
        typer.echo(f"Unknown preset: {schema_id}. Known: {', '.join(PRESETS)}", err=True)
        raise typer.Exit(1)
    settings = get_settings()
    report = asyncio.run(
        run_precision(
            load_record_cases(cases_file),
            schema=schema,
            documents_dir=documents_dir,
            llm=build_llm_client(settings),
            verifier_llm=build_verifier_llm_client(settings),
            settings=settings,
        )
    )
    for w in report.wrong_auto_accepted:
        typer.echo(f"WRONG {w['case_id']} {w['field_id']}: expected {w['expected']!r}, got {w['actual']!r}")
    precision = "n/a (nothing auto-accepted)" if report.precision is None else f"{report.precision:.1%}"
    typer.echo(
        f"{report.schema_id}: precision {precision} ({report.auto_accepted_correct}/{report.auto_accepted} auto-accepted), "
        f"coverage {report.coverage:.1%}, review rate {report.review_rate:.1%} of {report.total}."
    )
    if report.auto_accepted == 0:  # nothing to measure: a run that auto-accepts nothing cannot pass the gate
        typer.echo("FAIL: no value was auto-accepted, so precision is unmeasured.", err=True)
        raise typer.Exit(1)
    if report.precision < min_precision:
        raise typer.Exit(1)


def _decisions(run_store, run_id: str) -> list[ReviewDecision]:
    decisions, legacy = [], 0
    for r in run_store.read_decisions(run_id):
        try:
            decisions.append(ReviewDecision.model_validate(r))
        except ValidationError:  # a pre-step row (e.g. decision "edit", no user_id): no final-state info to export
            legacy += 1
    if legacy:
        typer.echo(f"Skipped {legacy} legacy decision row(s) that do not match the current review schema.", err=True)
    return decisions


@golden_set_app.command("export-labels")
def golden_set_export_labels(
    run_id: str = typer.Option(..., "--run-id", help="Extraction run whose review decisions become labelled cases."),
    out: Path = typer.Option(..., "--out", help="File to write the JSON array of RecordGoldenCase objects to."),
) -> None:
    """Turns a run's reviewer decisions (approve, correct, reject as not disclosed) into cases for
    `golden-set precision`. Escalated and other rejected items are left out."""
    run_store = _run_store()
    decisions = _decisions(run_store, run_id)
    cases = export_cases(run_store, run_id, decisions, schema=load_run_schema(run_store, run_id))
    out.write_text(json.dumps([c.model_dump(mode="json") for c in cases], indent=2))
    typer.echo(f"Wrote {len(cases)} case(s), {sum(len(c.expected) for c in cases)} labelled value(s), to {out}.")


@golden_set_app.command("retrieval")
def golden_set_retrieval(
    run_id: str = typer.Option(None, "--run-id", help="Reviewed extraction run whose approved citations are the gold spans."),
    cases_file: Path = typer.Option(None, "--cases", help="Committed retrieval cases file (gold spans as text) instead of a reviewed run."),
    documents_dir: Path = typer.Option(
        None, "--documents-dir",
        help="Directory holding <company_id>/ document folders. Defaults to the app's, or the cases file's documents/ sibling.",
    ),
    min_recall: float = typer.Option(None, "--min-recall", min=0.0, max=1.0, help="Exit 1 if recall@evidence_max_chunks is below this."),
    hybrid: bool = typer.Option(None, "--hybrid/--no-hybrid", help="Override hybrid_retrieval_enabled."),
    rerank: bool = typer.Option(None, "--rerank/--no-rerank", help="Override rerank_enabled."),
    tree_context: bool = typer.Option(
        None, "--tree-context/--no-tree-context",
        help="Override tree_context_enabled. On, each document's tree is built first (model calls unless stored).",
    ),
    rerank_candidates: int = typer.Option(None, "--rerank-candidates", min=1, help="Override rerank_candidates."),
    embed_models: str = typer.Option(
        None, "--embed-model", help="Comma-separated embedders to compare: minilm, e5-large, bge-m3."
    ),
    rerank_models: str = typer.Option(
        None, "--rerank-model", help="Comma-separated rerankers to compare: off, cross-encoder, colbert."
    ),
    out: Path = typer.Option(None, "--out", help="Also write the JSON report here (a list of reports when comparing)."),
) -> None:
    """Replays each reviewed field's evidence selection and reports how often it contains the span a
    reviewer approved (recall@5 and @evidence_max_chunks), plus seconds per field. No LLM calls, except
    building document trees with --tree-context.
    With --cases, the gold spans come from a committed cases file instead of a reviewed run.
    --embed-model / --rerank-model run every combination and print one line each."""
    if (run_id is None) == (cases_file is None):
        typer.echo("Pass exactly one of --cases or --run-id.", err=True)
        raise typer.Exit(2)
    settings = get_settings()
    overrides = {"hybrid_retrieval_enabled": hybrid, "rerank_enabled": rerank, "rerank_candidates": rerank_candidates,
                 "tree_context_enabled": tree_context}
    settings = settings.model_copy(update={k: v for k, v in overrides.items() if v is not None})
    compare = embed_models is not None or rerank_models is not None
    embeds = _choices(embed_models, "--embed-model", ("minilm", "e5-large", "bge-m3")) or [settings.embed_model]
    reranks = _choices(rerank_models, "--rerank-model", ("off", "cross-encoder", "colbert")) or [
        settings.rerank_model if settings.rerank_enabled else "off"
    ]
    combos = [(e, r) for e in embeds for r in reranks]
    reports: list[dict] = []
    try:
        for embed_model, rerank_model in combos:
            combo = settings.model_copy(update={"embed_model": embed_model, "rerank_enabled": rerank_model != "off"}
                                        | ({"rerank_model": rerank_model} if rerank_model != "off" else {}))
            if cases_file is not None:
                reports.append(asyncio.run(run_cases_retrieval_eval(
                    cases_file, documents_dir=documents_dir or cases_file.parent / "documents", settings=combo,
                    count_fallback=compare,
                )))
            else:
                run_store = _run_store()
                reports.append(asyncio.run(
                    run_retrieval_eval(
                        run_store, run_id, _decisions(run_store, run_id),
                        documents_dir=documents_dir or settings.documents_dir, settings=combo,
                        count_fallback=compare,
                    )
                ))
    except ValueError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1) from exc
    for (embed_model, rerank_model), report in zip(combos, reports, strict=True):
        if compare:  # without the new options the report is main's
            report["settings"] |= {"embed_model": embed_model, "rerank_model": None if rerank_model == "off" else rerank_model}
    if out:
        out.write_text(json.dumps(reports if compare else reports[0], indent=2))
    report = reports[0]  # every combination ranks the same gold spans
    if "tree_nodes" in report:
        typer.echo(f"Tree context: {report['tree_nodes_without_summary']} of {report['tree_nodes']} nodes have no summary.", err=True)
    if report["stale_spans"]:
        typer.echo(f"Left out {report['stale_spans']} span(s) whose text no longer matches the current parse.", err=True)
    if not report["gold_spans"]:
        typer.echo("No gold spans match the current parse." if cases_file else
                   "No approved, grounded citations that match the current parse: review some items first.", err=True)
        raise typer.Exit(1)
    k = settings.evidence_max_chunks
    below: list[str] = []
    for (embed_model, rerank_model), report in zip(combos, reports, strict=True):
        prefix = f"embed={embed_model} rerank={rerank_model}: " if compare else ""
        suffix = f"; fallback {report['fallback_fields']} field(s)." if compare else "."
        typer.echo(
            f"{prefix}{report['gold_spans']} gold span(s) over {report['fields_ranked']} field(s): recall@5 {report['recall_at_5']:.1%}, "
            f"recall@{k} {report[f'recall_at_{k}']:.1%}; {report['median_seconds_per_field']:.2f}s median, "
            f"{report['max_seconds_per_field']:.2f}s max per field{suffix}"
        )
        if min_recall is not None and report[f"recall_at_{k}"] < min_recall:
            below.append(f"{prefix}recall@{k} {report[f'recall_at_{k}']:.1%} is below the minimum {min_recall:.1%}.")
    for line in below:
        typer.echo(line, err=True)
    if below:
        raise typer.Exit(1)


def _choices(value: str | None, option: str, allowed: tuple[str, ...]) -> list[str]:
    """`value`'s comma-separated items; exit 2 on one not in `allowed`. Empty when the option was not given."""
    items = [v.strip() for v in value.split(",")] if value is not None else []
    if any(v not in allowed for v in items):
        typer.echo(f"{option} must be one of {', '.join(allowed)}", err=True)
        raise typer.Exit(2)
    return items


_CONFIDENCE_BINS = ((0.9, 1.0), (0.7, 0.9), (0.5, 0.7), (0.0, 0.5))


def _ratio(n: int, d: int) -> float | None:
    return round(n / d, 3) if d else None


def _shown(v: float | None) -> str:
    return "n/a" if v is None else f"{v:.3f}"


def _score_split(labels: list[str], rows: list[dict], grounded: int, citations: int) -> dict:
    """One split's metrics over its per-case rows (spec theme-precision-scorecard, slice 1)."""
    put_in = [r for r in rows if r["put_in"]]
    bins = [{"low": low, "high": high, "calls": 0, "correct": 0, "rate": None} for low, high in _CONFIDENCE_BINS]
    for r in rows:
        if r["confidence"] is not None:
            b = next(b for b in bins if r["confidence"] >= b["low"])
            b["calls"] += 1
            b["correct"] += r["correct"]
    for b in bins:
        b["rate"] = _ratio(b["correct"], b["calls"])
    return {
        "companies": len(rows),
        "labels": {label: sum(r["label"] == label for r in rows) for label in labels},
        "not_assessed": sum(not r["assessed"] for r in rows),
        "put_in": len(put_in),
        "precision": _ratio(sum(r["label"] != "not" for r in put_in), len(put_in)),
        "recall_core": _ratio(sum(r["label"] == "core" for r in put_in), sum(r["label"] == "core" for r in rows)),
        "recall_peripheral": _ratio(sum(r["label"] == "peripheral" for r in put_in),
                                    sum(r["label"] == "peripheral" for r in rows)),
        "quotes_found": _ratio(grounded, citations),
        "confidence": bins,
        "cases": rows,
    }


def _theme_set(set_name: str, taxonomy_id: str | None, taxonomy_version: int | None, taxonomies_dir: Path | None):
    """The activity exposure set and its taxonomy, as `golden-set theme` and `funnel-tune` resolve them; exit 1 on a
    missing set, a risk set or a missing taxonomy."""
    from arp.golden_set.exposure import load_set
    from arp.storage.taxonomy_store import TaxonomyStore

    set_dir = Path(__file__).resolve().parents[2] / "tests" / "golden" / "exposure" / set_name
    if not (set_dir / "cases.json").exists():
        set_dir = Path(set_name)
    if not (set_dir / "cases.json").exists():
        typer.echo(f"Golden set not found: {set_name}", err=True)
        raise typer.Exit(1)
    try:
        golden = load_set(set_dir)
    except ValueError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1) from None
    if golden.kind == "risk":
        typer.echo(f"Risk sets can't be scored yet: {golden.set_id}", err=True)
        raise typer.Exit(1)
    settings = get_settings()
    if taxonomy_id is None:
        taxonomy_id = f"tax_{golden.set_id}"
        taxonomy = TaxonomyStore(set_dir / "taxonomies").get(taxonomy_id)
    else:
        taxonomy = TaxonomyStore(taxonomies_dir or settings.taxonomies_dir).get(taxonomy_id, taxonomy_version)
    if taxonomy is None:
        typer.echo(f"Taxonomy not found: {taxonomy_id}", err=True)
        raise typer.Exit(1)
    return golden, taxonomy


@golden_set_app.command("theme")
def golden_set_theme(
    set_name: str = typer.Option(..., "--set", help="Exposure set id under tests/golden/exposure/, or a directory holding cases.json."),
    documents_dir: Path = typer.Option(None, "--documents-dir", help="Holds <case_id>/<doc_type>/<file> per case (default: the app's document sources)."),
    taxonomy_id: str = typer.Option(None, "--taxonomy", help="Default: tax_<set_id>, latest, from <set dir>/taxonomies."),
    taxonomy_version: int = typer.Option(None, "--taxonomy-version", help="Defaults to the latest version."),
    taxonomies_dir: Path = typer.Option(None, "--taxonomies-dir", help="Taxonomy store directory for --taxonomy (default: configured)."),
    split: str = typer.Option("both", "--split", help="tune, holdout or both."),
    min_precision: float = typer.Option(None, "--min-precision", help="Exit 1 if holdout precision is below x."),
    min_recall_core: float = typer.Option(None, "--min-recall-core", help="Exit 1 if holdout core recall is below x."),
    out: Path = typer.Option(None, "--out", help="Write the JSON report."),
) -> None:
    """Scores the theme matching on an activity exposure golden set: precision, recall, quotes found in source and
    confidence vs correct, per split. Writes no run; a run with the holdout split stores its report in scorecards_dir."""
    from datetime import UTC, datetime

    from arp.cli._shared import _registry
    from arp.cli.theme import _CaseFiles
    from arp.ingestion.registry import DocumentSourceRegistry
    from arp.research.pipeline import _match_company
    from arp.schemas.common import CompanyRef
    from arp.schemas.thematic import MatchVerdict

    if split not in ("tune", "holdout", "both"):
        typer.echo("--split must be one of tune, holdout, both", err=True)
        raise typer.Exit(2)
    settings = get_settings()
    golden, taxonomy = _theme_set(set_name, taxonomy_id, taxonomy_version, taxonomies_dir)
    if split == "tune" and (min_precision is not None or min_recall_core is not None):
        typer.echo("The gate needs the holdout split.", err=True)
        raise typer.Exit(1)

    splits = ["tune", "holdout"] if split == "both" else [split]
    registry = DocumentSourceRegistry([_CaseFiles(documents_dir)]) if documents_dir is not None else _registry()

    async def run() -> dict:
        llm, verifier = build_llm_client(settings), build_verifier_llm_client(settings)
        scored = {}
        for name in splits:
            rows, grounded, citations = [], 0, 0
            for case in (c for c in golden.cases if c.split == name):
                result = await _match_company(CompanyRef(company_id=case.case_id, name=case.company, isin=case.isin),
                                              taxonomy.theme, registry=registry, llm=llm, verifier_llm=verifier,
                                              settings=settings)
                matches = result.matches
                no_evidence = [m.advocate is not None and m.advocate.stance == "No evidence found" for m in matches]
                assessed = not all(n and m.verdict == MatchVerdict.UNCERTAIN for n, m in zip(no_evidence, matches, strict=True))
                adjudicated = [m for n, m in zip(no_evidence, matches, strict=True) if m.advocate is not None and not n]
                deciding = max(adjudicated, key=lambda m: (m.verdict == MatchVerdict.INCLUDE, m.confidence), default=None)
                included = [m for m in matches if m.verdict == MatchVerdict.INCLUDE]
                grounded += sum(c.grounded for m in included for c in m.citations)
                citations += sum(len(m.citations) for m in included)
                rows.append({"case_id": case.case_id, "label": case.label, "assessed": assessed, "put_in": bool(included),
                             "confidence": None if deciding is None else deciding.confidence,
                             "correct": None if deciding is None else
                             (deciding.verdict == MatchVerdict.INCLUDE) == (case.label != "not")})
            scored[name] = _score_split(golden.labels, rows, grounded, citations)
        return scored

    scored = asyncio.run(run())
    report = {"set_id": golden.set_id, "taxonomy_id": taxonomy.taxonomy_id, "taxonomy_version": taxonomy.version,
              "created_at": datetime.now(UTC).isoformat(), "splits": scored}
    for name, s in scored.items():
        labels = ", ".join(f"{label} {n}" for label, n in s["labels"].items())
        typer.echo(f"split: {name}\ncompanies: {s['companies']} ({labels})\nnot assessed: {s['not_assessed']}\n"
                   f"put in: {s['put_in']}\nprecision: {_shown(s['precision'])}\nrecall core: {_shown(s['recall_core'])}\n"
                   f"recall peripheral: {_shown(s['recall_peripheral'])}\nquotes found in source: {_shown(s['quotes_found'])}")
        for b in s["confidence"]:
            typer.echo(f"confidence {b['low']:.2f}-{b['high']:.2f}: calls {b['calls']}, correct {b['correct']}, rate {_shown(b['rate'])}")
    if out is not None:
        out.write_text(json.dumps(report, indent=2))
    if "holdout" not in scored:
        return
    settings.scorecards_dir.mkdir(parents=True, exist_ok=True)
    (settings.scorecards_dir / f"{taxonomy.taxonomy_id}_v{taxonomy.version}.json").write_text(json.dumps(report, indent=2))
    failed = False
    for label, value, minimum in (("precision", scored["holdout"]["precision"], min_precision),
                                  ("recall core", scored["holdout"]["recall_core"], min_recall_core)):
        if minimum is not None and (value is None or value < minimum):
            typer.echo(f"Holdout {label} {_shown(value)} is below {minimum}.", err=True)
            failed = True
    if failed:
        raise typer.Exit(1)


@golden_set_app.command("funnel-tune")
def golden_set_funnel_tune(
    set_name: str = typer.Option(..., "--set", help="Exposure set id under tests/golden/exposure/, or a directory holding cases.json."),
    documents_dir: Path = typer.Option(None, "--documents-dir", help="Holds <case_id>/<doc_type>/<file> per case (default: the app's document sources)."),
    taxonomy_id: str = typer.Option(None, "--taxonomy", help="Default: tax_<set_id>, latest, from <set dir>/taxonomies."),
    taxonomy_version: int = typer.Option(None, "--taxonomy-version", help="Defaults to the latest version."),
    taxonomies_dir: Path = typer.Option(None, "--taxonomies-dir", help="Taxonomy store directory for --taxonomy (default: configured)."),
    min_recall: float = typer.Option(0.95, "--min-recall", help="Share of assessed positives the funnel must keep."),
) -> None:
    """Fits the theme funnel's t_rerank and t_entail on the set's tune half, checks them on its holdout half and,
    only when the holdout recall meets --min-recall, writes them as the theme's tuned entry. No LLM call."""
    from datetime import UTC, datetime

    from arp.cli._shared import _registry
    from arp.cli.theme import _CaseFiles
    from arp.ingestion.registry import DocumentSourceRegistry
    from arp.research.funnel import funnel_query, pair_scores
    from arp.research.funnel_thresholds import _DEFAULT_PATH, thresholds_for
    from arp.research.match_graph import _funnel_content_store
    from arp.schemas.common import CompanyRef

    settings = get_settings()
    golden, taxonomy = _theme_set(set_name, taxonomy_id, taxonomy_version, taxonomies_dir)
    theme = taxonomy.theme
    path = settings.funnel_thresholds_path or _DEFAULT_PATH
    thresholds = thresholds_for(theme.theme_id, path)
    registry = DocumentSourceRegistry([_CaseFiles(documents_dir)]) if documents_dir is not None else _registry()
    store = _funnel_content_store(settings)
    scored: dict[str, list] = {"tune": [], "holdout": []}  # (label, (R, D) per activity, or None: not assessed)
    for case in (c for c in golden.cases if c.split in scored):
        docs = asyncio.run(registry.fetch_all(CompanyRef(company_id=case.case_id, name=case.company, isin=case.isin)))
        try:
            pairs = [pair_scores(docs, a, thresholds, store, funnel_query(theme, a)) for a in theme.activities] if docs else None
        except Exception as exc:  # noqa: BLE001 - any model failure ends the tune with nothing written
            typer.echo(f"The funnel models could not run: {exc}", err=True)
            raise typer.Exit(1) from None
        scored[case.split].append((case.label, pairs))

    def kept(pairs, tr, te):  # the funnel's own pass rule
        return any(p is not None and (p[0] is None or (p[0] >= tr and p[1] is not None and p[1] >= te)) for p in pairs)

    def counts(name, tr, te):  # kept positives, assessed positives, kept `not`, assessed `not`
        pos = [p for label, p in scored[name] if p is not None and label != "not"]
        neg = [p for label, p in scored[name] if p is not None and label == "not"]
        return sum(kept(p, tr, te) for p in pos), len(pos), sum(kept(p, tr, te) for p in neg), len(neg)

    def block(name, c):
        not_assessed = sum(p is None for _, p in scored[name])
        typer.echo(f"{name}: assessed positives {c[1]}, assessed not {c[3]}, not assessed {not_assessed}")

    tune_pairs = [p for _, ps in scored["tune"] if ps for p in ps if p is not None]
    fits = [(counts("tune", tr, te), tr, te)
            for tr in {p[0] for p in tune_pairs if p[0] is not None} for te in {p[1] for p in tune_pairs if p[1] is not None}]
    good = [f for f in fits if f[0][1] and f[0][0] / f[0][1] >= min_recall]
    best = min(good, key=lambda f: (f[0][2], -f[0][0], f[2], f[1]), default=None)
    block("tune", counts("tune", 0.0, 0.0))
    if best is None:
        typer.echo(f"No thresholds keep {min_recall} of tune positives; thresholds not written.")
        raise typer.Exit(1)
    tc, tr, te = best
    hc = counts("holdout", tr, te)
    holdout_recall = hc[0] / hc[1] if hc[1] else None
    typer.echo(f"fitted: t_rerank {tr:.3f}, t_entail {te:.3f}, k1 {int(thresholds['k1'])}, k2 {int(thresholds['k2'])}\n"
               f"tune recall: {_shown(tc[0] / tc[1])} ({tc[0]}/{tc[1]})\n"
               f"tune not kept: {_shown(_ratio(tc[2], tc[3]))} ({tc[2]}/{tc[3]})")
    block("holdout", hc)
    typer.echo(f"holdout recall: {_shown(holdout_recall)} ({hc[0]}/{hc[1]})\n"
               f"holdout not kept: {_shown(_ratio(hc[2], hc[3]))} ({hc[2]}/{hc[3]})")
    if holdout_recall is None or holdout_recall < min_recall:
        typer.echo(f"Holdout recall {_shown(holdout_recall)} is below {min_recall}; thresholds not written.")
        raise typer.Exit(1)
    data = json.loads(path.read_text())
    data[theme.theme_id] = {"k1": thresholds["k1"], "k2": thresholds["k2"], "t_rerank": tr, "t_entail": te, "tuned": {
        "set_id": golden.set_id, "taxonomy_id": taxonomy.taxonomy_id, "taxonomy_version": taxonomy.version,
        "created_at": datetime.now(UTC).isoformat(), "min_recall": min_recall, "tune_recall": round(tc[0] / tc[1], 3),
        "holdout_recall": round(holdout_recall, 3), "holdout_positives": hc[1]}}
    path.write_text(json.dumps(data, indent=2) + "\n")
    typer.echo(f"Holdout recall {_shown(holdout_recall)} meets {min_recall}; wrote {theme.theme_id} to {path}.")


@golden_set_app.command("calibrate")
def golden_set_calibrate(
    reports: list[Path] = typer.Option(..., "--report", help="A JSON report of `arp golden-set theme`; repeatable."),
) -> None:
    """Pools the tune confidence tables of theme reports into the confidence calibration file (holdout is ignored)."""
    from datetime import UTC, datetime

    bins = [{"low": low, "high": high, "calls": 0, "correct": 0, "rate": None} for low, high in _CONFIDENCE_BINS]
    for report in reports:
        tune = json.loads(report.read_text()).get("splits", {}).get("tune")
        if tune is None:
            typer.echo(f"{report} has no tune split.", err=True)
            raise typer.Exit(1)
        for b, t in zip(bins, tune["confidence"], strict=True):
            b["calls"] += t["calls"]
            b["correct"] += t["correct"]
    for b in bins:
        b["rate"] = _ratio(b["correct"], b["calls"]) if b["calls"] >= 5 else None
        typer.echo(f"{b['low']:.2f}-{b['high']:.2f}: " + (f"rate {b['rate']:.3f} from {b['calls']} calls" if b["rate"] is not None
                                                          else f"{b['calls']} calls, too few; raw confidence kept"))
    settings = get_settings()
    path = settings.confidence_calibration_path or settings.scorecards_dir / "confidence_calibration.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"created_at": datetime.now(UTC).isoformat(), "reports": [str(r) for r in reports],
                                "bins": bins}, indent=2))
