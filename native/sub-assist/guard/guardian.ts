// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { AuditLog, SessionStore, readSettings } from "../../core/index.ts";
import type { Clock, EnvSource, Receipt, SessionAccess } from "../../core/index.ts";
import type { AssistantTools } from "../shared/checks.ts";
import { guardOf } from "../shared/profile.ts";
import type { AssistantProfile } from "../shared/profile.ts";
import { readAssistSettings } from "../shared/settings.ts";
import type { WindowSink } from "../shared/window.ts";
import { ParallelDriver, TurnEndDriver } from "./drivers.ts";
import type { Assignment, Driver } from "./drivers.ts";
import type { MainEvent, MainSessionStream } from "./events.ts";
import { Interventions } from "./intervention.ts";
import type { InterventionPlan, MainControl } from "./intervention.ts";
import { LedgerStore } from "./ledger.ts";
import type { Agreement } from "./ledger.ts";
import { effectiveModes, readGuardSettings } from "./modes.ts";
import type { EffectiveModes } from "./modes.ts";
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

/** Dodatkowe reguły deterministyczne asystenta, sprawdzane na każdym zdarzeniu obok reguł rejestru. */
type ExtraRules = (event: MainEvent, agreements: readonly Agreement[]) => InterventionPlan[];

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
  #unsubscribe: (() => void) | null = null;
  #lastSeq: number | null = null;
  #issued = 0;

  constructor(options: GuardianOptions) {
    this.#options = options;
    const settings = readAssistSettings(options.env);
    const guardSettings = readGuardSettings(options.env);
    const lock = { timeoutMs: settings.lockTimeoutMs, staleMs: settings.lockStaleMs };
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
      onFailure: (error: unknown) => this.#report("assess_failed", error),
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
    return effectiveModes(this.#options.profile, this.#options.env, this.store.modeChoice());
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
    const agreements = guardOf(this.#options.profile).rules ? this.ledger.active() : [];
    const meta = { origin: "rule" as const, turn: event.turn, event_seq: event.seq, assessment_id: null, work_id: RULE_WORK };
    const actuators = { control: this.#options.control, tools: this.#options.tools ?? null, signal: new AbortController().signal };
    const groups = checkRules(agreements, event, this.#memory).map((violation) => {
      this.store.event("rule_violation", RULE_WORK, violation.agreement.id, { agreement_id: violation.agreement.id, reason: violation.reason, event_seq: event.seq, turn: event.turn });
      return plansOf(violation);
    });
    const extra = this.#options.rules === undefined ? [] : this.#options.rules(event, this.ledger.active());
    for (const plans of extra.length === 0 ? groups : [...groups, extra]) void this.#interventions.submit(plans, meta, modes.autonomy, actuators).catch((error: unknown) => this.#report("intervention_failed", error));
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

export { RULE_WORK, Guardian, plansOf, sessionAudit };
export type { GuardPort, ExtraRules, GuardianOptions };
