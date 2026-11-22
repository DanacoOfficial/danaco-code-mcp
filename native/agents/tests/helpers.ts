// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { join } from "node:path";
import { createHarness } from "../../core/testing.ts";
import type { HarnessOptions, TestHarness } from "../../core/testing.ts";
import type { ResultEvent, ToolDefinition } from "../../core/index.ts";
import { tools } from "../index.ts";
import { AgentStore } from "../store.ts";
import type { AgentRecord } from "../store.ts";

const FAKE_CLI = join(import.meta.dir, "fixtures", "fake-cli.ts");

/** Zadanie dłuższe niż próg minimalny z dopisanymi dyrektywami mocka Code CLI. */
function task(directives = ""): string {
  return "Sprawdź katalog projektu i opisz stan. " + directives;
}

interface AgentsHarness extends TestHarness {
  run(tool: string, input: Record<string, unknown>): Promise<ResultEvent>;
  submit(tool: string, input: Record<string, unknown>): string;
  record(number: number): AgentRecord | null;
  working(number: number): Promise<AgentRecord>;
}

function agentsHarness(env: Record<string, string> = {}, options: HarnessOptions = {}, extraTools: readonly ToolDefinition[] = []): AgentsHarness {
  const harness = createHarness([...tools, ...extraTools], {
    program: "agents",
    ...options,
    env: { DANACO_TOOLS_AGENTS_CLI_COMMAND: process.execPath, DANACO_TOOLS_AGENTS_CLI_ARGS: JSON.stringify([FAKE_CLI]), DANACO_TOOLS_CORE_WORK_STOP_GRACE_MS: "200", ...env },
  });
  const store = (): AgentStore => new AgentStore(harness.executor.session);
  const submit = (tool: string, input: Record<string, unknown>): string => {
    const receipt = harness.executor.submit(tool, input);
    if (!receipt.accepted || receipt.id === null) throw new Error(receipt.text);
    return receipt.id;
  };
  const record = (number: number): AgentRecord | null => (store().numbers().includes(number) ? store().find(number) : null);
  return {
    ...harness,
    submit,
    record,
    run: (tool, input) => harness.channel.result(submit(tool, input)),
    working: async (number) => {
      for (let attempt = 0; attempt < 400; attempt += 1) {
        const found = record(number);
        if (found !== null && found.state === "working" && found.steps > 0) return found;
        await Bun.sleep(10);
      }
      throw new Error("agent #" + String(number) + " nie rozpoczął pracy");
    },
  };
}

export { FAKE_CLI, agentsHarness, task };
export type { AgentsHarness };
