// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { existsSync } from "node:fs";
import { pathToFileURL } from "node:url";
import { Executor, ToolRegistry } from "../core/index.ts";
import type { DeliveryChannel, DeliveryEvent, EnvSource, ExecutorOptions, ResultEvent, ToolDefinition } from "../core/index.ts";
import type { BenchSide, Sample, SideCall, SideStatus } from "./types.ts";

const FALLBACK_PROGRAM = "core";

interface NativeOptions {
  modulePath: string;
  sessionDir: string;
  cwd: string;
  env: EnvSource;
  timeoutMs: number;
}

interface Arrival {
  event: ResultEvent;
  at: number;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function isTool(value: unknown): value is ToolDefinition {
  return isRecord(value) && typeof value["name"] === "string" && typeof value["run"] === "function" && isRecord(value["inputSchema"]);
}

function isToolList(value: unknown): value is ToolDefinition[] {
  return Array.isArray(value) && value.length > 0 && value.every(isTool);
}

/** Kanał doręczeń pomiaru: zapisuje chwilę nadejścia zdarzenia `result` każdego zadania. */
class TimedChannel implements DeliveryChannel {
  readonly #arrived = new Map<string, Arrival>();
  readonly #waiting = new Map<string, (arrival: Arrival) => void>();

  deliver(event: DeliveryEvent): void {
    if (event.type !== "result") return;
    const arrival = { event, at: performance.now() };
    const waiter = this.#waiting.get(event.id);
    if (waiter === undefined) {
      this.#arrived.set(event.id, arrival);
      return;
    }
    this.#waiting.delete(event.id);
    waiter(arrival);
  }

  /** Zwraca doręczenie zadania albo null po upływie limitu pomiaru. */
  result(id: string, timeoutMs: number): Promise<Arrival | null> {
    const present = this.#arrived.get(id);
    if (present !== undefined) {
      this.#arrived.delete(id);
      return Promise.resolve(present);
    }
    return new Promise((resolve) => {
      const timer = setTimeout(() => {
        this.#waiting.delete(id);
        resolve(null);
      }, timeoutMs);
      this.#waiting.set(id, (arrival) => {
        clearTimeout(timer);
        resolve(arrival);
      });
    });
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

function unavailable(reason: string, source: string): SideStatus {
  return { available: false, reason, startupMs: null, tools: 0, source };
}

/** Strona natywna pomiaru: rejestr z modułu, wykonawca w tle rdzenia i kanał doręczeń z pomiarem czasu. */
class NativeSide implements BenchSide {
  status: SideStatus;
  readonly #executor: Executor | null;
  readonly #channel: TimedChannel;
  readonly #registry: ToolRegistry;
  readonly #timeoutMs: number;

  private constructor(status: SideStatus, executor: Executor | null, channel: TimedChannel, registry: ToolRegistry, timeoutMs: number) {
    this.status = status;
    this.#executor = executor;
    this.#channel = channel;
    this.#registry = registry;
    this.#timeoutMs = timeoutMs;
  }

  static #absent(reason: string, options: NativeOptions): NativeSide {
    return new NativeSide(unavailable(reason, options.modulePath), null, new TimedChannel(), new ToolRegistry(), options.timeoutMs);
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
    const { registry, skipped } = buildRegistry(module);
    if (registry.names().length === 0) return NativeSide.#absent(["moduł nie eksportuje definicji narzędzi", ...skipped].join("; "), options);
    const channel = new TimedChannel();
    const settings: ExecutorOptions = { registry, env: { ...options.env, DANACO_SESSION: options.sessionDir }, cwd: options.cwd, channel };
    if (isRecord(module["services"])) settings.services = module["services"];
    const status: SideStatus = { available: true, reason: skipped.join("; "), startupMs: performance.now() - started, tools: registry.names().length, source: options.modulePath };
    return new NativeSide(status, new Executor(settings), channel, registry, options.timeoutMs);
  }

  has(tool: string): boolean {
    return this.#registry.get(tool) !== undefined;
  }

  async measure(call: SideCall): Promise<Sample & { text: string }> {
    if (this.#executor === null) throw new Error(this.status.reason);
    const started = performance.now();
    const receipt = this.#executor.submit(call.tool, call.arguments);
    const returnMs = performance.now() - started;
    if (!receipt.accepted || receipt.id === null) {
      return { returnMs, deliveryMs: returnMs, chars: receipt.text.length, textChars: receipt.text.length, fullChars: null, extraCalls: 0, isError: true, text: receipt.text };
    }
    const arrival = await this.#channel.result(receipt.id, this.#timeoutMs);
    if (arrival === null) {
      this.#executor.stop(receipt.id, "limit czasu pomiaru");
      throw new Error("brak doręczenia wyniku " + receipt.id + " w " + String(this.#timeoutMs) + " ms");
    }
    const { event } = arrival;
    return {
      returnMs,
      deliveryMs: arrival.at - started,
      chars: receipt.text.length + event.text.length,
      textChars: event.text.length,
      fullChars: event.chars,
      extraCalls: 0,
      isError: event.isError,
      text: event.text,
    };
  }

  async close(): Promise<void> {
    await this.#executor?.shutdown();
  }
}

export { NativeSide, TimedChannel, exportedTools, buildRegistry };
export type { NativeOptions };
