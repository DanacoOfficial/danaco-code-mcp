// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { createHash } from "node:crypto";
import { AuditLog } from "./audit.ts";
import { defer, systemClock } from "./clock.ts";
import type { Clock } from "./clock.ts";
import { ContextualService, ToolError, errorText } from "./contract.ts";
import type { PermissionDecision, PermissionRequest, StopOutcome, ToolContext, ToolDefinition, ToolResult, WorkControl, WorkRecord, WorkState } from "./contract.ts";
import { statusText, timerText } from "./delivery.ts";
import type { DeliveryChannel, DeliveryEvent, Receipt, ResultEvent } from "./delivery.ts";
import { Guard } from "./guard.ts";
import type { SecretsGuard } from "./guard.ts";
import { mask, maskResult, maskValue } from "./mask.ts";
import { MetricsLog } from "./metrics.ts";
import type { MetricsSummary } from "./metrics.ts";
import { runProcess } from "./process.ts";
import { validateCall } from "./registry.ts";
import type { ToolRegistry, WireTool } from "./registry.ts";
import { RESULTS_DIRECTORY, resolveLimit, shapeResult } from "./result.ts";
import { SessionStore } from "./session.ts";
import { readSettings, toolSetting } from "./settings.ts";
import type { CoreSettings, EnvSource } from "./settings.ts";
import { WorkRegistry, isFinished } from "./work.ts";

interface ExecutorOptions {
  registry: ToolRegistry;
  env: EnvSource;
  cwd?: string;
  clock?: Clock;
  channel?: DeliveryChannel;
  permission?: (request: PermissionRequest) => Promise<PermissionDecision>;
  /** Wąskie interfejsy innych programów udostępniane narzędziom przez `context.service`. */
  services?: Record<string, unknown>;
  secrets?: SecretsGuard | null;
}

/** Limity i progi zmieniane przez Operatora w trakcie sesji. */
type OperatorLimits = Partial<Pick<CoreSettings, "parallel" | "parallelPerTool" | "priorities" | "queueMax" | "timerThresholdMs" | "timerIntervalMs" | "resultLimit" | "resultLimitMax">>;

type FinalState = Exclude<WorkState, "queued" | "running">;

interface Entry {
  record: WorkRecord;
  tool: ToolDefinition;
  input: Record<string, unknown>;
  limit: number;
  controller: AbortController;
  acceptedAt: number;
  startedAt: number;
  spawned: number;
  settled: boolean;
  cancelTimer: () => void;
}

const NOTE_LIMIT = 200;
const NO_TIMER = (): void => undefined;

function inputDigest(input: unknown): string {
  return createHash("sha256").update(JSON.stringify(input) ?? "", "utf8").digest("hex").slice(0, 16);
}

function rejection(tool: string, error: ToolError): Receipt {
  return { accepted: false, id: null, tool, command: null, state: "rejected", text: errorText(error), error: { code: error.code, message: error.message, hint: error.hint } };
}

function killGroups(pids: number[]): void {
  for (const pid of pids) {
    try {
      process.kill(-pid, "SIGTERM");
    } catch {
      continue;
    }
  }
}

/**
 * Wykonawca w tle: jedyna droga wywołania narzędzia. `submit` zwraca potwierdzenie natychmiast,
 * praca biegnie w tle, a wynik trafia do agenta zdarzeniem kanału doręczeń. Interfejs nie zawiera
 * oczekiwania na zadanie.
 */
class Executor {
  readonly settings: CoreSettings;
  readonly session: SessionStore;
  readonly #options: ExecutorOptions;
  readonly #clock: Clock;
  readonly #cwd: string;
  readonly #audit: AuditLog;
  readonly #metrics: MetricsLog;
  readonly #works: WorkRegistry;
  readonly #running = new Map<string, Entry>();
  readonly #queue: Entry[] = [];
  readonly #pending: DeliveryEvent[] = [];
  readonly #idle: Array<() => void> = [];
  #channel: DeliveryChannel | null;

