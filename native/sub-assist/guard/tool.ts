// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { ToolError, defineCommandTool } from "../../core/index.ts";
import type { CommandSpec, JsonSchemaProperty, ToolContext, ToolDefinition, ToolResult } from "../../core/index.ts";
import { requireOperator } from "../shared/access.ts";
import { guardOf } from "../shared/profile.ts";
import type { AssistantProfile } from "../shared/profile.ts";
import { guardService, readAssistSettings } from "../shared/settings.ts";
import { optionalService, setWindowOpen, storeBase, windowSink } from "../shared/window.ts";
import { actuatorsOf, assess, interventionLine } from "./assess.ts";
import type { AssessHooks, GuardRuntime } from "./assess.ts";
import type { GuardPort } from "./guardian.ts";
import { Interventions } from "./intervention.ts";
import type { InterventionPlan } from "./intervention.ts";
import { KINDS, LedgerStore, REACTIONS, ledgerText } from "./ledger.ts";
import type { Agreement, AgreementKind } from "./ledger.ts";
import { AUTONOMIES, MODES, effectiveModes, modesText, readGuardSettings } from "./modes.ts";
import { GuardStore } from "./store.ts";
import { guardView, statusText } from "./view.ts";
import type { ViewInput } from "./view.ts";

type Input = Record<string, unknown>;
type Run = (input: Input, runtime: GuardRuntime) => Promise<ToolResult>;
type GuardCommand = Omit<CommandSpec, "run"> & { run: Run };

/** Rozszerzenie budowane w podkatalogu asystenta: zlecenie oceny, czynności po werdykcie i polecenia własne. */
interface GuardExtension extends AssessHooks {
  /** Polecenia własne asystenta; nazwa polecenia wspólnego jest błędem definicji. */
  commands?: Record<string, GuardCommand>;
}

const INTERVENTION_ID: JsonSchemaProperty = { type: "string", pattern: "^intervention-[0-9]+$", description: "Identyfikator interwencji. Domyślnie brak (wymagany)." };
const AGREEMENT_ID: JsonSchemaProperty = { type: "string", pattern: "^agreement-[0-9]+$", description: "Identyfikator pozycji rejestru ustaleń. Domyślnie brak (wymagany)." };
const CONTENT: JsonSchemaProperty = { type: "string", minLength: 1, description: "Treść Operatora: wiadomość dla agenta głównego (tell) albo brzmienie pozycji rejestru. Domyślnie brak." };
const REASON: JsonSchemaProperty = { type: "string", description: "Powód decyzji Operatora. Domyślnie brak." };
const KIND: JsonSchemaProperty = { type: "string", enum: [...KINDS], description: "Rodzaj pozycji: decision, scope, prohibition, obligation, procedure albo acceptance. Domyślnie brak." };
const RULE: JsonSchemaProperty = { type: "object", description: "Reguła deterministyczna pozycji: write_scope (allow), forbid (tools, pattern) albo require_before (step, before, per). Domyślnie brak reguły." };
const REACTION: JsonSchemaProperty = { type: "array", items: { type: "string", enum: [...REACTIONS] }, description: "Interwencje po naruszeniu reguły: stop, rollback, correction, escalation. Domyślnie stop i correction." };
const ROLLBACK: JsonSchemaProperty = { type: "array", items: { type: "object" }, description: "Kroki cofnięcia dla reakcji rollback: obiekty z polami tool (Undo albo GitCheckpoint) i input. Domyślnie brak." };

function text(input: Input, name: string): string {
  const value = input[name];
  return typeof value === "string" ? value.trim() : "";
}

/** Zależności wywołania; każde polecenie wymaga roli Operatora. */
function runtimeOf(context: ToolContext, profile: AssistantProfile): GuardRuntime {
  requireOperator(context);
  const base = storeBase(context);
  const store = new GuardStore(base, profile.id);
  store.sink = windowSink(context);
  const port = optionalService<GuardPort>(context, guardService(profile.id));
  const guardSettings = readGuardSettings(context.env);
  const interventions = new Interventions({ profile, store, audit: (event) => context.audit(event), lastSeq: () => port?.lastSeq() ?? null, historyKeep: guardSettings.historyKeep });
  return { context, profile, settings: readAssistSettings(context.env), guardSettings, store, ledger: new LedgerStore(base.session, base.clock, base.lock), interventions, port, modes: () => effectiveModes(profile, context.env, store.modeChoice()) };
}

