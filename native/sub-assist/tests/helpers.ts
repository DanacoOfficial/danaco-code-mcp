// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { readFileSync, rmSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { Executor, SEAL_AREA, SessionStore, ToolRegistry, defineTool, forgetSeal, sealedFile } from "../../core/index.ts";
import type { DeliveryEvent, EnvSource, Receipt, ResultEvent, ToolDefinition } from "../../core/index.ts";
import { MemoryChannel, temporarySession } from "../../core/testing.ts";
import { AREA, OperatorGate, SERVICES, createAssistantChecks, profileOf, tools, toolsService } from "../index.ts";
import type { AssistState, AssistantChecks, AssistantModel, MainSessionContext, ModelReply, ModelRequest, PromptQueuePort, WindowEvent } from "../index.ts";

type Step = string | Partial<ModelReply> | Error | ((request: ModelRequest) => Partial<ModelReply> | Promise<Partial<ModelReply>>);

/** Zaślepka klienta modelu: odpowiedzi według scenariusza, zapis wszystkich żądań. */
class ScriptedModel implements AssistantModel {
  readonly requests: ModelRequest[] = [];
  readonly steps: Step[] = [];

  script(...steps: Step[]): this {
    this.steps.push(...steps);
    return this;
  }

  async stream(request: ModelRequest, onChunk: (text: string) => void): Promise<ModelReply> {
    this.requests.push(structuredClone(request));
    const step = this.steps.shift();
    if (step === undefined) throw new Error("brak odpowiedzi w scenariuszu");
    if (step instanceof Error) throw step;
    const produced = typeof step === "function" ? await step(request) : typeof step === "string" ? { text: step } : step;
    const text = produced.text ?? "";
    const half = Math.ceil(text.length / 2);
    for (const chunk of [text.slice(0, half), text.slice(half)]) if (chunk !== "") onChunk(chunk);
    return { text, tool_calls: produced.tool_calls ?? [], model: produced.model ?? request.model };
  }
}

interface QueueStub extends PromptQueuePort {
  added: Array<{ content: string; position: number | undefined }>;
}

function queueStub(): QueueStub {
  const added: QueueStub["added"] = [];
  return {
    added,
    add(content, position) {
      added.push({ content, position });
      return { id: "prompt-" + added.length, number: position ?? added.length };
    },
  };
}

const MAIN_CONTEXT: MainSessionContext = {
  conversation: [
    { role: "operator", text: "Zbuduj program cron." },
    { role: "agent", text: "Test native/cron/tests/schedule.test.ts kończy się niepowodzeniem." },
  ],
  cwd: "/projekt/roboczy",
  tasks: [{ id: "7", subject: "Naprawa testu harmonogramu", state: "in_progress" }],
  instructions: "INSTRUKCJE-PROJEKTU: rewizje w Conventional Commits.",
};

function stubTool(name: string, sideEffects: ToolDefinition["sideEffects"]): ToolDefinition {
  return defineTool<{ file_path?: string }>({
    name,
    description: "Zaślepka narzędzia " + name + ".",
    sideEffects,
    inputSchema: { type: "object", properties: { file_path: { type: "string", description: "Ścieżka pliku. Domyślnie brak." } }, additionalProperties: false },
    run: async (input) => ({ text: name + ": " + String(input.file_path ?? "") + (input.file_path === "/długi" ? "x".repeat(5000) : "") }),
  });
}

interface CheckTools {
  checks: AssistantChecks;
  executor: Executor;
  events: DeliveryEvent[];
  /** Zdarzenia, których asystent nie przejął: trafiłyby do agenta głównego. */
  leaked: DeliveryEvent[];
  sessionDir: string;
}

/** Narzędzia sprawdzające na prawdziwym wykonawcy rdzenia z zaślepkami `Read`, `Stat`, `GitStatus` i zapisującym `Write`. */
function checkTools(names?: readonly string[]): CheckTools {
  const sessionDir = temporarySession("danaco-sub-assist-checks-");
  const definitions = [stubTool("Read", "read"), stubTool("Stat", "read"), stubTool("GitStatus", "read"), stubTool("Write", "write")];
  const registry = new ToolRegistry();
  registry.registerAll("files", definitions);
  const slot: { checks?: AssistantChecks } = {};
  const events: DeliveryEvent[] = [];
  const leaked: DeliveryEvent[] = [];
  const executor = new Executor({
    registry,
    env: { DANACO_SESSION: sessionDir },
    cwd: sessionDir,
    channel: {
      deliver(event) {
        events.push(event);
        if (slot.checks?.deliver(event) !== true) leaked.push(event);
      },
    },
  });
  const checks = createAssistantChecks({ profile: profileOf("subprom"), submit: (tool, input) => executor.submit(tool, input), definitions, ...(names === undefined ? {} : { names }), resultChars: 4000 });
  slot.checks = checks;
  return { checks, executor, events, leaked, sessionDir };
}

interface FixtureOptions {
  env?: EnvSource;
  sessionDir?: string;
  model?: AssistantModel | null;
  queue?: PromptQueuePort | null;
  mainContext?: MainSessionContext | null;
  withTools?: boolean;
  toolNames?: readonly string[];
  operator?: boolean;
  extra?: Record<string, unknown>;
}

