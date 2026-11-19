// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { existsSync, renameSync } from "node:fs";
import { AuditLog, SessionStore, ToolError, readSettings } from "../../core/index.ts";
import type { Clock, EnvSource, Receipt, SessionAccess } from "../../core/index.ts";
import type { AssistantTools } from "../shared/checks.ts";
import { guardOf } from "../shared/profile.ts";
import type { AssistantProfile } from "../shared/profile.ts";
import { AREA, readAssistSettings } from "../shared/settings.ts";
import type { WindowSink } from "../shared/window.ts";
import { ParallelDriver, TurnEndDriver } from "./drivers.ts";
import type { Assignment, Driver } from "./drivers.ts";
import { isChangingEvent } from "./events.ts";
import type { MainEvent, MainSessionStream } from "./events.ts";
import { Interventions } from "./intervention.ts";
import type { InterventionPlan, MainControl } from "./intervention.ts";
import { LedgerStore } from "./ledger.ts";
import type { Agreement } from "./ledger.ts";
import { effectiveModes, readGuardSettings } from "./modes.ts";
import type { EffectiveModes, ModeChoice } from "./modes.ts";
import { checkRules, emptyMemory } from "./rules.ts";
import type { Violation } from "./rules.ts";
import { GuardStore } from "./store.ts";

/** Połączenie narzędzia asystenta z działającym sterownikiem; integrator podłącza je pod nazwą `guardService(id)`. */
interface GuardPort {
  /** Materiał oceny zleconej biletem sterownika albo, dla `null`, oceny na żądanie Operatora. */
  claim(ticket: string | null): Assignment | null;
  /** Koniec oceny zleconej biletem; zwalnia sterownik dla następnej partii albo tury. */
  settle(ticket: string, error?: unknown): void;
  lastSeq(): number | null;
  /** Wznawia sterownik po zmianie trybu. */
  refresh(): void;
  status(): { busy: boolean; pending: number };
}

/** Dane sesji dla reguł dodatkowych: katalog stanu okien bocznych i rejestru ustaleń. */
interface RuleScope {
  stateRoot: string;
}

/** Dodatkowe reguły deterministyczne asystenta, sprawdzane na każdym zdarzeniu obok reguł rejestru. */
type ExtraRules = (event: MainEvent, agreements: readonly Agreement[], scope?: RuleScope) => InterventionPlan[];

interface GuardianOptions {
  profile: AssistantProfile;
  env: EnvSource;
  clock: Clock;
  session: SessionAccess;
  stream: MainSessionStream;
  control: MainControl;
  /** Wywołanie narzędzia asystenta w roli Operatora; wraca od razu z potwierdzeniem. */
  launch(input: Record<string, unknown>): Receipt;
  audit(event: Record<string, unknown>): void;
  tools?: AssistantTools | null;
  sink?: WindowSink | null;
  rules?: ExtraRules;
}

interface Ticket {
  assignment: Assignment;
  claimed: boolean;
  finish(error?: unknown): void;
}

const RULE_WORK = "rule";
/** Limit oczekiwania na blokadę stanu w obsłudze zdarzenia; strumień sesji głównej nie czeka dłużej. */
const EVENT_LOCK_MS = 50;

function corrupt(error: unknown): boolean {
  return error instanceof ToolError && error.code === "state_corrupt";
}

/** Zakres zdarzeń partii albo tury, której ocena nie powiodła się. */
function spanText(assignment: Assignment): string {
  const { events } = assignment.batch;
  const changing = events.filter(isChangingEvent).length;
  const turn = assignment.turn === null ? "" : "tura " + assignment.turn + ", ";
  return " [nieocenione: " + turn + "zdarzenia #" + (events[0]?.seq ?? "?") + "–#" + (events.at(-1)?.seq ?? "?") + ", zmieniających " + changing + "]";
}

function violationText(violation: Violation): string {
  return "Naruszono ustalenie " + violation.agreement.id + " („" + violation.agreement.text + "”): " + violation.reason + ". Przerwij tę czynność i wróć do ustaleń z Operatorem.";
}

/** Interwencje za naruszenie reguły; cofnięcie bez kroków staje się eskalacją do Operatora. */
function plansOf(violation: Violation): InterventionPlan[] {
  const { agreement } = violation;
  const text = violationText(violation);
  return agreement.reaction.map((type): InterventionPlan => {
    if (type !== "rollback") return { type, agreement_id: agreement.id, text };
    if (agreement.rollback.length === 0) return { type: "escalation", agreement_id: agreement.id, text: "Wymagane cofnięcie zmian; pozycja nie ma kroków cofnięcia. " + text };
    return { type, agreement_id: agreement.id, text, steps: agreement.rollback };
  });
}

