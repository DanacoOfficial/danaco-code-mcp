// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { resolveCall } from "./scenarios.ts";
import type { BenchSide, Sample, Scenario, ScenarioOutcome, SideCall, SideOutcome, Spread } from "./types.ts";

const PREVIEW_CHARS = 160;
const PRECISION = 1000;

interface RunSettings {
  repeat: number;
  warmup: number;
  values: Record<string, string | null>;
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
  return { available: false, reason, tool, samples: [], returnMs: null, deliveryMs: null, chars: null, textChars: null, fullChars: null, extraCalls: 0, errors: 0, preview: "" };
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
    errors: failures.length + samples.filter((sample) => sample.isError).length,
    preview: preview.replace(/\s+/g, " ").slice(0, PREVIEW_CHARS),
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

async function measureSide(side: BenchSide, declared: SideCall | undefined, settings: RunSettings): Promise<SideOutcome> {
  const resolved = declared === undefined ? undefined : resolveCall(declared, settings.values);
  const reason = skipReason(side, resolved?.call, resolved?.missing ?? []);
  if (resolved === undefined || reason !== null) return skipped(declared?.tool ?? "", reason ?? "");
  const samples: Sample[] = [];
  const failures: string[] = [];
  let preview = "";
  for (let turn = 0; turn < settings.warmup + settings.repeat; turn += 1) {
    try {
      const { text, ...sample } = await side.measure(resolved.call);
      if (turn < settings.warmup) continue;
      samples.push({ ...sample, returnMs: round(sample.returnMs), deliveryMs: round(sample.deliveryMs) });
      preview = text;
    } catch (error) {
      failures.push(error instanceof Error ? error.message : String(error));
    }
  }
  return summarize(resolved.call.tool, samples, failures, preview);
}

function ratio(numerator: number | null | undefined, denominator: number | null | undefined): number | null {
  if (numerator === null || numerator === undefined || denominator === null || denominator === undefined || denominator <= 0) return null;
  return round(numerator / denominator);
}

/** Mierzy scenariusz po obu stronach kolejno i wylicza ilorazy czasu doręczenia oraz liczby znaków. */
async function runScenario(scenario: Scenario, mcp: BenchSide, native: BenchSide, settings: RunSettings): Promise<ScenarioOutcome> {
  const repeat = scenario.repeat ?? settings.repeat;
  const mcpOutcome = await measureSide(mcp, scenario.mcp, { ...settings, repeat });
  const nativeOutcome = await measureSide(native, scenario.native, { ...settings, repeat });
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

export { runScenario, measureSide, median, spread, ratio };
export type { RunSettings };
