#!/usr/bin/env bun
// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { join, resolve } from "node:path";
import { runBench } from "./bench.ts";
import type { BenchOptions, SideChoice } from "./bench.ts";
import { ScenarioError } from "./scenarios.ts";
import type { ScenarioOutcome } from "./types.ts";

const USAGE = [
  "Użycie: bun native/bench/run.ts [opcje]",
  "  --scenarios <plik>       plik scenariuszy JSON (domyślnie native/bench/scenarios.json)",
  "  --only <id,id>           tylko wskazane scenariusze",
  "  --side both|mcp|native   mierzone strony (domyślnie both)",
  "  --repeat <n>             liczba pomiarów scenariusza (domyślnie z pliku)",
  "  --warmup <n>             liczba wywołań rozgrzewających (domyślnie z pliku)",
  "  --timeout-ms <n>         limit jednego wywołania (domyślnie 30000)",
  "  --native-module <plik>   moduł z definicjami narzędzi (domyślnie native/index.ts)",
  "  --mcp-command <polecenie> polecenie serwera MCP (domyślnie python3 build/danaco_mcp.py)",
  "  --out <katalog>          katalog raportu (domyślnie native/bench/reports)",
  "  --keep                   zachowuje dane próbne i katalogi sesji pomiaru",
  "  --samples                zapisuje w pliku JSON pojedyncze pomiary (domyślnie mediany, minima i maksima)",
].join("\n");

const SIDES: readonly string[] = ["both", "mcp", "native"];
const DEFAULT_TIMEOUT_MS = 30_000;

class UsageError extends Error {}

function integer(value: string | undefined, flag: string, minimum: number): number {
  const parsed = Number(value);
  if (value === undefined || !Number.isInteger(parsed) || parsed < minimum) throw new UsageError(flag + ": wymagana liczba całkowita od " + String(minimum));
  return parsed;
}

function text(value: string | undefined, flag: string): string {
  if (value === undefined || value === "") throw new UsageError(flag + ": brak wartości");
  return value;
}

function defaults(root: string): BenchOptions {
  return {
    root,
    scenarioFile: join(root, "native", "bench", "scenarios.json"),
    outDir: join(root, "native", "bench", "reports"),
    nativeModule: join(root, "native", "index.ts"),
    mcpCommand: ["python3", join(root, "build", "danaco_mcp.py")],
    sides: "both",
    only: [],
    repeat: null,
    warmup: null,
    timeoutMs: DEFAULT_TIMEOUT_MS,
    keep: false,
    env: process.env,
  };
}

type Setter = (options: BenchOptions, value: string | undefined, flag: string) => void;

const VALUE_FLAGS: Record<string, Setter> = {
  "--scenarios": (options, value, flag) => void (options.scenarioFile = resolve(text(value, flag))),
  "--only": (options, value, flag) => void (options.only = text(value, flag).split(",").filter((item) => item !== "")),
  "--repeat": (options, value, flag) => void (options.repeat = integer(value, flag, 1)),
  "--warmup": (options, value, flag) => void (options.warmup = integer(value, flag, 0)),
  "--timeout-ms": (options, value, flag) => void (options.timeoutMs = integer(value, flag, 1)),
  "--native-module": (options, value, flag) => void (options.nativeModule = resolve(text(value, flag))),
  "--mcp-command": (options, value, flag) => void (options.mcpCommand = text(value, flag).split(/\s+/)),
  "--out": (options, value, flag) => void (options.outDir = resolve(text(value, flag))),
  "--side": (options, value, flag) => {
    if (value === undefined || !SIDES.includes(value)) throw new UsageError(flag + ": dozwolone both, mcp, native");
    options.sides = value as SideChoice;
  },
};

function parseArguments(argv: string[], root: string): BenchOptions {
  const options = defaults(root);
  for (let index = 0; index < argv.length; index += 1) {
    const flag = argv[index] ?? "";
    const setter = VALUE_FLAGS[flag];
    if (flag === "--keep") options.keep = true;
    else if (flag === "--samples") options.samples = true;
    else if (setter === undefined) throw new UsageError("nieznana opcja " + flag);
    else setter(options, argv[(index += 1)], flag);
  }
  return options;
}

function summaryLine(outcome: ScenarioOutcome): string {
  const side = (label: string, median: number | undefined, chars: number | null, reason: string): string =>
    median === undefined ? label + " — (" + reason + ")" : label + " " + median.toFixed(2) + " ms, " + String(chars) + " zn.";
  return [outcome.id, side("MCP", outcome.mcp.deliveryMs?.median, outcome.mcp.chars, outcome.mcp.reason), side("natywne", outcome.native.deliveryMs?.median, outcome.native.chars, outcome.native.reason)].join(" | ");
}

async function main(argv: string[]): Promise<number> {
  if (argv.includes("--help")) {
    process.stdout.write(USAGE + "\n");
    return 0;
  }
  try {
    const run = await runBench(parseArguments(argv, resolve(import.meta.dir, "..", "..")));
    const lines = run.report.scenarios.map(summaryLine);
    if (run.files !== null) lines.push("raport: " + run.files.markdown, "dane: " + run.files.json);
    if (run.fixtureDir !== null) lines.push("dane próbne: " + run.fixtureDir);
    process.stdout.write(lines.join("\n") + "\n");
    const measured = run.report.scenarios.some((outcome) => outcome.mcp.samples.length + outcome.native.samples.length > 0);
    return measured ? 0 : 1;
  } catch (error) {
    if (!(error instanceof UsageError) && !(error instanceof ScenarioError)) throw error;
    process.stderr.write(error.message + "\n" + USAGE + "\n");
    return 2;
  }
}

if (import.meta.main) process.exit(await main(process.argv.slice(2)));

export { main, parseArguments, UsageError };
