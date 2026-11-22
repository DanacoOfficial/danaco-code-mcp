// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterAll, expect, test } from "bun:test";
import { spawnSync } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { runBench } from "../bench.ts";
import { SCREEN_HEIGHT, SCREEN_WIDTH, startWebServer, VM_CLIENT_NAME, VM_POOLS, writeVmClient } from "../local.ts";
import { measureSide } from "../measure.ts";
import { TimedChannel } from "../native-side.ts";
import { FIXTURE_MARK, NOISE_MARK, portableReport, toMarkdown } from "../report.ts";
import { parseScenarioFile, resolveCall } from "../scenarios.ts";
import type { BenchReport, BenchSide, ScenarioOutcome, SideOutcome } from "../types.ts";
import type { DeliveryEvent } from "../../core/index.ts";

const ROOT = resolve(import.meta.dir, "..", "..", "..");
const BENCH = resolve(import.meta.dir, "..");
const REAL_SERVER = ["python3", join(ROOT, "build", "danaco_mcp.py")];
const HAS_PYTHON = spawnSync("python3", ["--version"]).status === 0 && existsSync(REAL_SERVER[1] ?? "");
const base = process.env["TMPDIR"] ?? tmpdir();
const work = mkdtempSync(join(base, "danaco-bench-local-"));

afterAll(() => rmSync(work, { recursive: true, force: true }));

function client(directory: string, args: string[]): { status: number | null; stdout: string } {
  const outcome = spawnSync(join(directory, VM_CLIENT_NAME), args, { encoding: "utf8" });
  return { status: outcome.status, stdout: outcome.stdout };
}

function side(deliveryMs: number, chars: number, fixture = ""): SideOutcome {
  const spread = { median: deliveryMs, min: deliveryMs, max: deliveryMs };
  const sample = { returnMs: deliveryMs, deliveryMs, chars, textChars: chars, fullChars: null, extraCalls: 0, clientCalls: 2, isError: false };
  return { available: true, reason: fixture, tool: "Stat", samples: [sample], returnMs: spread, deliveryMs: spread, chars, textChars: chars, fullChars: null, extraCalls: 0, clientCalls: 2, errors: 0, preview: fixture };
}

test("zamiennik klienta maszyn: stan puli, wykaz pul, zrzut PNG, pobranie pliku, licznik uruchomień i operacja nieznana", () => {
  const directory = writeVmClient(join(work, "bin"));
  expect(JSON.parse(client(directory, ["linux", "stan"]).stdout)).toMatchObject({ strefa: "linux", gniazda: 2, sesje: [] });
  expect(Object.keys(JSON.parse(client(directory, ["strefy"]).stdout) as Record<string, unknown>)).toEqual(VM_POOLS);
  const image = join(work, "screen.png");
  expect(client(directory, ["--zadanie", "abc", "windows", "ekran", image]).stdout).toContain("zrzut zapisany");
  const bytes = readFileSync(image);
  expect([...bytes.subarray(1, 4)]).toEqual([80, 78, 71]);
  expect([bytes.readUInt32BE(16), bytes.readUInt32BE(20)]).toEqual([SCREEN_WIDTH, SCREEN_HEIGHT]);
  expect(client(directory, ["linux", "pobierz", "wynik.txt", "--do", join(work, "get")]).status).toBe(0);
  expect(readFileSync(join(work, "get", "wynik.txt"), "utf8")).toBe("bench\n");
  expect(client(directory, ["linux", "shell", "find . -type f -printf x"]).stdout).toBe("wynik.txt\t6\n");
  expect(client(directory, ["android", "ui"]).stdout).toContain("klikalny");
  expect(client(directory, ["linux", "nieznana"]).status).toBe(2);
  expect(readFileSync(join(directory, "calls.log"), "utf8").trim().split("\n").length).toBe(7);
});

