// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { createFixture } from "./fixture.ts";
import { McpSide } from "./mcp-side.ts";
import { runScenario, summarizeTools } from "./measure.ts";
import { NativeSide } from "./native-side.ts";
import { writeReport } from "./report.ts";
import { loadScenarioFile } from "./scenarios.ts";
import type { BenchReport, BenchSide, Measurement, Step } from "./types.ts";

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

/** Wykonuje pomiar: dane próbne w `$TMPDIR`, obie strony uruchomione raz, scenariusze kolejno, raport w `outDir`. */
async function runBench(options: BenchOptions): Promise<BenchRun> {
  const file = loadScenarioFile(options.scenarioFile);
  const scenarios = options.only.length === 0 ? file.scenarios : file.scenarios.filter((scenario) => options.only.includes(scenario.id));
  const fixture = createFixture(options.root, options.env["TMPDIR"]);
  const mcpEnv = { ...options.env, DANACO_TOOLS_CORE_GROUPS: "0", DANACO_SESSION: fixture.mcpSession };
  const mcp = options.sides === "native" ? disabledSide(options.mcpCommand.join(" ")) : await McpSide.open({ command: options.mcpCommand, cwd: options.root, env: mcpEnv, timeoutMs: options.timeoutMs });
  const native =
    options.sides === "mcp"
      ? disabledSide(options.nativeModule)
      : await NativeSide.open({ modulePath: options.nativeModule, sessionDir: fixture.nativeSession, cwd: fixture.values["fixture"] ?? fixture.dir, env: options.env, timeoutMs: options.timeoutMs });
  const settings = { repeat: options.repeat ?? file.defaults.repeat, warmup: options.warmup ?? file.defaults.warmup, values: fixture.values };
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
    unmeasured: file.unmeasured,
    notes: file.notes,
  };
  try {
    for (const scenario of scenarios) report.scenarios.push(await runScenario(scenario, mcp, native, settings));
  } finally {
    await mcp.close();
    await native.close();
    if (!options.keep) fixture.cleanup();
  }
  report.tools = summarizeTools(report.scenarios);
  const files = options.outDir === null ? null : writeReport(report, options.outDir);
  return { report, files, fixtureDir: options.keep ? fixture.dir : null };
}

export { runBench };
export type { BenchOptions, BenchRun, SideChoice };
