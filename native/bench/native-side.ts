// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { existsSync } from "node:fs";
import { pathToFileURL } from "node:url";
import { Executor, ToolRegistry } from "../core/index.ts";
import type { DeliveryChannel, DeliveryEvent, EnvSource, ExecutorOptions, Receipt, ResultEvent, ToolDefinition } from "../core/index.ts";
import type { BenchSide, Measurement, SideStatus, Step } from "./types.ts";

const FALLBACK_PROGRAM = "core";

interface NativeOptions {
  modulePath: string;
  sessionDir: string;
  cwd: string;
  env: EnvSource;
  timeoutMs: number;
  /** Interfejsy podawane sesji strony natywnej (np. `vm_backends` z backendami pomiaru). */
  services?: Record<string, unknown>;
}

/** Wykonawca strony natywnej: złożenie sesji z rejestru zbiorczego albo sam wykonawca rdzenia. */
interface Runner {
  registry: ToolRegistry;
  submit(tool: string, input: unknown): Receipt;
  stop(id: string, reason: string): void;
  shutdown(): Promise<void>;
}

interface Arrival<Event extends DeliveryEvent = ResultEvent> {
  event: Event;
  at: number;
}

type Watched = "result" | "status";

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function isTool(value: unknown): value is ToolDefinition {
  return isRecord(value) && typeof value["name"] === "string" && typeof value["run"] === "function" && isRecord(value["inputSchema"]);
}

function isToolList(value: unknown): value is ToolDefinition[] {
  return Array.isArray(value) && value.length > 0 && value.every(isTool);
}

/** Kanał doręczeń pomiaru: zapisuje chwilę nadejścia zdarzenia `result` i pierwszego zdarzenia `status` albo `notice` każdego zadania. */
class TimedChannel implements DeliveryChannel {
  readonly #arrived = new Map<string, Arrival<DeliveryEvent>>();
  readonly #waiting = new Map<string, (arrival: Arrival<DeliveryEvent>) => void>();

  deliver(event: DeliveryEvent): void {
    if (event.type !== "result" && event.type !== "status" && event.type !== "notice") return;
    const key = (event.type === "notice" ? "status" : event.type) + ":" + event.id;
    const arrival = { event, at: performance.now() };
    const waiter = this.#waiting.get(key);
    if (waiter === undefined) {
      if (!this.#arrived.has(key)) this.#arrived.set(key, arrival);
      return;
    }
    this.#waiting.delete(key);
    waiter(arrival);
  }

  #next(kind: Watched, id: string, timeoutMs: number): Promise<Arrival<DeliveryEvent> | null> {
    const key = kind + ":" + id;
    const present = this.#arrived.get(key);
    if (present !== undefined) {
      this.#arrived.delete(key);
      return Promise.resolve(present);
    }
    return new Promise((resolve) => {
      const timer = setTimeout(() => {
        this.#waiting.delete(key);
        resolve(null);
      }, timeoutMs);
      this.#waiting.set(key, (arrival) => {
        clearTimeout(timer);
        resolve(arrival);
      });
    });
  }

  /** Zwraca doręczenie wyniku zadania albo null po upływie limitu pomiaru. */
  async result(id: string, timeoutMs: number): Promise<Arrival | null> {
    const arrival = await this.#next("result", id, timeoutMs);
    return arrival === null || arrival.event.type !== "result" ? null : { event: arrival.event, at: arrival.at };
  }

  /** Zwraca pierwsze zdarzenie stanu albo powiadomienie zadania (trafienie subskrypcji `notice`, notatka postępu) albo null po upływie limitu. */
  status(id: string, timeoutMs: number): Promise<Arrival<DeliveryEvent> | null> {
    return this.#next("status", id, timeoutMs);
  }
}

/** Grupuje narzędzia z eksportów modułu: rejestr, tablica `tools`, zapis program → tablica oraz pojedyncze definicje. */
function exportedTools(module: Record<string, unknown>): Array<[string, ToolDefinition[]]> {
  const groups: Array<[string, ToolDefinition[]]> = [];
  for (const value of Object.values(module)) {
    if (value instanceof ToolRegistry) groups.push(...Object.entries(value.byProgram()));
    else if (isTool(value)) groups.push([FALLBACK_PROGRAM, [value]]);
    else if (isToolList(value)) groups.push([FALLBACK_PROGRAM, value]);
    else if (isRecord(value)) groups.push(...Object.entries(value).flatMap(([program, tools]): Array<[string, ToolDefinition[]]> => (isToolList(tools) ? [[program, tools]] : [])));
  }
  return groups;
}

function buildRegistry(module: Record<string, unknown>): { registry: ToolRegistry; skipped: string[] } {
  const registry = new ToolRegistry();
  const skipped: string[] = [];
  for (const [program, tools] of exportedTools(module)) {
    for (const tool of tools) {
      if (registry.get(tool.name) !== undefined) continue;
      try {
        registry.register(program, tool);
      } catch (error) {
        skipped.push(tool.name + ": " + (error instanceof Error ? error.message : String(error)));
      }
    }
  }
  return { registry, skipped };
}

function isRunner(value: unknown): value is { registry: ToolRegistry; executor: Executor; submit: Runner["submit"]; shutdown(): Promise<void> } {
  return isRecord(value) && value["registry"] instanceof ToolRegistry && value["executor"] instanceof Executor && typeof value["submit"] === "function" && typeof value["shutdown"] === "function";
}