/** Dziennik audytu rdzenia dla sterownika działającego poza wywołaniem narzędzia. */
function sessionAudit(env: EnvSource, clock: Clock): (event: Record<string, unknown>) => void {
  const log = new AuditLog(new SessionStore(env), clock, readSettings(env));
  return (event) => log.append(event);
}

/** Sterownik jednego asystenta nadzorującego: reaguje sam na zdarzenia sesji głównej i nigdy nie wstrzymuje agenta głównego. */
class Guardian {
  readonly store: GuardStore;
  readonly ledger: LedgerStore;
  readonly port: GuardPort;
  readonly #options: GuardianOptions;
  readonly #driver: Driver;
  readonly #interventions: Interventions;
  readonly #tickets = new Map<string, Ticket>();
  readonly #memory = emptyMemory();
  readonly #assessMs: number;
  readonly #faults = new Set<string>();
  readonly #scope: RuleScope;
  #choice: ModeChoice = { mode: null, autonomy: null, changed_at: null };
  #agreements: Agreement[] = [];
  #unsubscribe: (() => void) | null = null;
  #lastSeq: number | null = null;
  #issued = 0;

  constructor(options: GuardianOptions) {
    this.#options = options;
    const settings = readAssistSettings(options.env);
    const guardSettings = readGuardSettings(options.env);
    const lock = { timeoutMs: Math.min(settings.lockTimeoutMs, EVENT_LOCK_MS), staleMs: settings.lockStaleMs };
    this.#scope = { stateRoot: options.session.path(AREA) };
    this.store = new GuardStore({ session: options.session, clock: options.clock, lock }, options.profile.id);
    this.store.sink = options.sink ?? null;
    this.ledger = new LedgerStore(options.session, options.clock, lock);
    this.#assessMs = guardSettings.assessTimeS * 1000;
    this.#interventions = new Interventions({ profile: options.profile, store: this.store, audit: options.audit, lastSeq: () => this.#lastSeq, historyKeep: guardSettings.historyKeep });
    const driverOptions = {
      queueLimit: guardSettings.queueEvents,
      textLimit: guardSettings.eventChars,
      turnsKeep: guardSettings.turnsKeep,
      active: () => this.modes().mode === "watch",
      evaluate: (assignment: Assignment) => this.#evaluate(assignment),
      onFailure: (error: unknown, assignment: Assignment) => this.#report("assess_failed", (error instanceof Error ? error.message : String(error)) + spanText(assignment)),
    };
    this.#driver = guardOf(options.profile).driver === "parallel" ? new ParallelDriver(driverOptions) : new TurnEndDriver(driverOptions);
    this.port = {
      claim: (ticket) => this.#claim(ticket),
      settle: (ticket, error) => this.#tickets.get(ticket)?.finish(error),
      lastSeq: () => this.#lastSeq,
      refresh: () => this.#driver.resume(),
      status: () => ({ busy: this.#driver.busy, pending: this.#driver.pending }),
    };
  }

  modes(): EffectiveModes {
    return effectiveModes(this.#options.profile, this.#options.env, this.#readChoice());
  }

  /** Wybór trybu ze stanu okna; przy stanie nieczytelnym obowiązuje ostatni poprawny odczyt. */
  #readChoice(): ModeChoice {
    try {
      this.#choice = this.store.modeChoice();
      this.#faults.delete("state");
    } catch (error) {
      if (corrupt(error)) this.#heal();
      this.#fault("state", error);
    }
    return this.#choice;
  }

  /** Uszkodzony plik stanu okna jest odkładany obok, a okno dostaje stan pusty z ostatnim poprawnym wyborem trybu. */
  #heal(): void {
    try {
      if (existsSync(this.store.statePath)) renameSync(this.store.statePath, this.store.statePath + ".corrupt-" + this.#options.clock.now());
      const choice = this.#choice;
      this.store.update((state) => {
        state.mode = choice;
      });
    } catch (error) {
      this.#options.audit({ event: "sub_assist_guard_error", assistant: this.#options.profile.id, kind: "state_heal_failed", message: error instanceof Error ? error.message.slice(0, 300) : String(error) });
    }
  }

  /** Pozycje obowiązujące; przy rejestrze nieczytelnym obowiązuje ostatni poprawny odczyt, a sprawa trafia do Operatora. */
  #readAgreements(): Agreement[] {
    try {
      this.#agreements = this.ledger.active();
      this.#faults.delete("ledger");
    } catch (error) {
      this.#fault("ledger", error);
    }
    return this.#agreements;
  }

  /** Zgłasza Operatorowi nieczytelny stan albo rejestr; raz na każde uszkodzenie. */
  #fault(kind: "state" | "ledger", error: unknown): void {
    if (this.#faults.has(kind)) return;
    this.#faults.add(kind);
    this.#report(kind + "_unreadable", error);
    const subject = kind === "state" ? "Plik stanu okna" : "Rejestr ustaleń";
    const text = subject + " jest nieczytelny albo został zmieniony poza narzędziem (" + (error instanceof Error ? error.message : String(error)) + "). Nadzór działa na ostatnim poprawnym odczycie; sprawdź, kto zmienił plik.";
    const meta = { origin: "rule" as const, turn: null, event_seq: this.#lastSeq, assessment_id: null, work_id: RULE_WORK };
    const actuators = { control: this.#options.control, tools: this.#options.tools ?? null, signal: new AbortController().signal };
    void this.#interventions.submit([{ type: "escalation", agreement_id: null, text }], meta, "auto", actuators).catch((failure: unknown) => this.#report("intervention_failed", failure));
  }

  /** Rozpoczyna odbiór zdarzeń sesji głównej. */
  start(): void {
    this.#unsubscribe ??= this.#options.stream.subscribe((event) => this.#onEvent(event));
  }

  stop(): void {
    this.#unsubscribe?.();
    this.#unsubscribe = null;
  }

  settled(): Promise<void> {
    return this.#driver.settled();
  }

  #report(kind: string, error: unknown): void {
    const message = error instanceof Error ? error.message : String(error);
    this.#options.audit({ event: "sub_assist_guard_error", assistant: this.#options.profile.id, kind, message: message.slice(0, 300) });
    try {
      this.store.event("error", RULE_WORK, null, { code: kind, message });
    } catch {
      return;
    }
  }

  /** Obsługa zdarzenia jest synchroniczna i nie zgłasza wyjątku do strumienia. */
  #onEvent(event: MainEvent): void {
    this.#lastSeq = event.seq;
    try {
      const modes = this.modes();
      if (modes.mode === "watch") this.#enforce(event, modes);
    } catch (error) {
      this.#report("event_failed", error);
    }
    this.#driver.accept(event);
  }

  /** Reguły deterministyczne: sprawdzane natychmiast na każdym zdarzeniu, bez modelu. */
  #enforce(event: MainEvent, modes: EffectiveModes): void {
    const active = this.#readAgreements();
    const agreements = guardOf(this.#options.profile).rules ? active : [];
    const meta = { origin: "rule" as const, turn: event.turn, event_seq: event.seq, assessment_id: null, work_id: RULE_WORK };
    const actuators = { control: this.#options.control, tools: this.#options.tools ?? null, signal: new AbortController().signal };
    const groups = checkRules(agreements, event, this.#memory).map((violation) => {
      this.#note(violation, event);
      return plansOf(violation);
    });
    const extra = this.#options.rules === undefined ? [] : this.#options.rules(event, active, this.#scope);
    for (const plans of extra.length === 0 ? groups : [...groups, extra]) void this.#interventions.submit(plans, meta, modes.autonomy, actuators).catch((error: unknown) => this.#report("intervention_failed", error));
  }

  /** Zdarzenie okna o naruszeniu; jego błąd zapisu nie wstrzymuje interwencji. */
  #note(violation: Violation, event: MainEvent): void {
    try {
      this.store.event("rule_violation", RULE_WORK, violation.agreement.id, { agreement_id: violation.agreement.id, reason: violation.reason, event_seq: event.seq, turn: event.turn });
    } catch (error) {
      this.#report("event_failed", error);
    }
  }

