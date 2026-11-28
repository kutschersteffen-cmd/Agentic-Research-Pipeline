import { BatchToggle } from "../components/BatchToggle";
import { Fragment, useEffect, useMemo, useState } from "react";
import { FileLink } from "../components/FileLink";
import { api } from "../api/client";
import { RunProgress } from "../components/RunProgress";
import { UniversePicker } from "../components/UniversePicker";
import { InputPicker } from "../components/InputPicker";
import { ConfidenceBadge, VerdictBadge } from "../components/ConfidenceBadge";
import { CitationList } from "../components/CitationList";
import { SourcePanel, type ActiveSource } from "../components/SourcePanel";
import type { ActivityCatalogueMapping, ActivityDefinition, CompanyMatch, RunQuality, Taxonomy, ThemeDefinition } from "../types";
import { activatable } from "../lib/activatable";
import { ProposedTag } from "../components/ProposedTag";
import { ThemeLayersTable } from "../components/ThemeLayersTable";
import { errorDetail } from "../lib/themeLayers";
import { activityOptions, companies as companiesWord, savedDraftLine } from "../lib/themeBuilder";
import { DraftInput } from "../components/DraftInput";
import { listText, parseList } from "../lib/draftInput";

const EXPOSURE_RANK: Record<string, number> = { pure_play: 3, significant: 2, minor: 1, none: 0 };
const EXPOSURE_LABEL: Record<string, string> = { pure_play: "Pure play", significant: "Significant", minor: "Minor", none: "None" };

interface Props {
  onSendToArgus?: (path: string) => Promise<void>;
  pendingTaxonomyId?: string | null;
  /** Called once the pending taxonomy has been taken (loaded, or found missing), so it is not loaded again. */
  onPendingTaxonomyTaken?: () => void;
  /** A stored run to open, from `#/theme/<run id>`. */
  initialRunId?: string | null;
}

