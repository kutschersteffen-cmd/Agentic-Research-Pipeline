// API contract: each line fails `tsc -b` when the backend's response schema (from the generated
// schema.gen.ts) no longer fits the type the frontend reads it into, e.g. a renamed or removed field.
// Add a line when you type a new request<...>() against an endpoint with a response model and the
// frontend type is hand-written; a type declared as Served<S["..."]> in types.ts needs no line.
import type { Me } from "../lib/reviewKeys";
import type { BarrierValue, Cockpit, CompanyTransition, DataPointSchema, DeskAnswer, DeskSource, DeskTurn, EmergingThemesScheduleConfig, FundOverlap, IndexFieldInventory, IndexStartingUniverse, IndexStartingUniverseDetail, MechanismEnvelope, OverlapMatrix, QAAnswer, RadarResponse, ReplicationDatasetUpload, RuleGraph, S, Served, SignalExperimentDetail, SignalExperimentSummary } from "../types";

type Satisfies<Backend extends Frontend, Frontend> = [Backend, Frontend];
// The backend types these fields loosely (plain dicts, a list[str]); the frontend's narrower
// type is taken on trust until the backend models them.
type MechanismEnvelopeServed = Served<S["MechanismEnvelope"]> & { config: { rule_graph: RuleGraph | null; tier_graph: RuleGraph | null } };
type StartingUniverseDetailServed = Served<S["StartingUniverseDetail"]> & { fields: IndexFieldInventory };
type QAAnswerServed = Served<S["QAAnswer"]> & { spec: { date_range: [string, string] | null } | null };
type TransitionBarrierServed = Omit<Served<S["BarrierOut"]>, "values"> & { values: BarrierValue[] };
type DeskTurnServed = Omit<Served<S["DeskTurnOut"]>, "sources" | "answer"> & { sources: DeskSource[]; answer: DeskAnswer | null };
type TransitionServed = Omit<Served<S["TransitionOut"]>, "actions"> & {
  actions: (Omit<Served<S["ActionOut"]>, "barriers"> & { barriers: TransitionBarrierServed[] })[];
};

export type ApiContract = [
  Satisfies<Served<S["CockpitResponse"]>, Cockpit>,
  Satisfies<Served<S["DataPointSchema"]>, DataPointSchema>,
  Satisfies<DeskTurnServed, DeskTurn>,
  Satisfies<Served<S["EmergingThemesScheduleConfig"]>, EmergingThemesScheduleConfig>,
  Satisfies<Served<S["ExperimentDetail"]>, SignalExperimentDetail>,
  Satisfies<Served<S["ExperimentSummary"]>, SignalExperimentSummary>,
  Satisfies<Served<S["FundOverlap"]>, FundOverlap>,
  Satisfies<MechanismEnvelopeServed, MechanismEnvelope>,
  Satisfies<Served<S["Principal"]>, Me>,
  Satisfies<Served<S["StartingUniverse"]>, IndexStartingUniverse>,
  Satisfies<StartingUniverseDetailServed, IndexStartingUniverseDetail>,
  Satisfies<Served<S["OverlapMatrix"]>, OverlapMatrix>,
  Satisfies<QAAnswerServed, QAAnswer>,
  Satisfies<Served<S["RadarResponse"]>, RadarResponse>,
  Satisfies<Served<S["DatasetUploadResponse"]>, ReplicationDatasetUpload>,
  Satisfies<TransitionServed, CompanyTransition>,
];
