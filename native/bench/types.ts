// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

/** Fragment wyniku kroku zapisywany jako symbol zastępczy. */
interface Capture {
  name: string;
  pattern: string;
}

interface Step {
  tool: string;
  arguments: Record<string, unknown>;
  capture?: Capture;
  /** Krok nie czeka na wynik zadania w tle. */
  detach?: boolean;
  /** Strona natywna dolicza pierwsze zdarzenie stanu. */
  awaitStatus?: boolean;
}

/** Wywołanie mierzone: `setup` poza pomiarem, `follow` liczone łącznie. */
interface SideCall extends Step {
  setup?: Step[];
  follow?: Step[];
}

interface Unmeasured {
  tools: string[];
  reason: string;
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
  remarks: Record<string, string>;
  outputRemarks: Record<string, string>;
  unmeasured: Unmeasured[];
  notes: string[];
}

/** Pomiar: czasy w ms, rozmiary w znakach; `clientCalls` to uruchomienia klienta maszyn. */
interface Sample {
  returnMs: number;
  deliveryMs: number;
  chars: number;
  textChars: number;
  fullChars: number | null;
  extraCalls: number;
  clientCalls: number;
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
  clientCalls: number | null;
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

/** Zestawienie narzędzia: średnie median i średnie geometryczne ilorazów. */
interface ToolOutcome {
  tool: string;
  mcpTool: string;
  scenarios: string[];
  mcpReturnMs: number | null;
  mcpDeliveryMs: number | null;
  mcpChars: number | null;
  nativeReturnMs: number | null;
  nativeDeliveryMs: number | null;
  nativeChars: number | null;
  deliverySpeedup: number | null;
  charsRatio: number | null;
  errors: number;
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
  tools: ToolOutcome[];
  remarks: Record<string, string>;
  outputRemarks?: Record<string, string>;
  unmeasured: Unmeasured[];
  notes: string[];
}

/** Wynik wywołania strony z treścią i identyfikatorem zadania w tle. */
type Measurement = Omit<Sample, "clientCalls"> & { text: string; id?: string };

interface BenchSide {
  status: SideStatus;
  has(tool: string): boolean;
  measure(call: Step): Promise<Measurement>;
  close(): Promise<void>;
}

export type { Capture, Step, Unmeasured, ToolOutcome, Measurement, SideCall, Scenario, ScenarioFile, Sample, Spread, SideOutcome, ScenarioOutcome, SideStatus, BenchReport, BenchSide };
