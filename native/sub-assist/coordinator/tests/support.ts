// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { expect } from "bun:test";
import { readFileSync, rmSync } from "node:fs";
import { join } from "node:path";
import { Executor, SessionStore, ToolRegistry, defineTool, systemClock } from "../../../core/index.ts";
import type { DeliveryEvent, EnvSource, ResultEvent, SideEffects, ToolDefinition } from "../../../core/index.ts";
import { MemoryChannel, temporarySession } from "../../../core/testing.ts";
import { AREA, MainSessionSimulator, createWiring, tools } from "../../index.ts";
import type { AssistantId, ControlRecord, GuardState, LedgerState, Wiring, WindowEvent } from "../../index.ts";
import { RoutedModel, jsonLines, tick } from "../../tests/guard-helpers.ts";
import type { ToolCallRecord } from "../../tests/guard-helpers.ts";
import { MAIN_CONTEXT } from "../../tests/helpers.ts";
import { rules } from "../index.ts";

/** Zaślepki narzędzi rejestru zbiorczego: zestaw koordynatora oraz narzędzia, których mieć nie może. */
const STUBS: ReadonlyArray<[string, SideEffects]> = [
  ["Read", "read"],
  ["GitStatus", "read"],
  ["TaskList", "read"],
  ["TaskUpdate", "write"],
  ["Work", "exec"],
  ["PromptQuery", "write"],
  ["Undo", "write"],
  ["GitCheckpoint", "write"],
  ["Write", "write"],
  ["Edit", "write"],
  ["Bash", "exec"],
  ["AgentStart", "exec"],
  ["TaskDispatch", "exec"],
];

const TEXT = { type: "string", description: "Wartość zaślepki. Domyślnie brak." } as const;

function stubTool(name: string, sideEffects: SideEffects, calls: ToolCallRecord[]): ToolDefinition {
  return defineTool<Record<string, unknown>>({
    name,
    description: "Zaślepka narzędzia " + name + ".",
    sideEffects,
    inputSchema: { type: "object", properties: { action: TEXT, target: TEXT, file_path: TEXT, since: TEXT, operation_id: TEXT, checkpoint_id: TEXT }, additionalProperties: false },
    run: async (input) => {
      calls.push({ name, input: { ...input } });
      return { text: name + " wykonano", isError: String(input["file_path"] ?? input["target"] ?? "").includes("awaria") };
    },
  });
}

interface CoordinatorFixture {
  sessionDir: string;
  sim: MainSessionSimulator;
  wiring: Wiring;
  model: RoutedModel;
  window: WindowEvent[];
  calls: ToolCallRecord[];
  /** Zdarzenia, które trafiłyby do agenta głównego. */
  leaked: DeliveryEvent[];
  operator(input?: Record<string, unknown>, assistant?: AssistantId): Promise<ResultEvent>;
  agent(tool: string, input?: Record<string, unknown>): Promise<ResultEvent>;
  state(): GuardState;
  ledger(): LedgerState;
  audit(): Array<Record<string, unknown>>;
  journal(): Array<Record<string, unknown>>;
  /** Czynności sterowania sesją główną wykonane przez koordynatora. */
  controls(): ControlRecord[];
  idle(): Promise<void>;
  until(condition: () => boolean): Promise<void>;
  close(): Promise<void>;
}

const SUBVER_OFF = { DANACO_TOOLS_SUB_ASSIST_SUBVER_MODE: "on_demand" };

/** Składa trzy narzędzia programu na wykonawcy rdzenia z symulatorem sesji głównej; reguły dodatkowe wyłącznie koordynatora. */
function coordinatorFixture(options: { env?: EnvSource; connected?: boolean } = {}): CoordinatorFixture {
  const sessionDir = temporarySession("danaco-sub-assist-coordinator-");
  const env: EnvSource = { PATH: process.env["PATH"], HOME: process.env["HOME"], ...SUBVER_OFF, ...options.env, DANACO_SESSION: sessionDir };
  const calls: ToolCallRecord[] = [];
  const definitions = STUBS.map(([name, sideEffects]) => stubTool(name, sideEffects, calls));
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
    submit: (tool, input, role) => (slot.executor as Executor).submit(tool, input, role),
    definitions,
    model,
    mainContext: { snapshot: () => MAIN_CONTEXT },
    window: { push: (event) => void window.push(event) },
    ...(rules === undefined ? {} : { rules: { subcor: rules } }),
    ...(options.connected === false ? {} : { stream: sim, control: sim }),
  });
  const deliver = (event: DeliveryEvent): void => {
    if (!wiring.deliver(event)) leaked.push(event);
    channel.deliver(event);
  };
  const executor = new Executor({ registry, env, cwd: sessionDir, channel: { deliver }, services: wiring.services });
  slot.executor = executor;
  wiring.start();
  const result = async (receipt: { accepted: boolean; id: string | null; text: string }): Promise<ResultEvent> => {
    if (!receipt.accepted) throw new Error(receipt.text);
    return channel.result(receipt.id);
  };
  const idle = async (): Promise<void> => {
    for (let round = 0; round < 3; round += 1) {
      await wiring.guardians.subcor?.settled();
      await tick();
    }
  };
  return {
    sessionDir,
    sim,
    wiring,
    model,
    window,
    calls,
    leaked,
    operator: (input = {}, assistant = "subcor") => result(wiring.gate.submit((tool, value, role) => executor.submit(tool, value, role), input, assistant)),
    agent: (tool, input = {}) => result(executor.submit(tool, input)),
    state: () => JSON.parse(readFileSync(join(sessionDir, "native", AREA, "subcor", "state.json"), "utf8")) as GuardState,
    ledger: () => JSON.parse(readFileSync(join(sessionDir, "native", AREA, "ledger", "ledger.json"), "utf8")) as LedgerState,
    audit: () => jsonLines(join(sessionDir, "native", "audit.jsonl")),
    journal: () => jsonLines(join(sessionDir, "native", AREA, "subcor", "interventions.jsonl")),
    controls: () => sim.controls.filter((record) => record.meta.window === "subcor"),
    idle,
    async until(condition) {
      /** Stan okna powstaje przy pierwszym zapisie; brak pliku oznacza warunek niespełniony. */
      const holds = (): boolean => {
        try {
          return condition();
        } catch {
          return false;
        }
      };
      for (let round = 0; round < 2000 && !holds(); round += 1) await tick();
      expect(holds()).toBe(true);
      await idle();
    },
    async close() {
      wiring.stop();
      await executor.shutdown();
      rmSync(sessionDir, { recursive: true, force: true });
    },
  };
}

export { SUBVER_OFF, coordinatorFixture };
export type { CoordinatorFixture };
