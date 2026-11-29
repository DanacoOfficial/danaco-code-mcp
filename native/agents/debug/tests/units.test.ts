// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { expect, test } from "bun:test";
import { symlinkSync } from "node:fs";
import { join } from "node:path";
import { defineTool, systemClock } from "../../../core/index.ts";
import type { ToolContext } from "../../../core/index.ts";
import { createHarness } from "../../../core/testing.ts";
import { Boundary, DebugLoop, DebugSession, Ledger, establishScope, repositoryRoot } from "../index.ts";
import type { DebugMessage, TurnEndLock } from "../index.ts";
import { complement, count, formatRanges, mergeRanges, percent, unreadText } from "../ledger.ts";
import { normalizeReply, trimMessages } from "../loop.ts";
import { duration, limitText } from "../report.ts";
import { DEFAULTS, readSettings } from "../settings.ts";
import { FINDINGS_NONE, createRepository, end, read, scripted } from "./helpers.ts";

function entry(path: string, lines: number, scope = true): { path: string; scope: boolean; lines: number; hash: string; size: number; mtimeMs: number; ranges: [number, number][]; partial: null; note: string } {
  return { path, scope, lines, hash: "h", size: 1, mtimeMs: 1, ranges: [], partial: null, note: "" };
}

function texts(countOf: number, label = "w"): string[] {
  return Array.from({ length: countOf }, (_, index) => label + index);
}

test("zakresy: łączenie, dopełnienie, zapis", () => {
  expect(mergeRanges([[5, 6], [1, 2], [3, 3], [9, 9], [6, 7]])).toEqual([[1, 3], [5, 7], [9, 9]]);
  expect(complement([[2, 3], [6, 6]], 8)).toEqual([[1, 1], [4, 5], [7, 8]]);
  expect(complement([], 0)).toEqual([]);
  expect(count([[1, 3], [5, 5]])).toBe(4);
  expect(formatRanges([[1, 1], [4, 9]])).toBe("1, 4-9");
});

test("rejestr: odczyt, pokrycie fragmentu, pliki spoza zakresu, procent zaokrąglany w dół", () => {
  const ledger = new Ledger();
  ledger.add(entry("a", 1000), texts(1000));
  ledger.add(entry("b", 0), []);
  ledger.add(entry("x", 50, false), texts(50));
  ledger.markRead("a", 1, 999);
  ledger.markRead("a", 5, 2);
  ledger.markRead("missing", 1, 2);
  ledger.markRead("x", 1, 10);
  expect(ledger.totals()).toEqual({ files: 2, filesRead: 1, lines: 1000, linesRead: 999 });
  expect(percent(ledger.totals())).toBe("99.9");
  expect(ledger.complete()).toBe(false);
  expect(ledger.isCovered("a", 10, 20)).toBe(true);
  expect(ledger.isCovered("a", 999, 1000)).toBe(false);
  expect(ledger.missingIn("a", 990, 1000)).toEqual([[1000, 1000]]);
  expect(ledger.missingIn("nieznany", 2, 3)).toEqual([[2, 3]]);
  expect(ledger.unread()).toEqual([{ path: "a", ranges: [[1000, 1000]], lines: 1 }]);
  ledger.markRead("a", 1000, 5000);
  expect(ledger.complete()).toBe(true);
  expect(percent(ledger.totals())).toBe("100");
  expect(unreadText([{ path: "p", ranges: [[1, 2]], lines: 2 }, { path: "q", ranges: [[3, 3]], lines: 1 }, { path: "r", ranges: [[1, 9]], lines: 9 }], 1)).toBe("p: 1-2\n… oraz plików 2 (wierszy 10)");
});

test("rejestr: nowa treść zachowuje pokrycie niezmienionego początku i końca, reszta wymaga odczytu", () => {
  const ledger = new Ledger();
  const before = texts(10);
  ledger.add(entry("a", 10), before);
  ledger.markRead("a", 1, 10);
  const after = [...before.slice(0, 4), "nowy 1", "nowy 2", "nowy 3", ...before.slice(5)];
  expect(ledger.replace("a", after, { hash: "h2", size: 2, mtimeMs: 2 })).toEqual([5, 7]);
  expect(ledger.get("a")).toMatchObject({ lines: 12, hash: "h2", ranges: [[1, 4], [8, 12]] });
  expect(ledger.replace("a", after, { hash: "h2", size: 2, mtimeMs: 2 })).toBeNull();
  expect(ledger.replace("a", after.slice(0, 6), { hash: "h3", size: 2, mtimeMs: 2 })).toBeNull();
  expect(ledger.get("a")).toMatchObject({ lines: 6, ranges: [[1, 4]] });
  expect(ledger.replace("brak", [], { hash: "", size: 0, mtimeMs: 0 })).toBeNull();
  ledger.drop("a", "plik usunięty");
  ledger.drop("brak", "x");
  expect(ledger.get("a")).toMatchObject({ lines: 0, ranges: [], note: "plik usunięty" });
  expect(ledger.complete()).toBe(true);
});

