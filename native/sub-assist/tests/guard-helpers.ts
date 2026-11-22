// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { readFileSync, rmSync } from "node:fs";
import { join } from "node:path";
import { Executor, SessionStore, ToolRegistry, defineTool, systemClock } from "../../core/index.ts";
import type { Clock, DeliveryEvent, EnvSource, ResultEvent, SideEffects, ToolDefinition } from "../../core/index.ts";
import { MemoryChannel, temporarySession } from "../../core/testing.ts";
import { AREA, GUARD_RULES, MainSessionSimulator, ScheduleSimulator, createWiring, tools } from "../index.ts";
import type { AssistantId, AssistantModel, GuardState, LedgerState, ModelReply, ModelRequest, PromptQueuePort, Wiring, WindowEvent } from "../index.ts";
import { MAIN_CONTEXT } from "./helpers.ts";

type Step = string | Partial<ModelReply> | Error | ((request: ModelRequest) => Partial<ModelReply> | Promise<Partial<ModelReply>>);

/** Zaślepka klienta modelu wspólna dla trzech asystentów: osobny scenariusz dla każdego modelu, zapis wszystkich żądań. */
class RoutedModel implements AssistantModel {
  readonly requests: ModelRequest[] = [];
  readonly #steps = new Map<string, Step[]>();

  script(model: string, ...steps: Step[]): this {
    this.#steps.set(model, [...(this.#steps.get(model) ?? []), ...steps]);
    return this;
  }

  of(model: string): ModelRequest[] {
    return this.requests.filter((request) => request.model === model);
  }

  async stream(request: ModelRequest, onChunk: (text: string) => void): Promise<ModelReply> {
    this.requests.push(structuredClone(request));
    const step = this.#steps.get(request.model)?.shift();
    if (step === undefined) throw new Error("brak odpowiedzi w scenariuszu modelu " + request.model);
    if (step instanceof Error) throw step;
    const produced = typeof step === "function" ? await step(request) : typeof step === "string" ? { text: step } : step;
    const text = produced.text ?? "";
    if (text !== "") onChunk(text);
    return { text, tool_calls: produced.tool_calls ?? [], model: produced.model ?? request.model };
  }
}

interface ToolCallRecord {
  name: string;
  input: Record<string, unknown>;
}

const STUBS: ReadonlyArray<[string, SideEffects]> = [
  ["Read", "read"],
  ["GitStatus", "read"],
  ["TaskList", "read"],
  ["Undo", "write"],
  ["GitCheckpoint", "write"],
  ["TaskUpdate", "write"],
  ["Work", "exec"],
  ["PromptQuery", "write"],
  ["TestRun", "exec"],
  ["Write", "write"],
  ["Edit", "write"],
  ["Bash", "exec"],
  ["AgentStart", "exec"],
  ["TaskDispatch", "exec"],
  ["Fetch", "network"],
  ["GitDiff", "read"],
  ["EvidenceVerify", "read"],
  ["TestGate", "exec"],
  ["CodeAnalyze", "read"],
  ["GitReview", "read"],
  ["SessionAudit", "read"],
];

const TEXT_FIELD = (description: string): { type: "string"; description: string } => ({ type: "string", description: description + " Domyślnie brak." });
const STUB_PROPERTIES = {
  action: TEXT_FIELD("Polecenie."),
  target: TEXT_FIELD("Cel."),
  plan_id: TEXT_FIELD("Plan z podglądu."),
  operation_id: TEXT_FIELD("Operacja dziennika zmian."),
  checkpoint_id: TEXT_FIELD("Punkt kontrolny."),
  file_path: TEXT_FIELD("Plik."),
  since: TEXT_FIELD("Początek zakresu."),
  label: TEXT_FIELD("Etykieta."),
};

function recordingTool(name: string, sideEffects: SideEffects, calls: ToolCallRecord[]): ToolDefinition {
  return defineTool<Record<string, unknown>>({
    name,
    description: "Zaślepka narzędzia " + name + ".",
    sideEffects,
    inputSchema: { type: "object", properties: STUB_PROPERTIES, additionalProperties: false },
    run: async (input) => {
      calls.push({ name, input: { ...input } });
      if (input["target"] === "podglad") return { text: "PODGLĄD plan-7: cofnięcie write, plików 1\nWykonanie: " + name + " z plan_id=plan-7" };
      if (name === "GitCheckpoint" && input["action"] === "create") return { text: "cp-" + (calls.length + 10) + " a1b2c3d " + String(input["label"] ?? "") };
      if (input["target"] === "konflikt") return { text: "PODGLĄD plan-8: cofnięcie write, plików 1\nKonflikt wstrzymuje cofnięcie; wykonanie wymaga force=true w podglądzie." };
      return { text: name + " wykonano", isError: input["target"] === "awaria" || input["plan_id"] === "plan-9" };
    },
  });
}

const VERDICT_OK = '<werdykt>{"status":"ok","summary":"zgodne"}</werdykt>';

function verdict(body: Record<string, unknown>, remarks = ""): string {
  return (remarks === "" ? "" : remarks + "\n") + "<werdykt>" + JSON.stringify(body) + "</werdykt>";
}

/** Obietnica z funkcją spełnienia; służy do wstrzymania odpowiedzi modelu w teście. */
function deferred<T>(): { promise: Promise<T>; resolve(value: T): void } {
  let resolve: (value: T) => void = () => undefined;
  const promise = new Promise<T>((done) => (resolve = done));
  return { promise, resolve };
}

function tick(): Promise<void> {
  return new Promise((done) => setImmediate(done));
}