  #claim(ticket: string | null): Assignment | null {
    if (ticket === null) return this.#driver.claim();
    const entry = this.#tickets.get(ticket);
    if (entry === undefined || entry.claimed) return null;
    entry.claimed = true;
    return entry.assignment;
  }

  /** Zleca ocenę wywołaniem narzędzia w tle; obietnica spełnia się po `settle` albo po limicie czasu oceny. */
  #evaluate(assignment: Assignment): Promise<void> {
    this.#issued += 1;
    const ticket = "ticket-" + this.#issued;
    return new Promise((resolve, reject) => {
      const cancel = this.#options.clock.setTimeout(() => finish(new Error("przekroczono czas oceny " + ticket)), this.#assessMs, { unref: true });
      const finish = (error?: unknown): void => {
        if (!this.#tickets.delete(ticket)) return;
        cancel();
        if (error === undefined) resolve();
        else reject(error instanceof Error ? error : new Error(String(error)));
      };
      this.#tickets.set(ticket, { assignment, claimed: false, finish });
      const receipt = this.#options.launch({ action: "assess", ticket });
      if (!receipt.accepted) finish(new Error(receipt.text));
    });
  }
}

export { RULE_WORK, EVENT_LOCK_MS, Guardian, plansOf, sessionAudit };
export type { GuardPort, ExtraRules, RuleScope, GuardianOptions };
