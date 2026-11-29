// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { defineCommandTool, defineTool, isFinished, requireOperator } from "../index.ts";
import type { DeliveryMode, Executor, JsonSchemaProperty, ToolContext, ToolResult, WorkRecord } from "../index.ts";

/** Usługa `gate`: zadanie `hold` trwa do jej spełnienia albo zatrzymania. */
interface Gate {
  released: Promise<void>;
}

interface OpenGate {
  gate: Gate;
  open(): void;
}

function openGate(): OpenGate {
  let open: () => void = () => undefined;
  const released = new Promise<void>((resolve) => {
    open = resolve;
  });
  return { gate: { released }, open };
}

function text(name: string, required = false): JsonSchemaProperty {
  return { type: "string", description: "Parametr próbny " + name + ". Domyślnie brak" + (required ? " (wymagany)." : ".") };
}

function whole(name: string): JsonSchemaProperty {
  return { type: "integer", minimum: 0, description: "Liczba próbna " + name + ". Domyślnie brak." };
}

async function hold(context: ToolContext): Promise<ToolResult> {
  const stopped = new Promise<void>((resolve) => context.signal.addEventListener("abort", () => resolve(), { once: true }));
  await Promise.race([context.service<Gate>("gate").released, stopped]);
  return { text: context.signal.aborted ? "przerwano" : "zwolniono" };
}

/** Narzędzie z poleceniem długim, sterującym i wymagającym roli Operatora. */
const flowTool = defineCommandTool({
  name: "TestFlow",
  description: "Narzędzie próbne przepływu.",
  sideEffects: "exec",
  shared: {},
  commands: {
    run: { description: "trzyma zadanie do zwolnienia", run: (_input, context) => hold(context) },
    status: { description: "zwraca stan bez kolejki", control: true, sideEffects: "read", run: async (_input, context) => ({ text: "stan " + context.work.list().filter((item) => !isFinished(item)).length }) },
    role: { description: "zwraca rolę wywołania", run: async (_input, context) => ({ text: String(context.call.role) }) },
    admin: { description: "wymaga roli Operatora", operator: true, run: async (_input, context) => ({ text: "rola " + String(context.call.role) }) },
    guarded: {
      description: "sprawdza rolę w trakcie pracy",
      run: async (_input, context) => {
        requireOperator(context, "Dostępne jest polecenie role.");
        return { text: "dopuszczono" };
      },
    },
  },
});

/** Narzędzie długie z własną pulą równoległości. */
const agentTool = defineTool({
  name: "TestAgent",
  description: "Narzędzie próbne zadań długich.",
  sideEffects: "exec",
  pool: "agent",
  inputSchema: { type: "object", properties: {}, additionalProperties: false },
  run: (_input, context) => hold(context),
});

/** Narzędzie dostępne wyłącznie dla Operatora. */
const adminTool = defineTool({
  name: "TestAdmin",
  description: "Narzędzie próbne Operatora.",
  sideEffects: "read",
  operator: true,
  inputSchema: { type: "object", properties: {}, additionalProperties: false },
  run: async () => ({ text: "operator" }),
});

async function streamed(context: ToolContext): Promise<ToolResult> {
  const outcome = await context.spawn({
    argv: ["cat"],
    stdin: "a\n",
    onStart: (handle) => {
      handle.write("b\n");
      handle.end();
      handle.end();
    },
  });
  return { text: outcome.stdout };
}

const quietTool = defineCommandTool({
  name: "TestQuiet",
  description: "Narzędzie próbne doręczeń.",
  sideEffects: "exec",
  shared: {},
  commands: {
    silent: { description: "wynik bez zdarzenia", run: async () => ({ text: "cichy wynik", silent: true }) },
    mode: {
      description: "ustawia doręczanie wywołania",
      properties: { mode: text("mode", true), fail: { type: "boolean", description: "Czy zakończyć błędem. Domyślnie false." } },
      required: ["mode"],
      run: async (input, context) => {
        context.delivery(input["mode"] as DeliveryMode);
        return { text: "tryb " + String(input["mode"]), isError: input["fail"] === true };
      },
    },
    exit: {
      description: "kończy proces kodem",
      properties: { script: text("script", true) },
      required: ["script"],
      run: async (input, context) => ({ text: "kod " + String((await context.spawn({ argv: ["sh", "-c", String(input["script"])] })).exitCode) }),
    },
    code: { description: "podaje kod w wyniku", run: async () => ({ text: "własny kod", exitCode: 7, signal: "SIGUSR1" }) },
    notice: {
      description: "wysyła powiadomienie",
      properties: { text: text("text", true), topic: text("topic") },
      required: ["text"],
      run: async (input, context) => {
        const topic = input["topic"];
        context.notify(typeof topic === "string" ? { text: String(input["text"]), topic, data: { secret: String(input["text"]) } } : { text: String(input["text"]) });
        return { text: "wysłano" };
      },
    },
    retime: {
      description: "zmienia timer zadania",
      properties: { threshold_ms: whole("threshold_ms"), interval_ms: whole("interval_ms") },
      run: async (input, context) => {
        const change: { thresholdMs?: number; intervalMs?: number } = {};
        if (typeof input["threshold_ms"] === "number") change.thresholdMs = input["threshold_ms"];
        if (typeof input["interval_ms"] === "number") change.intervalMs = input["interval_ms"];
        context.timer(change);
        return hold(context);
      },
    },
    stream: { description: "pisze na wejście procesu etapami", run: (_input, context) => streamed(context) },
    hold: { description: "trzyma zadanie do zwolnienia", run: (_input, context) => hold(context) },
    rules: { description: "zwraca reguły strażnicy", run: async (_input, context) => ({ text: JSON.stringify(context.guard.rules()) }) },
  },
});

/** Odczekuje rozliczenie zadania bez zdarzenia; pomoc wyłącznie testowa. */
async function settled(executor: Executor, id: string | null): Promise<WorkRecord> {
  for (let attempt = 0; attempt < 400; attempt += 1) {
    const record = executor.work(id ?? "");
    if (record !== undefined && isFinished(record)) return record;
    await new Promise((resolve) => setTimeout(resolve, 5));
  }
  throw new Error("zadanie " + String(id) + " nie zostało rozliczone");
}

/** Odczekuje spełnienie warunku; pomoc wyłącznie testowa. */
async function until(condition: () => boolean, label: string): Promise<void> {
  for (let attempt = 0; attempt < 600; attempt += 1) {
    if (condition()) return;
    await new Promise((resolve) => setTimeout(resolve, 5));
  }
  throw new Error("warunek niespełniony: " + label);
}

function tick(): Promise<void> {
  return new Promise((resolve) => setImmediate(resolve));
}

export { openGate, flowTool, agentTool, adminTool, quietTool, settled, until, tick };
export type { Gate, OpenGate };
