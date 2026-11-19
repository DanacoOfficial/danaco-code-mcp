// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import type { AssistantId, AssistantProfile, GuardAutonomy, GuardDriver, GuardMode } from "../shared/profile.ts";
import { guardOf } from "../shared/profile.ts";
import type { WindowAction } from "../shared/window.ts";
import { interventionLine } from "./assess.ts";
import { pendingActions } from "./intervention.ts";
import type { Agreement } from "./ledger.ts";
import { AUTONOMY_LABELS, MODE_LABELS, modesText } from "./modes.ts";
import type { EffectiveModes } from "./modes.ts";
import type { Assessment, GuardMessage, GuardState, Intervention } from "./store.ts";

/** Przełącznik okna: akcja z oznaczeniem pozycji obowiązującej. */
interface Toggle extends WindowAction {
  active: boolean;
}

/** Model widoku okna asystenta nadzorującego. */
interface GuardView {
  window: AssistantId;
  open: boolean;
  model: string;
  max_tokens: number;
  driver: GuardDriver;
  /** Stan działającego sterownika albo `null`, gdy sterownik nie jest podłączony. */
  running: { busy: boolean; pending: number } | null;
  mode: GuardMode;
  autonomy: GuardAutonomy;
  mode_source: EffectiveModes["source"];
  toggles: Toggle[];
  waiting_operator: boolean;
  pending: Array<Intervention & { actions: WindowAction[] }>;
  interventions: Intervention[];
  assessments: Assessment[];
  agreements: Agreement[];
  messages: GuardMessage[];
}

interface ViewInput {
  profile: AssistantProfile;
  state: GuardState;
  modes: EffectiveModes;
  agreements: Agreement[];
  running: { busy: boolean; pending: number } | null;
  limit: number;
}

/** Przełączniki trybu i samodzielności; każdy odpowiada wywołaniu polecenia `mode`. */
function toggles(profile: AssistantProfile, modes: EffectiveModes): Toggle[] {
  const tool = profile.tool;
  return [
    { id: "mode_watch", label: MODE_LABELS.watch, tool, input: { action: "mode", mode: "watch" }, fill: [], active: modes.mode === "watch" },
    { id: "mode_on_demand", label: MODE_LABELS.on_demand, tool, input: { action: "mode", mode: "on_demand" }, fill: [], active: modes.mode === "on_demand" },
    { id: "autonomy_auto", label: AUTONOMY_LABELS.auto, tool, input: { action: "mode", autonomy: "auto" }, fill: [], active: modes.autonomy === "auto" },
    { id: "autonomy_consent", label: AUTONOMY_LABELS.consent, tool, input: { action: "mode", autonomy: "consent" }, fill: [], active: modes.autonomy === "consent" },
  ];
}

function guardView(input: ViewInput): GuardView {
  const { profile, state, modes, limit } = input;
  const pending = state.interventions.filter((item) => item.state === "pending");
  return {
    window: profile.id,
    open: state.window.open,
    model: profile.model,
    max_tokens: profile.maxTokens,
    driver: guardOf(profile).driver,
    running: input.running,
    mode: modes.mode,
    autonomy: modes.autonomy,
    mode_source: modes.source,
    toggles: toggles(profile, modes),
    waiting_operator: pending.length > 0,
    pending: pending.map((item) => ({ ...item, actions: pendingActions(profile, item) })),
    interventions: state.interventions.slice(-limit),
    assessments: state.assessments.slice(-limit),
    agreements: input.agreements,
    messages: state.messages.slice(-limit),
  };
}

/** Stan okna w jednym wyniku tekstowym: tryb, sterownik, interwencje czekające i ostatnia ocena. */
function statusText(input: ViewInput): string {
  const { state, modes, running } = input;
  const pending = state.interventions.filter((item) => item.state === "pending");
  const last = state.assessments.at(-1);
  const lines = [
    "okno " + (state.window.open ? "otwarte" : "zamknięte") + "; " + modesText(modes),
    "sterownik: " + (running === null ? "niepodłączony" : (running.busy ? "ocena w toku" : "bez oceny w toku") + ", oczekuje: " + running.pending),
    "interwencje: " + state.interventions.length + ", czekające na Operatora: " + pending.length + "; pozycje rejestru: " + input.agreements.length,
  ];
  if (last !== undefined) lines.push("ostatnia ocena: " + last.id + " [" + (last.state === "done" ? (last.status ?? "odpowiedź") : last.state) + "] " + last.summary);
  return [...lines, ...pending.map(interventionLine)].join("\n");
}

export { toggles, guardView, statusText };
export type { Toggle, GuardView, ViewInput };
