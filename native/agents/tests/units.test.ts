// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, expect, test } from "bun:test";
import { writeFileSync } from "node:fs";
import { join } from "node:path";
import { checkAll } from "../../core/index.ts";
import { tools } from "../index.ts";
import { checkResultSchema, extractJson, parseSections, shortDuration, taskPrompt, truncate } from "../report.ts";
import { readAgentsSettings } from "../settings.ts";
import { AgentStore } from "../store.ts";
import type { AgentRecord } from "../store.ts";
import { stepDescription } from "../turn.ts";
import { normalizeScope, overlap, scopeOverlaps, uncommittedLine } from "../workspace.ts";
import { agentsHarness, task } from "./helpers.ts";
import type { AgentsHarness } from "./helpers.ts";

let harness: AgentsHarness | null = null;

afterEach(async () => {
  if (harness === null) return;
  await harness.executor.shutdown();
  harness.cleanup();
  harness = null;
});

test("parseSections rozpoznaje nagłówki, a wynik bez nagłówków jest podsumowaniem", () => {
  const parsed = parseSections("## PODSUMOWANIE: gotowe\ndrugi wiersz\n**ZMIANY**: a.ts\nTESTY: brak\nPytania: -");
  expect(parsed).toEqual({ summary: "gotowe\ndrugi wiersz", changes: "a.ts", tests: "", questions: "" });
  expect(parseSections("sam tekst").summary).toBe("sam tekst");
});

test("extractJson czyta blok w ogrodzeniu, obiekt końcowy i sam obiekt", () => {
  expect(extractJson("opis\n```json\n{\"a\": 1}\n```")).toEqual({ a: 1 });
  expect(extractJson("opis\n{\"b\": 2}")).toEqual({ b: 2 });
  expect(extractJson("{\"c\": 3}")).toEqual({ c: 3 });
  expect(extractJson("```json\n{zepsuty\n```")).toBeUndefined();
  expect(checkResultSchema({ type: "object", properties: { a: { type: "integer" } }, required: ["a"] }, "{\"a\": 1}").problem).toBe("");
});

test("pomocnicze formaty czasu i skracania", () => {
  expect(shortDuration(42_000)).toBe("42s");
  expect(shortDuration(240_000)).toBe("4m");
  expect(shortDuration(3_900_000)).toBe("1h05m");
  expect(truncate("abcdef", 4)).toBe("abc…");
});

test("ustawienia: listy z JSON i z przecinków, wartości błędne wracają do domyślnych", () => {
  const settings = readAgentsSettings({ DANACO_TOOLS_AGENTS_CLI_ARGS: "[\"-p\", \"x\"]", DANACO_TOOLS_AGENTS_MODELS: "a, b", DANACO_TOOLS_AGENTS_MAX_PARALLEL: "minus", DANACO_TOOLS_AGENTS_PASS_ENV: "[zepsute" });
  expect(settings.cliArgs).toEqual(["-p", "x"]);
  expect(settings.models).toEqual(["a", "b"]);
  expect(settings.maxParallel).toBe(5);
  expect(settings.passEnv).toEqual([]);
  expect(readAgentsSettings({}).cliCommand).toBe("danaco-code");
});

test("stepDescription opisuje narzędzie i tekst, a pomija zdarzenia bez treści", () => {
  expect(stepDescription({ type: "assistant", message: { content: [{ type: "tool_use", name: "Read", input: { file_path: "/a" } }] } }, 100)).toBe("Read: /a");
  expect(stepDescription({ type: "assistant", message: { content: [{ type: "tool_use", name: "X", input: { inne: 1 } }] } }, 100)).toBe("X: {\"inne\":1}");
  expect(stepDescription({ type: "assistant", message: { content: [{ type: "thinking" }] } }, 100)).toBeNull();
  expect(stepDescription({ type: "user" }, 100)).toBeNull();
});

test("zakresy zapisu: nakładanie, normalizacja i wykaz kolizji pracujących agentów", () => {
  expect(overlap("/a/b", "/a/b/c")).toBe(true);
  expect(overlap("/a/b", "/a/bc")).toBe(false);
  expect(normalizeScope(["x", "x"], "/tmp/projekt")).toHaveLength(1);
  const base = { state: "working", writeScope: ["/p/a"] } as AgentRecord;
  expect(scopeOverlaps([{ ...base, number: 1 }, { ...base, number: 2, writeScope: ["/p/a/b"] }, { ...base, number: 3, state: "finished" }])).toEqual(["#1 i #2 (/p/a)"]);
  expect(uncommittedLine({ available: true, uncommitted: ["a", "b", "c"], stat: "" }, 2)).toBe("poza rewizją: 3 plików (a, b, +1)");
  expect(uncommittedLine({ available: false, uncommitted: [], stat: "" })).toBe("");
});

test("agent prowadzony przez nieistniejący proces przechodzi w stan failed, a uszkodzony wpis jest pomijany", async () => {
  harness = agentsHarness();
  await harness.run("AgentStart", { task: task(), write_scope: [join(harness.sessionDir, "zakres")], result_schema: { type: "object", properties: {} } });
  const store = new AgentStore(harness.executor.session);
  const record = store.load(1);
  expect(taskPrompt(record)).toContain("Zakres zapisu: ");
  expect(taskPrompt(record)).toContain("```json zgodny ze schematem");
  store.save({ ...record, state: "working", host: 2_147_483_646 });
  const lost = store.load(1);
  expect(lost.state).toBe("failed");
  expect(lost.error).toContain("proces prowadzący");
  writeFileSync(join(store.directory(store.allocate()), "record.json"), "{zepsuty");
  expect(store.all()).toHaveLength(1);
  writeFileSync(join(store.root, "list-seen.json"), "{zepsuty");
  expect(store.readSeen()).toEqual({});
  const resumed = await harness.run("AgentSend", { number: 1, text: "Wróć do pracy" });
  expect(resumed.text).toStartWith("#1 finished");
});

test("agent pracujący pod innym żywym procesem odrzuca wiadomość i daje się zatrzymać", async () => {
  harness = agentsHarness();
  await harness.run("AgentStart", { task: task() });
  const store = new AgentStore(harness.executor.session);
  store.save({ ...store.load(1), state: "working", host: process.ppid, currentWork: "work-1" });
  expect((await harness.run("AgentSend", { number: 1, text: "Halo" })).text).toContain("ERR busy");
  const stopped = await harness.run("AgentStop", { number: 1 });
  expect(stopped.text).toStartWith("#1 stopped");
});

test("nazwy, nagłówki i licencje programu przechodzą kontrolę rdzenia", async () => {
  expect(tools.map((tool) => tool.name)).toEqual(["AgentStart", "AgentResult", "AgentSend", "AgentStop", "AgentList"]);
  const verdict = await checkAll(join(import.meta.dir, "..", ".."));
  const own = (problem: string): boolean => problem.includes("agents") && !problem.includes("agents/orchestration") && !problem.includes("agents/review");
  expect([...verdict.names, ...verdict.headers, ...verdict.licenses].filter(own)).toEqual([]);
  expect(verdict.discovery.located.filter((tool) => tool.program === "agents").length).toBeGreaterThanOrEqual(5);
});
