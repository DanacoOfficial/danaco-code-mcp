// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { createHash } from "node:crypto";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { basename, join } from "node:path";
import type { ResultEvent } from "../../../core/index.ts";
import { ManualClock, createHarness } from "../../../core/testing.ts";
import type { HarnessOptions, TestHarness } from "../../../core/testing.ts";
import { tools } from "../index.ts";

/** Początek czasu testów: 2027-01-15T08:00:00Z. */
const START = 1_800_000_000_000;

interface OperatorHarness extends TestHarness {
  clock: ManualClock;
  /** Wywołuje narzędzie i zwraca zdarzenie doręczenia wyniku. */
  call(tool: string, input?: Record<string, unknown>): Promise<ResultEvent>;
  /** Ścieżka pliku w obszarze rdzenia katalogu sesji. */
  native(...segments: string[]): string;
}

function createOperatorHarness(options: HarnessOptions = {}): OperatorHarness {
  const clock = new ManualClock(START);
  const harness = createHarness(tools, { program: "session", clock, ...options });
  const native = (...segments: string[]): string => join(harness.sessionDir, "native", ...segments);
  mkdirSync(native("session"), { recursive: true });
  return {
    ...harness,
    clock,
    native,
    call: async (tool, input = {}) => {
      const receipt = harness.executor.submit(tool, input);
      if (!receipt.accepted) throw new Error(receipt.text);
      return harness.channel.result(receipt.id);
    },
  };
}

function isoOf(at: number): string {
  return new Date(at).toISOString().replace(/\.\d{3}Z$/, "Z");
}

/** Buduje dziennik audytu z poprawnym łańcuchem skrótów; pola `seq`, `ts`, `session` można nadpisać we wpisie. */
function chainText(sessionDir: string, events: readonly Record<string, unknown>[], start = START - 600_000): string {
  let previous = "0".repeat(64);
  const lines = events.map((event, index) => {
    const body = { seq: index + 1, ts: isoOf(start + index * 1000), session: basename(sessionDir), ...event, prev: previous };
    const hash = createHash("sha256").update(previous + "\n" + JSON.stringify(body), "utf8").digest("hex");
    previous = hash;
    return JSON.stringify({ ...body, hash });
  });
  return lines.join("\n") + "\n";
}

function writeAudit(harness: OperatorHarness, events: readonly Record<string, unknown>[]): void {
  writeFileSync(harness.native("audit.jsonl"), chainText(harness.sessionDir, events));
}

function readLines(path: string): string[] {
  return readFileSync(path, "utf8").split("\n").filter((line) => line !== "");
}

function writeJsonLines(path: string, rows: readonly unknown[]): void {
  writeFileSync(path, rows.map((row) => JSON.stringify(row)).join("\n") + "\n");
}

export { START, createOperatorHarness, chainText, writeAudit, readLines, writeJsonLines, isoOf };
export type { OperatorHarness };