test("lokalny serwer stron: strona próbna, wyniki wyszukiwania w układzie dostawcy, brak strony i zakończenie procesu", async () => {
  const server = await startWebServer(process.env);
  if (server === null) throw new Error("serwer stron nie podał portu");
  try {
    expect(server.url).toMatch(/^http:\/\/127\.0\.0\.1:\d+$/);
    const page = await (await fetch(server.url + "/page")).text();
    expect(page).toContain("<h1>Strona próbna pomiaru</h1>");
    const results = await (await fetch(server.url + "/search?q=pomiar")).text();
    expect(results.split("class=\"result__a\"").length - 1).toBe(8);
    expect(results).toContain("uddg=" + encodeURIComponent(server.url + "/page?n=0"));
    expect((await fetch(server.url + "/brak")).status).toBe(404);
  } finally {
    await server.close();
  }
  expect(await fetch(server.url + "/page").then(() => "działa", () => "zamknięty")).toBe("zamknięty");
});

test("raport do zapisu: bez pojedynczych pomiarów i bez ścieżek katalogu tymczasowego, iloraz orientacyjny oznaczony", () => {
  const fast: ScenarioOutcome = { id: "szybki", title: "szybki", repeat: 1, mcp: side(0.6, 40, "/tmp/danaco-bench-x/data/plik"), native: side(0.2, 20), deliverySpeedup: 3, charsRatio: 2 };
  const slow: ScenarioOutcome = { id: "wolny", title: "wolny", repeat: 1, mcp: side(6, 40), native: side(2, 20), deliverySpeedup: 3, charsRatio: 2 };
  const status = { available: true, reason: "", startupMs: 1, tools: 1, source: "test" };
  const report: BenchReport = { generatedAt: "t", root: "/r", scenarioFile: "/s", runtime: "Bun", mcp: status, native: status, scenarios: [fast, slow], tools: [], remarks: {}, unmeasured: [], notes: [] };
  const portable = portableReport(report, { fixtureDir: "/tmp/danaco-bench-x" });
  expect(portable.scenarios[0]?.mcp).toMatchObject({ samples: [], preview: FIXTURE_MARK + "/data/plik", reason: FIXTURE_MARK + "/data/plik", clientCalls: 2 });
  expect(portableReport(report, { samples: true }).scenarios[0]?.mcp.samples.length).toBe(1);
  expect(report.scenarios[0]?.mcp.samples.length).toBe(1);
  const markdown = toMarkdown(report);
  expect(markdown).toContain("| szybki | 0.60 | 0.60 | 40 | 0.20 | 0.20 | 20 | 3.00" + NOISE_MARK + " | 2.00 |");
  expect(markdown).toContain("| wolny | 6.00 | 6.00 | 40 | 2.00 | 2.00 | 20 | 3.00 | 2.00 |");
  expect(markdown).toContain("| szybki | MCP | Stat | zmierzono 1× | 0 | 0 | 2 |");
});

test("licznik uruchomień klienta maszyn obejmuje wywołanie mierzone i kroki follow, bez kroków setup", async () => {
  let launched = 0;
  const fake: BenchSide = {
    status: { available: true, reason: "", startupMs: 0, tools: 1, source: "test" },
    has: () => true,
    measure: (call) => {
      launched += call.tool === "Setup" ? 5 : 1;
      return Promise.resolve({ returnMs: 1, deliveryMs: 1, chars: 1, textChars: 1, fullChars: null, extraCalls: 0, isError: false, text: "" });
    },
    close: () => Promise.resolve(),
  };
  const declared = { tool: "Main", arguments: {}, setup: [{ tool: "Setup", arguments: {} }], follow: [{ tool: "Next", arguments: {} }] };
  const counted = await measureSide(fake, declared, { repeat: 3, warmup: 1, values: {}, clientCalls: { native: () => launched } }, "native");
  expect(counted.samples.map((sample) => sample.clientCalls)).toEqual([2, 2, 2]);
  expect(counted.clientCalls).toBe(2);
  expect((await measureSide(fake, declared, { repeat: 1, warmup: 0, values: {} }, "native")).clientCalls).toBe(0);
});

