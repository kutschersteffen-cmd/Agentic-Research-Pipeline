import { plainDetail } from "../lib/setupErrors";
import { clearToken, getToken } from "../lib/auth";
import type { Plan } from "../lib/plans";
import type { Board, BoardBlock } from "../lib/board";
import { filenameFromDisposition, inlineSafe } from "../lib/files";
import { profileEmbedParams } from "../lib/biEmbed";
import { cockpitPath } from "../lib/cockpit";
import type { RowLineage } from "../lib/lineage";
import type { Me } from "../lib/reviewKeys";
import type {
  AuthoritativeValue,
  Objective,
  WatchItemKind,
  WatchTopic,
  EvidenceSuggestion,
  WatchCheckResult,
  FindCommitmentsResult,
  ArgusDraft,
  ArgusFlow,
  Cockpit,
  FlowProgress,
  WorkbenchResponse,
  CompanyBallot,
  ClientEscalationPreview,
  BenchmarkInfo,
  CaseStudy,
  ClientReport,
  TrackedCommitment,
  TrackedEngagement,
  InteractionType,
  OutreachDraft,
  StyleFlag,
  ProgramMonitor,
  ProgramParams,
  ProgramRun,
  ProgramSimulation,
  ProgramVersion,
  CoveragePreview,
  EscalationPreview,
  EscalationRecommendation,
  MonitoringPreview,
  MonitoringTrigger,
  IssueCatalogue,
  ResearchDossier,
  StewardPolicyId,
  StewardPolicyInfo,
  StewardshipFlow,
  StewardshipStream,
  TriggerEvent,
  UnifiedTrigger,
  VoteRecord,
  VoteReviewDecision,
  VotingPreview,
  HolderStatus,
  IntakeResult,
  XbrlCompanyFiles,
  XbrlFact,
  XbrlPivot,
  XbrlRequiredRow,
  XbrlTag,
  XbrlVerifyRow,
  RfpDocument,
  RfpLibraryEntry,
  RfpProject,
  RfpProjectSummary,
  RefineDocument,
  RefineThread,
  RefineTurn,
  RefineTurnOut,
  DeskChat,
  DeskChatCreated,
  DeskChatSummary,
  DeskCompanies,
  DeskScopeItem,
  DeskStage,
  DeskTurn,
  DeskTurnStarted,
  SignalComparison,
  SignalExperimentDetail,
  SignalExperimentSummary,
  SignalMethod,
  BilateralPick,
  SelectionConfirmed,
  StewardNote,
  StewardNoteList,
  VoteList,
  PortfolioGroup,
  PriorityPreview,
  ProgrammeList,
  ProgrammeDetail,
  SelectionList,
  WorkProgramme,
  Worklist,
  WorklistScopes,
  FundOverlap,
  OverlapMatrix,
} from "../types";
import { tagQuery } from "../lib/xbrlTags";
import { encodeRef, factsUrl, type FactFilters } from "../pages/company/companyQuery";
import type { CompanyFactRow, CompanySearchHit, CompanySummary, CompanyTransition, FactTrail, SimulatedObservation, Taxonomy, RunQuality, ThemeLayers } from "../types";
import type {
  DatasetSummary,
  DecisionComparison,
  DecisionResult,
  EntitySensitivity,
  MechanismConfig,
  MechanismEnvelope,
  RuleGraph,
  RunDecision,
  LevelOverride,
  OverridesView,
  RunScoringKind,
  DataIssue,
  SmartSearchAnswer,
  OutputItem,
  OutputKind,
  FeedRow,
  SecurityMasterStatus,
  UnmatchedSecurity,
  TemplateMatch,
  Alert,
  AlertRule,
  AlertStatus,
  ConstructionSpec,
  IndexCalibration,
  IndexCatalogue,
  IndexStartingUniverse,
  IndexStartingUniverseDetail,
  IndexReviewResult,
  CompanyRef,
  DataPointSchema,
  RuleSuggestions,
  DemoSeedSummary,
  EmergingThemeCandidate,
  EmergingThemesScheduleConfig,
  PortfolioSummary,
  QAAnswer,
  SearchResponse,
  ExtractionProfile,
  PipelineShape,
  RunCompany,
  RunSteps,
  TnfdRecord,
  TransitionPlanIndicatorDef,
} from "../types";
import type { XbrlRunMarket } from "../types";
import type { AuthorityDraft, AuthorityRunRequest, AuthorityRunState } from "../types";
import type { VcExposure, VcFootprint, VcIcioCode, VcLinkRuleIn, VcLinks, VcMaterialFootprint, VcMaterialTree, VcNode, VcPortfolio, VcPriceShock, VcQuantityShock, VcRecipe, VcRecipeIn, VcRecipeList, VcRoutes, VcSearch, VcStatus, VcTree } from "../types";
import type { RunFailure } from "../types";
import type {
  Dossier,
  DossierItem,
  PositionDraft,
  PositionVersion,
  PositionView,
  ProposalStarted,
  ResearchRound,
  ResearchSource,
  ResearchView,
  RunStarted,
  SourceCategory,
  StandardsActivation,
  StandardsCheck,
  StandardsDraft,
  StandardsSaved,
  StandardsView,
} from "../types";
import type { AgentAsk, AskThread, Exploration, InboxRow, ItemContext, ItemDecisionBody, ItemSource, ItemState, PageBox, ReviewItem, SimilarDecision, WaitingCounts, Walkthrough } from "../types";
import type { DecisionInput, DocType, DocumentPassages, PublishedDecision, Readiness } from "../types";
import { formatValidationErrors } from "../lib/projects";
import type { BIChartPlan, BIDesignResult, BIEmbedToken, DashboardItem, ExportedDashboard, OpenedDashboard, OpenResult, ProjectSummary } from "../types";
import type { Finding, QuantitativeDataset, ReportManifest, ReportPlan, ReportRequest, Storyline, TemplateStyleProfile } from "../types";
import type { PaperCandidate, ReplicationDatasetUpload, ReplicationRunDetail, RegimeStratifiedReport, SanityCheckAssessment, SpecReviewState, StrategySpec } from "../types";
import type {
  BarrierCriterionDetail,
  BarrierMatrix,
  BarrierRefreshCoverage,
  BarrierCell,
  BarrierFactForm,
  BarrierStalenessReport,
} from "../types";

const API_BASE = import.meta.env.VITE_API_BASE ?? "http://localhost:8000";

function buildQuery(params: Record<string, string | string[] | undefined | null>): string {
  const usp = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === "") continue;
    if (Array.isArray(value)) {
      for (const v of value) usp.append(key, v);
    } else {
      usp.append(key, value);
    }
  }
  const qs = usp.toString();
  return qs ? `?${qs}` : "";
}

/** Policy endpoints act on the house by default, or on a client stream's own policies. */
const streamQuery = (stream?: string) => (stream ? `?stream=${encodeURIComponent(stream)}` : "");

async function errorFor(res: Response): Promise<Error> {
  let detail = res.statusText;
  try {
    const body = await res.json();
    detail = Array.isArray(body.detail)
      ? formatValidationErrors(body.detail)
      : typeof body.detail === "string"
        ? body.detail
        : JSON.stringify(body.detail ?? body);
  } catch {
    /* ignore parse failure */
  }
  return new Error(`${res.status}: ${plainDetail(detail)}`);
}

/** fetch with the bearer token; a 401 drops the token, any non-2xx throws. */
async function authFetch(url: string, init: RequestInit = {}): Promise<Response> {
  const token = getToken();
  const res = await fetch(url, {
    ...init,
    headers: { ...(token ? { Authorization: `Bearer ${token}` } : {}), ...((init.headers as Record<string, string> | undefined) ?? {}) },
  });
  if (res.status === 401) clearToken();
  if (!res.ok) throw await errorFor(res);
  return res;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const isFormData = init?.body instanceof FormData;
  const res = await authFetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      ...(isFormData ? {} : { "Content-Type": "application/json" }),
      ...((init?.headers as Record<string, string> | undefined) ?? {}),
    },
  });
  return res.json() as Promise<T>;
}

/** A file from one of the *Url builders below, fetched with the bearer token
 * (a plain <a href>/<img src>/<iframe src> cannot send it). A JSON `body` makes it a POST. */
