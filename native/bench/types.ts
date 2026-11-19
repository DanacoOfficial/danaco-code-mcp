// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

/** Zapis fragmentu wyniku kroku pod nazwą symbolu zastępczego; pierwsza grupa wzorca albo całe dopasowanie. */
interface Capture {
  name: string;
  pattern: string;
}

interface Step {
  tool: string;
  arguments: Record<string, unknown>;
  capture?: Capture;
  /** Krok nie czeka na wynik zadania w tle; dalsze kroki działają na zadaniu jeszcze pracującym. */
  detach?: boolean;
}

/** Wywołanie mierzone; `setup` działa przed pomiarem i nie jest liczone, `follow` to dalsze kroki liczone łącznie. */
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
  /** Przyczyna wyniku poniżej dwukrotnego przyspieszenia, według nazwy narzędzia natywnego. */
  remarks: Record<string, string>;
  unmeasured: Unmeasured[];
  /** Uwagi do pomiaru przenoszone do raportu bez zmian. */
  notes: string[];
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

/** Zestawienie scenariuszy jednego narzędzia: średnie median oraz średnie geometryczne ilorazów. */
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
  unmeasured: Unmeasured[];
  notes: string[];
}

/** Wynik jednego wywołania strony: pomiar, treść oraz identyfikator zadania w tle, gdy strona go nadała. */
type Measurement = Sample & { text: string; id?: string };

interface BenchSide {
  status: SideStatus;
  has(tool: string): boolean;
  measure(call: Step): Promise<Measurement>;
  close(): Promise<void>;
}

export type { Capture, Step, Unmeasured, ToolOutcome, Measurement, SideCall, Scenario, ScenarioFile, Sample, Spread, SideOutcome, ScenarioOutcome, SideStatus, BenchReport, BenchSide };