interface Fixture {
  sessionDir: string;
  executor: Executor;
  channel: MemoryChannel;
  main: MemoryChannel;
  gate: OperatorGate;
  model: ScriptedModel;
  queue: QueueStub;
  window: WindowEvent[];
  tools: CheckTools | null;
  /** Potwierdzenie przyjęcia wywołania w roli Operatora. */
  submit(input?: Record<string, unknown>): Receipt;
  /** Wywołanie w roli Operatora; zwraca zdarzenie wyniku. */
  operator(input?: Record<string, unknown>): Promise<ResultEvent>;
  /** Wywołanie zwykłą drogą wykonawcy, bez roli Operatora. */
  agent(input?: Record<string, unknown>): Promise<ResultEvent>;
  state(): AssistState;
  audit(): Array<Record<string, unknown>>;
  /** Zamyka wykonawcę; `keep` zostawia katalog sesji dla kolejnego uruchomienia. */
  close(keep?: boolean): Promise<void>;
}

function fixture(options: FixtureOptions = {}): Fixture {
  const sessionDir = options.sessionDir ?? temporarySession("danaco-sub-assist-");
  const gate = new OperatorGate();
  const model = new ScriptedModel();
  const queue = queueStub();
  const main = new MemoryChannel();
  const channel = new MemoryChannel();
  const window: WindowEvent[] = [];
  const checkSet = options.withTools === true ? checkTools(options.toolNames) : null;
  const services: Record<string, unknown> = { [SERVICES.window]: { push: (event: WindowEvent) => void window.push(event) }, [SERVICES.mainAgent]: main };
  if (options.model !== null) services[SERVICES.model] = options.model ?? model;
  if (options.queue !== null) services[SERVICES.queue] = options.queue ?? queue;
  if (options.mainContext !== null) services[SERVICES.mainContext] = { snapshot: () => options.mainContext ?? MAIN_CONTEXT };
  if (checkSet !== null) services[toolsService("subprom")] = checkSet.checks.service;
  Object.assign(services, options.extra ?? {});
  const registry = new ToolRegistry();
  registry.registerAll(AREA, tools);
  const env: EnvSource = { PATH: process.env["PATH"], HOME: process.env["HOME"], ...options.env, DANACO_SESSION: sessionDir };
  const executor = new Executor({ registry, env, cwd: sessionDir, channel, services });
  const result = async (receipt: Receipt): Promise<ResultEvent> => {
    if (!receipt.accepted) throw new Error(receipt.text);
    return channel.result(receipt.id);
  };
  const submit = (input: Record<string, unknown> = {}): Receipt => gate.submit((tool, value, role) => (options.operator === false ? executor.submit(tool, value) : executor.submit(tool, value, role)), input);
  return {
    sessionDir,
    executor,
    channel,
    main,
    gate,
    model,
    queue,
    window,
    tools: checkSet,
    submit,
    operator: (input = {}) => result(submit(input)),
    agent: (input = {}) => result(executor.submit("SubpromAssist", input)),
    state: () => JSON.parse(readFileSync(join(sessionDir, "native", AREA, "subprom", "state.json"), "utf8")) as AssistState,
    audit: () =>
      readFileSync(join(sessionDir, "native", "audit.jsonl"), "utf8")
        .split("\n")
        .filter((line) => line !== "")
        .map((line) => JSON.parse(line) as Record<string, unknown>),
    async close(keep = false) {
      await executor.shutdown();
      await checkSet?.executor.shutdown();
      if (checkSet !== null) rmSync(checkSet.sessionDir, { recursive: true, force: true });
      if (!keep) rmSync(sessionDir, { recursive: true, force: true });
    },
  };
}

const PROMPT = "<prompt>\n## Polecenia\n1. Popraw test w pliku `native/cron/tests/schedule.test.ts`.\n</prompt>";

function promptReply(body: string): string {
  return "<prompt>\n" + body + "\n</prompt>";
}

/**
 * Plik stanu zastany przy starcie procesu: bez pieczęci w pamięci i bez kopii wzorcowej, jak po procesie zakończonym awarią.
 * Magazyny utworzone wcześniej trzymają dawną pieczęć, więc plik podkłada się przed ich utworzeniem.
 */
function plantState(sessionDir: string, relative: string, text: string): string {
  const store = new SessionStore({ DANACO_SESSION: sessionDir });
  forgetSeal(store.dir);
  store.area(SEAL_AREA);
  rmSync(store.path(SEAL_AREA, relative.replace(/[^A-Za-z0-9._-]/g, "__") + ".master"), { force: true });
  const target = store.target(relative);
  writeFileSync(target, text);
  return target;
}

/** Zapis stanu uprawnionym kodem procesu testu: z pieczęcią sesji. */
function writeSealed(sessionDir: string, relative: string, text: string): string {
  return sealedFile(new SessionStore({ DANACO_SESSION: sessionDir }), relative).write(text);
}

export { MAIN_CONTEXT, PROMPT, ScriptedModel, fixture, plantState, promptReply, queueStub, stubTool, writeSealed };
export type { Fixture, FixtureOptions };