export async function fetchFile(url: string, body?: unknown): Promise<{ blob: Blob; filename: string | null }> {
  const res = await authFetch(url.split("#")[0], {
    method: body === undefined ? "GET" : "POST",
    headers: body === undefined ? {} : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  return { blob: await res.blob(), filename: filenameFromDisposition(res.headers.get("Content-Disposition"), "") || null };
}

function saveBlob(blob: Blob, filename: string) {
  const href = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = href;
  link.download = filename;
  link.click();
  setTimeout(() => URL.revokeObjectURL(href), 1000);
}

/** Saves an authenticated file, named by the server's Content-Disposition or the fallback. */
export async function downloadFile(url: string, fallbackName: string, body?: unknown): Promise<void> {
  const { blob, filename } = await fetchFile(url, body);
  saveBlob(blob, filename ?? fallbackName);
}

/** Opens an authenticated file in a new tab when its type is safe to show
 * from this origin (PDF, image, text); anything else (HTML, SVG) is saved instead. */
export async function openFile(url: string, fallbackName: string): Promise<void> {
  const tab = window.open("", "_blank"); // opened now, inside the click, so popup blockers allow it
  try {
    const { blob, filename } = await fetchFile(url);
    if (!tab || !inlineSafe(blob.type)) {
      tab?.close();
      saveBlob(blob, filename ?? fallbackName);
      return;
    }
    const href = URL.createObjectURL(blob);
    tab.location.href = `${href}${url.includes("#") ? url.slice(url.indexOf("#")) : ""}`;
    // ponytail: fixed delay; the tab has loaded the blob long before, revoke on tab close if that ever bites
    setTimeout(() => URL.revokeObjectURL(href), 60_000);
  } catch (err) {
    tab?.close();
    throw err;
  }
}

const rfpQuestion = (projectId: number, qid: number, action = "") => `/api/rfp/projects/${projectId}/questions/${qid}${action}`;
const research = (dossierId: string, action = "") => `/api/dossiers/${encodeURIComponent(dossierId)}/research${action}`;
const step5 = (dossierId: string, path: string) => `/api/dossiers/${encodeURIComponent(dossierId)}/${path}`;
const jsonBody = (method: string, body: unknown): RequestInit => ({ method, body: JSON.stringify(body) });
export type BoardKind = "plan" | "exploration";
const board = (id: string, rest = "", kind: BoardKind = "plan") => `/api/agent/boards/${kind}/${encodeURIComponent(id)}${rest}`;
const boardBlock = (id: string, blockId: string, rest = "", kind: BoardKind = "plan") =>
  board(id, `/blocks/${encodeURIComponent(blockId)}${rest}`, kind);

export const api = {
  listPlans: () => request<Plan[]>("/api/plans"),
  getPlan: (id: string) => request<Plan>(`/api/plans/${encodeURIComponent(id)}`),
  draftPlan: (brief: string) => request<Plan>("/api/plans", jsonBody("POST", { brief })),
  /** A POST whose path and body the Agent screen's rules decide (`composerRequest`, `draftPlanFromAsk` in lib/agent). */
  agentPost: <T>(path: string, body: unknown) => request<T>(path, jsonBody("POST", body)),
  listAskThreads: () => request<AskThread[]>("/api/agent/ask-threads"),
  getAskThread: (threadId: string) => request<AgentAsk[]>(`/api/agent/asks?thread_id=${encodeURIComponent(threadId)}`),
  editPlan: (id: string, script: string) => request<Plan>(`/api/plans/${encodeURIComponent(id)}`, jsonBody("PUT", { script })),
  approvePlan: (id: string) => request<Plan>(`/api/plans/${encodeURIComponent(id)}/approve`, { method: "POST" }),
  runPlan: (id: string) => request<{ plan_id: string; status: string }>(`/api/plans/${encodeURIComponent(id)}/run`, { method: "POST" }),
  replanPlan: (id: string) => request<Plan>(`/api/plans/${encodeURIComponent(id)}/replan`, { method: "POST" }),
  cancelPlan: (id: string) => request<Plan>(`/api/plans/${encodeURIComponent(id)}/cancel`, { method: "POST" }),
  getAgentInbox: () => request<InboxRow[]>("/api/agent/inbox"),
  listExplorations: () => request<Exploration[]>("/api/agent/explorations"),
  getExploration: (id: string) => request<Exploration>(`/api/agent/explorations/${encodeURIComponent(id)}`),
  acceptExploration: (id: string) => request<Exploration>(`/api/agent/explorations/${encodeURIComponent(id)}/accept`, { method: "POST" }),
  createMiniapp: (id: string) => request<Exploration>(`/api/agent/explorations/${encodeURIComponent(id)}/miniapp`, { method: "POST" }),
  getBoard: (planId: string, kind: BoardKind = "plan") => request<Board>(board(planId, "", kind)),
  addBlock: (planId: string, body: { kind: string; title: string; source: unknown; origin?: string; unverified?: number[]; position?: number }, kind: BoardKind = "plan") =>
    request<BoardBlock>(board(planId, "/blocks", kind), jsonBody("POST", body)),
  patchBlock: (planId: string, blockId: string, body: { title?: string; source?: unknown; position?: number }, kind: BoardKind = "plan") =>
    request<BoardBlock>(boardBlock(planId, blockId, "", kind), jsonBody("PATCH", body)),
  undoBlock: (planId: string, blockId: string, kind: BoardKind = "plan") =>
    request<BoardBlock>(boardBlock(planId, blockId, "/undo", kind), { method: "POST" }),
  deleteBlock: async (planId: string, blockId: string, kind: BoardKind = "plan") => {
    await authFetch(`${API_BASE}${boardBlock(planId, blockId, "", kind)}`, { method: "DELETE" }); // 204: no body to parse
  },
  drawBlock: (planId: string, prompt: string, blockId?: string, kind: BoardKind = "plan") =>
    request<BoardBlock>(board(planId, "/draw", kind), jsonBody("POST", blockId ? { prompt, block_id: blockId } : { prompt })),
  listRfpLibrary: () => request<RfpLibraryEntry[]>("/api/rfp/library"),
  importRfpLibrary: (files: File[]) => {
    const form = new FormData();
    files.forEach((f) => form.append("files", f));
    return request<{ imported: number; dropped: string[] }>("/api/rfp/library/import", { method: "POST", body: form });
  },
  retireRfpEntry: (id: number) => request<RfpLibraryEntry>(`/api/rfp/library/${id}/retire`, { method: "POST" }),
  listRfpDocuments: () => request<RfpDocument[]>("/api/rfp/documents"),
  uploadRfpDocument: (file: File, title: string, documentDate: string, priority: number, replaces: number | null) => {
    const form = new FormData();
    form.append("file", file);
    form.append("title", title);
    form.append("document_date", documentDate);
    form.append("priority", String(priority));
    if (replaces !== null) form.append("replaces", String(replaces));
    return request<RfpDocument>("/api/rfp/documents", { method: "POST", body: form });
  },
  retireRfpDocument: (id: number) => request<RfpDocument>(`/api/rfp/documents/${id}/retire`, { method: "POST" }),
  listRfpProjects: () => request<RfpProjectSummary[]>("/api/rfp/projects"),
  createRfpProject: (file: File, investor: string, dueDate: string) => {
    const form = new FormData();
    form.append("file", file);
    form.append("investor", investor);
    if (dueDate) form.append("due_date", dueDate);
    return request<RfpProject>("/api/rfp/projects", { method: "POST", body: form });
  },
  getRfpProject: (id: number) => request<RfpProject>(`/api/rfp/projects/${id}`),
  autofillRfp: (id: number) => request<RfpProject>(`/api/rfp/projects/${id}/autofill`, { method: "POST" }),
  editRfpAnswer: (id: number, qid: number, answer: string) => request<RfpProject>(rfpQuestion(id, qid), jsonBody("PUT", { answer })),
  assignRfp: (id: number, qid: number, userId: string | null) =>
    request<RfpProject>(rfpQuestion(id, qid, "/assignee"), jsonBody("PUT", { user_id: userId })),
  leaveRfpBlank: (id: number, qid: number) => request<RfpProject>(rfpQuestion(id, qid, "/leave-blank"), { method: "POST" }),
  approveRfp: (id: number, qid: number, confirmedFlags: string[]) =>
    request<RfpProject>(rfpQuestion(id, qid, "/approve"), jsonBody("POST", { confirmed_flags: confirmedFlags })),
  // Refine threads on the Agent screen (spec refine-chat-design): `kind` is rfp (doc id = project id) or deck (report id).
  // Research Desk (spec research-desk-wave1).
  listDeskChats: () => request<DeskChatSummary[]>("/api/desk/chats"),
  getDeskChat: (id: string) => request<DeskChat>(`/api/desk/chats/${encodeURIComponent(id)}`),
  createDeskChat: () => request<DeskChatCreated>("/api/desk/chats", { method: "POST", body: "{}" }),
  putDeskScope: (id: number, items: Pick<DeskScopeItem, "kind" | "ref">[]) =>
    request<{ scope: DeskScopeItem[] }>(`/api/desk/chats/${id}/scope`, { method: "PUT", body: JSON.stringify({ items }) }),
  listDeskCompanies: (q: string) => request<DeskCompanies>(`/api/desk/companies?q=${encodeURIComponent(q)}`),
  postDeskTurn: (chatId: number, question: string, mode: "quick" | "thorough") =>
    request<DeskTurnStarted>(`/api/desk/chats/${chatId}/turns`, { method: "POST", body: JSON.stringify({ question, mode }) }),
  getDeskTurn: (id: number) => request<DeskTurn>(`/api/desk/turns/${id}`),
  /** Reads a turn's event stream (fetch, so the bearer token goes along): calls `onStage` per stage record and
   * resolves with the `end` status, or null when the stream closes without one. */
  deskTurnEvents: async (id: number, onStage: (stage: DeskStage) => void, signal: AbortSignal): Promise<string | null> => {
    const res = await authFetch(`${API_BASE}/api/desk/turns/${id}/events`, { signal });
    const reader = res.body!.pipeThrough(new TextDecoderStream()).getReader();
    let buf = "";
    for (;;) {
      const { value, done } = await reader.read();
      if (done) return null;
      buf += value;
      let cut;
      while ((cut = buf.indexOf("\n\n")) >= 0) {
        const block = buf.slice(0, cut);
        buf = buf.slice(cut + 2);
        const event = /^event: (.*)$/m.exec(block)?.[1];
        const data = JSON.parse(/^data: (.*)$/m.exec(block)?.[1] ?? "null");
        if (event === "stage") onStage(data);
        if (event === "end") return data.status;
      }
    }
  },
  listRefineThreads: () => request<RefineThread[]>("/api/refine/threads"),
  listRefineDocuments: () => request<RefineDocument[]>("/api/refine/documents"),
  listRefineTurns: (kind: string, docId: string) => request<RefineTurn[]>(`/api/refine/${kind}/${encodeURIComponent(docId)}/turns`),
  getRefineTurn: (turnId: number) => request<RefineTurnOut>(`/api/refine/turns/${turnId}`),
  getDeckHtml: async (reportId: string) => (await authFetch(`${API_BASE}/api/reports/${encodeURIComponent(reportId)}/deck/html`)).text(),
  /** A Refine write (a turn or an undo): its status and parsed body, never a throw, so the screen can show the API's
   * own `detail`; a request that never got an answer has status `network`. */
  refineWrite: async (path: string, body?: unknown): Promise<{ status: number | "network"; body: unknown }> => {
    const token = getToken();
    let res: Response;
    try {
      res = await fetch(`${API_BASE}${path}`, {
        method: "POST",
        headers: { ...(token ? { Authorization: `Bearer ${token}` } : {}), ...(body === undefined ? {} : { "Content-Type": "application/json" }) },
        body: body === undefined ? undefined : JSON.stringify(body),
      });
    } catch {
      return { status: "network", body: null };
    }
    if (res.status === 401) clearToken();
    return { status: res.status, body: await res.json().catch(() => null) };
  },
  rfpExportUrl: (id: number) => `${API_BASE}/api/rfp/projects/${id}/export`,
  listReviewItems: (runId?: string) =>
    request<{ items: ReviewItem[] }>(`/api/review/items${runId ? `?run_id=${encodeURIComponent(runId)}` : ""}`),
  getWaiting: () => request<WaitingCounts>("/api/waiting"),
  getItemContext: (runId: string, itemKey: string) =>
    request<ItemContext>(`/api/review/runs/${encodeURIComponent(runId)}/items/${encodeURIComponent(itemKey)}/context`),
  getWalkthrough: (runId: string, companyId: string, q: { item: string; period_end?: string; basis?: string }) =>
    request<Walkthrough>(`/api/walkthrough/runs/${encodeURIComponent(runId)}/companies/${encodeURIComponent(companyId)}${buildQuery(q)}`),
  getItemSource: (runId: string, itemKey: string, docId: string, page: number) =>
    request<ItemSource>(
      `/api/review/runs/${encodeURIComponent(runId)}/items/${encodeURIComponent(itemKey)}/source?doc_id=${encodeURIComponent(docId)}&page=${page}`,
    ),
  decideItem: (runId: string, itemKey: string, body: ItemDecisionBody) =>
    request<{ state: ItemState; snapshot_id: string; second_reasons: string[] }>(
      `/api/review/runs/${encodeURIComponent(runId)}/items/${encodeURIComponent(itemKey)}/decision`,
      { method: "POST", body: JSON.stringify(body) },
    ),
  bulkAcceptItems: (runId: string, items: { item_key: string; context_etag: string }[]) =>
    request<{ accepted: number; second_review: string[]; refused?: { item_key: string; reason: string }[] }>(
      "/api/extraction/items/bulk-accept",
      { method: "POST", body: JSON.stringify({ run_id: runId, items }) },
    ),
  getSimilarDecisions: (runId: string, itemKey: string) =>
    request<{ items: SimilarDecision[] }>(
      `/api/extraction/items/${encodeURIComponent(itemKey)}/similar?run_id=${encodeURIComponent(runId)}`,
    ),

  base: API_BASE,

  // Holdings intake
  listHolders: () => request<{ holders: HolderStatus[] }>("/api/holdings/holders"),
  uploadHoldings: (f: {
    file: File; holder_id: string; kind: string; as_of: string; provider?: string; override_reason?: string;
    decimal?: "." | ","; weight_unit?: "percent" | "fraction";
  }) => {
    const form = new FormData();
    form.append("file", f.file);
    for (const k of ["holder_id", "kind", "as_of", "provider", "override_reason", "decimal", "weight_unit"] as const) if (f[k]) form.append(k, f[k]!);
    return request<IntakeResult>("/api/holdings/upload", { method: "POST", body: form });
  },
  pullHolder: (kind: string, holderId: string) =>
    request<IntakeResult>(`/api/holdings/holders/${kind}/${encodeURIComponent(holderId)}/pull`, { method: "POST" }),
  // Signals workbench
  signalExperiments: () => request<SignalExperimentSummary[]>("/api/signals/experiments"),
  signalExperiment: (id: string) => request<SignalExperimentDetail>(`/api/signals/experiments/${encodeURIComponent(id)}`),
  signalMethods: () => request<SignalMethod[]>("/api/signals/methods"),
  signalCompare: (a: string, b: string) =>
    request<SignalComparison>("/api/signals/compare", { method: "POST", body: JSON.stringify({ a, b }) }),
  signalDecide: (id: string, decision: "graduate" | "shelve") =>
    request<SignalExperimentDetail>(`/api/signals/experiments/${encodeURIComponent(id)}/decision`, { method: "POST", body: JSON.stringify({ decision }) }),
  signalRun: ({ recipe, prices, panels }: { recipe: File; prices: File; panels: Record<string, File> }) => {
    const form = new FormData();
    form.append("recipe", recipe);
    form.append("prices", prices);
    for (const [name, f] of Object.entries(panels)) form.append(`panel_${name}`, f);
    return request<SignalExperimentDetail>("/api/signals/runs", { method: "POST", body: form });
  },
  listOutputs: (kind?: OutputKind) => request<{ outputs: OutputItem[] }>(`/api/outputs${buildQuery({ kind })}`),
  listIssues: () => request<{ issues: DataIssue[] }>("/api/issues"),
  smartSearch: (question: string) =>
    request<SmartSearchAnswer>("/api/smart-search", { method: "POST", body: JSON.stringify({ question }) }),
  pullNews: () => request<{ added: number; unmatched: number; received: number }>("/api/feeds/news/pull", { method: "POST" }),
  pullEsg: (provider: string) =>
    request<{ status: "written" | "unchanged"; rows: number }>(`/api/feeds/esg/pull${buildQuery({ provider })}`, { method: "POST" }),
  listFeeds: () => request<{ feeds: FeedRow[] }>("/api/feeds"),
  securityMasterStatus: () => request<SecurityMasterStatus>("/api/security-master"),
  unmatchedSecurities: () => request<{ rows: UnmatchedSecurity[] }>("/api/security-master/unmatched"),
  uploadSecurityMaster: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<{ identifiers: number; issuers: number; content_hash: string }>("/api/security-master/upload", { method: "POST", body: form });
  },
  securityMasterTemplateUrl: () => `${API_BASE}/api/security-master/template`,
  holdingsTemplateUrl: (kind: string, format: string) => `${API_BASE}/api/holdings/template${buildQuery({ kind, format })}`,

  uploadEsg: (f: { file: File; month: string; provider?: string }) => {
    const form = new FormData();
    form.append("file", f.file);
    form.append("month", f.month);
    if (f.provider) form.append("provider", f.provider);
    return request<{ status: "written" | "unchanged"; rows: number }>("/api/portfolio/esg/upload", { method: "POST", body: form });
  },
  monthlyRunStatus: (month: string) =>
    request<{ month: string; holdings: Record<string, string>; esg: { provider: string; status: string }; blocked_reasons: string[] }>(
      `/api/portfolio/monthly-run/status${buildQuery({ month })}`,
    ),
  /** The newest monthly run that ran, or null when none has. */
  lastMonthlyRun: () => request<{ month: string; at: string; alerts: number; triggers: number } | null>("/api/portfolio/monthly-run/last"),
  runMonth: (month: string) =>
    request<{ status: "ran" | "blocked"; blocked_reasons: string[]; alerts: number; triggers: number }>("/api/portfolio/monthly-run", {
      method: "POST",
      body: JSON.stringify({ month }),
    }),
  esgTemplateUrl: (format: string) => `${API_BASE}/api/portfolio/esg/template${buildQuery({ format })}`,

  getMe: () => request<Me>("/api/me"),

  // Search
  searchAll: (q: string, types?: string[], limit?: number) =>
    request<SearchResponse>(`/api/search${buildQuery({ q, types, limit: limit ? String(limit) : undefined })}`),

  // Universe
  uploadUniverse: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<{ path: string; company_count: number; sample: unknown[] }>("/api/universe/upload", {
      method: "POST",
      headers: {},
      body: form,
    });
  },

  // Themes
  decomposeTheme: (name: string, description: string) =>
    request("/api/themes/decompose", { method: "POST", body: JSON.stringify({ name, description }) }),
  startThemeRun: (body: unknown) => request<{ run_id: string; company_count: number }>("/api/themes/runs", { method: "POST", body: JSON.stringify(body) }),
  getThemeResults: (runId: string, offset = 0, limit = 500) =>
    request(`/api/themes/runs/${runId}/results?offset=${offset}&limit=${limit}`),
  getThemeLayers: (runId: string, asOf: string) =>
    request<ThemeLayers>(`/api/themes/runs/${encodeURIComponent(runId)}/layers?as_of=${encodeURIComponent(asOf)}`),
  getThemeQuality: (runId: string) => request<RunQuality>(`/api/themes/runs/${encodeURIComponent(runId)}/quality`),
  submitThemeReview: (runId: string, body: unknown) =>
    request(`/api/themes/runs/${runId}/review`, { method: "POST", body: JSON.stringify(body) }),

  // Extraction
  draftSchema: (criteriaText: string) =>
    request("/api/extraction/schemas/draft", { method: "POST", body: JSON.stringify({ criteria_text: criteriaText }) }),
  suggestRules: (schema: DataPointSchema) =>
    request<RuleSuggestions>("/api/extraction/schemas/suggest-rules", { method: "POST", body: JSON.stringify(schema) }),
  /** The transition-plan preset's field names as the code builds them now; reads only, saves nothing. */
  getTransitionPlanFieldNames: async (): Promise<string[]> =>
    (await request<DataPointSchema>("/api/extraction/presets/transition_plan_indicators")).fields.map((f) => f.name),
  getExtractionResults: (runId: string, offset = 0, limit = 500) =>
    request(`/api/extraction/runs/${runId}/results?offset=${offset}&limit=${limit}`),
  getExtractionReviewDecisions: (runId: string) => request(`/api/extraction/runs/${runId}/review-decisions`),
  getExtractionResultsForCompany: (companyId: string) =>
    request(`/api/extraction/companies/${encodeURIComponent(companyId)}/results`),

  // Company Financials (business segments + CapEx + R&D, one combined pass)
  /** One entry point for every extraction profile; returns which run type it started. */
  startExtraction: (body: { profile: ExtractionProfile } & Record<string, unknown>) =>
    request<{ run_id: string; company_count: number; run_type: RunScoringKind }>("/api/extraction/start", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  getExtractionPipeline: (profile: ExtractionProfile) => request<PipelineShape>(`/api/extraction/pipeline?profile=${profile}`),
  getRunSteps: (runId: string, companyId?: string | null) =>
    request<RunSteps>(`/api/extraction/runs/${runId}/steps${companyId ? `?company_id=${encodeURIComponent(companyId)}` : ""}`),
  getRunCompanies: (runId: string) => request<{ companies: RunCompany[] }>(`/api/extraction/runs/${runId}/companies`),
  /** A new run from `from_step` on (the same run, rescored, from the rules step). */
  restartRun: (runId: string, body: { from_step: string; company_ids?: string[] }) =>
    request<{ run_id: string; run_type: RunScoringKind; rescored?: boolean }>(`/api/extraction/runs/${runId}/restart`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  getTnfdResults: (runId: string, offset = 0, limit = 500) =>
    request<{ total: number; results: TnfdRecord[] }>(`/api/tnfd/runs/${runId}/results?offset=${offset}&limit=${limit}`),
  getFinancialsResults: (runId: string, offset = 0, limit = 500) =>
    request(`/api/financials/runs/${runId}/results?offset=${offset}&limit=${limit}`),
  submitFinancialsReview: (runId: string, body: unknown) =>
    request(`/api/financials/runs/${runId}/review`, { method: "POST", body: JSON.stringify(body) }),
  getFinancialsReviewDecisions: (runId: string) => request(`/api/financials/runs/${runId}/review-decisions`),
  getFinancialsReviewHistory: (runId: string, itemKey: string) =>
    request(`/api/financials/runs/${runId}/review-history?item_key=${encodeURIComponent(itemKey)}`),
  getFinancialsResultsForCompany: (companyId: string) =>
    request(`/api/financials/companies/${encodeURIComponent(companyId)}/results`),

  // Transition Plan Assessment (64-indicator walk/talk RAG disclosure assessment)
  getTransitionPlanIndicators: () => request<TransitionPlanIndicatorDef[]>("/api/transition-plan/indicators"),
  getTnfdReviewHistory: (runId: string, itemKey: string) =>
    request(`/api/tnfd/runs/${runId}/review-history?item_key=${encodeURIComponent(itemKey)}`),
  submitTnfdReview: (runId: string, body: unknown) =>
    request(`/api/tnfd/runs/${runId}/review`, { method: "POST", body: JSON.stringify(body) }),
  submitTransitionPlanReview: (runId: string, body: unknown) =>
    request(`/api/transition-plan/runs/${runId}/review`, { method: "POST", body: JSON.stringify(body) }),
  getTransitionPlanReviewDecisions: (runId: string) => request(`/api/transition-plan/runs/${runId}/review-decisions`),
  getTransitionPlanReviewHistory: (runId: string, itemKey: string) =>
    request(`/api/transition-plan/runs/${runId}/review-history?item_key=${encodeURIComponent(itemKey)}`),

  // Transition Barrier Assessment (105-cell sector x region feasibility matrix)
  getBarrierMatrix: () => request<BarrierMatrix>("/api/transition-barrier/matrix"),
  getBarrierCriterionDetail: (code: string) =>
    request<BarrierCriterionDetail>(`/api/transition-barrier/criteria/${encodeURIComponent(code)}`),
  getBarrierStaleness: () => request<BarrierStalenessReport>("/api/transition-barrier/staleness"),
  getBarrierRefreshCoverage: () => request<BarrierRefreshCoverage>("/api/transition-barrier/refresh/coverage"),
  getBarrierCell: (code: string, region: string) =>
    request<BarrierCell>(`/api/transition-barrier/cells/${encodeURIComponent(code)}/${encodeURIComponent(region)}`),
  deriveBarrierCells: (cells: { code: string; region: string }[]) =>
    request<{ run_id: string }>("/api/transition-barrier/derive", { method: "POST", body: JSON.stringify({ cells }) }),
  addBarrierFact: (code: string, region: string, f: BarrierFactForm) => {
    const form = new FormData();
    for (const [k, v] of Object.entries(f)) if (k !== "file" && v) form.append(k, v as string);
    if (f.file) form.append("file", f.file);
    return request<{ id: number; page: number | null; machine_checked: boolean }>(
      `/api/transition-barrier/cells/${encodeURIComponent(code)}/${encodeURIComponent(region)}/facts`,
      { method: "POST", body: form },
    );
  },
  chooseBarrierValue: (code: string, region: string, body: { fact: string; value_id: string; reason: string }) =>
    request<{ id: number; run_id: string }>(
      `/api/transition-barrier/cells/${encodeURIComponent(code)}/${encodeURIComponent(region)}/choices`,
      { method: "POST", body: JSON.stringify(body) },
    ),
  barrierDocumentUrl: (id: number, page: number | null) => `${API_BASE}/api/transition-barrier/documents/${id}${page ? `#page=${page}` : ""}`,
  startBarrierRefreshRun: () =>
    request<{ run_id: string; source_count: number }>("/api/transition-barrier/refresh/runs", { method: "POST" }),

  // One-company view
  searchCompanies: (q: string) => request<CompanySearchHit[]>(`/api/companies${buildQuery({ q })}`),
  getCompany: (ref: string) => request<CompanySummary>(`/api/companies/${encodeRef(ref)}`),
  getCompanyFacts: (ref: string, filters: FactFilters) => request<CompanyFactRow[]>(factsUrl(ref, filters)),
  getFactTrail: (factId: number) => request<FactTrail>(`/api/facts/${factId}/trail`),
  getCompanyTransition: (ref: string) => request<CompanyTransition>(`/api/companies/${encodeRef(ref)}/transition`),
  getSimulatedEsg: (ref: string) => request<SimulatedObservation[]>(`/api/companies/${encodeRef(ref)}/simulated-esg`),

  // Documents
  listDocuments: (companyId: string) => request(`/api/documents/${companyId}`),
  uploadDocument: (companyId: string, docType: DocType, file: File) => {
    const form = new FormData();
    form.append("company_id", companyId);
    form.append("doc_type", docType);
    form.append("file", file);
    return request<{ path: string }>("/api/documents/upload", { method: "POST", headers: {}, body: form });
  },
  documentRawUrl: (companyId: string, docType: string, filename: string) =>
    `${API_BASE}/api/documents/${encodeURIComponent(companyId)}/${encodeURIComponent(docType)}/${encodeURIComponent(filename)}/raw`,
  /** documentRawUrl's PDF, one page as a PNG (for FileImg) and the boxes around `q` on it. */
  documentPageUrl: (rawUrl: string, page: number) => `${rawUrl.split("#")[0].replace(/\/raw$/, "")}/pages/${page}`,
  documentPageBoxes: (rawUrl: string, page: number, q: string) =>
    request<{ boxes: PageBox[] }>(
      `${rawUrl.split("#")[0].replace(/\/raw$/, "").slice(API_BASE.length)}/pages/${page}/boxes?q=${encodeURIComponent(q)}`,
    ),
  documentReadiness: (body: { universe_path?: string; companies?: unknown[] }) =>
    request<{ ready: (CompanyRef & { readiness: Readiness })[]; onboard: CompanyRef[]; readiness: Record<string, Readiness> }>(
      "/api/documents/readiness",
      { method: "POST", body: JSON.stringify(body) },
    ),
  listCachedDocuments: (offset = 0, limit = 25) => request(`/api/documents/cache?offset=${offset}&limit=${limit}`),
  getCachedDocumentText: (rowId: number) => request(`/api/documents/cache/${rowId}`),
  getCachedDocumentPassages: (rowId: number) => request<DocumentPassages>(`/api/documents/cache/${rowId}/passages`),

  // Discovery
  startDiscoveryRun: (body: unknown) =>
    request<{ run_id: string; company_count: number }>("/api/discovery/runs", { method: "POST", body: JSON.stringify(body) }),
  getDiscoveryResults: (runId: string, offset = 0, limit = 500) =>
    request(`/api/discovery/runs/${runId}/results?offset=${offset}&limit=${limit}`),

  // XBRL
  startXbrlRun: (body: { companies?: unknown[]; universe_path?: string; tags?: string[]; refresh?: boolean; market?: XbrlRunMarket }) =>
    request<{ run_id: string; company_count: number }>("/api/xbrl/runs", { method: "POST", body: JSON.stringify(body) }),
  getXbrlRun: (runId: string) => request(`/api/xbrl/runs/${encodeURIComponent(runId)}`),
  getXbrlResults: (runId: string, offset = 0, limit = 100) =>
    request(`/api/xbrl/runs/${encodeURIComponent(runId)}/results${buildQuery({ offset: String(offset), limit: String(limit) })}`),
  retryXbrlRun: (runId: string) =>
    request<{ run_id: string; company_count: number }>(`/api/xbrl/runs/${encodeURIComponent(runId)}/retry`, { method: "POST" }),
  searchXbrlTags: (p: Parameters<typeof tagQuery>[0]) =>
    request<{ items: XbrlTag[]; total: number }>(`/api/xbrl/tags${tagQuery(p)}`),
  updateXbrlTaxonomy: () => request("/api/xbrl/taxonomy/update", { method: "POST" }),
  saveXbrlSelection: (name: string, tags: string[]) =>
    request<{ name: string; tags: string[]; row_count: number }>(`/api/xbrl/selections/${encodeURIComponent(name)}`, {
      method: "PUT",
      body: JSON.stringify({ tags }),
    }),
  listXbrlSelections: () => request<Record<string, unknown>[]>("/api/xbrl/selections"),
  listXbrlCompanies: (offset = 0, limit = 50) =>
    request<{ items: XbrlCompanyFiles[]; total: number }>(
      `/api/xbrl/companies${buildQuery({ offset: String(offset), limit: String(limit) })}`,
    ),
  // Used with downloadFile() (bearer token), like the other file URLs.
  xbrlDownloadUrl: (cik: string, kind: string) =>
    `${API_BASE}/api/xbrl/companies/${encodeURIComponent(cik)}/files/${encodeURIComponent(kind)}`,
  getXbrlFacts: (
    cik: string,
    p: { q?: string; taxonomy?: string; form?: string; period_year?: number; annual_only?: boolean;
         sort?: string; order?: "asc" | "desc"; offset?: number; limit?: number } = {},
  ) =>
    request<{ items: XbrlFact[]; total: number }>(
      `/api/xbrl/companies/${encodeURIComponent(cik)}/facts${buildQuery({
        q: p.q, taxonomy: p.taxonomy, form: p.form,
        period_year: p.period_year?.toString(), annual_only: p.annual_only ? "true" : undefined,
        sort: p.sort, order: p.order, offset: p.offset?.toString(), limit: p.limit?.toString(),
      })}`,
    ),
  getXbrlPivot: (cik: string, p: { q?: string; taxonomy?: string; offset?: number; limit?: number } = {}) =>
    request<XbrlPivot>(
      `/api/xbrl/companies/${encodeURIComponent(cik)}/pivot${buildQuery({
        q: p.q, taxonomy: p.taxonomy, offset: p.offset?.toString(), limit: p.limit?.toString(),
      })}`,
    ),
  getXbrlRequired: (runId: string) => request<XbrlRequiredRow[]>(`/api/xbrl/required${buildQuery({ run_id: runId })}`),
  verifyXbrl: (body: { run_id: string; mapping: Record<string, string>; tolerance?: number }) =>
    request<XbrlVerifyRow[]>("/api/xbrl/verify", { method: "POST", body: JSON.stringify(body) }),

  // Taxonomy Researcher (standing agent)
  startTaxonomyResearcherRun: (body: unknown) =>
    request<{ run_id: string }>("/api/taxonomy-researcher/runs", { method: "POST", body: JSON.stringify(body) }),
  getTaxonomyResearcherResults: (runId: string, offset = 0, limit = 200) =>
    request(`/api/taxonomy-researcher/runs/${runId}/results?offset=${offset}&limit=${limit}`),
  getTaxonomyResearcherSchedule: () => request("/api/taxonomy-researcher/schedule"),
  updateTaxonomyResearcherSchedule: (config: unknown) =>
    request("/api/taxonomy-researcher/schedule", { method: "PUT", body: JSON.stringify(config) }),

  // Calibration Agent (standing agent)
  startCalibrationRun: () => request<{ run_id: string }>("/api/calibration/runs", { method: "POST" }),
  getCalibrationResults: (runId: string, offset = 0, limit = 200) =>
    request(`/api/calibration/runs/${runId}/results?offset=${offset}&limit=${limit}`),
  getCalibrationSchedule: () => request("/api/calibration/schedule"),
  updateCalibrationSchedule: (config: unknown) =>
    request("/api/calibration/schedule", { method: "PUT", body: JSON.stringify(config) }),

  // Emerging Themes Scanner ("Tool 0")
  startEmergingThemesRun: (body: { companies?: unknown[]; universe_path?: string }) =>
    request<{ run_id: string; company_count: number }>("/api/emerging-themes/runs", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  getEmergingThemesCandidates: (runId: string) =>
    request<{ total: number; candidates: EmergingThemeCandidate[] }>(
      `/api/emerging-themes/runs/${encodeURIComponent(runId)}/candidates`,
    ),
  promoteEmergingThemeCandidate: (runId: string, themeId: string, reason: string, taxonomyId?: string | null) =>
    request<EmergingThemeCandidate>(
      `/api/emerging-themes/runs/${encodeURIComponent(runId)}/candidates/${encodeURIComponent(themeId)}/promote`,
      { method: "POST", body: JSON.stringify({ reason, taxonomy_id: taxonomyId ?? null }) },
    ),
  rejectEmergingThemeCandidate: (runId: string, themeId: string, reason: string) =>
    request<{ theme_id: string; status: string }>(
      `/api/emerging-themes/runs/${encodeURIComponent(runId)}/candidates/${encodeURIComponent(themeId)}/reject`,
      { method: "POST", body: JSON.stringify({ reason }) },
    ),
  disconfirmEmergingThemeCandidate: (runId: string, themeId: string, reason: string) =>
    request<{ theme_id: string; status: string }>(
      `/api/emerging-themes/runs/${encodeURIComponent(runId)}/candidates/${encodeURIComponent(themeId)}/disconfirm`,
      { method: "POST", body: JSON.stringify({ reason }) },
    ),
  getEmergingThemesSchedule: () => request<EmergingThemesScheduleConfig>("/api/emerging-themes/schedule"),
  updateEmergingThemesSchedule: (config: EmergingThemesScheduleConfig) =>
    request<EmergingThemesScheduleConfig>("/api/emerging-themes/schedule", {
      method: "PUT",
      body: JSON.stringify(config),
    }),

  // Identity resolution (agentic name -> website/CIK, ahead of discovery)
  startIdentityRun: (body: unknown) =>
    request<{ run_id: string; company_count: number }>("/api/identity/runs", { method: "POST", body: JSON.stringify(body) }),
  getIdentityResults: (runId: string, offset = 0, limit = 500) =>
    request(`/api/identity/runs/${runId}/results?offset=${offset}&limit=${limit}`),
  getEnrichedUniverse: (runId: string) =>
    request<{ companies: Record<string, unknown>[] }>(`/api/identity/runs/${runId}/enriched-universe`),

  // Runs (generic)
  listRuns: (runType?: string) => request(`/api/runs${runType ? `?run_type=${runType}` : ""}`),
  getRun: (runId: string) => request(`/api/runs/${runId}`),
  getRunErrors: (runId: string) =>
    request<{ errors: { key: string; error: string }[] }>(`/api/runs/${encodeURIComponent(runId)}/errors`),
  getRunFailure: (runId: string) => request<RunFailure>(`/api/runs/${encodeURIComponent(runId)}/failure`),
  exportRunCsvUrl: (runId: string) => `${API_BASE}/api/runs/${runId}/export.csv`,
  cancelRun: (runId: string) => request(`/api/runs/${runId}/cancel`, { method: "POST" }),
  resumeRun: (runId: string) => request(`/api/runs/${runId}/resume`, { method: "POST" }),
  listKnownCompanies: (runType: string) => request(`/api/runs/known-companies?run_type=${runType}`),

  // Argus flows (#/argus/<flow_id>/<step>)
  createArgusFlow: () => request<ArgusFlow>("/api/argus/flows", { method: "POST" }),
  deleteArgusFlow: async (flowId: string): Promise<void> => {
    await authFetch(`${API_BASE}/api/argus/flows/${encodeURIComponent(flowId)}`, { method: "DELETE" }); // 204: no body to parse
  },
  /** Deletes a draft with whatever it holds; its documents stay on the companies. */
  discardArgusFlow: async (flowId: string): Promise<void> => {
    await authFetch(`${API_BASE}/api/argus/flows/${encodeURIComponent(flowId)}/discard`, { method: "POST" }); // 204: no body to parse
  },
  listArgusFlows: () => request<{ flows: ArgusDraft[] }>("/api/argus/flows"),
  getArgusFlow: (flowId: string) => request<ArgusFlow>(`/api/argus/flows/${encodeURIComponent(flowId)}`),
  patchArgusFlow: (flowId: string, body: Partial<Pick<ArgusFlow, "identity_run_id" | "reporting_year" | "source" | "step" | "schema_choice" | "settings" | "repeat">>) =>
    request<ArgusFlow>(`/api/argus/flows/${encodeURIComponent(flowId)}`, { method: "PATCH", body: JSON.stringify(body) }),
  updateFlowCompany: (flowId: string, companyId: string, company: { name: string; ticker?: string; isin?: string; lei?: string; cik?: string }) =>
    request<ArgusFlow>(`/api/argus/flows/${encodeURIComponent(flowId)}/companies/${encodeURIComponent(companyId)}`, { method: "PUT", body: JSON.stringify(company) }),
  removeFlowCompany: (flowId: string, companyId: string) =>
    request<ArgusFlow>(`/api/argus/flows/${encodeURIComponent(flowId)}/companies/${encodeURIComponent(companyId)}`, { method: "DELETE" }),
  uploadFlowCompanies: (flowId: string, file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<ArgusFlow>(`/api/argus/flows/${encodeURIComponent(flowId)}/companies/upload`, { method: "POST", headers: {}, body: form });
  },
  findFlowDocuments: (flowId: string) => request<ArgusFlow>(`/api/argus/flows/${encodeURIComponent(flowId)}/documents/find`, { method: "POST" }),
  uploadFlowDocument: (flowId: string, companyId: string, docType: string, file: File) => {
    const form = new FormData();
    form.append("company_id", companyId);
    form.append("doc_type", docType);
    form.append("file", file);
    return request<ArgusFlow>(`/api/argus/flows/${encodeURIComponent(flowId)}/documents/upload`, { method: "POST", headers: {}, body: form });
  },
  startArgusFlow: (flowId: string) => request<ArgusFlow>(`/api/argus/flows/${encodeURIComponent(flowId)}/start`, { method: "POST" }),
  getFlowProgress: (flowId: string) => request<FlowProgress>(`/api/argus/flows/${encodeURIComponent(flowId)}/progress`),
  retryFlowCompany: (flowId: string, companyId: string) =>
    request<FlowProgress>(`/api/argus/flows/${encodeURIComponent(flowId)}/companies/${encodeURIComponent(companyId)}/retry`, { method: "POST" }),
  decideFlowFiles: (flowId: string, body: { keys?: string[]; state?: "kept" | "removed"; all_that_pass?: boolean; all?: boolean }) =>
    request<ArgusFlow>(`/api/argus/flows/${encodeURIComponent(flowId)}/files`, { method: "POST", body: JSON.stringify(body) }),
  addFlowCompanies: (flowId: string, body: { universe_path?: string; company?: { name: string; ticker?: string; isin?: string; lei?: string; cik?: string } }) =>
    request<ArgusFlow>(`/api/argus/flows/${encodeURIComponent(flowId)}/companies`, { method: "POST", body: JSON.stringify(body) }),

  // Universe from an in-hand company list (e.g. filtered thematic-run matches)
  /** `basePath`: a saved universe the new list starts from; it is not changed. */
  universeFromCompanies: (companies: unknown[], name: string, basePath?: string) =>
    request<{ path: string; company_count: number; sample: unknown[] }>("/api/universe/from-companies", {
      method: "POST",
      body: JSON.stringify({ companies, name, base_path: basePath }),
    }),

  universeWorkbench: (body: { companies?: unknown[]; universe_path?: string; availability?: boolean }) =>
    request<WorkbenchResponse>("/api/universe/workbench", { method: "POST", body: JSON.stringify(body) }),

  // Authority taxonomy run
  startAuthorityRun: (body: AuthorityRunRequest) =>
    request<{ id: string; stage: string }>("/api/authority-taxonomy/runs", jsonBody("POST", body)),
  getAuthorityRun: (id: string) => request<AuthorityRunState>(`/api/authority-taxonomy/runs/${encodeURIComponent(id)}`),
  selectAuthoritySources: (id: string, body: { urls: string[]; files: string[] }) =>
    request<AuthorityRunState>(`/api/authority-taxonomy/runs/${encodeURIComponent(id)}/sources`, jsonBody("POST", body)),
  putAuthorityDraft: (id: string, draft: AuthorityDraft) =>
    request<AuthorityRunState>(`/api/authority-taxonomy/runs/${encodeURIComponent(id)}/draft`, jsonBody("PUT", draft)),
  acceptAuthorityRun: (id: string) =>
    request<{ taxonomy_id: string }>(`/api/authority-taxonomy/runs/${encodeURIComponent(id)}/accept`, { method: "POST" }),
  cancelAuthorityRun: async (id: string): Promise<void> => {
    await authFetch(`${API_BASE}/api/authority-taxonomy/runs/${encodeURIComponent(id)}`, { method: "DELETE" });
  },
  uploadAuthorityDocument: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<{ path: string }>("/api/authority-taxonomy/uploads", { method: "POST", body: form });
  },

  // Taxonomy library
  discoverTaxonomySources: (name: string) =>
    request<{ authority_sources: unknown[]; thematic_funds: unknown[]; search_unreachable: boolean }>("/api/taxonomies/discover-sources", {
      method: "POST",
      body: JSON.stringify({ name }),
    }),
  inspectSourceUrl: (url: string) => `${API_BASE}/api/taxonomies/sources/inspect?url=${encodeURIComponent(url)}`,
  createTaxonomy: (body: unknown) => request("/api/taxonomies", { method: "POST", body: JSON.stringify(body) }),
  listTaxonomies: () => request<{ taxonomies: unknown[] }>("/api/taxonomies"),
  listDossiers: () => request<{ items: DossierItem[] }>("/api/dossiers"),
  createDossier: (name: string, taxonomyId: string | null) =>
    request<Dossier>("/api/dossiers", jsonBody("POST", { name, taxonomy_id: taxonomyId })),
  getDossier: (id: string) => request<Dossier>(`/api/dossiers/${encodeURIComponent(id)}`),
  patchDossier: (id: string, body: { taxonomy_id: string } | { status: "shelved"; reason: string } | { status: "active" }) =>
    request<Dossier>(`/api/dossiers/${encodeURIComponent(id)}`, jsonBody("PATCH", body)),
  getResearch: (id: string) => request<ResearchView>(research(id)),
  proposeSources: (id: string) => request<ProposalStarted>(research(id, "/propose"), { method: "POST" }),
  addResearchSource: (id: string, body: { title: string; publisher: string; url: string; category: SourceCategory; why: string; how: string }) =>
    request<ResearchSource>(research(id, "/sources"), jsonBody("POST", body)),
  removeResearchSource: (id: string, sourceId: string) =>
    request<{ deleted: string }>(research(id, `/sources/${encodeURIComponent(sourceId)}`), { method: "DELETE" }),
  uploadResearchFile: (id: string, sourceId: string, file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<ResearchSource>(research(id, `/sources/${encodeURIComponent(sourceId)}/file`), { method: "POST", body: form });
  },
  approveSourcePlan: (id: string) => request<ResearchRound>(research(id, "/plan/approve"), { method: "POST" }),
  writeNote: (id: string) => request<RunStarted>(research(id, "/note"), { method: "POST" }),
  approveNote: (id: string) => request<ResearchRound>(research(id, "/note/approve"), { method: "POST" }),
  rejectNote: (id: string, reason: string) => request<ResearchRound>(research(id, "/note/reject"), jsonBody("POST", { reason })),
  getPosition: (id: string) => request<PositionView>(step5(id, "position")),
  draftPosition: (id: string, instructions: string | null) =>
    request<PositionVersion>(step5(id, "position/draft"), jsonBody("POST", { instructions })),
  savePosition: (id: string, body: PositionDraft) => request<PositionVersion>(step5(id, "position/versions"), jsonBody("POST", body)),
  approvePosition: (id: string, version: number) => request(step5(id, "position/approve"), jsonBody("POST", { version })),
  getStandards: (id: string) => request<StandardsView>(step5(id, "standards")),
  draftStandards: (id: string, instructions: string | null) =>
    request<StandardsSaved>(step5(id, "standards/draft"), jsonBody("POST", { instructions })),
  saveStandards: (id: string, body: StandardsDraft) => request<StandardsSaved>(step5(id, "standards/versions"), jsonBody("POST", body)),
  activateStandards: (id: string, version: number) =>
    request<StandardsActivation>(step5(id, "standards/activate"), jsonBody("POST", { version })),
  checkStandards: (id: string) => request<StandardsCheck>(step5(id, "standards/check"), { method: "POST" }),
  newTaxonomyVersion: (taxonomyId: string, body: unknown) =>
    request(`/api/taxonomies/${taxonomyId}/versions`, { method: "POST", body: JSON.stringify(body) }),
  ratifyTaxonomy: (taxonomyId: string, body: { version: number }) =>
    request(`/api/taxonomies/${taxonomyId}/ratify`, { method: "POST", body: JSON.stringify(body) }),
  listTaxonomyVersions: (taxonomyId: string) => request<{ versions: Taxonomy[] }>(`/api/taxonomies/${taxonomyId}/versions`),
  getTaxonomySchema: (taxonomyId: string, version: number) =>
    request<DataPointSchema>(`/api/taxonomies/${taxonomyId}/versions/${version}/schema`),
  generateTaxonomySchema: (taxonomyId: string, version: number) =>
    request<DataPointSchema>(`/api/taxonomies/${taxonomyId}/versions/${version}/schema`, { method: "POST" }),
  listSchemas: () =>
    request<{ schema_id: string; version: number; name: string; release_flag: boolean; saved_at: string; field_count: number }[]>("/api/extraction/schemas"),
  getSchema: (schemaId: string, version: number) =>
    request<DataPointSchema>(`/api/extraction/schemas/${encodeURIComponent(schemaId)}?version=${version}`),
  registerSchema: (schema: DataPointSchema) =>
    request<DataPointSchema>("/api/extraction/schemas", { method: "POST", body: JSON.stringify(schema) }),
  listPresets: () => request<{ preset_id: string; name: string; field_count: number }[]>("/api/extraction/presets"),
  installPreset: (presetId: string) =>
    request<{ schema_id: string; version: number }>(`/api/extraction/presets/${encodeURIComponent(presetId)}/install`, { method: "POST" }),
  releaseSchema: (schemaId: string, version: number) =>
    request<DataPointSchema>(`/api/extraction/schemas/${encodeURIComponent(schemaId)}/versions/${version}/release`, { method: "POST" }),
  compareTaxonomies: (body: unknown) => request("/api/taxonomies/compare", { method: "POST", body: JSON.stringify(body) }),
  mergeTaxonomies: (body: unknown) => request("/api/taxonomies/merge", { method: "POST", body: JSON.stringify(body) }),
  mapStandards: (taxonomyId: string, body: unknown) =>
    request(`/api/taxonomies/${taxonomyId}/map-standards`, { method: "POST", body: JSON.stringify(body) }),
  standardsCsvUrl: (taxonomyId: string) => `${API_BASE}/api/taxonomies/${taxonomyId}/standards.csv`,

  // Universe builder
  rawUpload: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<{ path: string }>("/api/universe/raw-upload", { method: "POST", headers: {}, body: form });
  },
  universeFromHoldings: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<{ path: string; company_count: number; sample: unknown[] }>("/api/universe/from-holdings", {
      method: "POST",
      headers: {},
      body: form,
    });
  },

  // ETF holdings overlap
  computeOverlap: (funds: Record<string, string>) =>
    request("/api/etf-overlap", { method: "POST", body: JSON.stringify({ funds }) }),

  // Revenue/CapEx catalogue mapping
  suggestCatalogueMapping: (body: { taxonomy_id: string; taxonomy_version?: number | null; catalogue_path: string }) =>
    request("/api/revenue-catalogue/suggest-mapping", { method: "POST", body: JSON.stringify(body) }),

  // Engagement (stewardship)
  listTriggers: (status?: UnifiedTrigger["status"]) =>
    request<{ triggers: UnifiedTrigger[] }>(`/api/stewardship/triggers${status ? `?status=${status}` : ""}`),
  transitionTrigger: (triggerId: string, body: { status: UnifiedTrigger["status"]; decided_by: string; reason?: string }) =>
    request<UnifiedTrigger>(`/api/stewardship/triggers/${encodeURIComponent(triggerId)}/transition`, { method: "POST", body: JSON.stringify(body) }),
  getCockpit: (asOf?: string, portfolioId?: string | null) => request<Cockpit>(cockpitPath(asOf, portfolioId)),
  listStewardshipStreams: () => request<{ streams: StewardshipStream[] }>("/api/stewardship/streams"),
  createStewardshipStream: (body: { name: string; vehicle_type: string; client_policy?: unknown }) =>
    request<{ stream_id: string }>("/api/stewardship/streams", { method: "POST", body: JSON.stringify(body) }),
  getStewardshipFlow: (streamId: string) => request<StewardshipFlow>(`/api/stewardship/streams/${encodeURIComponent(streamId)}/flow`),
  recordPolicyDecision: (streamId: string, body: { issue_id: string; decision: string; note?: string }) =>
    request(`/api/stewardship/streams/${encodeURIComponent(streamId)}/decisions`, { method: "POST", body: JSON.stringify(body) }),
  confirmTiers: (body: { issuer_ids?: string[] }) =>
    request<{ confirmed: number }>("/api/stewardship/tiers/confirm", { method: "POST", body: JSON.stringify(body) }),
  getBilateralPicks: () => request<{ picks: BilateralPick[] }>("/api/stewardship/tiers"),
  pickBilateral: (body: { issuer_id: string; reason: string }) =>
    request<{ picked: string }>("/api/stewardship/tiers/bilateral", { method: "POST", body: JSON.stringify(body) }),
  withdrawBilateral: (issuerId: string) =>
    request<{ withdrawn: string }>(`/api/stewardship/tiers/bilateral/${encodeURIComponent(issuerId)}/withdraw`, { method: "POST" }),
  getStewardPolicy: (policyId: StewardPolicyId, stream?: string) =>
    request<StewardPolicyInfo>(`/api/stewardship/policies/${policyId}${streamQuery(stream)}`),
  getStewardPolicyVersion: (policyId: StewardPolicyId, version: number, stream?: string) =>
    request<Record<string, unknown>>(`/api/stewardship/policies/${policyId}/versions/${version}${streamQuery(stream)}`),
  saveStewardPolicyVersion: (policyId: StewardPolicyId, body: { content: unknown; note: string }, stream?: string) =>
    request<{ version: number }>(`/api/stewardship/policies/${policyId}/versions${streamQuery(stream)}`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  activateStewardPolicy: (policyId: StewardPolicyId, body: { version: number }, stream?: string) =>
    request(`/api/stewardship/policies/${policyId}/activate${streamQuery(stream)}`, { method: "POST", body: JSON.stringify(body) }),
  listBenchmarks: () => request<{ benchmarks: BenchmarkInfo[] }>("/api/stewardship/benchmarks"),
  uploadBenchmark: (text: string) =>
    request<BenchmarkInfo>("/api/stewardship/benchmarks", { method: "POST", body: JSON.stringify({ text }) }),
  getProgram: (streamId: string) =>
    request<{
      saved: { params: ProgramParams; updated_by: string; updated_at: string } | null;
      versions: ProgramVersion[];
      runs: ProgramRun[];
      simulation: ProgramSimulation;
    }>(
      `/api/stewardship/streams/${encodeURIComponent(streamId)}/program`,
    ),
  simulateProgram: (streamId: string, params: ProgramParams) =>
    request<ProgramSimulation>(`/api/stewardship/streams/${encodeURIComponent(streamId)}/program/simulate`, {
      method: "POST",
      body: JSON.stringify({ params }),
    }),
  saveProgram: (streamId: string, params: ProgramParams) =>
    request(`/api/stewardship/streams/${encodeURIComponent(streamId)}/program`, {
      method: "PUT",
      body: JSON.stringify({ params }),
    }),
  approveProgram: (streamId: string) =>
    request<ProgramVersion>(`/api/stewardship/streams/${encodeURIComponent(streamId)}/program/approve`, { method: "POST", body: "{}" }),
  monitorProgram: (streamId: string) => request<ProgramMonitor>(`/api/stewardship/streams/${encodeURIComponent(streamId)}/program/monitor`),
  recordProgramRun: (streamId: string) =>
    request<ProgramRun>(`/api/stewardship/streams/${encodeURIComponent(streamId)}/program/runs`, { method: "POST" }),
  programProposalUrl: (streamId: string) => `${API_BASE}/api/stewardship/streams/${encodeURIComponent(streamId)}/program/proposal.pptx`,
  checkStyle: (text: string) =>
    request<{ flags: StyleFlag[] }>("/api/stewardship/style/check", { method: "POST", body: JSON.stringify({ text }) }),
  listDrafts: () => request<{ drafts: OutreachDraft[] }>("/api/stewardship/drafts"),
  createDraft: (body: { company_id: string; issue_id: string; type: string; text: string }) =>
    request<OutreachDraft>("/api/stewardship/drafts", { method: "POST", body: JSON.stringify(body) }),
  updateDraft: (draftId: string, body: { text?: string; interaction_type?: InteractionType }) =>
    request<OutreachDraft>(`/api/stewardship/drafts/${encodeURIComponent(draftId)}`, { method: "PUT", body: JSON.stringify(body) }),
  approveDraft: (draftId: string, body: { note?: string }) =>
    request<OutreachDraft>(`/api/stewardship/drafts/${encodeURIComponent(draftId)}/approve`, { method: "POST", body: JSON.stringify(body) }),
  markDraftSent: (draftId: string) =>
    request<OutreachDraft>(`/api/stewardship/drafts/${encodeURIComponent(draftId)}/sent`, {
      method: "POST",
    }),
  getTracking: () => request<{ commitments: TrackedCommitment[]; engagements: TrackedEngagement[] }>("/api/stewardship/tracking"),
  addCommitment: (body: { company_id: string; issue_id: string; text: string; target_date?: string }) =>
    request("/api/stewardship/tracking/commitments", { method: "POST", body: JSON.stringify(body) }),
  setCommitmentStatus: (
    commitmentId: string,
    body: { company_id: string; issue_id: string; status: "verified" | "missed"; evidence?: string },
  ) =>
    request(`/api/stewardship/tracking/commitments/${encodeURIComponent(commitmentId)}`, { method: "POST", body: JSON.stringify(body) }),
  closeEngagement: (body: { company_id: string; issue_id: string; status: "resolved" | "closed"; outcome: string }) =>
    request("/api/stewardship/tracking/close", { method: "POST", body: JSON.stringify(body) }),
  getCaseStudy: (companyId: string, issueId: string) =>
    request<CaseStudy>(`/api/stewardship/tracking/case-study/${encodeURIComponent(companyId)}/${encodeURIComponent(issueId)}`),
  getClientReport: (streamId: string) => request<ClientReport>(`/api/stewardship/streams/${encodeURIComponent(streamId)}/report`),
  clientReportPptxUrl: (streamId: string) => `${API_BASE}/api/stewardship/streams/${encodeURIComponent(streamId)}/report.pptx`,
  getClientEscalationExample: () => request<Record<string, unknown>>("/api/stewardship/studio/escalation/client-example"),
  previewClientEscalation: (streamId: string, graph: unknown) =>
    request<ClientEscalationPreview>(`/api/stewardship/streams/${encodeURIComponent(streamId)}/studio/escalation/preview`, {
      method: "POST",
      body: JSON.stringify({ graph }),
    }),
  decideClientException: (
    streamId: string,
    body: { issue_id: string; client_step: string; decision: "adopt" | "decline"; note?: string },
  ) => request(`/api/stewardship/streams/${encodeURIComponent(streamId)}/exceptions`, { method: "POST", body: JSON.stringify(body) }),
  getIssueCatalogue: () => request<IssueCatalogue>("/api/stewardship/catalogue"),
  getCoverageInputs: () => request<{ contexts: Record<string, unknown>[] }>("/api/stewardship/studio/coverage/inputs"),
  // The stewardship workbench (spec stewardship-priority-worklist)
  getWorklist: (scope: string) => request<Worklist>(`/api/stewardship/worklist${buildQuery({ scope })}`),
  getWorklistScopes: () => request<WorklistScopes>("/api/stewardship/worklist/scopes"),
  getFundOverlap: () => request<FundOverlap>("/api/stewardship/overlap"),
  // `n` counts for basis top, `scope` for basis selection; the server ignores the other one.
  getOverlapMatrix: (basis: "top" | "selection", n: number, scope?: string) =>
    request<OverlapMatrix>(`/api/stewardship/overlap/matrix${buildQuery({ basis, n: String(n), scope })}`),
  getSelection: (scope: string, cycle?: string) => request<SelectionList>(`/api/stewardship/selection${buildQuery({ scope, cycle })}`),
  changeSelection: (body: { cycle: string; scope: string; add?: string[]; remove?: string[] }) =>
    request<SelectionList>("/api/stewardship/selection", jsonBody("POST", body)),
  confirmSelection: (body: { cycle: string; scope: string }) =>
    request<SelectionConfirmed>("/api/stewardship/selection/confirm", jsonBody("POST", body)),
  listProgrammes: () => request<ProgrammeList>("/api/stewardship/programmes"),
  createProgramme: (name: string) => request<WorkProgramme>("/api/stewardship/programmes", jsonBody("POST", { name })),
  addProgrammeMembers: (programmeId: string, add: string[]) =>
    request<ProgrammeDetail>(`/api/stewardship/programmes/${encodeURIComponent(programmeId)}/members`, jsonBody("POST", { add })),
  previewPriority: (content: unknown) =>
    request<PriorityPreview>("/api/stewardship/studio/priority/preview", jsonBody("POST", { content })),
  createPortfolioGroup: (body: { name: string; kind: "portfolios" | "companies"; members: string[] }) =>
    request<PortfolioGroup>("/api/portfolio/groups", jsonBody("POST", body)),
  getSimulatedSchema: () => request<DataPointSchema>("/api/climate/simulated-schema"),
  getNotes: (companyId: string) => request<StewardNoteList>(`/api/stewardship/notes${buildQuery({ company_id: companyId })}`),
  addNote: (body: { company_id: string; text: string; scope: string }) => request<StewardNote>("/api/stewardship/notes", jsonBody("POST", body)),
  getVotes: (companyId: string) => request<VoteList>(`/api/stewardship/votes${buildQuery({ company_id: companyId })}`),
  previewCoverage: (graph: unknown) =>
    request<CoveragePreview>("/api/stewardship/studio/coverage/preview", { method: "POST", body: JSON.stringify({ graph }) }),
  getMonitoringTriggers: () => request<{ triggers: MonitoringTrigger[] }>("/api/stewardship/studio/monitoring/triggers"),
  previewMonitoring: (graph: unknown) =>
    request<MonitoringPreview>("/api/stewardship/studio/monitoring/preview", { method: "POST", body: JSON.stringify({ graph }) }),
  openEngagementFromTrigger: (body: { issuer_id: string; rule: string }) =>
    request<{ issue_id: string }>("/api/stewardship/monitoring/open-engagement", { method: "POST", body: JSON.stringify(body) }),
  getEscalationRecommendations: () =>
    request<{ recommendations: EscalationRecommendation[] }>("/api/stewardship/studio/escalation/recommendations"),
  previewEscalation: (graph: unknown) =>
    request<EscalationPreview>("/api/stewardship/studio/escalation/preview", { method: "POST", body: JSON.stringify({ graph }) }),
  previewVoting: (policy: unknown) =>
    request<VotingPreview>("/api/stewardship/studio/voting/preview", { method: "POST", body: JSON.stringify({ policy }) }),
  buildStreamPolicy: (streamId: string) =>
    request<{ positions_from_client: number }>(`/api/stewardship/streams/${encodeURIComponent(streamId)}/build`, { method: "POST" }),
  listEngagementRecords: () => request<{ records: unknown[] }>("/api/engagement/records"),
  createEngagementRecord: (body: { company_id: string; name: string; sector?: string | null }) =>
    request("/api/engagement/records", { method: "POST", body: JSON.stringify(body) }),
  getEngagementRecord: (companyId: string) => request(`/api/engagement/records/${encodeURIComponent(companyId)}`),
  addEngagementContact: (companyId: string, body: unknown) =>
    request(`/api/engagement/records/${encodeURIComponent(companyId)}/contacts`, { method: "POST", body: JSON.stringify(body) }),
  openEngagementIssue: (companyId: string, name: string, body: { theme: string; severity?: string; source_detail?: string; sector?: string | null }) =>
    request(`/api/engagement/records/${encodeURIComponent(companyId)}/issues?name=${encodeURIComponent(name)}`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  getEngagementNextAction: (companyId: string, issueId: string) =>
    request(`/api/engagement/records/${encodeURIComponent(companyId)}/issues/${encodeURIComponent(issueId)}/next-action`),
  escalateEngagementIssue: (companyId: string, issueId: string, body: { stage: string; reason?: string }) =>
    request(`/api/engagement/records/${encodeURIComponent(companyId)}/issues/${encodeURIComponent(issueId)}/escalate`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  triggerScan: (body: { companies: unknown[]; signals: unknown[] }) =>
    request<{ events: TriggerEvent[]; unlisted_signals: { count: number; company_ids: string[] } }>("/api/engagement/trigger-scan", { method: "POST", body: JSON.stringify(body) }),
  draftDossier: (companyId: string, issueId: string, company: unknown) =>
    request<{ dossier: ResearchDossier; needs_review: boolean }>(
      `/api/engagement/records/${encodeURIComponent(companyId)}/issues/${encodeURIComponent(issueId)}/dossier`,
      { method: "POST", body: JSON.stringify(company) },
    ),
  draftOutreachLetter: (companyId: string, issueId: string, body: { company_name: string; recipient: string; dossier: unknown; house_style_notes?: string }) =>
    request(`/api/engagement/records/${encodeURIComponent(companyId)}/issues/${encodeURIComponent(issueId)}/outreach-letter`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  draftTalkingPoints: (companyId: string, issueId: string, body: { company_name: string; dossier: unknown }) =>
    request(`/api/engagement/records/${encodeURIComponent(companyId)}/issues/${encodeURIComponent(issueId)}/talking-points`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  draftMeetingSummary: (companyId: string, issueId: string, body: { company_name: string; notes_or_transcript: string }) =>
    request(`/api/engagement/records/${encodeURIComponent(companyId)}/issues/${encodeURIComponent(issueId)}/meeting-summary`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  logOutreachSent: (companyId: string, issueId: string, body: { summary: string; doc_ref?: string | null }) =>
    request(`/api/engagement/records/${encodeURIComponent(companyId)}/issues/${encodeURIComponent(issueId)}/log-outreach-sent`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  logMeetingSummaryValidated: (
    companyId: string,
    issueId: string,
    body: { summary: string; commitments?: string[] },
  ) =>
    request(`/api/engagement/records/${encodeURIComponent(companyId)}/issues/${encodeURIComponent(issueId)}/log-meeting-summary-validated`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  verifyCommitment: (companyId: string, issueId: string, body: { commitment_id: string; evidence?: string }) =>
    request(`/api/engagement/records/${encodeURIComponent(companyId)}/issues/${encodeURIComponent(issueId)}/verify-commitment`, {
      method: "POST",
      body: JSON.stringify(body),
    }),

  // Watch list (spec stewardship-commitment-loop)
  setProofStatement: (kind: WatchItemKind, id: string, body: { company_id: string; issue_id: string; proof_statement: string }) =>
    request<unknown>(`/api/stewardship/watch-items/${kind}/${encodeURIComponent(id)}/proof-statement`, jsonBody("POST", body)),
  listWatchTopics: (companyId: string) =>
    request<{ topics: WatchTopic[] }>(`/api/stewardship/watch-topics?company_id=${encodeURIComponent(companyId)}`),
  addWatchTopic: (body: { company_id: string; issue_id: string; question: string; proof_statement?: string; target_date?: string }) =>
    request<WatchTopic>("/api/stewardship/watch-topics", jsonBody("POST", body)),
  closeWatchTopic: (topicId: string) => request<WatchTopic>(`/api/stewardship/watch-topics/${encodeURIComponent(topicId)}/close`, { method: "POST" }),
  recordObjectiveResult: (
    objectiveId: string,
    body: { company_id: string; issue_id: string; result: string; influence_level: string | null; outcome: string },
  ) => request<Objective>(`/api/stewardship/objectives/${encodeURIComponent(objectiveId)}/result`, jsonBody("POST", body)),
  listSuggestions: (companyId: string, status: "pending" | "confirmed" | "rejected") =>
    request<{ suggestions: EvidenceSuggestion[] }>(`/api/stewardship/evidence-suggestions?company_id=${encodeURIComponent(companyId)}&status=${status}`),
  confirmSuggestion: (id: string, body: { text?: string; proof_statement?: string; target_date?: string } = {}) =>
    request<EvidenceSuggestion>(`/api/stewardship/evidence-suggestions/${encodeURIComponent(id)}/confirm`, jsonBody("POST", body)),
  rejectSuggestion: (id: string, reason: string) =>
    request<EvidenceSuggestion>(`/api/stewardship/evidence-suggestions/${encodeURIComponent(id)}/reject`, jsonBody("POST", { reason })),
  checkWatchItem: (kind: WatchItemKind, id: string, companyId: string) =>
    request<WatchCheckResult>(`/api/stewardship/watch-items/${kind}/${encodeURIComponent(id)}/check`, jsonBody("POST", { company_id: companyId })),
  findCommitments: (activityId: string) =>
    request<FindCommitmentsResult>(`/api/stewardship/activities/${encodeURIComponent(activityId)}/find-commitments`, { method: "POST" }),

  // Voting (proxy)
  startVotingRun: (body: { companies?: unknown[]; universe_path?: string; meeting_dates?: Record<string, string> }) =>
    request<{ run_id: string; company_count: number }>("/api/voting/runs", { method: "POST", body: JSON.stringify(body) }),
  getVotingBallots: (runId: string) => request<{ ballots: CompanyBallot[] }>(`/api/voting/runs/${runId}/ballots`),
  getVotingReviewQueue: (runId: string) =>
    request<{ pending: Record<string, unknown>[]; decided: { item: Record<string, unknown>; decision: VoteReviewDecision }[] }>(
      `/api/voting/runs/${runId}/review-queue`,
    ),
  submitVotingReview: (
    runId: string,
    body: { item_key: string; decision: "approve" | "edit" | "reject"; reviewer: string; vote?: string | null; co_signed_by?: string | null; comment?: string | null },
  ) => request(`/api/voting/runs/${runId}/review`, { method: "POST", body: JSON.stringify(body) }),
  castVotes: (runId: string) => request<{ cast_count: number; votes: VoteRecord[] }>(`/api/voting/runs/${runId}/cast`, { method: "POST" }),
  getCastVotes: (runId: string) => request<{ votes: VoteRecord[] }>(`/api/voting/runs/${runId}/cast`),
  // Portfolio risk & exposure monitoring
  seedPortfolioDemo: () => request<DemoSeedSummary>("/api/portfolio/demo/seed", { method: "POST" }),
  listPortfolios: () => request<PortfolioSummary[]>("/api/portfolio/portfolios"),
  holdingsUniverse: (body: { portfolio_ids: string[]; as_of?: string }) =>
    request<{ path: string; company_count: number; as_of: string; unresolved: number }>("/api/portfolio/universe", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  listPortfolioCompanies: () => request<CompanyRef[]>("/api/portfolio/companies"),
  askPortfolio: (body: { question: string; portfolio_ids?: string[]; as_of?: string; date_range?: [string, string] }) =>
    request<QAAnswer>("/api/portfolio/ask", { method: "POST", body: JSON.stringify(body) }),
  listMonitoringRules: () => request<AlertRule[]>("/api/portfolio/monitoring/rules"),
  /** Without `rule_id` a new rule; with the `rule_id` and `created_at` of a stored rule, that rule is replaced. */
  createMonitoringRule: (rule: Omit<AlertRule, "rule_id" | "created_at"> & Partial<Pick<AlertRule, "rule_id" | "created_at">>) =>
    request<AlertRule>("/api/portfolio/monitoring/rules", { method: "POST", body: JSON.stringify(rule) }),
  deleteMonitoringRule: async (ruleId: string) => {
    await authFetch(`${API_BASE}/api/portfolio/monitoring/rules/${encodeURIComponent(ruleId)}`, { method: "DELETE" }); // 204: no body to parse
  },
  clearRuleAlerts: (ruleId: string, status: "resolved" | "false_positive") =>
    request<{ cleared: number }>(`/api/portfolio/monitoring/rules/${encodeURIComponent(ruleId)}/clear-alerts`, {
      method: "POST",
      body: JSON.stringify({ status }),
    }),
  listAlerts: (status?: AlertStatus) => request<Alert[]>(`/api/portfolio/monitoring/alerts${buildQuery({ status })}`),
  transitionAlert: (scopeId: string, alertId: string, body: { status: AlertStatus; reason?: string; owner?: string }) =>
    request<Alert>(`/api/portfolio/monitoring/alerts/${encodeURIComponent(scopeId)}/${encodeURIComponent(alertId)}/transition`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  evaluateMonitoringNow: () =>
    request<{ threshold_alerts_raised: number; news_alerts_raised: number }>("/api/portfolio/monitoring/evaluate-now", { method: "POST" }),

  // Superset BI designer (/api/bi): drafts dashboards in Superset itself
  designBI: (body: { brief: string }) => request<BIDesignResult>("/api/bi/design", { method: "POST", body: JSON.stringify(body) }),
  askBI: (question: string) => request<BIDesignResult>("/api/bi/ask", { method: "POST", body: JSON.stringify({ question }) }),
  biDashboards: () => request<DashboardItem[]>("/api/bi/dashboards"),
  biEmbedToken: (dashboardId: number, companyId: string | null = null) =>
    request<BIEmbedToken>("/api/bi/embed-token", {
      method: "POST",
      body: JSON.stringify({ dashboard_id: String(dashboardId), ...profileEmbedParams(companyId) }),
    }),

  // Projects (/api/projects)
  listProjects: () => request<ProjectSummary[]>("/api/projects"),
  createProject: (body: { name: string; description: string }) =>
    request<{ id: string; name: string }>("/api/projects", { method: "POST", body: JSON.stringify(body) }),
  uploadProjectData: (id: string, file: File, notionalEur: number) => {
    const form = new FormData();
    form.append("file", file);
    form.append("notional_eur", String(notionalEur));
    return request<{ id: string }>(`/api/projects/${encodeURIComponent(id)}/data`, { method: "POST", body: form });
  },
  openProject: (id: string) => request<OpenResult>(`/api/projects/${encodeURIComponent(id)}/open`, { method: "POST" }),
  saveProjectDashboard: (id: string, body: { title: string; plan: BIChartPlan }) =>
    request<OpenedDashboard>(`/api/projects/${encodeURIComponent(id)}/dashboards`, { method: "POST", body: JSON.stringify(body) }),
  exportProjectDashboard: (id: string, dashboardId: number) =>
    request<ExportedDashboard>(`/api/projects/${encodeURIComponent(id)}/dashboards/export`, {
      method: "POST",
      body: JSON.stringify({ dashboard_id: dashboardId }),
    }),

  // Climate analytics
  getClimateSchema: () => request<DataPointSchema>("/api/climate/schema"),

  // Presentation & Reporting Tool
  uploadReportTemplate: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<TemplateStyleProfile>("/api/reports/templates", { method: "POST", headers: {}, body: form });
  },
  listReportTemplates: () => request<{ templates: TemplateStyleProfile[] }>("/api/reports/templates"),
  uploadReportDataset: (file: File, name?: string) => {
    const form = new FormData();
    form.append("file", file);
    return request<QuantitativeDataset>(`/api/reports/datasets/upload${buildQuery({ name })}`, { method: "POST", headers: {}, body: form });
  },
  createReport: (body: ReportRequest, render = false) =>
    request<ReportManifest>(`/api/reports${buildQuery({ render: String(render) })}`, { method: "POST", body: JSON.stringify(body) }),
  listReports: () => request<{ reports: ReportManifest[] }>("/api/reports"),
  getReport: (reportId: string) => request<ReportManifest>(`/api/reports/${encodeURIComponent(reportId)}`),
  /** Discards an unfinished report (plan_ready, storyline_ready or failed); a finished one is refused with 409. */
  deleteReport: async (reportId: string) => {
    await authFetch(`${API_BASE}/api/reports/${encodeURIComponent(reportId)}`, { method: "DELETE" }); // 204: no body to parse
  },
  getReportPlan: (reportId: string) => request<ReportPlan>(`/api/reports/${encodeURIComponent(reportId)}/plan`),
  updateReportPlan: (reportId: string, plan: ReportPlan) =>
    request<ReportPlan>(`/api/reports/${encodeURIComponent(reportId)}/plan`, { method: "PUT", body: JSON.stringify(plan) }),
  renderReport: (reportId: string) => request<ReportManifest>(`/api/reports/${encodeURIComponent(reportId)}/render`, { method: "POST" }),
  getStoryline: (reportId: string) => request<Storyline>(`/api/reports/${encodeURIComponent(reportId)}/storyline`),
  updateStoryline: (reportId: string, storyline: Storyline) =>
    request<Storyline>(`/api/reports/${encodeURIComponent(reportId)}/storyline`, { method: "PUT", body: JSON.stringify(storyline) }),
  approveStoryline: (reportId: string) =>
    request<ReportManifest>(`/api/reports/${encodeURIComponent(reportId)}/storyline/approve`, { method: "POST" }),
  /** Accepts slide `n` (1-based) as it is, clearing the fit ladder's needs-review flag that blocks the download. */
  approveSlide: async (reportId: string, n: number) => {
    await authFetch(`${API_BASE}/api/reports/${encodeURIComponent(reportId)}/slides/${n}/approve`, { method: "POST" });
  },
  getReportFindings: (reportId: string) => request<{ findings: Finding[] }>(`/api/reports/${encodeURIComponent(reportId)}/findings`),
  reportDownloadUrl: (reportId: string, file?: string) =>
    `${API_BASE}/api/reports/${encodeURIComponent(reportId)}/download${buildQuery({ file })}`,
  getReportPreview: (reportId: string) => request<{ page_count: number }>(`/api/reports/${encodeURIComponent(reportId)}/preview`),
  reportPreviewPageUrl: (reportId: string, page: number) => `${API_BASE}/api/reports/${encodeURIComponent(reportId)}/preview/${page}`,


  // Investment Strategy Replication
  discoverReplicationPapers: (topic: string, maxCandidates = 10) =>
    request<{ candidates: PaperCandidate[] }>("/api/replication/discover", {
      method: "POST",
      body: JSON.stringify({ topic, max_candidates: maxCandidates }),
    }),
  createSpecDraft: (paperCitation: string, paperText: string) =>
    request<{ spec_run_id: string; spec: StrategySpec; approved: boolean }>("/api/replication/specs", {
      method: "POST",
      body: JSON.stringify({ paper_citation: paperCitation, paper_text: paperText }),
    }),
  getSpecDraft: (specRunId: string) => request<SpecReviewState>(`/api/replication/specs/${encodeURIComponent(specRunId)}`),
  updateSpecDraft: (specRunId: string, spec: StrategySpec) =>
    request<{ spec_run_id: string; spec: StrategySpec; approved: boolean }>(`/api/replication/specs/${encodeURIComponent(specRunId)}`, {
      method: "PUT",
      body: JSON.stringify(spec),
    }),
  reviseSpecDraft: (specRunId: string, instruction: string) =>
    request<{ spec_run_id: string; spec: StrategySpec; approved: boolean }>(`/api/replication/specs/${encodeURIComponent(specRunId)}/revise`, {
      method: "POST",
      body: JSON.stringify({ instruction }),
    }),
  approveSpecDraft: (specRunId: string) =>
    request<{ spec_run_id: string; spec: StrategySpec; approved: boolean }>(`/api/replication/specs/${encodeURIComponent(specRunId)}/approve`, {
      method: "POST",
      body: JSON.stringify({}),
    }),
  uploadPriceDataset: (specRunId: string, file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<ReplicationDatasetUpload>(`/api/replication/specs/${encodeURIComponent(specRunId)}/datasets/prices`, {
      method: "POST",
      headers: {},
      body: form,
    });
  },
  uploadCharacteristicsDataset: (specRunId: string, name: string, file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<ReplicationDatasetUpload>(
      `/api/replication/specs/${encodeURIComponent(specRunId)}/datasets/characteristics/${encodeURIComponent(name)}`,
      { method: "POST", headers: {}, body: form }
    );
  },
  runReplicationBacktest: (
    specRunId: string,
    body: {
      tickers: string[];
      prices_ref: string;
      characteristics_refs?: Record<string, string>;
      price_kind?: string;
      benchmark?: string | null;
      out_of_sample_start?: string | null;
      out_of_sample_end?: string | null;
    }
  ) =>
    request<{ run_id: string; verdict: string }>(`/api/replication/specs/${encodeURIComponent(specRunId)}/backtest`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  getReplicationRunDetail: (runId: string) => request<ReplicationRunDetail>(`/api/replication/runs/${encodeURIComponent(runId)}`),
  runReplicationSanityCheck: (runId: string) =>
    request<SanityCheckAssessment>(`/api/replication/runs/${encodeURIComponent(runId)}/sanity-check`, { method: "POST" }),
  runReplicationRegimeReport: (runId: string, trailingWindowMonths = 12) =>
    request<RegimeStratifiedReport>(
      `/api/replication/runs/${encodeURIComponent(runId)}/regime-report${buildQuery({ trailing_window_months: String(trailingWindowMonths) })}`,
      { method: "POST" }
    ),

  // trail records.
  uploadDecisionDataset: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<DatasetSummary>("/api/decision/datasets", { method: "POST", body: form });
  },
  decisionDatasetFromSource: (body: { source: string; run_id?: string; run_ids?: string[]; as_of?: string; portfolio_ids?: string[]; region?: string; sectors?: string[]; include_indicators?: boolean }) =>
    request<DatasetSummary>("/api/decision/datasets/from-source", { method: "POST", body: JSON.stringify(body) }),
  listDecisionDatasets: () => request<DatasetSummary[]>("/api/decision/datasets"),
  calculatedColumns: (datasetId: string, ruleGraph: RuleGraph) =>
    request<DatasetSummary>(`/api/decision/datasets/${datasetId}/calculated`, { method: "POST", body: JSON.stringify({ rule_graph: ruleGraph }) }),
  deriveMechanism: (body: { dataset_id: string; name?: string; cluster_threshold?: number; save?: boolean; framework_id?: string }) =>
    request<MechanismEnvelope>("/api/decision/mechanisms/derive", { method: "POST", body: JSON.stringify(body) }),
  saveMechanism: (body: { config: MechanismConfig; base_version?: number | null }) =>
    request<MechanismEnvelope>("/api/decision/mechanisms", { method: "POST", body: JSON.stringify(body) }),
  ratifyMechanism: (frameworkId: string, version: number | undefined) =>
    request<MechanismConfig>(`/api/decision/mechanisms/${frameworkId}/ratify${buildQuery({ version: version ? String(version) : undefined })}`, {
      method: "POST",
    }),
  scoreDecision: (body: { dataset_id: string; config?: MechanismConfig; framework_id?: string; version?: number }) =>
    request<DecisionResult>("/api/decision/score", { method: "POST", body: JSON.stringify(body) }),
  decisionSensitivity: (body: { dataset_id: string; config?: MechanismConfig; entity_keys?: string[]; steps?: number }) =>
    request<EntitySensitivity[]>("/api/decision/sensitivity", { method: "POST", body: JSON.stringify(body) }),
  compareDecisions: (body: { dataset_id_before: string; dataset_id_after: string; config?: MechanismConfig; framework_id?: string; version?: number }) =>
    request<DecisionComparison>("/api/decision/compare", { method: "POST", body: JSON.stringify(body) }),
  decisionExportUrl: () => `${API_BASE}/api/decision/export.csv`,
  getMechanism: (frameworkId: string, version?: number) =>
    request<MechanismEnvelope>(`/api/decision/mechanisms/${frameworkId}${buildQuery({ version: version ? String(version) : undefined })}`),
  exportMechanismUrl: (frameworkId: string, version?: number) =>
    `${API_BASE}/api/decision/mechanisms/${frameworkId}/export${buildQuery({ version: version ? String(version) : undefined })}`,
  importMechanism: (template: unknown) =>
    request<MechanismEnvelope>("/api/decision/mechanisms/import", { method: "POST", body: JSON.stringify({ template }) }),
  importIndicatorList: (file: File, name: string) => {
    const form = new FormData();
    form.append("file", file);
    form.append("name", name);
    return request<MechanismEnvelope>("/api/decision/mechanisms/from-indicators", { method: "POST", body: form });
  },
  matchTemplates: (body: { run_type?: RunScoringKind; field_names?: string[]; columns?: string[]; ratified_only?: boolean }) =>
    request<TemplateMatch[]>("/api/decision/templates/match", { method: "POST", body: JSON.stringify(body) }),
  attachRunFramework: (runId: string, frameworkId: string, version?: number) =>
    request(`/api/decision/runs/${runId}/framework`, { method: "PUT", body: JSON.stringify({ framework_id: frameworkId, version }) }),
  getRunDecision: (runId: string) => request<RunDecision>(`/api/decision/runs/${runId}/decision`),
  setRunOverride: (runId: string, body: LevelOverride) =>
    request<RunDecision>(`/api/decision/runs/${runId}/overrides`, { method: "POST", body: JSON.stringify(body) }),
  removeRunOverride: (runId: string, body: { entity_key: string; criterion_id: string; reason: string }) =>
    request<RunDecision>(`/api/decision/runs/${runId}/overrides/remove`, { method: "POST", body: JSON.stringify(body) }),
  setDatasetOverride: (datasetId: string, body: LevelOverride) =>
    request<OverridesView>(`/api/decision/datasets/${datasetId}/overrides`, { method: "POST", body: JSON.stringify(body) }),
  removeDatasetOverride: (datasetId: string, body: { entity_key: string; criterion_id: string; reason: string }) =>
    request<OverridesView>(`/api/decision/datasets/${datasetId}/overrides/remove`, { method: "POST", body: JSON.stringify(body) }),
  rescoreRunDecision: (runId: string) => request<RunDecision>(`/api/decision/runs/${runId}/decision/rescore`, { method: "POST" }),
  publishRunDecision: (runId: string) =>
    request<PublishedDecision>(`/api/decision/runs/${runId}/publish`, { method: "POST", body: "{}" }),
  publishDecision: (body: { dataset_id: string; framework_id: string; version?: number; id_column?: string; note?: string }) =>
    request<PublishedDecision>("/api/decision/publish", { method: "POST", body: JSON.stringify(body) }),
  listPublishedDecisions: () => request<PublishedDecision[]>("/api/decision/published"),
  listAuthoritativeValues: (frameworkId: string) =>
    request<AuthoritativeValue[]>(`/api/authoritative/values?framework_id=${encodeURIComponent(frameworkId)}`),
  getAuthoritativeValue: (id: number) => request<AuthoritativeValue>(`/api/authoritative/values/${id}`),
  getRowLineage: (snapshotId: string, entityId: string) =>
    request<RowLineage>(`/api/decision/published/${encodeURIComponent(snapshotId)}/rows/${encodeURIComponent(entityId)}/lineage`),
  lineageUrl: (snapshotId: string, format: "csv" | "json") => `${API_BASE}/api/decision/published/${encodeURIComponent(snapshotId)}/lineage.${format}`,
  getHouseUniverse: () =>
    request<{ source: "sample" | "portfolio"; set_by: string | null; set_at: string | null; issuers: number; note: string | null }>(
      "/api/stewardship/universe",
    ),
  setHouseUniverse: (body: { source: "sample" | "portfolio" }) =>
    request<{ source: "sample" | "portfolio"; issuers: number }>("/api/stewardship/universe", { method: "PUT", body: JSON.stringify(body) }),
  getDecisionInputs: () => request<{ in_scope: number; published: DecisionInput[] }>("/api/stewardship/decision-inputs"),
  // Index construction
  getIndexCatalogue: () => request<IndexCatalogue>("/api/index/catalogue"),
  listIndexUniverses: () => request<IndexStartingUniverse[]>("/api/index/universes"),
  getIndexUniverse: (universeId: string) =>
    request<IndexStartingUniverseDetail>(`/api/index/universes/${encodeURIComponent(universeId)}`),
  getIndexPreset: (name: string) => request<ConstructionSpec>(`/api/index/presets/${name}`),
  getIndexScreenBundle: (name: string) =>
    request<{ name: string; screens: ConstructionSpec["screens"] }>(`/api/index/screen-bundles/${name}`),
  listIndexCalibrations: () => request<IndexCalibration[]>("/api/index/calibrations"),
  getIndexCalibration: (calibrationId: string, version?: number) =>
    request<IndexCalibration>(`/api/index/calibrations/${calibrationId}${buildQuery({ version: version?.toString() })}`),
  approveIndexCalibration: (calibrationId: string) =>
    request<IndexCalibration>(`/api/index/calibrations/${calibrationId}/approve`, { method: "POST" }),
  listIndexCalibrationVersions: (calibrationId: string) =>
    request<IndexCalibration[]>(`/api/index/calibrations/${calibrationId}/versions`),
  createIndexCalibration: (body: { name: string; effective_from: string; spec: ConstructionSpec; notes?: string }) =>
    request<IndexCalibration>("/api/index/calibrations", { method: "POST", body: JSON.stringify(body) }),
  createIndexCalibrationVersion: (
    calibrationId: string,
    body: { name: string; effective_from: string; spec: ConstructionSpec; notes?: string },
  ) => request<IndexCalibration>(`/api/index/calibrations/${calibrationId}/versions`, { method: "POST", body: JSON.stringify(body) }),
  runIndexReview: (body: {
    index_id: string;
    review_date: string;
    spec?: ConstructionSpec;
    calibration_id?: string;
    persist?: boolean;
    use_prior_state?: boolean;
    decision_snapshot_ids?: string[];
    universe?: string;
  }) => request<IndexReviewResult>("/api/index/run", { method: "POST", body: JSON.stringify(body) }),
  // Value chain explorer
  valueChainStatus: () => request<VcStatus>("/api/value-chain/status"),
  valueChainSearch: (q: string, limit?: number) =>
    request<VcSearch>(`/api/value-chain/nodes${buildQuery({ q, limit: limit === undefined ? undefined : String(limit) })}`),
  valueChainNode: (id: string, opts: { order: "total" | "direct"; excludeOwn: boolean }) =>
    request<VcNode>(`/api/value-chain/nodes/${encodeURIComponent(id)}${buildQuery({ order: opts.order, exclude_own: String(opts.excludeOwn) })}`),
  valueChainTree: (id: string, opts: { depth: number; cutoff: number; goodsOnly: boolean; material?: string; amount?: number }) =>
    request<VcTree | VcMaterialTree>(
      `/api/value-chain/nodes/${encodeURIComponent(id)}/tree${buildQuery({
        depth: String(opts.depth),
        width: "3",
        cutoff: String(opts.cutoff),
        goods_only: String(opts.goodsOnly),
        material: opts.material,
        amount_meur: opts.material ? String(opts.amount ?? 1) : undefined,
      })}`,
    ),
  valueChainFootprint: (id: string, opts: { indicator: string; amount: number }) =>
    request<VcFootprint | VcMaterialFootprint>(
      `/api/value-chain/nodes/${encodeURIComponent(id)}/footprint${buildQuery({ indicator: opts.indicator, amount_meur: String(opts.amount), top: "6" })}`,
    ),
  valueChainShockQuantity: (opts: { model: "demand" | "supply"; change: number; node?: string[]; region?: string[]; sector?: string[]; focus: string; portfolio?: string }) =>
    request<VcQuantityShock>(
      `/api/value-chain/shock/quantity${buildQuery({ model: opts.model, change: String(opts.change), unit: "pct", node: opts.node, region: opts.region, sector: opts.sector, top: "6", focus: opts.focus, portfolio: opts.portfolio })}`,
    ),
  valueChainShockPrice: (opts: { carbon: number; region: string[]; focus: string; portfolio?: string }) =>
    request<VcPriceShock>(
      `/api/value-chain/shock/price${buildQuery({ carbon_eur_per_t: String(opts.carbon), region: opts.region, top: "6", focus: opts.focus, portfolio: opts.portfolio })}`,
    ),
  valueChainCodes: () => request<VcIcioCode[]>("/api/value-chain/codes"),
  valueChainPortfolio: (id: string, opts: { asOf?: string; indicator: "ghg" | "energy" | "jobs"; taxonomy?: string; activity?: string }) =>
    request<VcPortfolio>(
      `/api/value-chain/portfolio/${encodeURIComponent(id)}${buildQuery({ as_of: opts.asOf, indicator: opts.indicator, top: "6", taxonomy: opts.taxonomy, activity: opts.activity })}`,
    ),
  // `subject` is `company/<id>` or `activity/<taxonomy id>/<activity id>`, each part URL-encoded.
  valueChainLinks: (subject: string) => request<VcLinks>(`/api/value-chain/links/${subject}`),
  saveValueChainLinks: (subject: string, rule: VcLinkRuleIn) => request<VcLinks>(`/api/value-chain/links/${subject}`, jsonBody("PUT", rule)),
  resetValueChainLinks: async (subject: string): Promise<void> => {
    await authFetch(`${API_BASE}/api/value-chain/links/${subject}`, { method: "DELETE" }); // 204: no body to parse
  },
  // `target` is a node id or recipe:<recipe id>.
  valueChainExposure: (target: string) => request<VcExposure>(`/api/value-chain/exposure${buildQuery({ target, top: "20" })}`),
  valueChainRoutes: (target: string, from: string) => request<VcRoutes>(`/api/value-chain/routes${buildQuery({ target, from })}`),
  valueChainRecipes: () => request<VcRecipeList>("/api/value-chain/recipes"),
  valueChainRecipe: (rid: string) => request<VcRecipe>(`/api/value-chain/recipes/${encodeURIComponent(rid)}`),
  saveValueChainRecipe: (rid: string | null, body: VcRecipeIn) =>
    rid === null
      ? request<VcRecipe>("/api/value-chain/recipes", jsonBody("POST", body))
      : request<VcRecipe>(`/api/value-chain/recipes/${encodeURIComponent(rid)}`, jsonBody("PUT", body)),
  deleteValueChainRecipe: async (rid: string): Promise<void> => {
    await authFetch(`${API_BASE}/api/value-chain/recipes/${encodeURIComponent(rid)}`, { method: "DELETE" }); // 204: no body to parse
  },
};