function viewInput(runtime: GuardRuntime): ViewInput {
  const agreements = runtime.ledger.read().agreements.filter((item) => item.state !== "revoked");
  return { profile: runtime.profile, state: runtime.store.read(), modes: runtime.modes(), agreements, running: runtime.port?.status() ?? null, limit: runtime.settings.listLimit };
}

function statusResult(runtime: GuardRuntime): ToolResult {
  const input = viewInput(runtime);
  return { text: statusText(input), data: { view: guardView(input), events_path: runtime.store.eventsPath, journal_path: runtime.store.journalPath, ledger_path: runtime.ledger.path } };
}

const runStatus: Run = async (_input, runtime) => statusResult(runtime);

const runOpen: Run = async (_input, runtime) => {
  setWindowOpen(runtime.store, true, runtime.context.call.id);
  return statusResult(runtime);
};

const runClose: Run = async (_input, runtime) => {
  setWindowOpen(runtime.store, false, runtime.context.call.id);
  return statusResult(runtime);
};

/** Zmiana trybu w trakcie sesji: zapis trwały w stanie okna, zdarzenie okna i wznowienie sterownika. */
const runMode: Run = async (input, runtime) => {
  const { store, context, profile } = runtime;
  const mode = MODES.find((item) => item === input["mode"]) ?? null;
  const autonomy = AUTONOMIES.find((item) => item === input["autonomy"]) ?? null;
  if (mode === null && autonomy === null) throw new ToolError("invalid_argument", "Polecenie mode wymaga parametru mode albo autonomy.");
  store.update((state) => {
    state.mode = { mode: mode ?? state.mode.mode, autonomy: autonomy ?? state.mode.autonomy, changed_at: store.now() };
  });
  const modes = runtime.modes();
  store.event("mode_changed", context.call.id, null, { mode: modes.mode, autonomy: modes.autonomy, source: modes.source });
  context.audit({ event: "sub_assist_mode", assistant: profile.id, mode: modes.mode, autonomy: modes.autonomy });
  runtime.port?.refresh();
  return { text: modesText(modes), data: { view: guardView(viewInput(runtime)) } };
};

function runAssess(hooks: AssessHooks): Run {
  return async (input, runtime) => {
    const ticket = text(input, "ticket") || null;
    const assignment = runtime.port?.claim(ticket) ?? null;
    if (ticket !== null && assignment === null) throw new ToolError("not_found", "Zlecenie oceny " + ticket + " nie istnieje albo zostało już podjęte.");
    try {
      return await assess(runtime, { origin: ticket === null ? "operator" : "driver", assignment, question: text(input, "question") }, hooks);
    } finally {
      if (ticket !== null) runtime.port?.settle(ticket);
    }
  };
}

/** Boczna droga Operatora do agenta głównego: wiadomość natychmiastowa, opcjonalnie z zatrzymaniem tury. */
const runTell: Run = async (input, runtime) => {
  const content = text(input, "content");
  if (content === "") throw new ToolError("invalid_argument", "Polecenie tell wymaga parametru content.");
  const plans: InterventionPlan[] = [{ type: "correction", agreement_id: text(input, "agreement_id") || null, text: content }];
  if (input["stop"] === true) plans.push({ type: "stop", agreement_id: null, text: "Zatrzymanie na polecenie Operatora." });
  runtime.store.event("operator_message", runtime.context.call.id, null, { kind: "tell", text: content });
  const meta = { origin: "operator" as const, turn: null, event_seq: runtime.port?.lastSeq() ?? null, assessment_id: null, work_id: runtime.context.call.id };
  const done = await runtime.interventions.submit(plans, meta, "auto", actuatorsOf(runtime));
  return { text: done.map(interventionLine).join("\n"), data: { interventions: done }, isError: done.some((item) => item.state === "failed") };
};

const runApprove: Run = async (input, runtime) => {
  const done = await runtime.interventions.approve(text(input, "intervention_id"), actuatorsOf(runtime), runtime.context.call.id);
  return { text: interventionLine(done), data: { intervention: done }, isError: done.state === "failed" };
};

