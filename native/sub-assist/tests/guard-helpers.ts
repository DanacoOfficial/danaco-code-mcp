// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { readFileSync, rmSync } from "node:fs";
import { join } from "node:path";
import { Executor, SessionStore, ToolRegistry, defineTool, systemClock } from "../../core/index.ts";
import type { DeliveryEvent, EnvSource, ResultEvent, SideEffects, ToolDefinition } from "../../core/index.ts";
import { MemoryChannel, temporarySession } from "../../core/testing.ts";
import { AREA, GUARD_RULES, MainSessionSimulator, createWiring, tools } from "../index.ts";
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
];

function recordingTool(name: string, sideEffects: SideEffects, calls: ToolCallRecord[]): ToolDefinition {
  return defineTool<Record<string, unknown>>({
    name,
    description: "Zaślepka narzędzia " + name + ".",
    sideEffects,
    inputSchema: { type: "object", properties: { action: { type: "string", description: "Polecenie. Domyślnie brak." }, target: { type: "string", description: "Cel. Domyślnie brak." }, plan_id: { type: "string", description: "Plan z podglądu. Domyślnie brak." } }, additionalProperties: false },
    run: async (input) => {
      calls.push({ name, input: { ...input } });
      if (input["target"] === "podglad") return { text: "PODGLĄD plan-7: cofnięcie write, plików 1\nWykonanie: " + name + " z plan_id=plan-7" };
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
}

interface GuardFixture {
  sessionDir: string;
  executor: Executor;
  channel: MemoryChannel;
  sim: MainSessionSimulator;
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
  const env: EnvSource = { PATH: process.env["PATH"], HOME: process.env["HOME"], ...options.env, DANACO_SESSION: sessionDir };
  const calls: ToolCallRecord[] = [];
  const definitions = STUBS.map(([name, sideEffects]) => recordingTool(name, sideEffects, calls));
  const registry = new ToolRegistry();
  registry.registerAll(AREA, tools);
  registry.registerAll("files", definitions);
  const sim = new MainSessionSimulator(systemClock);
  const model = new RoutedModel();
  const window: WindowEvent[] = [];
  const channel = new MemoryChannel();
  const leaked: DeliveryEvent[] = [];
  const slot: { executor?: Executor } = {};
  const wiring = createWiring({
    env,
    session: new SessionStore(env),
    submit: (tool, input) => (slot.executor as Executor).submit(tool, input),
    definitions,
    model,
    mainContext: { snapshot: () => MAIN_CONTEXT },
    window: { push: (event) => void window.push(event) },
    rules: GUARD_RULES,
    ...(options.queue === undefined ? {} : { queue: options.queue }),
    ...(options.connected === false ? {} : { stream: sim, control: sim }),
  });
  const deliver = (event: DeliveryEvent): void => {
    if (!wiring.deliver(event)) leaked.push(event);
    channel.deliver(event);
  };
  const executor = new Executor({ registry, env, cwd: sessionDir, channel: { deliver }, services: { ...wiring.services, ...(options.extra ?? {}) } });
  slot.executor = executor;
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
    wiring,
    model,
    window,
    calls,
    leaked,
    operator: (assistant, input = {}) => result(wiring.gate.submit((tool, value) => executor.submit(tool, value), input, assistant)),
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
      wiring.stop();
      await executor.shutdown();
      if (!keep) rmSync(sessionDir, { recursive: true, force: true });
    },
  };
}

const MODELS = { subprom: "claude-haiku-5-5", subcor: "claude-fable-5-2", subver: "claude-opus-5-5" } as const;

export { MODELS, VERDICT_OK, RoutedModel, deferred, guardFixture, jsonLines, tick, verdict };
export type { GuardFixture, GuardFixtureOptions, ToolCallRecord };