test("rejestr: długi wiersz liczy się po odcinkach dostarczonych po kolei", () => {
  const ledger = new Ledger();
  ledger.add(entry("a", 2), ["x", "y"]);
  expect(ledger.markSegment("brak", 1, 0, 10, 10)).toBe(false);
  expect(ledger.markSegment("a", 1, 100, 200, 300)).toBe(false);
  expect(ledger.markSegment("a", 1, 0, 100, 300)).toBe(false);
  expect(ledger.markSegment("a", 2, 0, 100, 300)).toBe(false);
  expect(ledger.markSegment("a", 1, 100, 200, 300)).toBe(false);
  expect(ledger.markSegment("a", 2, 100, 300, 300)).toBe(true);
  expect(ledger.get("a")?.ranges).toEqual([[2, 2]]);
});

test("granica: ścieżki i wzorce poza repozytorium są odrzucane", () => {
  const repository = createRepository();
  try {
    const boundary = new Boundary(repository.root);
    symlinkSync(repository.base, join(repository.root, "up"));
    expect(boundary.resolve("src/alpha.ts")).toBe(join(repository.root, "src/alpha.ts"));
    expect(boundary.resolve(join(repository.root, "src", "new.ts"))).toBe(join(repository.root, "src/new.ts"));
    expect(boundary.resolve("nowy/katalog/plik.ts")).toBe(join(repository.root, "nowy/katalog/plik.ts"));
    expect(boundary.relative(boundary.resolve("./docs/guide.md"))).toBe("docs/guide.md");
    expect(boundary.pattern("./src/**/*.ts")).toBe("src/**/*.ts");
    for (const path of ["..", "../x", "a/../../x", "..\\x", repository.outside, "/", "~", "~root/x", "up/outside.txt", "up/nowy/plik", "a\0b"]) expect(() => boundary.resolve(path)).toThrow(/poza przypisanym repozytorium|człon „..”|katalog domowy|znak zerowy/);
    for (const path of [".git", ".git/config", "src/.git/x"]) expect(() => boundary.resolve(path)).toThrow(/\.git/);
    for (const path of ["", 7, null, undefined]) expect(() => boundary.resolve(path)).toThrow("musi być niepustym napisem");
    for (const pattern of ["/abs/*", "C:/x/*", "../*", "a/../*", "~/*"]) expect(() => boundary.pattern(pattern)).toThrow();
  } finally {
    repository.cleanup();
  }
});

test("ustawienia: wartości błędne i poniżej minimum dają wartość domyślną", () => {
  expect(readSettings({})).toEqual(DEFAULTS);
  expect(readSettings({ DANACO_TOOLS_AGENTS_DEBUG_PAGE_LINES: "50", DANACO_TOOLS_AGENTS_DEBUG_PAGE_CHARS: "10", DANACO_TOOLS_AGENTS_DEBUG_CONTEXT_CHARS: "x", DANACO_TOOLS_AGENTS_DEBUG_MAX_PARALLEL: "0", DANACO_TOOLS_AGENTS_DEBUG_STALL_NOTICE: "2.5" })).toEqual({ ...DEFAULTS, pageLines: 50 });
});

test("opis czasu i limitu", () => {
  expect([duration(0), duration(59_400), duration(61_000), duration(3_725_000)]).toEqual(["0s", "59s", "1m 1s", "1h 2m 5s"]);
  expect([limitText({ seconds: 0, tokens: 0 }), limitText({ seconds: 5, tokens: 9 })]).toEqual(["bez limitu", "czas 5 s, tokeny 9"]);
});

test("skracanie rozmowy zachowuje wprowadzenie i najnowszy krok w całości", () => {
  const group = (index: number): DebugMessage[] => [
    { role: "assistant", text: "", calls: [{ id: "c" + index, name: "Read", input: {} }] },
    { role: "tool", callId: "c" + index, name: "Read", text: "x".repeat(100), isError: false },
  ];
  const messages: DebugMessage[] = [{ role: "user", text: "wprowadzenie" }, ...group(1), ...group(2), ...group(3)];
  expect(trimMessages([...messages], 10_000, () => "s")).toBe(false);
  const trimmed = [...messages];
  expect(trimMessages(trimmed, 320, () => "streszczenie")).toBe(true);
  expect(trimmed.map((message) => message.role)).toEqual(["user", "user", "assistant", "tool", "assistant", "tool"]);
  expect(trimmed[1]?.text).toBe("streszczenie");
  const tight = [...messages];
  expect(trimMessages(tight, 10, () => "s")).toBe(true);
  expect(tight).toHaveLength(4);
  expect(tight[2]).toEqual(group(3)[0] as DebugMessage);
  const single: DebugMessage[] = [{ role: "user", text: "w".repeat(50) }, ...group(1)];
  expect(trimMessages(single, 10, () => "s")).toBe(false);
});