const runDismiss: Run = async (input, runtime) => {
  const done = runtime.interventions.dismiss(text(input, "intervention_id"), text(input, "reason"), runtime.context.call.id);
  return { text: interventionLine(done), data: { intervention: done } };
};

const runInterventions: Run = async (_input, runtime) => {
  const items = runtime.store.read().interventions.slice(-runtime.settings.listLimit);
  return { text: items.length === 0 ? "brak interwencji" : items.map(interventionLine).join("\n"), data: { interventions: items, journal_path: runtime.store.journalPath } };
};

const runLedger: Run = async (input, runtime) => {
  const scope = text(input, "scope") || "open";
  const all = runtime.ledger.read().agreements;
  const items = all.filter((item) => scope === "all" || (scope === "open" ? item.state !== "revoked" : item.state === scope));
  return { text: ledgerText(items), data: { agreements: items, ledger_path: runtime.ledger.path } };
};

function ledgerResult(runtime: GuardRuntime, item: Agreement, change: string): ToolResult {
  runtime.store.event("ledger_changed", runtime.context.call.id, item.id, { change, agreement: item });
  runtime.context.audit({ event: "sub_assist_ledger", assistant: runtime.profile.id, change, agreement: item.id });
  return { text: ledgerText([item]), data: { agreement: item, ledger_path: runtime.ledger.path } };
}

const runLedgerAdd: Run = async (input, runtime) => {
  const kind = text(input, "kind") as AgreementKind;
  const item = runtime.ledger.add("operator", { kind, text: text(input, "content"), quote: text(input, "content"), rule: (input["rule"] ?? null) as never, reaction: input["reaction"] as never, rollback: input["rollback"] as never });
  return ledgerResult(runtime, item, "added");
};

const runLedgerEdit: Run = async (input, runtime) => {
  const kind = text(input, "kind");
  const patch = { text: text(input, "content"), ...(kind === "" ? {} : { kind: kind as AgreementKind }), rule: input["rule"], reaction: input["reaction"], rollback: input["rollback"] };
  return ledgerResult(runtime, runtime.ledger.edit("operator", text(input, "agreement_id"), patch), "edited");
};

const runLedgerConfirm: Run = async (input, runtime) => ledgerResult(runtime, runtime.ledger.confirm("operator", text(input, "agreement_id")), "confirmed");

const runLedgerRevoke: Run = async (input, runtime) => ledgerResult(runtime, runtime.ledger.revoke("operator", text(input, "agreement_id"), text(input, "reason")), "revoked");

const runEvents: Run = async (input, runtime) => {
  const after = typeof input["after"] === "number" ? input["after"] : 0;
  const events = runtime.store.events(after);
  const lines = events.filter((event) => event.type !== "assistant_chunk").map((event) => event.seq + " " + event.type + (event.subject_id === null ? "" : " " + event.subject_id));
  return { text: lines.length === 0 ? "brak nowych zdarzeń" : lines.join("\n"), data: { events, events_path: runtime.store.eventsPath } };
};

function bound(profile: AssistantProfile, run: Run): CommandSpec["run"] {
  return (input, context) => run(input as Input, runtimeOf(context, profile));
}

