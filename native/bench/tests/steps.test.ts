// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterAll, expect, test } from "bun:test";
import { mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { createRegistry } from "../../index.ts";
import { createFixture, EDIT_FILES } from "../fixture.ts";
import { McpSide } from "../mcp-side.ts";
import { measureSide, summarizeTools } from "../measure.ts";
import { NativeSide } from "../native-side.ts";
import { toMarkdown } from "../report.ts";
import { parseScenarioFile, resolveCall, ScenarioError } from "../scenarios.ts";
import type { BenchReport, BenchSide, Measurement, ScenarioOutcome, SideOutcome, Step } from "../types.ts";

const ROOT = resolve(import.meta.dir, "..", "..", "..");
const BENCH = resolve(import.meta.dir, "..");
const MCP_EQUIVALENTS = 98;
const work = mkdtempSync(join(process.env["TMPDIR"] ?? tmpdir(), "danaco-bench-steps-"));

afterAll(() => rmSync(work, { recursive: true, force: true }));

/** Strona w pamięci: zapisuje wywołania i odpowiada treścią zależną od narzędzia. */
function recordingSide(calls: Step[], reply: (call: Step) => Partial<Measurement>): BenchSide {
  return {
    status: { available: true, reason: "", startupMs: 0, tools: 1, source: "test" },
    has: () => true,
    measure: (call) => {
      calls.push(call);
      return Promise.resolve({ returnMs: 1, deliveryMs: 2, chars: 10, textChars: 10, fullChars: null, extraCalls: 0, isError: false, text: "", ...reply(call) });
    },
    close: () => Promise.resolve(),
  };
}

function side(tool: string, delivery: number, chars: number, errors = 0): SideOutcome {
  const spread = { median: delivery, min: delivery, max: delivery };
  return { available: true, reason: "", tool, samples: [{ returnMs: 1, deliveryMs: delivery, chars, textChars: chars, fullChars: null, extraCalls: 0, clientCalls: 0, isError: false }], returnMs: { median: 1, min: 1, max: 1 }, deliveryMs: spread, chars, textChars: chars, fullChars: null, extraCalls: 0, clientCalls: 0, errors, preview: "" };
}

function outcome(id: string, mcp: SideOutcome, native: SideOutcome): ScenarioOutcome {
  return { id, title: id, repeat: 1, mcp, native, deliverySpeedup: (mcp.deliveryMs?.median ?? 0) / (native.deliveryMs?.median ?? 1), charsRatio: (mcp.chars ?? 0) / (native.chars ?? 1) };
}

test("plik scenariuszy: kroki setup i follow, capture, detach, przyczyny i narzędzia niezmierzone", () => {
  const step = { tool: "Bash", arguments: { command: "x" }, capture: { name: "plan", pattern: "plan-(\\d+)" }, detach: true };
  const parsed = parseScenarioFile(JSON.stringify({ version: 1, scenarios: [{ id: "a", native: { tool: "Work", setup: [step], follow: [{ tool: "Work" }] } }], remarks: { Work: "powód" }, unmeasured: [{ tools: ["VmLinuxStart"], reason: "wymaga maszyny" }], notes: ["uwaga"] }));
  expect(parsed.notes).toEqual(["uwaga"]);
  expect(parsed.scenarios[0]?.native).toEqual({ tool: "Work", arguments: {}, setup: [step], follow: [{ tool: "Work", arguments: {} }] });
  expect(parsed.remarks).toEqual({ Work: "powód" });
  expect(parsed.unmeasured).toEqual([{ tools: ["VmLinuxStart"], reason: "wymaga maszyny" }]);
  expect(resolveCall(step, {}).call.detach).toBe(true);
  const scenario = (native: unknown): string => JSON.stringify({ version: 1, scenarios: [{ id: "a", native }] });
  const invalid = [
    scenario({ tool: "Work", setup: {} }),
    scenario({ tool: "Work", follow: [{ tool: "" }] }),
    scenario({ tool: "Work", capture: { name: "Zła", pattern: "x" } }),
    scenario({ tool: "Work", capture: { name: "plan", pattern: "(" } }),
    JSON.stringify({ version: 1, scenarios: [{ id: "a", native: { tool: "Work" } }], remarks: { Work: 1 } }),
    JSON.stringify({ version: 1, scenarios: [{ id: "a", native: { tool: "Work" } }], unmeasured: {} }),
    JSON.stringify({ version: 1, scenarios: [{ id: "a", native: { tool: "Work" } }], notes: [1] }),
    JSON.stringify({ version: 1, scenarios: [{ id: "a", native: { tool: "Work" } }], unmeasured: [{ tools: "x", reason: "y" }] }),
  ];
  for (const text of invalid) expect(() => parseScenarioFile(text)).toThrow(ScenarioError);
});

test("pomiar z krokami: setup poza pomiarem, symbole n, side, last i capture, follow liczone łącznie", async () => {
  const calls: Step[] = [];
  const fake = recordingSide(calls, (call) => (call.tool === "Start" ? { text: "przyjęto work-7", id: "work-7" } : call.tool === "Plan" ? { text: "plan-42 gotowy" } : { text: "koniec", fullChars: 99 }));
  const declared = {
    tool: "Plan",
    arguments: { id: "{last}", file: "{side}-{n}" },
    capture: { name: "plan", pattern: "plan-(\\d+)" },
    setup: [{ tool: "Start", arguments: {} }],
    follow: [{ tool: "Apply", arguments: { plan_id: "{plan}" } }],
  };
  const measured = await measureSide(fake, declared, { repeat: 2, warmup: 1, values: {} }, "native");
  expect(measured.samples.length).toBe(2);
  expect(measured.samples[0]).toMatchObject({ returnMs: 1, deliveryMs: 4, chars: 20, extraCalls: 1, fullChars: 99 });
  expect(measured.preview).toBe("koniec");
  expect(calls.slice(0, 3).map((call) => call.arguments)).toEqual([{}, { id: "work-7", file: "native-0" }, { plan_id: "42" }]);
  expect(calls[7]?.arguments).toEqual({ id: "work-7", file: "native-2" });
});

test("pomiar z krokami: błąd przygotowania i brak dopasowania capture trafiają do błędów pomiaru", async () => {
  const failing = recordingSide([], (call) => (call.tool === "Start" ? { isError: true, text: "ERR brak" } : {}));
  const prepared = await measureSide(failing, { tool: "Main", arguments: {}, setup: [{ tool: "Start", arguments: {} }] }, { repeat: 1, warmup: 0, values: {} });
  expect(prepared).toMatchObject({ errors: 1, reason: "przygotowanie Start: ERR brak" });
  const silent = recordingSide([], () => ({ text: "bez identyfikatora" }));
  const captured = await measureSide(silent, { tool: "Main", arguments: {}, capture: { name: "plan", pattern: "plan-\\d+" } }, { repeat: 1, warmup: 0, values: {} });
  expect(captured.samples.length).toBe(0);
  expect(captured.reason).toContain("capture plan: brak dopasowania");
});

test("zestawienie według narzędzia: średnie median, średnia geometryczna ilorazów i pominięcie stron niezmierzonych", () => {
  const empty = { ...side("Stat", 1, 1), samples: [] };
  const tools = summarizeTools([outcome("a", side("Jobs", 8, 400), side("Work", 2, 100)), outcome("b", side("Jobs", 2, 100), side("Work", 1, 100, 1)), outcome("c", side("Read", 3, 30), side("Read", 2, 10)), outcome("d", empty, side("Stat", 1, 1))]);
  expect(tools.map((tool) => tool.tool)).toEqual(["Read", "Work"]);
  expect(tools[1]).toMatchObject({ mcpTool: "Jobs", scenarios: ["a", "b"], mcpDeliveryMs: 5, nativeDeliveryMs: 1.5, mcpChars: 250, nativeChars: 100, deliverySpeedup: 2.828, charsRatio: 2, errors: 1 });
  const report: BenchReport = { generatedAt: "t", root: "/r", scenarioFile: "/s", runtime: "Bun", mcp: { available: true, reason: "", startupMs: 1, tools: 1, source: "m" }, native: { available: true, reason: "", startupMs: 1, tools: 1, source: "n" }, scenarios: [], tools, remarks: { Read: "odczyt pliku dominuje" }, unmeasured: [{ tools: ["VmLinuxStart", "VmLinuxStop"], reason: "wymaga maszyny" }], notes: ["uwaga do pomiaru"] };
  const markdown = toMarkdown(report);
  expect(markdown).toContain("| Work (MCP Jobs) | 2 | 1.00 | 5.00 | 250 | 1.00 | 1.50 | 100 | 2.83 | 2.00 | 1 |");
  expect(markdown).toContain("Poniżej progu 2×: 1 z 2 zmierzonych narzędzi.");
  expect(markdown).toContain("- narzędzia zmierzone po obu stronach: 2 (scenariusze: 0 z 0); niezmierzone z podaną przyczyną: 2");
  expect(markdown).toContain("- przyspieszenie co najmniej 2×: 1 narzędzi; poniżej: 1; wolniejsze od MCP: 0");
  expect(markdown).toContain("- mediana przyspieszenia narzędzi: 2.16×; mediana oszczędności znaków: 2.50×; narzędzia z wynikiem dłuższym niż MCP: 0");
  expect(markdown).toContain("- uwaga do pomiaru");
  expect(markdown).toContain("| Read | 1.50 | 3.00 | odczyt pliku dominuje |");
  expect(markdown).toContain("| 2 | VmLinuxStart, VmLinuxStop | wymaga maszyny |");
  expect(toMarkdown({ ...report, remarks: {}, unmeasured: [] })).toContain("przyczyna nieopisana");
  expect(markdown).toContain("Wolniejsze od MCP (iloraz poniżej 1): brak.");
  expect(markdown).not.toContain("## Narzędzia z wynikiem dłuższym niż MCP");
});

test("raport wymienia narzędzia wolniejsze od MCP i z wynikiem dłuższym niż MCP z przyczyną", () => {
  const tools = summarizeTools([outcome("a", side("Edit", 2, 100), side("Edit", 8, 250)), outcome("b", side("Read", 6, 300), side("Read", 2, 100))]);
  const status = { available: true, reason: "", startupMs: 1, tools: 1, source: "s" };
  const report: BenchReport = { generatedAt: "t", root: "/r", scenarioFile: "/s", runtime: "Bun", mcp: status, native: status, scenarios: [], tools, remarks: {}, outputRemarks: { Edit: "wynik z planem" }, unmeasured: [], notes: [] };
  const markdown = toMarkdown(report);
  expect(markdown).toContain("Wolniejsze od MCP (iloraz poniżej 1): Edit.");
  expect(markdown).toContain("Wynik dłuższy niż w MCP: 1 z 2 zmierzonych narzędzi.");
  expect(markdown).toContain("| Edit | 100 | 250 | 0.40 | wynik z planem |");
  expect(toMarkdown({ ...report, outputRemarks: {} })).toContain("| Edit | 100 | 250 | 0.40 | przyczyna nieopisana w pliku scenariuszy |");
  const parsed = parseScenarioFile(JSON.stringify({ version: 1, scenarios: [{ id: "a", native: { tool: "Edit" } }], output_remarks: { Edit: "powód" } }));
  expect(parsed.outputRemarks).toEqual({ Edit: "powód" });
  expect(() => parseScenarioFile(JSON.stringify({ version: 1, scenarios: [{ id: "a", native: { tool: "Edit" } }], output_remarks: { Edit: 1 } }))).toThrow("output_remarks");
});

test("strona natywna: rejestr zbiorczy przez createNative, wynik z identyfikatorem i krok bez oczekiwania", async () => {
  const fixture = createFixture(ROOT, work);
  const native = await NativeSide.open({ modulePath: join(ROOT, "native", "index.ts"), sessionDir: fixture.nativeSession, cwd: fixture.values["fixture"] ?? fixture.dir, env: process.env, timeoutMs: 10_000 });
  try {
    expect(native.status.tools).toBe(createRegistry(process.env).names().length);
    const stat = await native.measure({ tool: "Stat", arguments: { paths: [fixture.values["text"]] } });
    expect(stat).toMatchObject({ isError: false, id: expect.stringMatching(/^work-\d+$/) });
    expect(stat.deliveryMs).toBeGreaterThanOrEqual(stat.returnMs);
    const detached = await native.measure({ tool: "Stat", arguments: { paths: [fixture.values["text"]] }, detach: true });
    expect(detached).toMatchObject({ isError: false, fullChars: null, deliveryMs: detached.returnMs });
    const listed = await native.measure({ tool: "Work", arguments: { action: "status", work_id: detached.id } });
    expect(listed.text).toContain(detached.id ?? "brak");
  } finally {
    await native.close();
    fixture.cleanup();
  }
});

test("strona MCP: krok bez oczekiwania nie odpytuje zadania w tle", async () => {
  const mcp = await McpSide.open({ command: [process.execPath, join(import.meta.dir, "fake-mcp-server.ts")], cwd: work, env: process.env, timeoutMs: 5_000 });
  try {
    expect(await mcp.measure({ tool: "Bash", arguments: { command: "x", background: true }, detach: true })).toMatchObject({ id: "job-1", extraCalls: 0, text: "JOB job-1" });
    expect((await mcp.measure({ tool: "Bash", arguments: { command: "x", background: true } })).extraCalls).toBeGreaterThan(0);
  } finally {
    await mcp.close();
  }
});

test("dane próbne: pliki do zmiany, notatnik i repozytoria osobne dla każdej strony", () => {
  const fixture = createFixture(ROOT, work);
  const data = fixture.values["fixture"] ?? "";
  for (const name of ["mcp", "native"]) {
    expect(readFileSync(join(data, "edit", name, "g-" + String(EDIT_FILES - 1) + ".ts"), "utf8")).toContain("benchTarget");
    expect(JSON.parse(readFileSync(join(data, "edit", name, "nb-0.ipynb"), "utf8")).cells.length).toBe(3);
  }
  expect(readFileSync(fixture.values["py"] ?? "", "utf8")).toContain("bench_add");
  fixture.cleanup();
});

test("scenariusze repozytorium: każde narzędzie z odpowiednikiem MCP jest mierzone albo ma podaną przyczynę braku pomiaru", () => {
  const file = parseScenarioFile(readFileSync(join(BENCH, "scenarios.json"), "utf8"));
  const measured = new Set(file.scenarios.flatMap((scenario) => (scenario.mcp !== undefined && scenario.native !== undefined ? [scenario.native.tool] : [])));
  const unmeasured = file.unmeasured.flatMap((entry) => entry.tools);
  const registry = createRegistry({});
  for (const tool of [...measured, ...unmeasured]) expect(registry.get(tool)?.name ?? "brak " + tool).toBe(tool);
  expect(unmeasured.filter((tool) => measured.has(tool))).toEqual([]);
  expect(new Set(unmeasured).size).toBe(unmeasured.length);
  expect(measured.size + unmeasured.length).toBe(MCP_EQUIVALENTS);
  for (const entry of file.unmeasured) expect(entry.reason.length).toBeGreaterThan(20);
  for (const tool of Object.keys(file.remarks)) expect(measured.has(tool)).toBe(true);
  for (const tool of Object.keys(file.outputRemarks)) expect(measured.has(tool)).toBe(true);
});