test("odpowiedź usługi modelu błędnego kształtu jest sprowadzana do postaci bezpiecznej", () => {
  expect(normalizeReply(null)).toEqual({ text: "", calls: [] });
  expect(normalizeReply({ text: 5, calls: "x", inputTokens: -1, outputTokens: "9" })).toEqual({ text: "", calls: [] });
  expect(normalizeReply({ text: "t", calls: [null, { name: "Read", id: 3, input: { a: 1 } }], inputTokens: 2, outputTokens: 3 })).toEqual({ text: "t", calls: [{ id: "call-0", name: "", input: undefined }, { id: "call-1", name: "Read", input: { a: 1 } }], inputTokens: 2, outputTokens: 3 });
  expect(normalizeReply({ calls: Array.from({ length: 100 }, () => ({ name: "Read" })) }).calls).toHaveLength(64);
});

/** Narzędzie próbne: buduje blokadę w kontekście zadania i oddaje ją funkcji testu. */
function probeHarness(body: (lock: TurnEndLock, session: DebugSession, context: ToolContext) => Promise<string>): { run(root: string): Promise<string> } {
  const probe = defineTool<{ root: string }>({
    name: "SessionProbe",
    description: "Narzędzie próbne testu blokady końca tury.",
    sideEffects: "write",
    inputSchema: { type: "object", properties: { root: { type: "string", description: "Katalog repozytorium. Domyślnie brak (wymagany)." } }, required: ["root"], additionalProperties: false },
    async run(input, context) {
      const scope = await establishScope(context, await repositoryRoot(context, input.root), []);
      const session = new DebugSession({ context, run: "run-1", boundary: scope.boundary, ledger: scope.ledger, tracked: scope.tracked, settings: DEFAULTS, edits: [] });
      return { text: await body(session, session, context) };
    },
  });
  return {
    async run(root) {
      const harness = createHarness([probe], { program: "session", env: { DANACO_TOOLS_CORE_RESULT_LIMIT: "20000" } });
      try {
        const receipt = harness.executor.submit("SessionProbe", { root });
        return (await harness.channel.result(receipt.id)).text;
      } finally {
        await harness.executor.shutdown();
        harness.cleanup();
      }
    },
  };
}

test("blokada końca tury działa samodzielnie w pętli prowadzonej przez Code CLI", async () => {
  const repository = createRepository();
  try {
    const output = await probeHarness(async (lock) => {
      const log: string[] = [lock.tools().map((tool) => tool.name).join(",")];
      log.push(String(lock.endTurn("koniec").allowed));
      log.push((await lock.call("Bash", { command: "ls" })).text.slice(0, 16));
      for (const path of ["src/alpha.ts", "src/beta.ts", "docs/guide.md"]) await lock.call("Read", { file_path: path });
      const refused = lock.endTurn("koniec " + FINDINGS_NONE);
      log.push(String(refused.allowed), refused.text.split("\n")[1] ?? "");
      await lock.call("Read", { file_path: ".gitignore" });
      log.push(String(lock.endTurn("").allowed), String(lock.endTurn("koniec").allowed));
      return log.join("|");
    }).run(repository.root);
    expect(output).toBe("SearchFile,SearchContent,Read,Edit|false|ERR tool_blocked|false|.gitignore: 1|true|true");
  } finally {
    repository.cleanup();
  }
});

test("pętla: sygnał zatrzymania przed startem i w trakcie kroku narzędzia", async () => {
  const repository = createRepository();
  try {
    const output = await probeHarness(async (_lock, session) => {
      const options = { run: "run-1", model: null, goal: "cel", limit: { seconds: 0, tokens: 0 }, clock: systemClock, contextChars: 100_000, stallNotice: 5, onMessage: () => undefined, onStep: () => undefined, onStall: () => undefined };
      const before = new AbortController();
      before.abort();
      const first = await new DebugLoop(session, scripted([]), { ...options, signal: before.signal }).run();
      const during = new AbortController();
      const model = scripted([
        () => {
          during.abort();
          return { ...read("src/alpha.ts"), calls: [...read("src/alpha.ts").calls, ...read("src/beta.ts").calls] };
        },
      ]);
      const second = await new DebugLoop(session, model, { ...options, signal: during.signal }).run();
      const untouched = session.totals().linesRead;
      const third = await new DebugLoop(session, scripted([() => read("src/alpha.ts")], () => end("x")), { ...options, limit: { seconds: 0, tokens: 20 }, signal: new AbortController().signal }).run();
      return [first.state, first.steps, second.state, second.steps, untouched, third.state, third.reason].join("|");
    }).run(repository.root);
    expect(output).toBe("stopped|0|stopped|0|0|unfinished|limit tokenów 20");
  } finally {
    repository.cleanup();
  }
});
