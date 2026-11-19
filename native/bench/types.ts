// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

interface SideCall {
  tool: string;
  arguments: Record<string, unknown>;
}

interface Scenario {
  id: string;
  title: string;
  mcp?: SideCall;
  native?: SideCall;
  repeat?: number;
}

interface ScenarioFile {
  version: 1;
  defaults: { repeat: number; warmup: number };
  scenarios: Scenario[];
}

/** Pojedynczy pomiar: czasy w milisekundach, rozmiary w znakach; `chars` to wszystko, co trafia do kontekstu. */
interface Sample {
  returnMs: number;
  deliveryMs: number;
  chars: number;
  textChars: number;
  fullChars: number | null;
  extraCalls: number;
  isError: boolean;
}

interface Spread {
  median: number;
  min: number;
  max: number;
}

interface SideOutcome {
  available: boolean;
  reason: string;
  tool: string;
  samples: Sample[];
  returnMs: Spread | null;
  deliveryMs: Spread | null;
  chars: number | null;
  textChars: number | null;
  fullChars: number | null;
  extraCalls: number;
  errors: number;
  preview: string;
}

interface ScenarioOutcome {
  id: string;
  title: string;
  repeat: number;
  mcp: SideOutcome;
  native: SideOutcome;
  deliverySpeedup: number | null;
  charsRatio: number | null;
}

interface SideStatus {
  available: boolean;
  reason: string;
  startupMs: number | null;
  tools: number;
  source: string;
}

interface BenchReport {
  generatedAt: string;
  root: string;
  scenarioFile: string;
  runtime: string;
  mcp: SideStatus;
  native: SideStatus;
  scenarios: ScenarioOutcome[];
}

interface BenchSide {
  status: SideStatus;
  has(tool: string): boolean;
  measure(call: SideCall): Promise<Sample & { text: string }>;
  close(): Promise<void>;
}

export type { SideCall, Scenario, ScenarioFile, Sample, Spread, SideOutcome, ScenarioOutcome, SideStatus, BenchReport, BenchSide };