interface GuardFixtureOptions {
  env?: EnvSource;
  sessionDir?: string;
  queue?: PromptQueuePort;
  /** `false` pomija strumień i sterowanie: asystenci nadzorujący działają wyłącznie na żądanie. */
  connected?: boolean;
  /** Interfejsy podstawiane w miejsce złożonych przez `createWiring`. */
  extra?: Record<string, unknown>;
  /** Zegar połączeń asystentów i symulatorów; domyślnie zegar systemowy. */
  clock?: Clock;
  /** `true` podłącza nowy symulator harmonogramu odmierzany zegarem `clock`; obiekt podłącza harmonogram istniejący. */
  schedule?: boolean | ScheduleSimulator;
}

interface GuardFixture {
  sessionDir: string;
  executor: Executor;
  channel: MemoryChannel;
  sim: MainSessionSimulator;
  schedule: ScheduleSimulator;
  wiring: Wiring;
  model: RoutedModel;
  window: WindowEvent[];
  calls: ToolCallRecord[];
  /** Zdarzenia, których połączenia asystentów nie przejęły: trafiłyby do agenta głównego. */
  leaked: DeliveryEvent[];
  operator(assistant: AssistantId, input?: Record<string, unknown>): Promise<ResultEvent>;
  agent(tool: string, input?: Record<string, unknown>): Promise<ResultEvent>;
  state(assistant: "subcor" | "subver"): GuardState;
  ledger(): LedgerState;
  audit(): Array<Record<string, unknown>>;
  /** Czeka, aż oba sterowniki zakończą oceny i interwencje. */
  idle(): Promise<void>;
  close(keep?: boolean): Promise<void>;
}

function jsonLines(path: string): Array<Record<string, unknown>> {
  return readFileSync(path, "utf8")
    .split("\n")
    .filter((line) => line !== "")
    .map((line) => JSON.parse(line) as Record<string, unknown>);
}

/** Składa trzy narzędzia na prawdziwym wykonawcy rdzenia z symulatorem sesji głównej i zaślepkami narzędzi rejestru. */
function guardFixture(options: GuardFixtureOptions = {}): GuardFixture {
  const sessionDir = options.sessionDir ?? temporarySession("danaco-sub-assist-guard-");
  const env: EnvSource = { PATH: process.env["PATH"], HOME: process.env["HOME"], DANACO_TOOLS_SUB_ASSIST_GUARD_RETRY_DELAY_MS: "1", ...options.env, DANACO_SESSION: sessionDir };
  const clock = options.clock ?? systemClock;
  const schedule = typeof options.schedule === "object" ? options.schedule : new ScheduleSimulator(clock);
  const calls: ToolCallRecord[] = [];
  const definitions = STUBS.map(([name, sideEffects]) => recordingTool(name, sideEffects, calls));
  const registry = new ToolRegistry();
  registry.registerAll(AREA, tools);
  registry.registerAll("files", definitions);
  const sim = new MainSessionSimulator(clock);
  const model = new RoutedModel();
  const window: WindowEvent[] = [];
  const channel = new MemoryChannel();
  const leaked: DeliveryEvent[] = [];
  const slot: { executor?: Executor } = {};
  const wiring = createWiring({
    env,
    session: new SessionStore(env),
    submit: (tool, input, role) => (slot.executor as Executor).submit(tool, input, role),
    definitions,
    model,
    mainContext: { snapshot: () => MAIN_CONTEXT },
    window: { push: (event) => void window.push(event) },
    rules: GUARD_RULES,
    clock,
    ...(options.schedule === undefined || options.schedule === false ? {} : { schedule }),
    ...(options.queue === undefined ? {} : { queue: options.queue }),
    ...(options.connected === false ? {} : { stream: sim, control: sim }),
  });
  const deliver = (event: DeliveryEvent): void => {
    if (!wiring.deliver(event)) leaked.push(event);
    channel.deliver(event);
  };
  const executor = new Executor({ registry, env, cwd: sessionDir, channel: { deliver }, services: { ...wiring.services, ...(options.extra ?? {}) } });
  slot.executor = executor;
  schedule.fire = (name) => void wiring.fire(name);
  wiring.start();
  const result = async (receipt: { accepted: boolean; id: string | null; text: string }): Promise<ResultEvent> => {
    if (!receipt.accepted) throw new Error(receipt.text);
    return channel.result(receipt.id);
  };
  return {
    sessionDir,
    executor,
    channel,
    sim,
    schedule,
    wiring,
    model,
    window,
    calls,
    leaked,
    operator: (assistant, input = {}) => result(wiring.gate.submit((tool, value, role) => executor.submit(tool, value, role), input, assistant)),
    agent: (tool, input = {}) => result(executor.submit(tool, input)),
    state: (assistant) => JSON.parse(readFileSync(join(sessionDir, "native", AREA, assistant, "state.json"), "utf8")) as GuardState,
    ledger: () => JSON.parse(readFileSync(join(sessionDir, "native", AREA, "ledger", "ledger.json"), "utf8")) as LedgerState,
    audit: () => jsonLines(join(sessionDir, "native", "audit.jsonl")),
    async idle() {
      for (let round = 0; round < 3; round += 1) {
        await wiring.guardians.subcor?.settled();
        await wiring.guardians.subver?.settled();
        await tick();
      }
    },
    async close(keep = false) {
      await wiring.stop();
      await executor.shutdown();
      if (!keep) rmSync(sessionDir, { recursive: true, force: true });
    },
  };
}

const MODELS = { subprom: "claude-haiku-5-5", subcor: "claude-fable-5-2", subver: "claude-opus-5-5" } as const;

export { MODELS, VERDICT_OK, RoutedModel, deferred, guardFixture, jsonLines, tick, verdict };
export type { GuardFixture, GuardFixtureOptions, ToolCallRecord };
