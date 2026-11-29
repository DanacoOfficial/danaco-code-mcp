// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, expect, test } from "bun:test";
import { mkdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { defineTool } from "../../core/index.ts";
import { AGENT_POOL, agentsService } from "../index.ts";
import type { AgentView } from "../index.ts";
import { AgentStore } from "../store.ts";
import { agentsHarness, task } from "./helpers.ts";
import type { AgentsHarness } from "./helpers.ts";

const harnesses: AgentsHarness[] = [];

function open(env: Record<string, string> = {}, extra: Parameters<typeof agentsHarness>[2] = []): AgentsHarness {
  const created = agentsHarness(env, {}, extra);
  harnesses.push(created);
  return created;
}

/** Pomoc wyłącznie testowa: koniec zadania, którego wynik został wyciszony i nie daje zdarzenia. */
async function settled(harness: AgentsHarness, id: string): Promise<void> {
  for (let attempt = 0; attempt < 400 && harness.executor.work(id)?.endedAt == null; attempt += 1) await Bun.sleep(10);
}

afterEach(async () => {
  for (const created of harnesses.splice(0)) {
    await created.executor.shutdown();
    created.cleanup();
  }
});

test("tury agentów biegną w osobnej puli i nie zajmują limitu wspólnego", async () => {
  const probe = defineTool({
    name: "TaskProbe",
    description: "Narzędzie testowe limitu wspólnego.",
    sideEffects: "read",
    inputSchema: { type: "object", properties: {}, additionalProperties: false },
    run: async () => ({ text: "wolne" }),
  });
  const harness = open({ DANACO_TOOLS_CORE_WORK_PARALLEL: "1" }, [probe]);
  const first = harness.submit("AgentStart", { task: task("FAKE:hang") });
  const second = harness.submit("AgentStart", { task: task("FAKE:hang") });
  await harness.working(1);
  await harness.working(2);
  expect(harness.executor.work(first)).toMatchObject({ pool: AGENT_POOL, state: "running" });
  expect(harness.executor.work(second)).toMatchObject({ pool: AGENT_POOL, state: "running" });
  expect((await harness.run("TaskProbe", {})).text).toBe("wolne");
  const sent = harness.submit("AgentSend", { number: 1, text: "korekta" });
  expect(harness.executor.work(sent)?.pool).toBe(AGENT_POOL);
  const stopped = await harness.run("AgentStop", { all: true });
  expect(stopped.text).toContain("#1 stopped");
  expect(stopped.text).toContain("#2 stopped");
  expect(harness.executor.work(stopped.id)).toMatchObject({ control: true });
  await harness.channel.result(first);
  await harness.channel.result(second);
  await harness.channel.result(sent);
});

test("limit puli agentów ustawia Operator, a zadanie ponad limit czeka w kolejce", async () => {
  const harness = open({ DANACO_TOOLS_CORE_WORK_POOL_LIMIT_AGENT: "1" });
  const first = harness.submit("AgentStart", { task: task("FAKE:hang") });
  await harness.working(1);
  const second = harness.executor.submit("AgentStart", { task: task() });
  expect(second.state).toBe("queued");
  await harness.run("AgentStop", { number: 1 });
  await harness.channel.result(first);
  expect((await harness.channel.result(second.id)).text).toStartWith("#2 finished");
});

test("notify wycisza doręczenie wyniku, a wynik zostaje w pliku sesji", async () => {
  const harness = open();
  const silent = harness.submit("AgentStart", { task: task(), notify: "none" });
  const loud = await harness.run("AgentStart", { task: task(), notify: "finish" });
  expect(loud.text).toStartWith("#2 finished");
  await settled(harness, silent);
  const record = harness.executor.work(silent);
  expect(record).toMatchObject({ state: "done", delivery: "none", delivered: false });
  expect(readFileSync(record?.resultPath ?? "", "utf8")).toStartWith("#1 finished");
  expect(harness.channel.of("result").some((event) => event.id === silent)).toBe(false);
  expect((await harness.run("AgentResult", { number: 1 })).text).toStartWith("#1 finished");

  const quiet = harness.submit("AgentStart", { task: task(), notify: "error" });
  const failed = await harness.run("AgentStart", { task: task("FAKE:error"), notify: "error" });
  expect(failed.isError).toBe(true);
  expect(failed.text).toStartWith("#4 failed");
  await settled(harness, quiet);
  expect(harness.executor.work(quiet)).toMatchObject({ state: "done", delivered: false });
  expect(harness.executor.submit("AgentStart", { task: task(), notify: "zawsze" }).accepted).toBe(false);
  expect((await harness.run("AgentStart", { task: "za krótkie", notify: "none" })).text).toStartWith("ERR invalid_argument: task");
});

test("wartość domyślną notify ustawia Operator", async () => {
  const harness = open({ DANACO_TOOLS_AGENTS_NOTIFY: "error" });
  const quiet = harness.submit("AgentStart", { task: task() });
  const loud = await harness.run("AgentStart", { task: task(), notify: "finish" });
  expect(loud.text).toStartWith("#2 finished");
  await settled(harness, quiet);
  expect(harness.executor.work(quiet)).toMatchObject({ state: "done", delivery: "error", delivered: false });
});

test("zakres zapisu, numer podagenta, wysiłek i budżet trafiają do procesu Code CLI", async () => {
  const harness = open();
  const scope = join(harness.sessionDir, "zakres");
  mkdirSync(scope, { recursive: true });
  const event = await harness.run("AgentStart", { task: task(), write_scope: [scope], effort: "high", budget_usd: 2 });
  const full = readFileSync(harness.record(1)?.resultPath ?? "", "utf8");
  expect(event.state).toBe("done");
  expect(full).toContain(" sub=1 scope=" + JSON.stringify([scope]));
  expect(full).toContain("--effort high --max-budget-usd 2.00");
  const resumed = await harness.run("AgentSend", { number: 1, text: "dalej" });
  expect(resumed.state).toBe("done");
  expect(readFileSync(harness.record(1)?.resultPath ?? "", "utf8")).toContain("--max-budget-usd 1.75");
  await harness.run("AgentStart", { task: task() });
  const plain = readFileSync(harness.record(2)?.resultPath ?? "", "utf8");
  expect(plain).toContain("scope=undefined");
  expect(plain).not.toContain("--max-budget-usd");
  expect(plain).not.toContain("--effort");
});

test("flagi wysiłku i budżetu wyłącza Operator pustą wartością", async () => {
  const harness = open({ DANACO_TOOLS_AGENTS_CLI_EFFORT_FLAG: "", DANACO_TOOLS_AGENTS_CLI_BUDGET_FLAG: "" });
  await harness.run("AgentStart", { task: task(), effort: "high", budget_usd: 2 });
  const full = readFileSync(harness.record(1)?.resultPath ?? "", "utf8");
  expect(full).not.toContain("--effort");
  expect(full).not.toContain("--max-budget-usd");
  expect(harness.record(1)?.effort).toBe("high");
});

test("przekroczenie budżetu agenta uruchomionego przez usługę kończy samą turę, a zmiany stanu trafiają do odbiorcy sesji", async () => {
  const seen: string[] = [];
  const probe = defineTool({
    name: "AgentProbe",
    description: "Narzędzie testowe usługi agents.",
    sideEffects: "exec",
    inputSchema: { type: "object", properties: {}, additionalProperties: false },
    async run(_input, context) {
      const leave = agentsService.subscribe(context, (view: AgentView) => {
        if (seen.at(-1) !== view.state) seen.push(view.state);
      });
      const started = await agentsService.start(context, { task: task("FAKE:midcost=5"), budget_usd: 1 });
      const view = await started.finished;
      leave();
      return { text: "po turze: " + view.state + " " + view.error };
    },
  });
  const harness = open({}, [probe]);
  const other = open();
  const foreign: string[] = [];
  const leaveOther = new AgentStore(other.executor.session).subscribe((record) => foreign.push(record.state));
  const event = await harness.run("AgentProbe", {});
  expect(event.state).toBe("done");
  expect(event.text).toBe("po turze: stopped przekroczono budżet 1.00$");
  expect(seen).toEqual(["working", "stopped"]);
  expect(foreign).toEqual([]);
  await other.run("AgentStart", { task: task() });
  expect(foreign.at(-1)).toBe("finished");
  expect(seen).toEqual(["working", "stopped"]);
  leaveOther();
});

test("AgentSend sprawdza treść i wskazanie agenta bez czytania ustawień przy odmowie", async () => {
  const harness = open({ DANACO_TOOLS_AGENTS_MESSAGE_MAX_CHARS: "10" });
  expect((await harness.run("AgentSend", { number: 9, text: "krótka" })).text).toStartWith("ERR not_found: Brak agenta #9");
  expect((await harness.run("AgentSend", { number: 9, text: "   " })).text).toStartWith("ERR invalid_argument: text");
  await harness.run("AgentStart", { task: task() });
  expect((await harness.run("AgentSend", { number: 1, text: "wiadomość dłuższa niż limit" })).text).toStartWith("ERR invalid_argument: text: wymagane od 1 do 10 znaków.");
});

test("wartości domyślne roli ustawia Operator obiektem JSON, a parametr wywołania ma pierwszeństwo", async () => {
  const role = { model: "sonnet-5-5", effort: "low", max_turns: 9, budget_usd: 3, type: "weryfikator", worktree: "tak", nieznane: 1 };
  const harness = open({ DANACO_TOOLS_AGENTS_ROLE_RESEARCHER: JSON.stringify(role), DANACO_TOOLS_AGENTS_ROLE_DEBUGGER: "{błąd" });
  const event = await harness.run("AgentStart", { task: task(), role: "researcher" });
  expect(event.text).toStartWith("#1 finished weryfikator sonnet-5-5 ");
  expect(harness.record(1)).toMatchObject({ maxTurns: 9, budgetUsd: 3, effort: "low", branch: "" });
  expect(readFileSync(harness.record(1)?.resultPath ?? "", "utf8")).toContain("--model sonnet-5-5 --max-turns 9 --effort low --max-budget-usd 3.00");
  await harness.run("AgentStart", { task: task(), role: "researcher", model: "opus-5-5", max_turns: 2, effort: "high", type: "rozpoznanie" });
  expect(harness.record(2)).toMatchObject({ model: "opus-5-5", maxTurns: 2, effort: "high", budgetUsd: 3, type: "rozpoznanie" });
  await harness.run("AgentStart", { task: task(), role: "controller" });
  expect(harness.record(3)).toMatchObject({ type: "weryfikator", maxTurns: 0, budgetUsd: 0, model: "", effort: "" });
  await harness.run("AgentStart", { task: task(), role: "debugger", worktree: false });
  expect(harness.record(4)).toMatchObject({ type: "wykonawca", maxTurns: 0 });
});
