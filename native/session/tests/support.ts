// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { ToolError, defineTool } from "../../core/index.ts";
import type { ResultEvent, ToolDefinition } from "../../core/index.ts";
import { createHarness } from "../../core/testing.ts";
import type { HarnessOptions, TestHarness } from "../../core/testing.ts";
import { openSafety } from "../../safety/index.ts";
import { tools } from "../index.ts";

interface ProbeInput extends Record<string, unknown> {
  mode?: string;
  path?: string;
}

/** Funkcje zwalniające wywołania próbne wstrzymane trybem `hold`. */
const releases: Array<() => void> = [];

function probe(name: string): ToolDefinition {
  return defineTool<ProbeInput>({
    name,
    description: "Narzędzie próbne testów programu session.",
    sideEffects: "write",
    inputSchema: {
      type: "object",
      properties: {
        mode: { type: "string", description: "Tryb próby: ok, fail, big, deny, hold, edit albo exit. Domyślnie ok." },
        path: { type: "string", description: "Ścieżka pliku dla trybu edit. Domyślnie brak." },
      },
      required: [],
      additionalProperties: false,
    },
    async run(input, context) {
      if (input.mode === "fail") {
        context.emit("awaria próbna");
        throw new ToolError("probe_failed", "awaria próbna");
      }
      if (input.mode === "big") return { text: "x".repeat(5000) };
      if (input.mode === "exit") return { text: "kod wyjścia 3", exitCode: 3 };
      if (input.mode === "deny") return { text: context.guard.check("read", "/etc/shadow") };
      if (input.mode === "hold") {
        context.emit("trwa próba");
        await new Promise<void>((resolve) => releases.push(resolve));
        return { text: "zwolniono" };
      }
      if (input.mode === "edit") {
        const record = openSafety(context).changes.begin({ summary: "zmiana próbna" }).write(String(input.path), "pierwszy\ndrugi\n").commit();
        return { text: record?.id ?? "brak" };
      }
      return { text: "ok" };
    },
  });
}

const probes: readonly ToolDefinition[] = [probe("SessionProbe"), probe("TestProbe")];

/** Wykonawca z narzędziami programu i narzędziami próbnymi w tymczasowym katalogu sesji. */
function sessionHarness(options: HarnessOptions = {}): TestHarness {
  return createHarness([...tools, ...probes], { program: "session", ...options });
}

/** Wysyła wywołanie i zwraca zdarzenie wyniku doręczone kanałem testowym. */
async function call(harness: TestHarness, tool: string, input: Record<string, unknown> = {}): Promise<ResultEvent> {
  const receipt = harness.executor.submit(tool, input);
  if (!receipt.accepted) throw new Error(receipt.text);
  return harness.channel.result(receipt.id);
}

/** Zwalnia wszystkie wywołania próbne wstrzymane trybem `hold`. */
function releaseAll(): void {
  for (const release of releases.splice(0)) release();
}

/** Zamyka wykonawcę i usuwa katalog sesji testu. */
async function dispose(harness: TestHarness): Promise<void> {
  releaseAll();
  await harness.executor.shutdown();
  harness.cleanup();
}

export { sessionHarness, call, releaseAll, dispose };