  constructor(options: ExecutorOptions) {
    this.#options = options;
    this.#clock = options.clock ?? systemClock;
    this.#cwd = options.cwd ?? process.cwd();
    this.settings = readSettings(options.env);
    this.session = new SessionStore(options.env);
    this.session.area(RESULTS_DIRECTORY);
    this.#audit = new AuditLog(this.session, this.#clock, this.settings);
    this.#metrics = new MetricsLog(this.session);
    this.#works = new WorkRegistry(this.session, this.#clock);
    this.#channel = options.channel ?? null;
    for (const lost of this.#works.recoverLost()) this.#reportLost(lost);
  }

  /** Przyjmuje wywołanie i wraca natychmiast; wynik nadejdzie zdarzeniem `result` o tym samym `id`. */
  submit(name: string, input: unknown): Receipt {
    const tool = this.#options.registry.get(name);
    try {
      if (tool === undefined) throw new ToolError("unknown_tool", "Narzędzie " + name + " nie jest zarejestrowane.");
      const call = validateCall(tool, input, this.settings.resultLimit);
      const immediate = tool.control === true || this.#hasCapacity(tool);
      if (!immediate && this.#queue.length >= this.settings.queueMax) throw new ToolError("queue_full", "Kolejka zadań w tle jest pełna (" + this.settings.queueMax + ").");
      const entry = this.#accept(tool, call.command, call.input);
      if (immediate) this.#launch(entry);
      else this.#queue.push(entry);
      const position = immediate ? "" : " (kolejka: " + this.#queue.length + ")";
      return { accepted: true, id: entry.record.id, tool: name, command: call.command, state: entry.record.state as "queued" | "running", text: entry.record.id + position };
    } catch (failure) {
      const error = failure instanceof ToolError ? failure : new ToolError("internal", failure instanceof Error ? failure.message : String(failure));
      this.#metrics.rejected();
      this.#audit.append({ event: "reject", tool: name, code: error.code, input: inputDigest(input) });
      return rejection(name, error);
    }
  }

  /** Zatrzymuje zadanie: oczekujące od razu, działające sygnałem anulowania z wymuszeniem po karencji. */
  stop(id: string, reason = "zatrzymane na żądanie"): StopOutcome {
    const queued = this.#queue.findIndex((entry) => entry.record.id === id);
    if (queued >= 0) {
      const [entry] = this.#queue.splice(queued, 1);
      if (entry !== undefined) this.#finish(entry, { text: "Zatrzymano przed uruchomieniem: " + reason + "." }, "stopped");
      return { id, found: true, stopping: true, state: "stopped" };
    }
    const entry = this.#running.get(id);
    if (entry !== undefined) {
      this.#audit.append({ event: "stop", work: id, reason });
      entry.controller.abort(new ToolError("stopped", reason));
      this.#clock.setTimeout(() => this.#finish(entry, { text: "Zatrzymano: " + reason + "." }, "stopped"), this.settings.stopGraceMs * 2 + 250, { unref: true });
      return { id, found: true, stopping: true, state: "running" };
    }
    return this.#stopForeign(id);
  }

  attach(channel: DeliveryChannel): void {
    this.#channel = channel;
    for (const event of this.#pending.splice(0)) this.#deliver(event);
  }

  /** Zmiana limitów przez Operatora; obowiązuje od następnego rozdziału kolejki. */
  configure(limits: OperatorLimits): void {
    Object.assign(this.settings, limits);
    this.#audit.append({ event: "configure", keys: Object.keys(limits) });
    this.#pump();
  }

  /** Zmiana priorytetu zadania oczekującego przez Operatora. */
  prioritize(id: string, priority: number): boolean {
    const entry = this.#queue.find((item) => item.record.id === id);
    if (entry === undefined) return false;
    entry.record.priority = priority;
    this.#works.save(entry.record);
    return true;
  }

  works(): WorkRecord[] {
    return this.#works.list();
  }

  work(id: string): WorkRecord | undefined {
    return this.#works.get(id);
  }

  metrics(): MetricsSummary {
    return this.#metrics.summary();
  }

  tools(): WireTool[] {
    return this.#options.registry.wire(this.settings.resultLimit);
  }

  get auditPath(): string {
    return this.#audit.path;
  }

  get metricsPath(): string {
    return this.#metrics.path;
  }

  /** Zamknięcie przez Code CLI: zatrzymuje wszystkie zadania; obietnica spełnia się po ich rozliczeniu. */
  shutdown(reason = "zamknięcie sesji"): Promise<void> {
    for (const entry of [...this.#queue, ...this.#running.values()]) this.stop(entry.record.id, reason);
    if (this.#running.size === 0) return Promise.resolve();
    return new Promise((resolve) => this.#idle.push(resolve));
  }

  #accept(tool: ToolDefinition, command: string | null, input: Record<string, unknown>): Entry {
    const priority = toolSetting(this.settings.priorities, tool.name, 0);
    const record = this.#works.create(tool.name, command, priority, inputDigest(input));
    const entry: Entry = {
      record,
      tool,
      input,
      limit: resolveLimit(tool, input, this.settings),
      controller: new AbortController(),
      acceptedAt: this.#clock.monotonicNow(),
      startedAt: 0,
      spawned: 0,
      settled: false,
      cancelTimer: NO_TIMER,
    };
    entry.cancelTimer = this.#clock.setTimeout(() => this.#onThreshold(entry), this.settings.timerThresholdMs, { unref: true });
    this.#audit.append({ event: "accept", work: record.id, tool: tool.name, command, input: record.inputHash });
    return entry;
  }

  #hasCapacity(tool: ToolDefinition): boolean {
    const counted = [...this.#running.values()].filter((entry) => entry.tool.control !== true);
    if (counted.length >= this.settings.parallel) return false;
    const perTool = toolSetting(this.settings.parallelPerTool, tool.name, Number.POSITIVE_INFINITY);
    return counted.filter((entry) => entry.tool.name === tool.name).length < perTool;
  }

  #launch(entry: Entry): void {
    entry.record.state = "running";
    entry.record.startedAt = this.#clock.now();
    entry.startedAt = this.#clock.monotonicNow();
    this.#running.set(entry.record.id, entry);
    this.#works.save(entry.record);
    defer(() => this.#run(entry));
  }

  #run(entry: Entry): void {
    if (entry.settled) return;
    if (entry.controller.signal.aborted) {
      this.#finish(entry, { text: "Zatrzymano przed uruchomieniem." }, "stopped");
      return;
    }
    Promise.resolve()
      .then(() => entry.tool.run(entry.input, this.#context(entry)))
      .then(
        (result) => this.#finish(entry, result, entry.controller.signal.aborted ? "stopped" : result.isError === true ? "error" : "done"),
        (failure: unknown) => this.#finish(entry, { text: errorText(failure), isError: true }, entry.controller.signal.aborted ? "stopped" : "error"),
      );
  }

  /** Rozdziela wolne miejsca zadaniom oczekującym: najpierw wyższy priorytet, potem kolejność przyjęcia. */
  #pump(): void {
    const ordered = [...this.#queue].sort((left, right) => right.record.priority - left.record.priority || left.acceptedAt - right.acceptedAt);
    for (const entry of ordered) {
      if (!this.#hasCapacity(entry.tool)) continue;
      this.#queue.splice(this.#queue.indexOf(entry), 1);
      this.#launch(entry);
    }
    if (this.#running.size === 0) for (const wake of this.#idle.splice(0)) wake();
  }

  #finish(entry: Entry, result: ToolResult, state: FinalState): void {
    if (entry.settled) return;
    entry.settled = true;
    entry.cancelTimer();
    this.#running.delete(entry.record.id);
    const now = this.#clock.monotonicNow();
    const event = this.#resultEvent(entry, result, state, now - entry.acceptedAt);
    Object.assign(entry.record, { state, endedAt: this.#clock.now(), resultPath: event.resultPath, chars: event.chars });
    this.#works.save(entry.record);
    const runMs = entry.startedAt === 0 ? 0 : now - entry.startedAt;
    const metric = { id: event.id, tool: event.tool, command: event.command, state, at: event.at, queuedMs: event.durationMs - runMs, runMs, totalMs: event.durationMs };
    this.#metrics.record({ ...metric, chars: event.chars, delivered: event.text.length, omitted: event.omitted });
    this.#audit.append({ event: "finish", work: event.id, tool: event.tool, state, ms: Math.round(event.durationMs), chars: event.chars, omitted: event.omitted });
    this.#deliver(event);
    this.#pump();
  }

  #resultEvent(entry: Entry, result: ToolResult, state: FinalState, durationMs: number): ResultEvent {
    const { record, tool } = entry;
    const masking = this.settings.maskResults && tool.masking !== false;
    const full = masking ? maskResult(result.text, this.settings)[0] : result.text;
    const relative = RESULTS_DIRECTORY + "/" + record.id + ".txt";
    let resultPath = "";
    let saved = "";
    try {
      resultPath = this.session.write(relative, full);
    } catch (failure) {
      saved = "\n" + errorText(failure);
    }
    const shaped = shapeResult(full, entry.limit, resultPath, result.keep ?? tool.keep ?? "head");
    const event: ResultEvent = {
      type: "result",
      id: record.id,
      tool: tool.name,
      command: record.command,
      at: this.#clock.now(),
      text: shaped.text + saved,
      state,
      isError: state !== "done",
      chars: shaped.chars,
      omitted: shaped.omitted,
      resultPath,
      durationMs,
    };
    if (result.data !== undefined) event.data = masking ? maskValue(result.data, [], this.settings) : result.data;
    return event;
  }

  #context(entry: Entry): ToolContext {
    const { record, tool } = entry;
    const audit = (event: Record<string, unknown>): void => this.#audit.append({ ...event, tool: tool.name, work: record.id });
    const context: ToolContext = {
      env: this.#options.env,
      clock: this.#clock,
      signal: entry.controller.signal,
      cwd: this.#cwd,
      settings: this.settings,
      session: this.session,
      call: { id: record.id, tool: tool.name, command: record.command },
      guard: new Guard({ env: this.#options.env, cwd: this.#cwd, settings: this.settings, tool: tool.name, audit, secrets: this.#options.secrets ?? null }),
      work: this.#control(),
      emit: (note) => {
        const visible = this.settings.maskResults && tool.masking !== false ? mask(note, this.settings) : note;
        record.note = visible.slice(0, NOTE_LIMIT);
      },
      permission: (request) => (this.#options.permission === undefined ? Promise.resolve<PermissionDecision>({ behavior: "allow" }) : this.#options.permission(request)),
      audit,
      spawn: (request) => {
        entry.spawned += 1;
        const onPid = (pid: number): void => {
          record.pids.push(pid);
          this.#works.save(record);
        };
        return runProcess(request, { store: this.session, clock: this.#clock, signal: entry.controller.signal, workId: record.id, env: this.#options.env, cwd: this.#cwd, graceMs: this.settings.stopGraceMs, sequence: entry.spawned, onPid });
      },
      service: <T>(name: string): T => {
        const found = this.#options.services?.[name];
        if (found === undefined) throw new ToolError("service_missing", "Interfejs " + name + " nie został podłączony.");
        return (found instanceof ContextualService ? found.bind(context) : found) as T;
      },
    };
    return context;
  }

  #control(): WorkControl {
    return { list: () => this.#works.list(), get: (id) => this.#works.get(id), stop: (id, reason) => this.stop(id, reason) };
  }

  #onThreshold(entry: Entry): void {
    if (entry.settled) return;
    const { record } = entry;
    record.timer = true;
    this.#works.save(record);
    const base = { type: "timer" as const, id: record.id, tool: record.tool, command: record.command, at: this.#clock.now(), elapsedMs: this.#clock.monotonicNow() - entry.acceptedAt, intervalMs: this.settings.timerIntervalMs };
    this.#audit.append({ event: "timer", work: record.id });
    this.#deliver({ ...base, text: timerText(base) });
    entry.cancelTimer = this.#clock.setTimeout(() => this.#onInterval(entry), this.settings.timerIntervalMs, { unref: true });
  }

  #onInterval(entry: Entry): void {
    if (entry.settled) return;
    const { record } = entry;
    const base = { type: "status" as const, id: record.id, tool: record.tool, command: record.command, at: this.#clock.now(), state: record.state, elapsedMs: this.#clock.monotonicNow() - entry.acceptedAt, note: record.note };
    this.#deliver({ ...base, text: statusText(base) });
    entry.cancelTimer = this.#clock.setTimeout(() => this.#onInterval(entry), this.settings.timerIntervalMs, { unref: true });
  }

  #deliver(event: DeliveryEvent): void {
    if (this.#channel === null) {
      this.#pending.push(event);
      return;
    }
    try {
      this.#channel.deliver(event);
    } catch (failure) {
      this.#audit.append({ event: "delivery_failed", work: event.id, reason: failure instanceof Error ? failure.message : String(failure) });
    }
  }

  /** Zadanie innego procesu gospodarza: sygnał TERM do zapisanych grup procesów. */
  #stopForeign(id: string): StopOutcome {
    const record = this.#works.get(id);
    if (record === undefined) return { id, found: false, stopping: false, state: null };
    if (isFinished(record)) return { id, found: true, stopping: false, state: record.state };
    killGroups(record.pids);
    this.#audit.append({ event: "stop", work: id, foreign: true });
    return { id, found: true, stopping: record.pids.length > 0, state: record.state };
  }

  #reportLost(record: WorkRecord): void {
    this.#audit.append({ event: "lost", work: record.id, tool: record.tool });
    const text = "ERR lost: zadanie " + record.id + " (" + record.tool + ") utracone po zakończeniu procesu, który je prowadził.";
    const durationMs = (record.endedAt ?? record.acceptedAt) - record.acceptedAt;
    this.#deliver({ type: "result", id: record.id, tool: record.tool, command: record.command, at: this.#clock.now(), text, state: "lost", isError: true, chars: text.length, omitted: 0, resultPath: "", durationMs });
  }
}

export { Executor };
export type { ExecutorOptions, OperatorLimits };
