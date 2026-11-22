// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { readFileSync } from "node:fs";
import { ToolError, cleanOutput, defineCommandTool, defineTool } from "../index.ts";
import type { ToolContext, ToolDefinition, ToolResult } from "../index.ts";

/** Usługa `release` wstrzykiwana w testach: zadanie `hold` trwa do jej spełnienia albo zatrzymania. */
interface Release {
  released: Promise<void>;
}

function untilStopped(context: ToolContext): Promise<void> {
  return new Promise((resolve) => context.signal.addEventListener("abort", () => resolve(), { once: true }));
}

async function echo(input: Record<string, unknown>): Promise<ToolResult> {
  const repeat = typeof input["repeat"] === "number" ? input["repeat"] : 1;
  return { text: String(input["text"]).repeat(repeat) };
}

async function run(input: Record<string, unknown>, context: ToolContext): Promise<ToolResult> {
  const request = { argv: input["argv"] as string[], onLine: (_stream: string, line: string) => context.emit(line) };
  const timeout = input["timeout_s"];
  const outcome = await context.spawn(typeof timeout === "number" ? { ...request, timeoutMs: timeout * 1000 } : request);
  const status = outcome.timedOut ? "TIMEOUT" : outcome.exitCode === 0 ? "" : "EXIT " + String(outcome.exitCode ?? outcome.signal);
  const text = [status, cleanOutput(outcome.stdout), cleanOutput(outcome.stderr)].filter((part) => part !== "").join("\n");
  return { text, isError: outcome.exitCode !== 0, keep: "tail", data: { stdoutPath: outcome.stdoutPath } };
}

async function hold(input: Record<string, unknown>, context: ToolContext): Promise<ToolResult> {
  if (typeof input["note"] === "string") context.emit(input["note"]);
  await Promise.race([context.service<Release>("release").released, untilStopped(context)]);
  return { text: context.signal.aborted ? "przerwano" : "zwolniono" };
}

async function fail(input: Record<string, unknown>): Promise<ToolResult> {
  if (input["plain"] === true) throw new Error("awaria wzorcowa");
  throw new ToolError("sample_failure", "Błąd wzorcowy.", "Popraw wejście.");
}

/** Narzędzie wzorcowe z poleceniami; istnieje wyłącznie w testach rdzenia, poza rejestrem zbiorczym. */
const sampleTool: ToolDefinition = defineCommandTool({
  name: "TestSample",
  description: "Narzędzie wzorcowe rdzenia: pokazuje polecenia, procesy potomne, usługi i zatrzymanie.",
  sideEffects: "exec",
  shared: { note: { type: "string", description: "Notatka postępu widoczna w zdarzeniach stanu. Domyślnie brak." } },
  commands: {
    echo: {
      description: "zwraca tekst",
      sideEffects: "read",
      properties: {
        text: { type: "string", description: "Tekst do zwrócenia. Domyślnie brak (wymagany)." },
        repeat: { type: "integer", minimum: 1, maximum: 100000, description: "Liczba powtórzeń tekstu. Domyślnie 1." },
      },
      required: ["text"],
      run: echo,
    },
    run: {
      description: "uruchamia proces potomny",
      properties: {
        argv: { type: "array", items: { type: "string" }, minItems: 1, description: "Program i argumenty. Domyślnie brak (wymagany)." },
        timeout_s: { type: "number", minimum: 0, description: "Limit czasu procesu w sekundach. Domyślnie brak." },
      },
      required: ["argv"],
      run,
    },
    hold: { description: "trwa do zwolnienia albo zatrzymania", run: hold },
    fail: { description: "kończy się błędem", properties: { plain: { type: "boolean", description: "Zgłasza błąd bez kodu. Domyślnie false." } }, run: fail },
  },
});

/** Narzędzie wzorcowe bez poleceń: odczyt pliku przez strażnicę, z własną nazwą limitu znaków. */
const sampleReader: ToolDefinition = defineTool<{ file_path: string }>({
  name: "TestSampleRead",
  description: "Narzędzie wzorcowe rdzenia: czyta plik tekstowy po kontroli strażnicy ścieżek.",
  sideEffects: "read",
  limitParameter: "max_output_chars",
  inputSchema: {
    type: "object",
    properties: {
      file_path: { type: "string", minLength: 1, description: "Ścieżka pliku do odczytu. Domyślnie brak (wymagany)." },
      max_output_chars: { type: "integer", minimum: 0, description: "Limit znaków wyniku pod nazwą zgodną z MCP. Domyślnie 1000." },
    },
    required: ["file_path"],
    additionalProperties: false,
  },
  async run(input, context) {
    const path = context.guard.check("read", input.file_path);
    context.audit({ event: "sample_read" });
    return { text: readFileSync(path, "utf8") };
  },
});

/** Narzędzie sterujące wzorcowe: wykaz i zatrzymanie zadań w tle poza limitem równoległości. */
const sampleControl: ToolDefinition = defineCommandTool({
  name: "TestSampleControl",
  description: "Narzędzie wzorcowe rdzenia: wykaz i zatrzymanie zadań w tle.",
  sideEffects: "exec",
  control: true,
  commands: {
    list: { description: "wykaz zadań", sideEffects: "read", run: async (_input, context) => ({ text: context.work.list().map((item) => item.id + " " + item.state).join("\n") }) },
    stop: {
      description: "zatrzymuje zadanie",
      properties: { work_id: { type: "string", pattern: "^work-[0-9]+$", description: "Identyfikator zadania. Domyślnie brak (wymagany)." } },
      required: ["work_id"],
      run: async (input, context) => {
        const outcome = context.work.stop(String(input["work_id"]));
        return { text: outcome.found ? outcome.id + " " + (outcome.stopping ? "zatrzymywane" : String(outcome.state)) : "ERR not_found: brak zadania " + outcome.id, isError: !outcome.found };
      },
    },
  },
});

export { sampleTool, sampleReader, sampleControl };
export type { Release };
