// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterAll, expect, test } from "bun:test";
import { spawnSync } from "node:child_process";
import { existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { runBench } from "../bench.ts";
import type { BenchOptions } from "../bench.ts";
import { createFixture, TEXT_LINES } from "../fixture.ts";
import { McpSide, measureResult } from "../mcp-side.ts";
import { median, ratio, spread } from "../measure.ts";
import { NativeSide } from "../native-side.ts";
import { toMarkdown } from "../report.ts";
import { parseScenarioFile, resolveCall, ScenarioError } from "../scenarios.ts";
import { main, parseArguments, UsageError } from "../run.ts";

const ROOT = resolve(import.meta.dir, "..", "..", "..");
const BENCH = resolve(import.meta.dir, "..");
const SAMPLE_MODULE = join(ROOT, "native", "core", "tests", "sample-tool.ts");
const FAKE_SERVER = [process.execPath, join(import.meta.dir, "fake-mcp-server.ts")];
const REAL_SERVER = ["python3", join(ROOT, "build", "danaco_mcp.py")];
const HAS_PYTHON = spawnSync("python3", ["--version"]).status === 0 && existsSync(REAL_SERVER[1] ?? "");
const work = mkdtempSync(join(process.env["TMPDIR"] ?? tmpdir(), "danaco-bench-test-"));

afterAll(() => rmSync(work, { recursive: true, force: true }));

function options(overrides: Partial<BenchOptions>): BenchOptions {
  return {
    root: ROOT,
    scenarioFile: join(BENCH, "scenarios.sample.json"),
    outDir: null,
    nativeModule: SAMPLE_MODULE,
    mcpCommand: FAKE_SERVER,
    sides: "both",
    only: [],
    repeat: 2,
    warmup: 0,
    timeoutMs: 10_000,
    keep: false,
    env: process.env,
    ...overrides,
  };
}

function scenarioFile(name: string, scenarios: unknown[]): string {
  const path = join(work, name);
  writeFileSync(path, JSON.stringify({ version: 1, defaults: { repeat: 2, warmup: 0 }, scenarios }));
  return path;
}

test("plik scenariuszy: wartości domyślne, kontrola pól i powtórzeń id", () => {
  const parsed = parseScenarioFile(JSON.stringify({ version: 1, scenarios: [{ id: "a", native: { tool: "Read" } }] }));
  expect(parsed.defaults).toEqual({ repeat: 5, warmup: 1 });
  expect(parsed.scenarios[0]).toEqual({ id: "a", title: "a", native: { tool: "Read", arguments: {} } });
  const invalid = [
    "{",
    JSON.stringify({ version: 2, scenarios: [] }),
    JSON.stringify({ version: 1, scenarios: [] }),
    JSON.stringify({ version: 1, scenarios: [7] }),
    JSON.stringify({ version: 1, scenarios: [{ id: "Zły id", mcp: { tool: "Read" } }] }),
    JSON.stringify({ version: 1, scenarios: [{ id: "a" }] }),
    JSON.stringify({ version: 1, scenarios: [{ id: "a", mcp: { tool: "" } }] }),
    JSON.stringify({ version: 1, scenarios: [{ id: "a", mcp: { tool: "Read", arguments: [] } }] }),
    JSON.stringify({ version: 1, scenarios: [{ id: "a", mcp: { tool: "Read" }, repeat: -1 }] }),
    JSON.stringify({ version: 1, defaults: { repeat: 1.5 }, scenarios: [{ id: "a", mcp: { tool: "Read" } }] }),
    JSON.stringify({ version: 1, scenarios: [{ id: "a", mcp: { tool: "Read" } }, { id: "a", mcp: { tool: "Read" } }] }),
  ];
  for (const text of invalid) expect(() => parseScenarioFile(text)).toThrow(ScenarioError);
});

test("pliki scenariuszy repozytorium są poprawne i obejmują Read, SearchContent, Bash i GitStatus", () => {
  const main = parseScenarioFile(readFileSync(join(BENCH, "scenarios.json"), "utf8"));
  const tools = new Set(main.scenarios.flatMap((scenario) => [scenario.mcp?.tool, scenario.native?.tool]));
  for (const tool of ["Read", "SearchContent", "Bash", "GitStatus", "Jobs", "Work"]) expect(tools.has(tool)).toBe(true);
  expect(parseScenarioFile(readFileSync(join(BENCH, "scenarios.sample.json"), "utf8")).scenarios.length).toBe(4);
});

test("symbole zastępcze: podstawienie zagnieżdżone, symbol nieznany i wartość niedostępna", () => {
  const call = { tool: "Read", arguments: { file_path: "{text}", paths: ["{tree}/a", 3], nested: { repo: "{repo}", raw: "{inny}" } } };
  const resolved = resolveCall(call, { text: "/t.txt", tree: "/tree", repo: null });
  expect(resolved.call.arguments).toEqual({ file_path: "/t.txt", paths: ["/tree/a", 3], nested: { repo: "{repo}", raw: "{inny}" } });
  expect(resolved.missing).toEqual(["repo"]);
});

test("statystyki: mediana, rozrzut i iloraz", () => {
  expect(median([3, 1, 2])).toBe(2);
  expect(median([4, 1, 2, 3])).toBe(2.5);
  expect(spread([])).toBeNull();
  expect(spread([2, 8, 4])).toEqual({ median: 4, min: 2, max: 8 });
  expect(ratio(10, 4)).toBe(2.5);
  expect(ratio(10, 0)).toBeNull();
  expect(ratio(null, 4)).toBeNull();
});

test("dane próbne: plik tekstowy, drzewo i repozytorium git w katalogu tymczasowym", () => {
  const fixture = createFixture(ROOT, work);
  expect(fixture.dir.startsWith(work)).toBe(true);
  expect(readFileSync(fixture.values["text"] ?? "", "utf8").split("\n").length).toBe(TEXT_LINES + 1);
  expect(existsSync(join(fixture.values["tree"] ?? "", "module-09", "unit-19.ts"))).toBe(true);
  if (fixture.values["repo"] !== null) expect(existsSync(join(fixture.values["repo"] ?? "", ".git"))).toBe(true);
  fixture.cleanup();
  expect(existsSync(fixture.dir)).toBe(false);
});

test("rozmiar wyniku MCP: treść tekstowa i bloki dodatkowe liczone osobno", () => {
  const link = { type: "resource_link", uri: "file:///a" };
  const measured = measureResult({ content: [{ type: "text", text: "abc" }, link, { type: "text", text: "de" }], isError: true });
  expect(measured).toEqual({ text: "abc\nde", textChars: 6, chars: 5 + JSON.stringify(link).length, isError: true });
  expect(measureResult(null)).toEqual({ text: "", textChars: 0, chars: 0, isError: false });
});

test("strona natywna na narzędziu wzorcowym rdzenia: zwrot sterowania przed doręczeniem, limit 1000 znaków", async () => {
  const fixture = createFixture(ROOT, work);
  const side = await NativeSide.open({ modulePath: SAMPLE_MODULE, sessionDir: fixture.nativeSession, cwd: fixture.dir, env: process.env, timeoutMs: 10_000 });
  expect(side.status.available).toBe(true);
  expect(side.status.tools).toBe(3);
  expect(side.has("TestSampleRead")).toBe(true);
  expect(side.has("Read")).toBe(false);
  const sample = await side.measure({ tool: "TestSampleRead", arguments: { file_path: fixture.values["text"] } });
  expect(sample.isError).toBe(false);
  expect(sample.returnMs).toBeLessThanOrEqual(sample.deliveryMs);
  expect(sample.fullChars).toBeGreaterThan(10_000);
  expect(sample.textChars).toBeLessThan(1_300);
  expect(sample.text).toContain(join(fixture.nativeSession, "native", "results"));
  const rejected = await side.measure({ tool: "TestSampleRead", arguments: {} });
  expect(rejected.isError).toBe(true);
  expect(rejected.text).toContain("ERR");
  await side.close();
  fixture.cleanup();
});

test("strona natywna: brak pliku, błąd importu, moduł bez narzędzi i limit czasu doręczenia", async () => {
  const base = { sessionDir: work, cwd: work, env: process.env, timeoutMs: 50 };
  const missing = await NativeSide.open({ ...base, modulePath: join(work, "brak.ts") });
  expect(missing.status).toMatchObject({ available: false, tools: 0 });
  expect(missing.status.reason).toContain("brak pliku rejestru");
  await expect(missing.measure({ tool: "Read", arguments: {} })).rejects.toThrow("brak pliku rejestru");
  writeFileSync(join(work, "broken.ts"), "import './nie-istnieje.ts';\n");
  expect((await NativeSide.open({ ...base, modulePath: join(work, "broken.ts") })).status.reason).toContain("błąd importu rejestru");
  writeFileSync(join(work, "empty.ts"), "export const tools = [];\nexport const other = { a: 1 };\n");
  expect((await NativeSide.open({ ...base, modulePath: join(work, "empty.ts") })).status.reason).toContain("nie eksportuje definicji");
  const module = "import { sampleTool } from " + JSON.stringify(SAMPLE_MODULE) + ";\nexport const programs = { core: [sampleTool], inny: [{ ...sampleTool, name: \"zla_nazwa\" }] };\nexport const services = { release: { released: new Promise(() => undefined) } };\n";
  writeFileSync(join(work, "programs.ts"), module);
  const fixture = createFixture(ROOT, work);
  const side = await NativeSide.open({ ...base, sessionDir: fixture.nativeSession, modulePath: join(work, "programs.ts") });
  expect(side.status.tools).toBe(1);
  expect(side.status.reason).toContain("zla_nazwa");
  await expect(side.measure({ tool: "TestSample", arguments: { action: "hold" } })).rejects.toThrow("brak doręczenia wyniku");
  await side.close();
  fixture.cleanup();
});

test("strona MCP na serwerze zastępczym: wywołanie, zadanie w tle z odpytywaniem, błąd i zakończenie serwera", async () => {
  const side = await McpSide.open({ command: FAKE_SERVER, cwd: work, env: process.env, timeoutMs: 5_000 });
  expect(side.status).toMatchObject({ available: true, tools: 4 });
  const read = await side.measure({ tool: "Read", arguments: { file_path: "/a" } });
  expect(read.text).toBe("treść /a");
  expect(read.chars).toBeGreaterThan(read.textChars);
  expect(read.extraCalls).toBe(0);
  const background = await side.measure({ tool: "Bash", arguments: { command: "x", background: true } });
  expect(background.extraCalls).toBe(2);
  expect(background.text).toContain("DONE job-1");
  expect(background.deliveryMs).toBeGreaterThan(background.returnMs);
  expect((await side.measure({ tool: "Broken", arguments: {} })).isError).toBe(true);
  await expect(side.measure({ tool: "Crash", arguments: {} })).rejects.toThrow("serwer MCP zakończył pracę");
  await expect(side.measure({ tool: "Read", arguments: {} })).rejects.toThrow("serwer MCP zakończył pracę");
  await side.close();
});

test("strona MCP: polecenie nieistniejące i serwer bez odpowiedzi dają stronę niedostępną z powodem", async () => {
  const absent = await McpSide.open({ command: [join(work, "nie-ma-programu")], cwd: work, env: process.env, timeoutMs: 2_000 });
  expect(absent.status.available).toBe(false);
  expect(absent.status.reason).not.toBe("");
  expect(absent.has("Read")).toBe(false);
  await expect(absent.measure({ tool: "Read", arguments: {} })).rejects.toThrow();
  await absent.close();
  const silent = await McpSide.open({ command: [process.execPath, "-e", "setInterval(() => undefined, 1000)"], cwd: work, env: process.env, timeoutMs: 200 });
  expect(silent.status.reason).toContain("brak odpowiedzi na initialize");
});

test("pomiar całościowy: raport Markdown i JSON, strony pominięte z powodem, narzędzie nieobecne", async () => {
  const outDir = join(work, "report");
  const run = await runBench(options({ outDir }));
  const byId = Object.fromEntries(run.report.scenarios.map((outcome) => [outcome.id, outcome]));
  expect(Object.keys(byId)).toEqual(["sample-read", "sample-process", "sample-echo", "sample-missing"]);
  expect(byId["sample-read"]?.native.samples.length).toBe(2);
  expect(byId["sample-read"]?.mcp.samples.length).toBe(2);
  expect(byId["sample-read"]?.deliverySpeedup).not.toBeNull();
  expect(byId["sample-process"]?.native.fullChars).toBeGreaterThan(8_000);
  expect(byId["sample-echo"]?.mcp).toMatchObject({ available: false, reason: "scenariusz nie definiuje tej strony" });
  expect(byId["sample-missing"]?.native).toMatchObject({ available: false, reason: "brak narzędzia Stat" });
  expect(byId["sample-missing"]?.mcp).toMatchObject({ available: false, reason: "brak narzędzia Stat" });
  expect(run.fixtureDir).toBeNull();
  const markdown = readFileSync(run.files?.markdown ?? "", "utf8");
  expect(markdown).toContain("| sample-read |");
  expect(markdown).toContain("brak narzędzia Stat");
  expect(JSON.parse(readFileSync(run.files?.json ?? "", "utf8")).scenarios.length).toBe(4);
  expect(toMarkdown(run.report)).toBe(markdown);
});

test("pomiar całościowy: wybór strony i scenariuszy, brak danych próbnych, zachowanie katalogu", async () => {
  const file = scenarioFile("repo.json", [
    { id: "needs-unknown", native: { tool: "TestSample", arguments: { action: "echo", text: "{text}" } } },
    { id: "failing", native: { tool: "TestSample", arguments: { action: "fail" } }, repeat: 1 },
    { id: "skipped", native: { tool: "TestSample", arguments: { action: "echo", text: "x" } } },
  ]);
  const run = await runBench(options({ scenarioFile: file, sides: "native", only: ["needs-unknown", "failing"], keep: true }));
  expect(run.report.mcp.reason).toContain("--side");
  expect(run.report.scenarios.map((outcome) => outcome.id)).toEqual(["needs-unknown", "failing"]);
  expect(run.report.scenarios[1]?.native.errors).toBe(1);
  expect(run.report.scenarios[1]?.repeat).toBe(1);
  expect(existsSync(run.fixtureDir ?? "")).toBe(true);
  rmSync(run.fixtureDir ?? "", { recursive: true, force: true });
  const mcpOnly = await runBench(options({ sides: "mcp", only: ["sample-read"], nativeModule: join(work, "brak.ts") }));
  expect(mcpOnly.report.native.available).toBe(false);
  expect(mcpOnly.report.scenarios[0]?.mcp.samples.length).toBe(2);
  expect(mcpOnly.report.scenarios[0]?.charsRatio).toBeNull();
});

test("wiersz poleceń: opcje, błędy użycia i kody wyjścia", async () => {
  const parsed = parseArguments(["--only", "a,b", "--side", "mcp", "--repeat", "3", "--warmup", "0", "--timeout-ms", "500", "--keep", "--out", "/x", "--mcp-command", "bun serwer.ts", "--native-module", "/m.ts", "--scenarios", "/s.json"], "/repo");
  expect(parsed).toMatchObject({ only: ["a", "b"], sides: "mcp", repeat: 3, warmup: 0, timeoutMs: 500, keep: true, outDir: "/x", mcpCommand: ["bun", "serwer.ts"], nativeModule: "/m.ts", scenarioFile: "/s.json" });
  expect(parseArguments([], "/repo")).toMatchObject({ scenarioFile: "/repo/native/bench/scenarios.json", nativeModule: "/repo/native/index.ts", outDir: "/repo/native/bench/reports" });
  for (const argv of [["--nieznana"], ["--side", "obie"], ["--repeat", "0"], ["--only"], ["--timeout-ms", "x"]]) expect(() => parseArguments(argv, "/repo")).toThrow(UsageError);
  expect(await main(["--help"])).toBe(0);
  expect(await main(["--nieznana"])).toBe(2);
  expect(await main(["--scenarios", join(work, "brak-scenariuszy.json")])).toBe(2);
  writeFileSync(join(work, "bad.json"), "{}");
  expect(await main(["--scenarios", join(work, "bad.json")])).toBe(2);
  const sample = ["--scenarios", join(BENCH, "scenarios.sample.json"), "--native-module", SAMPLE_MODULE, "--mcp-command", FAKE_SERVER.join(" "), "--repeat", "1", "--warmup", "0", "--out", join(work, "cli")];
  expect(await main([...sample, "--only", "sample-echo"])).toBe(0);
  expect(existsSync(join(work, "cli", "benchmark.md"))).toBe(true);
  expect(await main([...sample, "--only", "sample-missing"])).toBe(1);
});

test.skipIf(!HAS_PYTHON)("serwer MCP repozytorium: Read, SearchContent, Bash i GitStatus mierzone przez JSON-RPC", async () => {
  const run = await runBench(options({ scenarioFile: join(BENCH, "scenarios.json"), mcpCommand: REAL_SERVER, sides: "mcp", only: ["read-head", "search-content-files", "bash-echo", "bash-background", "git-status"], repeat: 1 }));
  expect(run.report.mcp.available).toBe(true);
  expect(run.report.mcp.tools).toBeGreaterThan(50);
  const byId = Object.fromEntries(run.report.scenarios.map((outcome) => [outcome.id, outcome]));
  for (const id of ["read-head", "search-content-files", "bash-echo"]) {
    expect(byId[id]?.mcp.samples.length).toBe(1);
    expect(byId[id]?.mcp.errors).toBe(0);
  }
  expect(byId["read-head"]?.mcp.preview).toContain("wiersz 1:");
  expect(byId["bash-echo"]?.mcp.preview).toContain("bench");
  expect(byId["bash-background"]?.mcp.extraCalls).toBeGreaterThan(0);
  expect(byId["bash-background"]?.mcp.preview).toContain("done");
  if (byId["git-status"]?.mcp.available === true) expect(byId["git-status"].mcp.preview).toContain("bench");
}, 30_000);
