// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { mkdirSync, realpathSync } from "node:fs";
import { join } from "node:path";
import { NATIVE_AREA, ToolError } from "../core/index.ts";
import type { Clock, EnvSource, ToolContext, WorkControl } from "../core/index.ts";
import { nextAfter, parseSchedule } from "./schedule.ts";
import { readCronSettings } from "./settings.ts";
import type { CronSettings } from "./settings.ts";
import { CronStore, statusOf } from "./store.ts";
import type { RunEntry, TaskDefinition, TaskRuntime } from "./store.ts";

/** Wąski interfejs wykonawcy rdzenia: uruchomienie zadania jest zwykłym wywołaniem w tle z samoczynnym doręczeniem wyniku. */
interface CronHost {
  submit(name: string, input: unknown): { accepted: boolean; id: string | null; text: string };
}

/** Nazwa interfejsu pobieranego przez `context.service`; podłącza go integrator. */
const HOST_SERVICE = "executor";
const RUN_TOOL = "CronCreate";
const RUN_COMMAND = "run";
const AREA = "cron";
const LONGEST_TIMER_MS = 86_400_000;

/** Harmonogram jednej sesji: jedno odliczanie zegara rdzenia ustawione na najbliższy termin. */
class Scheduler {
  readonly store: CronStore;
  readonly settings: CronSettings;
  readonly #clock: Clock;
  #host: CronHost | null = null;
  #work: WorkControl | null = null;
  #cancel: (() => void) | null = null;

  constructor(store: CronStore, clock: Clock, settings: CronSettings) {
    this.store = store;
    this.settings = settings;
    this.#clock = clock;
  }

  connect(host: CronHost | null, work: WorkControl | null): void {
    if (host !== null) this.#host = host;
    if (work !== null) this.#work = work;
  }

  get connected(): boolean {
    return this.#host !== null;
  }

  /** Uruchomienie trwa, gdy wskazane zadanie w tle istnieje i nie jest zakończone. */
  isRunning(runtime: TaskRuntime): boolean {
    if (runtime.running === null) return false;
    const record = this.#work?.get(runtime.running);
    return record !== undefined && (record.state === "queued" || record.state === "running");
  }

  /** Pierwszy termin zadania liczony od wskazanej chwili. */
  first(definition: TaskDefinition, now: number): number | null {
    if (definition.schedule === null) return definition.at;
    return nextAfter(parseSchedule(definition.schedule, 1), now);
  }

  /** Uruchamia terminy zaległe i ustawia odliczanie na najbliższy termin aktywnego zadania. */
  sync(): void {
    this.stop();
    const now = this.#clock.now();
    let nearest = Number.POSITIVE_INFINITY;
    for (const definition of this.store.list()) {
      const next = this.#advance(definition, now);
      if (next !== null) nearest = Math.min(nearest, next);
    }
    if (nearest === Number.POSITIVE_INFINITY) return;
    const delay = Math.min(LONGEST_TIMER_MS, Math.max(0, nearest - now));
    this.#cancel = this.#clock.setTimeout(() => this.sync(), delay, { unref: true });
  }

  stop(): void {
    this.#cancel?.();
    this.#cancel = null;
  }

