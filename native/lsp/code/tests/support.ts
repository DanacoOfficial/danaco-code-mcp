// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { mkdirSync, readFileSync, realpathSync, rmSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import type { PermissionDecision, ResultEvent, ToolDefinition } from "../../../core/index.ts";
import { createHarness, temporarySession } from "../../../core/testing.ts";
import type { TestHarness } from "../../../core/testing.ts";
import { findOccurrences, languageOf, lineAt, lineStarts, undo } from "../../../safety/index.ts";
import { tools } from "../index.ts";
import type { LanguageProblem, LanguageRenameRequest, LanguageService, LanguageTextEdit } from "../index.ts";

interface Bench {
  harness: TestHarness;
  root: string;
  path(relative: string): string;
  file(relative: string, content: string): string;
  read(relative: string): string;
  call(tool: string, input: Record<string, unknown>): Promise<ResultEvent>;
}

interface BenchOptions {
  env?: Record<string, string>;
  services?: Record<string, unknown>;
  permission?: () => Promise<PermissionDecision>;
}

interface StubOptions {
  unsupported?: boolean;
  /** Zmiany dopisywane do wyniku serwera (na przykład zmiana inna niż nazwa). */
  extra?: (request: LanguageRenameRequest) => LanguageTextEdit[];
  diagnostics?: (file: string) => LanguageProblem[];
}

const opened: Bench[] = [];
const ALL_TOOLS: readonly ToolDefinition[] = [...tools, undo];

function createBench(options: BenchOptions = {}): Bench {
  const root = realpathSync(temporarySession("danaco-code-work-"));
  const overrides = options.permission === undefined ? { cwd: root } : { cwd: root, permission: options.permission };
  const harness = createHarness(ALL_TOOLS, { program: "lsp", env: { DANACO_TOOLS_CORE_RESULT_LIMIT: "20000", ...options.env }, overrides, ...(options.services === undefined ? {} : { services: options.services }) });
  const path = (relative: string): string => join(root, relative);
  const bench: Bench = {
    harness,
    root,
    path,
    file(relative, content) {
      mkdirSync(dirname(path(relative)), { recursive: true });
      writeFileSync(path(relative), content);
      return path(relative);
    },
    read: (relative) => readFileSync(path(relative), "utf8"),
    async call(tool, input) {
      const receipt = harness.executor.submit(tool, input);
      if (!receipt.accepted) throw new Error(receipt.text);
      return harness.channel.result(receipt.id);
    },
  };
  opened.push(bench);
  return bench;
}

async function closeBenches(): Promise<void> {
  for (const bench of opened.splice(0)) {
    await bench.harness.executor.shutdown();
    bench.harness.cleanup();
    rmSync(bench.root, { recursive: true, force: true });
  }
}

function identifierAt(text: string, offset: number): string {
  let start = offset;
  let end = offset;
  while (start > 0 && /\w/.test(text.charAt(start - 1))) start -= 1;
  while (end < text.length && /\w/.test(text.charAt(end))) end += 1;
  return text.slice(start, end);
}

/** Zaślepka serwera języka: zwraca wystąpienia identyfikatora w kodzie plików TypeScript projektu. */
function languageStub(options: StubOptions = {}): LanguageService & { calls: LanguageRenameRequest[] } {
  const calls: LanguageRenameRequest[] = [];
  const service: LanguageService & { calls: LanguageRenameRequest[] } = {
    calls,
    async rename(request) {
      calls.push(request);
      if (options.unsupported === true) return null;
      const source = readFileSync(request.file, "utf8");
      const name = identifierAt(source, (lineStarts(source)[request.line - 1] ?? 0) + request.column - 1);
      const edits: LanguageTextEdit[] = [];
      for (const path of [...new Bun.Glob("**/*.ts").scanSync({ cwd: request.root, absolute: true })].sort()) {
        const text = readFileSync(path, "utf8");
        const starts = lineStarts(text);
        for (const hit of findOccurrences(text, name, languageOf(path), true).filter((found) => found.region === "code")) {
          const line = lineAt(starts, hit.offset);
          const column = hit.offset - (starts[line - 1] ?? 0) + 1;
          edits.push({ path, line, column, endLine: line, endColumn: column + name.length, newText: request.newName });
        }
      }
      return { edits: [...edits, ...(options.extra?.(request) ?? [])], server: "stub-ls" };
    },
  };
  if (options.diagnostics !== undefined) {
    const diagnostics = options.diagnostics;
    service.diagnostics = async (request) => diagnostics(request.file);
  }
  return service;
}

function planOf(event: ResultEvent): string {
  const id = /plan-\d+/.exec(event.text)?.[0];
  if (id === undefined) throw new Error("brak planu: " + event.text);
  return id;
}

export { createBench, closeBenches, languageStub, planOf };
export type { Bench };