function commonCommands(profile: AssistantProfile, hooks: AssessHooks): Record<string, GuardCommand> {
  const MODE_PROPERTIES = {
    mode: { type: "string", enum: [...MODES], description: "Tryb: watch (czuwanie, asystent reaguje sam) albo on_demand (wyłącznie na żądanie Operatora). Domyślnie bez zmiany." },
    autonomy: { type: "string", enum: [...AUTONOMIES], description: "Samodzielność interwencji: auto (samodzielnie) albo consent (za zgodą Operatora). Domyślnie bez zmiany." },
  } satisfies Record<string, JsonSchemaProperty>;
  const ASSESS_PROPERTIES = {
    question: { type: "string", minLength: 1, description: "Pytanie albo polecenie Operatora do asystenta. Domyślnie ocena bez pytania." },
    ticket: { type: "string", pattern: "^ticket-[0-9]+$", description: "Bilet oceny zleconej przez sterownik zdarzeń. Domyślnie ocena na żądanie Operatora." },
  } satisfies Record<string, JsonSchemaProperty>;
  const SCOPE: JsonSchemaProperty = { type: "string", enum: ["open", "active", "pending", "revoked", "all"], description: "Zakres wykazu rejestru. Domyślnie open (pozycje obowiązujące i do potwierdzenia)." };
  return {
    status: { description: "stan okna, trybu, sterownika, interwencji i ocen", sideEffects: "read", run: runStatus },
    open: { description: "otwiera okno boczne", run: runOpen },
    close: { description: "zamyka okno boczne; nadzór i stan pozostają", run: runClose },
    mode: { description: "przełącznik trybu i samodzielności interwencji; działa od razu, bez restartu", properties: MODE_PROPERTIES, run: runMode },
    assess: { description: "ocena " + guardOf(profile).focus + " i ewentualne interwencje", sideEffects: "network", properties: ASSESS_PROPERTIES, run: runAssess(hooks) },
    tell: { description: "wiadomość Operatora natychmiast do agenta głównego, opcjonalnie z zatrzymaniem tury", properties: { content: CONTENT, agreement_id: AGREEMENT_ID, stop: { type: "boolean", description: "Wartość true zatrzymuje bieżącą turę i zadania w tle. Domyślnie false." } }, required: ["content"], run: runTell },
    approve: { description: "przycisk Wykonaj: zgoda Operatora na interwencję oczekującą", properties: { intervention_id: INTERVENTION_ID }, required: ["intervention_id"], run: runApprove },
    dismiss: { description: "przycisk Odrzuć: zamyka interwencję oczekującą bez wykonania", properties: { intervention_id: INTERVENTION_ID, reason: REASON }, required: ["intervention_id"], run: runDismiss },
    interventions: { description: "wykaz interwencji i ścieżka dziennika interwencji", sideEffects: "read", run: runInterventions },
    ledger: { description: "wykaz rejestru ustaleń sesji", sideEffects: "read", properties: { scope: SCOPE }, run: runLedger },
    ledger_add: { description: "Operator dodaje pozycję rejestru ustaleń", properties: { kind: KIND, content: CONTENT, rule: RULE, reaction: REACTION, rollback: ROLLBACK }, required: ["kind", "content"], run: runLedgerAdd },
    ledger_edit: { description: "Operator poprawia pozycję rejestru ustaleń", properties: { agreement_id: AGREEMENT_ID, kind: KIND, content: CONTENT, rule: RULE, reaction: REACTION, rollback: ROLLBACK }, required: ["agreement_id"], run: runLedgerEdit },
    ledger_confirm: { description: "Operator potwierdza pozycję oznaczoną jako niejednoznaczna", properties: { agreement_id: AGREEMENT_ID }, required: ["agreement_id"], run: runLedgerConfirm },
    ledger_revoke: { description: "Operator uchyla pozycję rejestru ustaleń", properties: { agreement_id: AGREEMENT_ID, reason: REASON }, required: ["agreement_id"], run: runLedgerRevoke },
    events: { description: "zdarzenia okna bocznego", sideEffects: "read", properties: { after: { type: "integer", minimum: 0, description: "Numer zdarzenia, po którym zaczyna się wykaz. Domyślnie 0." } }, run: runEvents },
  };
}

/** Buduje narzędzie asystenta nadzorującego z profilu; rozszerzenie dokłada zlecenie oceny i polecenia własne. */
function defineGuardTool(profile: AssistantProfile, extension: GuardExtension = {}): ToolDefinition {
  const guard = guardOf(profile);
  const common = commonCommands(profile, extension);
  const commands: Record<string, CommandSpec> = {};
  for (const [name, command] of Object.entries({ ...common, ...(extension.commands ?? {}) })) {
    if (name in common && extension.commands !== undefined && name in extension.commands) throw new ToolError("invalid_definition", profile.tool + ": polecenie " + name + " jest poleceniem wspólnym.");
    commands[name] = { ...command, run: bound(profile, command.run) };
  }
  return defineCommandTool({
    name: profile.tool,
    description:
      "Okno boczne: " + profile.title + " Operatora. Nadzoruje agenta głównego (" + guard.focus + "), reaguje samodzielnie na zdarzenia sesji głównej korektą, zatrzymaniem, cofnięciem zmian albo eskalacją do Operatora. Polecenia wymagają roli Operatora; wynik nadchodzi zdarzeniem.",
    sideEffects: "write",
    control: true,
    defaultCommand: "status",
    commands,
  });
}

export { defineGuardTool, runtimeOf };
export type { GuardExtension, GuardCommand, Run };