  /** Zgłasza koniec uruchomienia: startuje uruchomienie odłożone (`overlap=queue`) i odświeża odliczanie. */
  finished(id: string): void {
    const definition = this.store.find(id);
    const runtime = this.store.runtime(id);
    if (definition !== null && runtime.queued) {
      runtime.queued = false;
      if (statusOf(definition, runtime, this.#clock.now()) === "active") this.#launch(definition, runtime, this.#clock.now());
      else this.store.saveRuntime(id, runtime);
    }
    this.sync();
  }

  /** Zleca uruchomienie zadania wykonawcy; zwraca identyfikator zadania w tle albo zgłasza odmowę. */
  submitRun(id: string): string {
    if (this.#host === null) throw new ToolError("service_missing", "Interfejs " + HOST_SERVICE + " nie został podłączony.", "Harmonogram wymaga wykonawcy rdzenia podłączonego przez integratora.");
    const receipt = this.#host.submit(RUN_TOOL, { action: RUN_COMMAND, id });
    if (!receipt.accepted || receipt.id === null) throw new ToolError("rejected", receipt.text);
    return receipt.id;
  }

  #advance(definition: TaskDefinition, now: number): number | null {
    const runtime = this.store.runtime(definition.id);
    if (statusOf(definition, runtime, now) !== "active") return null;
    if (runtime.next_run === null) {
      runtime.next_run = this.first(definition, now);
      this.store.saveRuntime(definition.id, runtime);
    }
    if (runtime.next_run !== null && runtime.next_run <= now) this.#due(definition, runtime, runtime.next_run, now);
    return statusOf(definition, runtime, now) === "active" ? runtime.next_run : null;
  }

  #following(definition: TaskDefinition, scheduled: number, now: number): number | null {
    if (definition.schedule === null) return null;
    const schedule = parseSchedule(definition.schedule, 1);
    const next = nextAfter(schedule, scheduled);
    return next > now ? next : nextAfter(schedule, now);
  }

  #due(definition: TaskDefinition, runtime: TaskRuntime, scheduled: number, now: number): void {
    runtime.next_run = this.#following(definition, scheduled, now);
    const missed = now - scheduled > this.settings.misfireS * 1000;
    if (missed || this.isRunning(runtime)) {
      if (!missed && definition.overlap === "queue") runtime.queued = true;
      else runtime.skipped += 1;
      if (missed && runtime.next_run === null) runtime.ended = "expired";
      this.store.saveRuntime(definition.id, runtime);
      return;
    }
    this.#launch(definition, runtime, scheduled);
  }

  #launch(definition: TaskDefinition, runtime: TaskRuntime, at: number): void {
    runtime.run_count += 1;
    if (runtime.next_run === null || (definition.max_runs !== null && runtime.run_count >= definition.max_runs)) {
      runtime.ended = "completed";
      runtime.next_run = null;
    }
    try {
      runtime.running = this.submitRun(definition.id);
    } catch (failure) {
      const rejected: RunEntry = { at, trigger: "schedule", state: "rejected", exit: null, duration_ms: 0, work: null, output: failure instanceof Error ? failure.message : String(failure) };
      runtime.history = [...runtime.history, rejected].slice(-this.settings.historyKeep);
    }
    this.store.saveRuntime(definition.id, runtime);
  }
}

const schedulers = new Map<string, Scheduler>();

function schedulerAt(root: string, clock: Clock, env: EnvSource): Scheduler {
  mkdirSync(root, { recursive: true });
  const key = realpathSync(root);
  const present = schedulers.get(key);
  if (present !== undefined) return present;
  const created = new Scheduler(new CronStore(key), clock, readCronSettings(env));
  schedulers.set(key, created);
  return created;
}

function optionalHost(context: ToolContext): CronHost | null {
  try {
    return context.service<CronHost>(HOST_SERVICE);
  } catch {
    return null;
  }
}

/** Zwraca harmonogram sesji wywołania, podłącza bieżące interfejsy i nadrabia stan (zadania przywrócone, terminy zaległe). */
function schedulerFor(context: ToolContext): Scheduler {
  const scheduler = schedulerAt(context.session.area(AREA), context.clock, context.env);
  scheduler.connect(optionalHost(context), context.work);
  scheduler.sync();
  return scheduler;
}

interface CronStartOptions {
  sessionDir: string;
  clock: Clock;
  env: EnvSource;
  host: CronHost;
  work?: WorkControl;
}

/** Wznawia harmonogram zadań zapisanych w katalogu sesji; wywołuje integrator przy starcie Code CLI. */
function startCron(options: CronStartOptions): Scheduler {
  const scheduler = schedulerAt(join(options.sessionDir, NATIVE_AREA, AREA), options.clock, options.env);
  scheduler.connect(options.host, options.work ?? null);
  scheduler.sync();
  return scheduler;
}

/** Zatrzymuje odliczanie harmonogramów; wywołuje integrator przy zamknięciu Code CLI. */
function stopCron(): void {
  for (const scheduler of schedulers.values()) scheduler.stop();
  schedulers.clear();
}

export { Scheduler, schedulerFor, startCron, stopCron, HOST_SERVICE, RUN_TOOL, RUN_COMMAND };
export type { CronHost, CronStartOptions };