/** Składa wykonawcę: eksport `createNative` daje sesję z interfejsami między programami, inne kształty sam wykonawca rdzenia. */
function buildRunner(module: Record<string, unknown>, settings: Omit<ExecutorOptions, "registry">): { runner: Runner | null; skipped: string[] } {
  const factory = module["createNative"];
  if (typeof factory === "function") {
    const built: unknown = factory({ env: settings.env, cwd: settings.cwd, channel: settings.channel, ...(settings.services === undefined ? {} : { services: settings.services }) });
    if (isRunner(built)) return { runner: { registry: built.registry, submit: (tool, input) => built.submit(tool, input), stop: (id, reason) => void built.executor.stop(id, reason), shutdown: () => built.shutdown() }, skipped: [] };
  }
  const { registry, skipped } = buildRegistry(module);
  if (registry.names().length === 0) return { runner: null, skipped };
  const options: ExecutorOptions = { ...settings, registry };
  if (isRecord(module["services"])) options.services = { ...module["services"], ...settings.services };
  const executor = new Executor(options);
  return { runner: { registry, submit: (tool, input) => executor.submit(tool, input), stop: (id, reason) => void executor.stop(id, reason), shutdown: () => executor.shutdown() }, skipped };
}

function unavailable(reason: string, source: string): SideStatus {
  return { available: false, reason, startupMs: null, tools: 0, source };
}

/** Strona natywna pomiaru: rejestr z modułu, wykonawca w tle rdzenia i kanał doręczeń z pomiarem czasu. */
class NativeSide implements BenchSide {
  status: SideStatus;
  readonly #runner: Runner | null;
  readonly #channel: TimedChannel;
  readonly #timeoutMs: number;

  private constructor(status: SideStatus, runner: Runner | null, channel: TimedChannel, timeoutMs: number) {
    this.status = status;
    this.#runner = runner;
    this.#channel = channel;
    this.#timeoutMs = timeoutMs;
  }

  static #absent(reason: string, options: NativeOptions): NativeSide {
    return new NativeSide(unavailable(reason, options.modulePath), null, new TimedChannel(), options.timeoutMs);
  }

  static async open(options: NativeOptions): Promise<NativeSide> {
    if (!existsSync(options.modulePath)) return NativeSide.#absent("brak pliku rejestru " + options.modulePath, options);
    const started = performance.now();
    let module: Record<string, unknown>;
    try {
      module = (await import(pathToFileURL(options.modulePath).href)) as Record<string, unknown>;
    } catch (error) {
      return NativeSide.#absent("błąd importu rejestru: " + (error instanceof Error ? error.message : String(error)), options);
    }
    const channel = new TimedChannel();
    const { runner, skipped } = buildRunner(module, { env: { ...options.env, DANACO_SESSION: options.sessionDir }, cwd: options.cwd, channel, ...(options.services === undefined ? {} : { services: options.services }) });
    if (runner === null) return NativeSide.#absent(["moduł nie eksportuje definicji narzędzi", ...skipped].join("; "), options);
    const status: SideStatus = { available: true, reason: skipped.join("; "), startupMs: performance.now() - started, tools: runner.registry.names().length, source: options.modulePath };
    return new NativeSide(status, runner, channel, options.timeoutMs);
  }

  has(tool: string): boolean {
    return this.#runner?.registry.get(tool) !== undefined;
  }

  async measure(call: Step): Promise<Measurement> {
    if (this.#runner === null) throw new Error(this.status.reason);
    const started = performance.now();
    const receipt = this.#runner.submit(call.tool, call.arguments);
    const returnMs = performance.now() - started;
    if (!receipt.accepted || receipt.id === null) {
      return { returnMs, deliveryMs: returnMs, chars: receipt.text.length, textChars: receipt.text.length, fullChars: null, extraCalls: 0, isError: true, text: receipt.text };
    }
    if (call.detach === true) return { returnMs, deliveryMs: returnMs, chars: receipt.text.length, textChars: receipt.text.length, fullChars: null, extraCalls: 0, isError: false, text: receipt.text, id: receipt.id };
    const arrival = await this.#channel.result(receipt.id, this.#timeoutMs);
    if (arrival === null) {
      this.#runner.stop(receipt.id, "limit czasu pomiaru");
      throw new Error("brak doręczenia wyniku " + receipt.id + " w " + String(this.#timeoutMs) + " ms");
    }
    const { event } = arrival;
    const sample: Measurement = { returnMs, deliveryMs: arrival.at - started, chars: receipt.text.length + event.text.length, textChars: event.text.length, fullChars: event.chars, extraCalls: 0, isError: event.isError, text: event.text, id: receipt.id };
    if (call.awaitStatus !== true || event.isError) return sample;
    const followed = await this.#channel.status(receipt.id, this.#timeoutMs);
    if (followed === null) throw new Error("brak zdarzenia stanu " + receipt.id + " w " + String(this.#timeoutMs) + " ms");
    return { ...sample, deliveryMs: followed.at - started, chars: sample.chars + followed.event.text.length, textChars: sample.textChars + followed.event.text.length, text: followed.event.text };
  }

  async close(): Promise<void> {
    await this.#runner?.shutdown();
  }
}

export { NativeSide, TimedChannel, exportedTools, buildRegistry, buildRunner };
export type { NativeOptions };
