// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { existsSync, mkdirSync, readFileSync } from "node:fs";
import { delimiter, join } from "node:path";
import { createFixture } from "./fixture.ts";
import type { Fixture } from "./fixture.ts";
import { startWebServer, VM_CLIENT_NAME, writeVmClient } from "./local.ts";
import type { WebServer } from "./local.ts";
import { McpSide } from "./mcp-side.ts";
import { runScenario, summarizeTools } from "./measure.ts";
import { NativeSide } from "./native-side.ts";
import { writeReport } from "./report.ts";
import { loadScenarioFile } from "./scenarios.ts";
import type { BenchReport, BenchSide, Measurement, Step } from "./types.ts";
import { benchVmBackends } from "./vm-backends.ts";

type SideChoice = "both" | "mcp" | "native";

interface BenchOptions {
  /** Katalog główny repozytorium: źródło serwera MCP i rejestru narzędzi natywnych. */
  root: string;
  scenarioFile: string;
  /** Katalog raportu; null pomija zapis plików. */
  outDir: string | null;
  nativeModule: string;
  mcpCommand: string[];
  sides: SideChoice;
  only: string[];
  repeat: number | null;
  warmup: number | null;
  timeoutMs: number;
  keep: boolean;
  /** Zapisuje w pliku JSON raportu pojedyncze pomiary. */
  samples?: boolean;
  env: Record<string, string | undefined>;
}

interface BenchRun {
  report: BenchReport;
  files: { json: string; markdown: string } | null;
  fixtureDir: string | null;
}

const DISABLED = "strona wyłączona parametrem --side";

function disabledSide(source: string): BenchSide {
  return {
    status: { available: false, reason: DISABLED, startupMs: null, tools: 0, source },
    has: () => false,
    measure: (_call: Step): Promise<Measurement> => Promise.reject(new Error(DISABLED)),
    close: () => Promise.resolve(),
  };
}

/** Identyfikator sesji Code CLI nadawany obu stronom: oddziela pomiar od agentów i maszyn sesji uruchamiającej. */
const BENCH_SESSION_ID = "bench000-0000-4000-8000-000000000000";
const CLIENT_LOG = "calls.log";

/** Środowisko strony pomiaru: własny katalog tymczasowy, zamiennik klienta maszyn na początku `PATH` (strona natywna: backendy pomiaru z tego katalogu), lokalny serwer stron. */
function sideEnvironment(options: BenchOptions, fixture: Fixture, side: string, web: WebServer | null): { env: Record<string, string | undefined>; bin: string; clientCalls: () => number } {
  const scratch = join(fixture.dir, side + "-tmp");
  mkdirSync(scratch);
  const bin = writeVmClient(join(fixture.dir, side + "-bin"));
  const log = join(bin, CLIENT_LOG);
  const env: Record<string, string | undefined> = {
    ...options.env,
    TMPDIR: scratch,
    PATH: bin + delimiter + (options.env["PATH"] ?? ""),
    DANACO_TOOLS_VM_CLIENT: VM_CLIENT_NAME,
    DANACO_CODE_CLI_SESSION_ID: BENCH_SESSION_ID,
    CLAUDE_CODE_SESSION_ID: BENCH_SESSION_ID,
  };
  if (web !== null) Object.assign(env, { DANACO_TOOLS_WEB_LOCAL_ALLOWED: "1", DANACO_TOOLS_WEB_SEARCH_URL: web.url + "/search" });
  return { env, bin, clientCalls: () => (existsSync(log) ? readFileSync(log, "utf8").split("\n").length - 1 : 0) };
}

/** Wykonuje pomiar: dane próbne w `$TMPDIR`, obie strony uruchomione raz, scenariusze kolejno, raport w `outDir`. */
async function runBench(options: BenchOptions): Promise<BenchRun> {
  const file = loadScenarioFile(options.scenarioFile);
  const scenarios = options.only.length === 0 ? file.scenarios : file.scenarios.filter((scenario) => options.only.includes(scenario.id));
  const fixture = createFixture(options.root, options.env["TMPDIR"]);
  const web = await startWebServer(options.env);
  const mcpLocal = sideEnvironment(options, fixture, "mcp", web);
  const nativeLocal = sideEnvironment(options, fixture, "native", web);
  const mcpEnv = { ...mcpLocal.env, DANACO_TOOLS_CORE_GROUPS: "0", DANACO_SESSION: fixture.mcpSession };
  const mcp = options.sides === "native" ? disabledSide(options.mcpCommand.join(" ")) : await McpSide.open({ command: options.mcpCommand, cwd: options.root, env: mcpEnv, timeoutMs: options.timeoutMs });
  const native =
    options.sides === "mcp"
      ? disabledSide(options.nativeModule)
      : await NativeSide.open({
          modulePath: options.nativeModule,
          sessionDir: fixture.nativeSession,
          cwd: fixture.values["fixture"] ?? fixture.dir,
          env: nativeLocal.env,
          timeoutMs: options.timeoutMs,
          services: { vm_backends: benchVmBackends(nativeLocal.bin) },
        });
  const settings = {
    repeat: options.repeat ?? file.defaults.repeat,
    warmup: options.warmup ?? file.defaults.warmup,
    values: { ...fixture.values, web: web?.url ?? null },
    clientCalls: { mcp: mcpLocal.clientCalls, native: nativeLocal.clientCalls },
  };
  const report: BenchReport = {
    generatedAt: new Date().toISOString(),
    root: options.root,
    scenarioFile: options.scenarioFile,
    runtime: "Bun " + Bun.version,
    mcp: mcp.status,
    native: native.status,
    scenarios: [],
    tools: [],
    remarks: file.remarks,
    outputRemarks: file.outputRemarks,
    unmeasured: file.unmeasured,
    notes: file.notes,
  };
  try {
    for (const scenario of scenarios) report.scenarios.push(await runScenario(scenario, mcp, native, settings));
  } finally {
    await mcp.close();
    await native.close();
    await web?.close();
    if (!options.keep) fixture.cleanup();
  }
  report.tools = summarizeTools(report.scenarios);
  const files = options.outDir === null ? null : writeReport(report, options.outDir, { fixtureDir: fixture.dir, samples: options.samples === true });
  return { report, files, fixtureDir: options.keep ? fixture.dir : null };
}

export { runBench };
export type { BenchOptions, BenchRun, SideChoice };
