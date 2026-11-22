// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, realpathSync, rmSync, statSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { SessionStore, isFinished } from "../../../core/index.ts";
import type { ResultEvent, ToolDefinition, WorkRecord } from "../../../core/index.ts";
import { ManualClock, createHarness } from "../../../core/testing.ts";
import type { HarnessOptions, TestHarness } from "../../../core/testing.ts";
import { openSafety } from "../../../safety/index.ts";
import type { Safety } from "../../../safety/index.ts";
import { tools } from "../index.ts";

interface WorkspaceHarness extends TestHarness {
  clock: ManualClock;
  roots: string[];
  /** Wywołuje narzędzie bez roli i zwraca zdarzenie wyniku. */
  call(tool: string, input?: Record<string, unknown>): Promise<ResultEvent>;
  /** Wywołuje narzędzie z rolą Operatora i zwraca zdarzenie wyniku. */
  operator(tool: string, input?: Record<string, unknown>): Promise<ResultEvent>;
  /** Zapisuje plik w korzeniu o podanym indeksie; zwraca ścieżkę bezwzględną. */
  put(root: number, relative: string, content: string, mode?: number): string;
  /** Warstwa bezpieczeństwa sesji testu: zmiana pliku „narzędziem sesji”. */
  safety(): Safety;
  /** Obraz korzeni: ścieżka względna z indeksem korzenia na treść i prawa. */
  snapshot(): Record<string, string>;
  dispose(): Promise<void>;
}

interface WorkspaceOptions extends HarnessOptions {
  rootCount?: number;
  toolset?: readonly ToolDefinition[];
}

function temporaryRoot(): string {
  return realpathSync(mkdtempSync(join(process.env["TMPDIR"] ?? tmpdir(), "danaco-native-root-")));
}

function listFiles(directory: string): string[] {
  return readdirSync(directory, { withFileTypes: true }).flatMap((item) => (item.isDirectory() ? listFiles(join(directory, item.name)) : [join(directory, item.name)]));
}

function createWorkspaceHarness(options: WorkspaceOptions = {}): WorkspaceHarness {
  const clock = new ManualClock();
  const roots = Array.from({ length: options.rootCount ?? 1 }, temporaryRoot);
  const services = { workspace: { roots: () => roots.map((path) => ({ path, writable: true })) }, ...options.services };
  const harness = createHarness(options.toolset ?? tools, { program: "session", clock, ...options, services });
  const run = async (tool: string, input: Record<string, unknown>, operator: boolean): Promise<ResultEvent> => {
    clock.advance(1000);
    const receipt = harness.executor.submit(tool, input, operator ? { role: "operator" } : {});
    if (!receipt.accepted) throw new Error(receipt.text);
    return harness.channel.result(receipt.id);
  };
  return {
    ...harness,
    clock,
    roots,
    call: (tool, input = {}) => run(tool, input, false),
    operator: (tool, input = {}) => run(tool, input, true),
    put: (root, relative, content, mode) => {
      const path = join(roots[root] as string, relative);
      mkdirSync(dirname(path), { recursive: true });
      writeFileSync(path, content, mode === undefined ? {} : { mode });
      return path;
    },
    safety: () => openSafety({ session: new SessionStore(harness.env), clock, env: harness.env }),
    snapshot: () =>
      Object.fromEntries(
        roots.flatMap((root, index) => listFiles(root).map((path) => [String(index) + ":" + path.slice(root.length + 1), (statSync(path).mode & 0o777).toString(8) + " " + readFileSync(path, "utf8")])),
      ),
    dispose: async () => {
      await harness.executor.shutdown();
      harness.cleanup();
      for (const root of roots) rmSync(root, { recursive: true, force: true });
    },
  };
}

/** Odczekuje rozliczenie zadania bez zdarzenia; pomoc wyłącznie testowa. */
async function settled(harness: TestHarness, id: string | null): Promise<WorkRecord> {
  for (let attempt = 0; attempt < 400; attempt += 1) {
    const record = harness.executor.work(id ?? "");
    if (record !== undefined && isFinished(record)) return record;
    await new Promise((resolve) => setTimeout(resolve, 5));
  }
  throw new Error("zadanie " + String(id) + " nie zostało rozliczone");
}

/** Identyfikator planu z pierwszych wierszy podglądu. */
function planOf(text: string): string {
  const id = /plan-\d+/.exec(text)?.[0];
  if (id === undefined) throw new Error("brak planu w wyniku: " + text);
  return id;
}

function pointOf(text: string): string {
  const id = /cp-\d+/.exec(text)?.[0];
  if (id === undefined) throw new Error("brak punktu w wyniku: " + text);
  return id;
}

export { createWorkspaceHarness, settled, planOf, pointOf, existsSync };
export type { WorkspaceHarness };