export function ThemeBuilder({ onSendToArgus, pendingTaxonomyId, onPendingTaxonomyTaken, initialRunId }: Props = {}) {
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [theme, setTheme] = useState<ThemeDefinition | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [universePath, setUniversePath] = useState<string | null>(null);
  const [companyCount, setCompanyCount] = useState(0);
  const [runId, setRunId] = useState<string | null>(initialRunId ?? null);
  const [results, setResults] = useState<CompanyMatch[]>([]);
  const [expanded, setExpanded] = useState<string | null>(null);
  const [quality, setQuality] = useState<RunQuality | "missing" | "error" | null>(null);
  const [batch, setBatch] = useState(false);
  const [useSampleIo, setUseSampleIo] = useState(false);
  const [taxonomies, setTaxonomies] = useState<Taxonomy[]>([]);
  const [selectedTaxonomyId, setSelectedTaxonomyId] = useState("");
  const [loadedTaxonomy, setLoadedTaxonomy] = useState<Taxonomy | null>(null);
  const [versions, setVersions] = useState<Taxonomy[]>([]);
  const [schemaReleased, setSchemaReleased] = useState<boolean | null>(null);
  const [cataloguePath, setCataloguePath] = useState<string | null>(null);
  const [catalogueStatus, setCatalogueStatus] = useState("");
  const [catalogueMappings, setCatalogueMappings] = useState<ActivityCatalogueMapping[]>([]);
  const [mappingBusy, setMappingBusy] = useState(false);
  const [verdictFilter, setVerdictFilter] = useState("all");
  const [activityFilter, setActivityFilter] = useState("all");
  const [flaggedOnly, setFlaggedOnly] = useState(false);
  const [sortBy, setSortBy] = useState<"confidence_desc" | "confidence_asc" | "exposure_desc" | "name_asc">("exposure_desc");
  const [sendBusy, setSendBusy] = useState(false);
  const [sendStatus, setSendStatus] = useState("");
  const [sentUniverse, setSentUniverse] = useState<{ path: string; count: number } | null>(null);
  const [activeSource, setActiveSource] = useState<ActiveSource | null>(null);
  const [savedDraft, setSavedDraft] = useState<Taxonomy | null>(null);

  const [taxonomiesLoaded, setTaxonomiesLoaded] = useState(false);
  useEffect(() => {
    api.listTaxonomies().then((res) => setTaxonomies((res as { taxonomies: Taxonomy[] }).taxonomies)).catch(() => {}).finally(() => setTaxonomiesLoaded(true));
  }, []);

  // A taxonomy sent over from the Taxonomy Library's "Use in Thematic
  // Universe" button arrives here as an id -- load it as soon as the
  // taxonomy list itself has loaded, same as picking it from the dropdown
  // by hand.
  // It is taken once, on the first loaded list: later list changes and later visits load nothing.
  useEffect(() => {
    if (!pendingTaxonomyId || !taxonomiesLoaded) return;
    loadTaxonomyById(pendingTaxonomyId);
    onPendingTaxonomyTaken?.();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pendingTaxonomyId, taxonomiesLoaded]);

  async function decompose() {
    setBusy(true);
    setError(null);
    try {
      const drafted = (await api.decomposeTheme(name, description)) as ThemeDefinition;
      setTheme(drafted);
      setLoadedTaxonomy(null);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function saveAsDraft() {
    if (!theme) return;
    setBusy(true);
    setError(null);
    try {
      const created = (await api.createTaxonomy({ name, description, derivation_method: "llm_draft", theme })) as Taxonomy;
      setTaxonomies((ts) => [...ts, created]);
      setSelectedTaxonomyId(created.taxonomy_id);
      setVersions([created]);
      loadVersion(created);
      setSavedDraft(created);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  function loadTaxonomyById(taxonomyId: string) {
    const t = taxonomies.find((tax) => tax.taxonomy_id === taxonomyId);
    if (!t) return;
    setSelectedTaxonomyId(taxonomyId);
    loadVersion(t);
    setVersions([t]);
    api.listTaxonomyVersions(taxonomyId).then((r) => setVersions([...r.versions].reverse())).catch(() => {});
  }

  function loadVersion(t: Taxonomy) {
    setName(t.theme.name);
    setDescription(t.theme.description);
    setTheme(t.theme);
    setLoadedTaxonomy(t);
  }

  // Only a ratified version whose generated schema is released can run.
  useEffect(() => {
    setSchemaReleased(null);
    if (loadedTaxonomy?.status !== "ratified") return;
    let stale = false; // a slower answer for a version no longer selected must not land
    api
      .getTaxonomySchema(loadedTaxonomy.taxonomy_id, loadedTaxonomy.version)
      .then((s) => !stale && setSchemaReleased(!!s.release_flag))
      .catch(() => !stale && setSchemaReleased(false));
    return () => {
      stale = true;
    };
  }, [loadedTaxonomy]);

  const runBlocked = !loadedTaxonomy
    ? "Load a ratified taxonomy version first."
    : loadedTaxonomy.status !== "ratified"
      ? "Ratify this version and release its schema first."
      : schemaReleased === false
        ? "Release this version's schema in the Taxonomy Library first."
        : theme && JSON.stringify(theme) !== JSON.stringify(loadedTaxonomy.theme)
          ? "Save the edits as a new taxonomy version, ratify it and release its schema to run."
          : null;

  function loadFromTaxonomy() {
    loadTaxonomyById(selectedTaxonomyId);
  }

  function updateActivity(idx: number, patch: Partial<ActivityDefinition>) {
    if (!theme) return;
    const activities = theme.activities.map((a, i) => (i === idx ? { ...a, ...patch } : a));
    setTheme({ ...theme, activities });
  }

  function removeActivity(idx: number) {
    if (!theme) return;
    setTheme({ ...theme, activities: theme.activities.filter((_, i) => i !== idx) });
  }

  async function startRun() {
    if (!loadedTaxonomy) return;
    if (!universePath) return setError("Choose the company universe first.");
    setBusy(true);
    setError(null);
    try {
      const res = await api.startThemeRun({
        taxonomy_id: loadedTaxonomy.taxonomy_id,
        taxonomy_version: loadedTaxonomy.version,
        universe_path: universePath,
        use_sample_io: useSampleIo,
        batch,
        ...(cataloguePath && catalogueMappings.length > 0
          ? { revenue_catalogue_path: cataloguePath, catalogue_mapping: catalogueMappings }
          : {}),
      });
      setRunId(res.run_id);
      setResults([]);
      // The address names the run (reloadable, shareable) without remounting the form.
      history.replaceState(null, "", `#/theme/${encodeURIComponent(res.run_id)}`);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function uploadCatalogue(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    setCatalogueStatus("Uploading...");
    try {
      const res = await api.rawUpload(file);
      setCataloguePath(res.path);
      setCatalogueStatus(`Ready: ${file.name}`);
      setCatalogueMappings([]);
    } catch (err) {
      setCatalogueStatus(`Upload failed: ${(err as Error).message}`);
    }
  }

  async function suggestMapping() {
    if (!cataloguePath || !loadedTaxonomy) return;
    setMappingBusy(true);
    setError(null);
    try {
      const res = (await api.suggestCatalogueMapping({
        taxonomy_id: loadedTaxonomy.taxonomy_id,
        taxonomy_version: loadedTaxonomy.version,
        catalogue_path: cataloguePath,
      })) as { mappings: ActivityCatalogueMapping[] };
      setCatalogueMappings(res.mappings);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setMappingBusy(false);
    }
  }

  function updateMappingLabels(idx: number, labelsText: string) {
    setCatalogueMappings((prev) =>
      prev.map((m, i) => (i === idx ? { ...m, matched_labels: parseList(labelsText) } : m))
    );
  }

  function activityName(activityId: string): string {
    return theme?.activities.find((a) => a.activity_id === activityId)?.name ?? activityId;
  }

  // A run opened from #/theme/<run id> shows its stored results straight away.
  // A run started meanwhile changes runId, which drops this response.
  useEffect(() => {
    if (!initialRunId || runId !== initialRunId) return;
    let current = true;
    api
      .getThemeResults(initialRunId)
      .then((res) => current && setResults((res as { results: CompanyMatch[] }).results))
      .catch((e) => current && setError(errorDetail(e)));
    return () => {
      current = false;
    };
  }, [initialRunId, runId]);

  useEffect(() => {
    if (!runId) return;
    let current = true;
    setQuality(null);
    api
      .getThemeQuality(runId)
      .then((q) => current && setQuality(q))
      .catch((e: Error) => current && setQuality(e.message.startsWith("404") ? "missing" : "error"));
    return () => {
      current = false;
    };
  }, [runId]);

  async function refreshResults() {
    if (!runId) return;
    const res = (await api.getThemeResults(runId)) as { results: CompanyMatch[] };
    setResults(res.results);
  }

  const filteredResults = useMemo(() => {
    let rows = results;
    if (verdictFilter !== "all") rows = rows.filter((m) => m.verdict === verdictFilter);
    if (activityFilter !== "all") rows = rows.filter((m) => m.activity_id === activityFilter);
    if (flaggedOnly) rows = rows.filter((m) => m.flagged_for_review);
    const sorted = [...rows];
    const conf = (m: CompanyMatch) => m.calibrated_confidence ?? m.confidence;
    switch (sortBy) {
      case "confidence_desc":
        sorted.sort((a, b) => conf(b) - conf(a));
        break;
      case "confidence_asc":
        sorted.sort((a, b) => conf(a) - conf(b));
        break;
      case "exposure_desc":
        sorted.sort(
          (a, b) =>
            (EXPOSURE_RANK[b.exposure_estimate] ?? 0) - (EXPOSURE_RANK[a.exposure_estimate] ?? 0) ||
            conf(b) - conf(a) ||
            a.name.localeCompare(b.name)
        );
        break;
      case "name_asc":
        sorted.sort((a, b) => a.name.localeCompare(b.name));
        break;
    }
    return sorted;
  }, [results, verdictFilter, activityFilter, flaggedOnly, sortBy]);

  async function sendToExtraction() {
    setSendBusy(true);
    setSendStatus("");
    setSentUniverse(null);
    try {
      const seen = new Set<string>();
      const companies = filteredResults
        .filter((m) => (seen.has(m.company_id) ? false : (seen.add(m.company_id), true)))
        .map((m) => ({ company_id: m.company_id, name: m.name, ticker: m.ticker }));
      if (companies.length === 0) {
        setSendStatus("No companies match the current filters.");
        return;
      }
      const res = await api.universeFromCompanies(companies, `${theme?.name ?? "theme"}_screen`);
      setSendStatus(`Saved ${companiesWord(res.company_count)} as a universe.`);
      setSentUniverse({ path: res.path, count: res.company_count });
    } catch (err) {
      setSendStatus(`Failed: ${(err as Error).message}`);
    } finally {
      setSendBusy(false);
    }
  }

  return (
    <div className="page">
      <h1>Thematic Universe</h1>
      <p className="help-text">Break a theme into checkable activities, then screen a universe against each one. An advocate, an opponent and an adjudicator argue every call, with grounded citations.</p>

      <section className="card">
        <h2>1. Define the theme</h2>
        <label className="field-label">
          Macro theme name
          <input value={name} onChange={(e) => setName(e.target.value)} />
        </label>
        <label className="field-label">
          Description
          <textarea rows={3} value={description} onChange={(e) => setDescription(e.target.value)} />
        </label>
        <button onClick={decompose} disabled={busy || !name.trim()}>
          Decompose into activities
        </button>
        {theme && !loadedTaxonomy && (
          <button className="secondary" onClick={saveAsDraft} disabled={busy}>
            Save as taxonomy draft
          </button>
        )}
        {savedDraft && loadedTaxonomy?.taxonomy_id === savedDraft.taxonomy_id && (
          <p className="status-text" role="status">
            {savedDraftLine(savedDraft.name)} <a href="#/taxonomy">Open the Taxonomy Library</a>
          </p>
        )}

        <p className="help-text" style={{ marginTop: 16 }}>
          Or load an existing, versioned taxonomy from the Taxonomy Library instead of drafting a new one:
        </p>
        <div className="inline-fields">
          <InputPicker kind="taxonomy" label="Saved taxonomy" value={selectedTaxonomyId} onChange={(o) => setSelectedTaxonomyId(o?.id ?? "")} autoSelect />
          <button onClick={loadFromTaxonomy} disabled={!selectedTaxonomyId}>
            Load
          </button>
          {loadedTaxonomy && versions.length > 0 && (
            <label className="field-label">
              Version
              <select
                value={loadedTaxonomy.version}
                onChange={(e) => {
                  const v = versions.find((x) => x.version === Number(e.target.value));
                  if (v) loadVersion(v);
                }}
              >
                {versions.map((v) => (
                  <option key={v.version} value={v.version}>
                    v{v.version} · {v.status}
                  </option>
                ))}
              </select>
            </label>
          )}
        </div>
        {loadedTaxonomy && (
          <p className="status-text">
            Loaded {loadedTaxonomy.name} v{loadedTaxonomy.version} ({loadedTaxonomy.derivation_method},{" "}
            {loadedTaxonomy.status}) — {loadedTaxonomy.theme.activities.length} activities. Edits below are local to
            this run and aren't saved back to the taxonomy; use the Taxonomy Library to save changes permanently.
          </p>
        )}
      </section>

      {theme && (
        <section className="card">
          <h2>2. Review &amp; edit activities</h2>
          {theme.activities.map((a, idx) => (
            <div className="activity-editor" key={a.activity_id}>
              <input aria-label={`Activity ${idx + 1} name`} value={a.name} onChange={(e) => updateActivity(idx, { name: e.target.value })} />
              <label className="field-label">
                In scope
                <textarea
                  rows={2}
                  value={a.in_scope_description}
                  onChange={(e) => updateActivity(idx, { in_scope_description: e.target.value })}
                />
              </label>
              <label className="field-label">
                Out of scope
                <textarea
                  rows={2}
                  value={a.out_of_scope_description}
                  onChange={(e) => updateActivity(idx, { out_of_scope_description: e.target.value })}
                />
              </label>
              <label className="field-label">
                Seed keywords (comma-separated)
                <DraftInput
                  value={listText(a.seed_keywords)}
                  onText={(t) => updateActivity(idx, { seed_keywords: parseList(t) })}
                />
              </label>
              <button className="link-button" onClick={() => removeActivity(idx)}>
                Remove activity
              </button>
            </div>
          ))}
        </section>
      )}

      <section className="card">
        <h2>3. Choose the company universe</h2>
        <UniversePicker
          onResolved={(path, count) => {
            setUniversePath(path);
            setCompanyCount(count);
          }}
        />
        <label className="checkbox-label">
          <input type="checkbox" checked={useSampleIo} onChange={(e) => setUseSampleIo(e.target.checked)} />
          Also find companies linked to the theme through supply chains (uses sample data)
        </label>
        <p className="help-text">
          Finds companies that never mention the theme but buy from or sell to those that do. The sample data is for trying this out only; for a real run, set ARP_VALUE_CHAIN_DIR on the backend and leave this off.
        </p>

        <p className="help-text" style={{ marginTop: 16 }}>
          Optional: upload a CSV of company revenue and capital spending by activity. Where a company is in the file, its figures are used first; the written debate above is used only when there are none.
        </p>
        <input type="file" accept=".csv" aria-label="Revenue and capital spending file (CSV)" onChange={uploadCatalogue} />
        {catalogueStatus && <p className="status-text">{catalogueStatus}</p>}
        {cataloguePath && !loadedTaxonomy && (
          <p className="help-text">Load a saved taxonomy above first. Matching activities to file labels needs one.</p>
        )}
        {cataloguePath && loadedTaxonomy && (
          <button onClick={suggestMapping} disabled={mappingBusy}>
            Match activities to file labels
          </button>
        )}
        {catalogueMappings.length > 0 && (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Activity</th>
                  <th>Metric</th>
                  <th>Matched labels</th>
                  <th>Rationale</th>
                </tr>
              </thead>
              <tbody>
                {catalogueMappings.map((m, idx) => (
                  <tr key={`${m.activity_id}-${m.metric}`}>
                    <td>{activityName(m.activity_id)}</td>
                    <td>{m.metric}</td>
                    <td>
                      <DraftInput aria-label={`Matched labels for ${activityName(m.activity_id)} ${m.metric}`} value={listText(m.matched_labels)} onText={(t) => updateMappingLabels(idx, t)} />
                    </td>
                    <td className="muted">{m.rationale}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        <BatchToggle checked={batch} onChange={setBatch} />
        <div className="toolbar">
          <button onClick={startRun} disabled={busy || !!runBlocked || schemaReleased !== true}>
            Run screen against {companyCount ? `${companyCount} companies` : "your companies (upload them first)"}
          </button>
          {runBlocked && <span className="muted" role="status">{runBlocked}</span>}
        </div>
      </section>

      {error && <p className="error-text" role="alert">{error}</p>}

      {runId && (
        <section className="card">
          <h2>4. Run progress</h2>
          <RunProgress runId={runId} onFinish={() => refreshResults().catch((e) => setError(errorDetail(e)))} />
          <div className="toolbar">
            <button onClick={() => refreshResults().catch((e) => setError(errorDetail(e)))}>Refresh results</button>
            <FileLink url={api.exportRunCsvUrl(runId)} name={`${runId}.csv`}>
              Export CSV
            </FileLink>
          </div>
          <section aria-labelledby="run-quality-heading">
            <h3 id="run-quality-heading">Run quality</h3>
            {quality === "missing" && <p className="muted">Not measured on a golden set yet.</p>}
            {quality === "error" && <p className="error-text">Run quality could not be loaded.</p>}
            {quality && typeof quality === "object" && (
              <div className="metric-grid">
                {([
                  ["Precision", quality.precision?.toFixed(2)],
                  ["Recall, core", quality.recall_core?.toFixed(2)],
                  ["Quotes found in source", quality.quotes_found == null ? null : `${Math.round(quality.quotes_found * 100)}%`],
                  ["Checked on", `${quality.holdout_companies} holdout companies`],
                ] as const).map(([label, value]) => (
                  <div key={label} className="metric-tile">
                    <span className="metric-tile-label">{label}</span>
                    <span className="metric-tile-value">{value ?? "n/a"}</span>
                  </div>
                ))}
              </div>
            )}
          </section>
          {results.length > 0 && (
            <>
              <div className="inline-fields">
                <select aria-label="Filter by verdict" value={verdictFilter} onChange={(e) => setVerdictFilter(e.target.value)}>
                  <option value="all">All verdicts</option>
                  <option value="include">Include</option>
                  <option value="exclude">Exclude</option>
                  <option value="uncertain">Uncertain</option>
                </select>
                <select aria-label="Filter by activity" value={activityFilter} onChange={(e) => setActivityFilter(e.target.value)}>
                  <option value="all">All activities</option>
                  {activityOptions(theme, results).map((a) => (
                    <option key={a.id} value={a.id}>
                      {a.name}
                    </option>
                  ))}
                </select>
                <label className="checkbox-label">
                  <input type="checkbox" checked={flaggedOnly} onChange={(e) => setFlaggedOnly(e.target.checked)} />
                  Flagged for review only
                </label>
                <select aria-label="Sort results" value={sortBy} onChange={(e) => setSortBy(e.target.value as typeof sortBy)}>
                  <option value="exposure_desc">Sort: strongest exposure first</option>
                  <option value="confidence_desc">Sort: confidence (high to low)</option>
                  <option value="confidence_asc">Sort: confidence (low to high)</option>
                  <option value="name_asc">Sort: company name (A-Z)</option>
                </select>
              </div>
              <p className="muted">
                Showing {filteredResults.length} of {results.length} results.
              </p>
              <div className="toolbar">
                <button onClick={sendToExtraction} disabled={sendBusy || filteredResults.length === 0}>
                  Save {companiesWord(new Set(filteredResults.map((m) => m.company_id)).size)} as a universe
                </button>
                {sentUniverse && (
                  <button
                    disabled={sendBusy}
                    onClick={() => onSendToArgus?.(sentUniverse.path).catch((err) => setSendStatus(`Failed: ${(err as Error).message}`))}
                  >
                    Argus &rarr;
                  </button>
                )}
              </div>
              {sendStatus && <p className="status-text">{sendStatus}</p>}
            </>
          )}
          {filteredResults.length > 0 && (
            <div className="split-review">
              <div className="split-review-main">
                <div className="table-wrap">
                    <table className="data-table">
                    <thead>
                      <tr>
                        <th>Company</th>
                        <th>Activity</th>
                        <th>Verdict</th>
                        <th>Exposure</th>
                        <th>Confidence</th>
                        <th>Source</th>
                        <th>Structural</th>
                        <th>Review</th>
                      </tr>
                    </thead>
                    <tbody>
                    {filteredResults.map((m) => {
                      const key = `${m.company_id}:${m.activity_id}`;
                      const io = m.indirect_exposure;
                      const revenue = m.revenue_exposure?.revenue;
                      return (
                        <Fragment key={key}>
                          <tr {...activatable(() => setExpanded(expanded === key ? null : key), expanded === key)} className="clickable-row">
                            <td>{m.name} {m.ticker && <span className="muted">({m.ticker})</span>}</td>
                            <td>{m.activity_name}</td>
                            <td><VerdictBadge verdict={m.verdict} /></td>
                            <td>{EXPOSURE_LABEL[m.exposure_estimate] ?? m.exposure_estimate}</td>
                            <td><ConfidenceBadge value={m.calibrated_confidence ?? m.confidence} /></td>
                            <td>
                              {revenue && revenue.value_pct != null ? (
                                <span className={revenue.source === "catalogue" ? "badge badge-high" : "badge badge-mid"}>
                                  {revenue.source} ({(revenue.value_pct * 100).toFixed(1)}%)
                                </span>
                              ) : (
                                <span className="muted">qualitative</span>
                              )}
                            </td>
                            <td>
                              {io ? (
                                <span className="muted">
                                  &uarr;{Math.round(io.upstream_exposure * 100)}% &darr;{Math.round(io.downstream_exposure * 100)}%
                                </span>
                              ) : (
                                ""
                              )}
                            </td>
                            <td>{m.flagged_for_review ? <ProposedTag /> : ""}</td>
                          </tr>
                          {expanded === key && (
                            <tr>
                              <td colSpan={8} className="detail-cell">
                                <p><strong>Rationale:</strong> {m.adjudicator_rationale}</p>
                                {m.calibrated_confidence != null && (
                                  <p>Confidence: correct {Math.round(m.calibrated_confidence * 10)} in 10 at this level</p>
                                )}
                                <p><strong>Citations:</strong></p>
                                <CitationList citations={m.citations} onOpenSource={setActiveSource} />
                                {m.revenue_exposure && (
                                  <>
                                    <p><strong>Revenue/CapEx exposure:</strong></p>
                                    <ul>
                                      <li>
                                        Revenue: {m.revenue_exposure.revenue.value_pct != null ? `${(m.revenue_exposure.revenue.value_pct * 100).toFixed(1)}%` : "unresolved"}
                                        {" "}({m.revenue_exposure.revenue.source})
                                        {m.revenue_exposure.revenue.matched_catalogue_labels.length > 0 &&
                                          ` — ${m.revenue_exposure.revenue.matched_catalogue_labels.join(", ")}`}
                                      </li>
                                      <li>
                                        CapEx: {m.revenue_exposure.capex.value_pct != null ? `${(m.revenue_exposure.capex.value_pct * 100).toFixed(1)}%` : "unresolved"}
                                        {" "}({m.revenue_exposure.capex.source})
                                        {m.revenue_exposure.capex.matched_catalogue_labels.length > 0 &&
                                          ` — ${m.revenue_exposure.capex.matched_catalogue_labels.join(", ")}`}
                                      </li>
                                      <li className="muted">Sector-relevant to this company: {m.revenue_exposure.sector_relevant ? "yes" : "no"}</li>
                                    </ul>
                                  </>
                                )}
                                {io && (
                                  <>
                                    <p>
                                      <strong>Indirect (structural) exposure:</strong> {io.isic_label ?? io.isic_code}{" "}
                                      {io.core_sector && <span className="badge badge-high">core sector</span>}
                                    </p>
                                    <ul>
                                      <li>Upstream exposure: {(io.upstream_exposure * 100).toFixed(1)}% — share of this industry's total input requirement traceable to the activity's core sectors</li>
                                      <li>Downstream exposure: {(io.downstream_exposure * 100).toFixed(1)}% — share of this industry's output propagation landing in the activity's core sectors</li>
                                      <li className="muted">Computed from {io.icio_edition}</li>
                                    </ul>
                                  </>
                                )}
                              </td>
                            </tr>
                          )}
                        </Fragment>
                      );
                    })}
                    </tbody>
                  </table>
                </div>
              </div>
              {activeSource && <SourcePanel source={activeSource} onClose={() => setActiveSource(null)} />}
            </div>
          )}
        </section>
      )}

      {runId && <ThemeLayersTable runId={runId} results={results} />}
    </div>
  );
}
