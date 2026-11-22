// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { resolveCall } from "./scenarios.ts";
import type { BenchSide, Measurement, Sample, Scenario, ScenarioOutcome, SideCall, SideOutcome, Spread, Step, ToolOutcome } from "./types.ts";

const PREVIEW_CHARS = 160;
/** Ścieżka bezwzględna o co najmniej trzech członach: w podglądzie zostaje ostatni człon, aby długość katalogu nie wypierała treści. */
const LONG_PATH = /(?:\/[^\s/]+){3,}\/([^\s/]+)/g;
const PRECISION = 1000;
const WORK_ID = /\b(?:job|work)-\d+\b/;

interface RunSettings {
  repeat: number;
  warmup: number;
  values: Record<string, string | null>;
  /** Liczniki uruchomień klienta maszyn obu stron; brak oznacza pomiar bez zamiennika klienta. */
  clientCalls?: Record<string, () => number>;
}

function round(value: number): number {
  return Math.round(value * PRECISION) / PRECISION;
}

function median(values: number[]): number {
  const sorted = [...values].sort((left, right) => left - right);
  const middle = Math.floor(sorted.length / 2);
  const upper = sorted[middle] ?? 0;
  return sorted.length % 2 === 1 ? upper : (upper + (sorted[middle - 1] ?? upper)) / 2;
}

function spread(values: number[]): Spread | null {
  if (values.length === 0) return null;
  return { median: round(median(values)), min: round(Math.min(...values)), max: round(Math.max(...values)) };
}

function skipped(tool: string, reason: string): SideOutcome {
  return { available: false, reason, tool, samples: [], returnMs: null, deliveryMs: null, chars: null, textChars: null, fullChars: null, extraCalls: 0, clientCalls: null, errors: 0, preview: "" };
}

function summarize(tool: string, samples: Sample[], failures: string[], preview: string): SideOutcome {
  const full = samples.flatMap((sample) => (sample.fullChars === null ? [] : [sample.fullChars]));
  return {
    available: true,
    reason: failures[failures.length - 1] ?? "",
    tool,
    samples,
    returnMs: spread(samples.map((sample) => sample.returnMs)),
    deliveryMs: spread(samples.map((sample) => sample.deliveryMs)),
    chars: samples.length === 0 ? null : median(samples.map((sample) => sample.chars)),
    textChars: samples.length === 0 ? null : median(samples.map((sample) => sample.textChars)),
    fullChars: full.length === 0 ? null : median(full),
    extraCalls: samples.reduce((sum, sample) => sum + sample.extraCalls, 0),
    clientCalls: samples.length === 0 ? null : median(samples.map((sample) => sample.clientCalls)),
    errors: failures.length + samples.filter((sample) => sample.isError).length,
    preview: preview.replace(/\s+/g, " ").replace(LONG_PATH, "…/$1").slice(0, PREVIEW_CHARS),
  };
}

/** Powód pominięcia strony scenariusza albo null, gdy pomiar jest możliwy. */
function skipReason(side: BenchSide, call: SideCall | undefined, missing: string[]): string | null {
  if (call === undefined) return "scenariusz nie definiuje tej strony";
  if (!side.status.available) return side.status.reason;
  if (missing.length > 0) return "brak danych próbnych: " + missing.join(", ");
  if (!side.has(call.tool)) return "brak narzędzia " + call.tool;
  return null;
}

/** Wykonuje krok z bieżącymi wartościami symboli i zapisuje `{last}` (identyfikator zadania) oraz symbol z `capture`. */
async function runStep(side: BenchSide, step: Step, scope: Record<string, string | null>): Promise<Measurement> {
  const measured = await side.measure(resolveCall(step, scope).call);
  const id = measured.id ?? WORK_ID.exec(measured.text)?.[0];
  if (id !== undefined) scope["last"] = id;
  if (step.capture !== undefined) {
    const found = new RegExp(step.capture.pattern).exec(measured.text);
    if (found === null) throw new Error("capture " + step.capture.name + ": brak dopasowania w wyniku " + step.tool + ": " + measured.text.slice(0, PREVIEW_CHARS));
    scope[step.capture.name] = found[1] ?? found[0];
  }
  return measured;
}

/** Jeden pomiar scenariusza: kroki `setup` poza pomiarem, wywołanie główne i kroki `follow` liczone łącznie. */
async function measureTurn(side: BenchSide, declared: SideCall, scope: Record<string, string | null>, counter: () => number): Promise<Measurement & { clientCalls: number }> {
  for (const step of declared.setup ?? []) {
    const prepared = await runStep(side, step, scope);
    if (prepared.isError) throw new Error("przygotowanie " + step.tool + ": " + prepared.text.slice(0, PREVIEW_CHARS));
  }
  const before = counter();
  const total = await runStep(side, declared, scope);
  for (const step of declared.follow ?? []) {
    const next = await runStep(side, step, scope);
    total.deliveryMs += next.deliveryMs;
    total.chars += next.chars;
    total.textChars += next.textChars;
    total.fullChars = next.fullChars;
    total.extraCalls += 1 + next.extraCalls;
    total.isError = total.isError || next.isError;
    total.text = next.text;
  }
  return { ...total, clientCalls: counter() - before };
}

