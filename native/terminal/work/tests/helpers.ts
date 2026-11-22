// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { appendFileSync } from "node:fs";
import { join } from "node:path";
import { cleanOutput, defineCommandTool } from "../../../core/index.ts";
import type { Clock, EnvSource, PermissionDecision, PermissionRequest, ResultEvent, ToolContext, ToolDefinition, ToolResult } from "../../../core/index.ts";
import { createHarness } from "../../../core/testing.ts";
import type { TestHarness } from "../../../core/testing.ts";
import { WORK_SERVICE, createWorkHost, tools } from "../index.ts";
import type { WorkHost } from "../index.ts";

type Input = Record<string, unknown>;

function untilStopped(context: ToolContext): Promise<void> {
  return new Promise((resolve) => context.signal.addEventListener("abort", () => resolve(), { once: true }));
}

async function hold(input: Input, context: ToolContext): Promise<ToolResult> {
  if (typeof input["note"] === "string") context.emit(input["note"]);
  await untilStopped(context);
  return { text: "przerwano" };
}

async function spawnCommand(input: Input, context: ToolContext): Promise<ToolResult> {
  const outcome = await context.spawn({ argv: input["argv"] as string[] });
  const text = [cleanOutput(outcome.stdout), cleanOutput(outcome.stderr)].filter((part) => part !== "").join("\n");
  return { text: text === "" ? "kod " + String(outcome.exitCode ?? outcome.signal) : text, isError: outcome.exitCode !== 0 };
}

/** Narzędzie próbne testów: zadanie trwające do zatrzymania, proces potomny i tekst stały. */
const probe: ToolDefinition = defineCommandTool({
  name: "TestProbe",
  description: "Narzędzie próbne testów programu terminal.",
  sideEffects: "exec",
  shared: { description: { type: "string", description: "Etykieta zadania. Domyślnie brak." } },
  commands: {
    hold: { description: "trwa do zatrzymania", properties: { note: { type: "string", description: "Notatka postępu. Domyślnie brak." } }, run: hold },
    spawn: {
      description: "uruchamia proces",
      properties: { argv: { type: "array", items: { type: "string" }, minItems: 1, description: "Program i argumenty. Domyślnie brak (wymagany)." } },
      required: ["argv"],
      run: spawnCommand,
    },
    echo: {
      description: "zwraca tekst",
      properties: { text: { type: "string", description: "Tekst wyniku. Domyślnie brak (wymagany)." } },
      required: ["text"],
      run: async (input) => ({ text: String(input["text"]), isError: input["text"] === "awaria" }),
    },
  },
});

interface Bench extends TestHarness {
  host: WorkHost;
  services: Record<string, unknown>;
  decisions: PermissionRequest[];
  /** Wywołuje narzędzie przez usługę i zwraca zdarzenie wyniku. */
  call(tool: string, input: Input): Promise<ResultEvent>;
  /** Przyjmuje wywołanie i zwraca identyfikator zadania bez odbioru wyniku. */
  start(tool: string, input: Input): string;
  /** Dopisuje tekst do pliku wyjścia zadania, tak jak proces potomny rdzenia. */
  write(id: string, text: string, stream?: "stdout" | "stderr", sequence?: number): string;
  close(): Promise<void>;
}

interface BenchOptions {
  env?: EnvSource;
  clock?: Clock;
  services?: Record<string, unknown>;
  withoutHost?: boolean;
  permission?: (request: PermissionRequest) => PermissionDecision;
}

function createBench(options: BenchOptions = {}): Bench {
  const services: Record<string, unknown> = { ...options.services };
  const decisions: PermissionRequest[] = [];
  const permission = async (request: PermissionRequest): Promise<PermissionDecision> => {
    decisions.push(request);
    return options.permission?.(request) ?? { behavior: "allow" };
  };
  const settings = { program: "terminal", env: options.env ?? {}, services, overrides: { permission } };
  const harness = createHarness([...tools, probe], options.clock === undefined ? settings : { ...settings, clock: options.clock });
  const hostOptions = { executor: harness.executor, channel: harness.channel, env: harness.env };
  const host = createWorkHost(options.clock === undefined ? hostOptions : { ...hostOptions, clock: options.clock });
  if (options.withoutHost !== true) services[WORK_SERVICE] = host;
  const start = (tool: string, input: Input): string => {
    const receipt = host.submit(tool, input);
    if (!receipt.accepted || receipt.id === null) throw new Error(receipt.text);
    return receipt.id;
  };
  return {
    ...harness,
    host,
    services,
    decisions,
    start,
    call: (tool, input) => harness.channel.result(start(tool, input)),
    write(id, text, stream = "stdout", sequence = 1) {
      const path = join(harness.sessionDir, "native", "work", id + "." + sequence + "." + stream);
      appendFileSync(path, text);
      return path;
    },
    async close() {
      host.monitors.close();
      await harness.executor.shutdown();
      harness.cleanup();
    },
  };
}

/** Odczekuje kolejkę zdarzeń środowiska, aby rdzeń uruchomił przyjęte zadania. */
function settle(): Promise<void> {
  return new Promise((resolve) => setImmediate(() => setImmediate(resolve)));
}

export { probe, createBench, settle };
export type { Bench, BenchOptions };