test("kanał doręczeń pomiaru: pierwsze zdarzenie stanu zadania, limit czasu i pole awaitStatus scenariusza", async () => {
  const channel = new TimedChannel();
  const event = (type: "status" | "result", text: string): DeliveryEvent => ({ type, id: "work-1", tool: "Monitor", command: null, at: 0, text, state: "running", elapsedMs: 0, note: "" }) as DeliveryEvent;
  channel.deliver(event("status", "pierwsze"));
  channel.deliver(event("status", "drugie"));
  expect((await channel.status("work-1", 50))?.event.text).toBe("pierwsze");
  const pending = channel.status("work-1", 500);
  channel.deliver(event("status", "trzecie"));
  expect((await pending)?.event.text).toBe("trzecie");
  expect(await channel.status("work-2", 20)).toBeNull();
  expect(await channel.result("work-1", 20)).toBeNull();
  const parsed = parseScenarioFile(JSON.stringify({ version: 1, scenarios: [{ id: "a", native: { tool: "Monitor", awaitStatus: true } }] }));
  expect(parsed.scenarios[0]?.native?.awaitStatus).toBe(true);
  expect(resolveCall(parsed.scenarios[0]?.native ?? { tool: "", arguments: {} }, {}).call.awaitStatus).toBe(true);
});

test.skipIf(!HAS_PYTHON)("pomiar obu stron bez sieci i maszyn: narzędzia Vm przez zamiennik klienta, Fetch i SearchWeb przez serwer lokalny, pierwsze trafienie Monitor", async () => {
  const scratch = join(work, "tmp");
  mkdirSync(scratch);
  const only = ["vm-linux-exec", "vm-linux-stop", "vm-windows-screenshot", "vm-android-input", "fetch-local", "search-web-fresh", "monitor-first-hit"];
  const run = await runBench({ root: ROOT, scenarioFile: join(BENCH, "scenarios.json"), outDir: null, nativeModule: join(ROOT, "native", "index.ts"), mcpCommand: REAL_SERVER, sides: "both", only, repeat: 1, warmup: 0, timeoutMs: 20_000, keep: false, env: { ...process.env, TMPDIR: scratch } });
  const byId = Object.fromEntries(run.report.scenarios.map((outcome) => [outcome.id, outcome]));
  for (const id of only) {
    expect([id, byId[id]?.mcp.errors, byId[id]?.mcp.samples.length, byId[id]?.mcp.reason]).toEqual([id, 0, 1, ""]);
    expect([id, byId[id]?.native.errors, byId[id]?.native.samples.length, byId[id]?.native.reason]).toEqual([id, 0, 1, ""]);
  }
  expect([byId["vm-linux-exec"]?.mcp.clientCalls, byId["vm-linux-exec"]?.native.clientCalls]).toEqual([1, 1]);
  expect(byId["vm-android-input"]?.mcp.clientCalls).toBe(3);
  expect(byId["vm-linux-stop"]?.native.extraCalls).toBe(1);
  expect(byId["vm-linux-stop"]?.native.preview).toContain("zatrzymano linux/");
  expect(byId["vm-windows-screenshot"]?.native.preview).toContain(String(SCREEN_WIDTH) + "x" + String(SCREEN_HEIGHT));
  expect(byId["fetch-local"]?.native.preview).toContain("Strona próbna pomiaru");
  expect(byId["fetch-local"]?.mcp.preview).toContain("Strona próbna pomiaru");
  expect(byId["search-web-fresh"]?.native.preview).toContain("Wynik 1 dla pomiar native 0");
  expect(byId["monitor-first-hit"]?.native.preview).toContain("tick");
  expect(readdirSync(scratch)).toEqual([]);
}, 60_000);