async function measureSide(side: BenchSide, declared: SideCall | undefined, settings: RunSettings, label = ""): Promise<SideOutcome> {
  const values = { ...settings.values, side: label };
  const resolved = declared === undefined ? undefined : resolveCall(declared, values);
  const reason = skipReason(side, resolved?.call, resolved?.missing ?? []);
  if (declared === undefined || reason !== null) return skipped(declared?.tool ?? "", reason ?? "");
  const samples: Sample[] = [];
  const failures: string[] = [];
  let preview = "";
  const counter = settings.clientCalls?.[label] ?? ((): number => 0);
  for (let turn = 0; turn < settings.warmup + settings.repeat; turn += 1) {
    try {
      const { text, id: _id, ...sample } = await measureTurn(side, declared, { ...values, n: String(turn) }, counter);
      if (turn < settings.warmup) continue;
      samples.push({ ...sample, returnMs: round(sample.returnMs), deliveryMs: round(sample.deliveryMs) });
      preview = text;
    } catch (error) {
      failures.push(error instanceof Error ? error.message : String(error));
    }
  }
  return summarize(declared.tool, samples, failures, preview);
}

function ratio(numerator: number | null | undefined, denominator: number | null | undefined): number | null {
  if (numerator === null || numerator === undefined || denominator === null || denominator === undefined || denominator <= 0) return null;
  return round(numerator / denominator);
}

/** Mierzy scenariusz po obu stronach kolejno i wylicza ilorazy czasu doręczenia oraz liczby znaków. */
async function runScenario(scenario: Scenario, mcp: BenchSide, native: BenchSide, settings: RunSettings): Promise<ScenarioOutcome> {
  const repeat = scenario.repeat ?? settings.repeat;
  const mcpOutcome = await measureSide(mcp, scenario.mcp, { ...settings, repeat }, "mcp");
  const nativeOutcome = await measureSide(native, scenario.native, { ...settings, repeat }, "native");
  return {
    id: scenario.id,
    title: scenario.title,
    repeat,
    mcp: mcpOutcome,
    native: nativeOutcome,
    deliverySpeedup: ratio(mcpOutcome.deliveryMs?.median, nativeOutcome.deliveryMs?.median),
    charsRatio: ratio(mcpOutcome.chars, nativeOutcome.chars),
  };
}

function mean(values: Array<number | null | undefined>): number | null {
  const present = values.filter((value): value is number => typeof value === "number");
  return present.length === 0 ? null : round(present.reduce((sum, value) => sum + value, 0) / present.length);
}

function geometricMean(values: Array<number | null>): number | null {
  const present = values.filter((value): value is number => value !== null && value > 0);
  return present.length === 0 ? null : round(Math.exp(present.reduce((sum, value) => sum + Math.log(value), 0) / present.length));
}

/** Zestawia scenariusze zmierzone po obu stronach według narzędzia natywnego; ilorazy to średnie geometryczne scenariuszy. */
function summarizeTools(outcomes: ScenarioOutcome[]): ToolOutcome[] {
  const groups = new Map<string, ScenarioOutcome[]>();
  for (const outcome of outcomes) {
    if (outcome.mcp.samples.length === 0 || outcome.native.samples.length === 0) continue;
    groups.set(outcome.native.tool, [...(groups.get(outcome.native.tool) ?? []), outcome]);
  }
  return [...groups.entries()]
    .sort(([left], [right]) => left.localeCompare(right))
    .map(([tool, list]) => ({
      tool,
      mcpTool: list[0]?.mcp.tool ?? tool,
      scenarios: list.map((outcome) => outcome.id),
      mcpReturnMs: mean(list.map((outcome) => outcome.mcp.returnMs?.median)),
      mcpDeliveryMs: mean(list.map((outcome) => outcome.mcp.deliveryMs?.median)),
      mcpChars: mean(list.map((outcome) => outcome.mcp.chars)),
      nativeReturnMs: mean(list.map((outcome) => outcome.native.returnMs?.median)),
      nativeDeliveryMs: mean(list.map((outcome) => outcome.native.deliveryMs?.median)),
      nativeChars: mean(list.map((outcome) => outcome.native.chars)),
      deliverySpeedup: geometricMean(list.map((outcome) => outcome.deliverySpeedup)),
      charsRatio: geometricMean(list.map((outcome) => outcome.charsRatio)),
      errors: list.reduce((sum, outcome) => sum + outcome.mcp.errors + outcome.native.errors, 0),
    }));
}

export { runScenario, measureSide, summarizeTools, median, spread, ratio };
export type { RunSettings };
