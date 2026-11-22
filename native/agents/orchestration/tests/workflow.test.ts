// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, expect, test } from "bun:test";
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import type { ResultEvent } from "../../../core/index.ts";
import { ManualClock, createHarness } from "../../../core/testing.ts";
import type { HarnessOptions, TestHarness } from "../../../core/testing.ts";
import { tools } from "../index.ts";
import type { WorkflowRecord } from "../runner.ts";
import { AgentsStub, settle } from "./stubs.ts";

interface Bench {
  harness: TestHarness;
  agents: AgentsStub;
}

const benches: Bench[] = [];

function bench(env: Record<string, string> = {}, extra: Partial<HarnessOptions> = {}): Bench {
  const agents = new AgentsStub();
  agents.reply = (request) => ({ result: "wynik: " + request.task, cost_usd: 0.1 });
  const harness = createHarness(tools, { program: "agents", env, services: { agents }, ...extra });
  const created = { harness, agents };
  benches.push(created);
  return created;
}

async function call(target: Bench, input: Record<string, unknown>): Promise<ResultEvent> {
  const receipt = target.harness.executor.submit("AgentWorkflow", input);
  expect(receipt.accepted).toBe(true);
  return target.harness.channel.result(receipt.id);
}

function stateFile(target: Bench, id: string): string {
  return join(target.harness.sessionDir, "native", "agents", "workflow", id + ".json");
}

function readState(target: Bench, id: string): WorkflowRecord {
  return JSON.parse(readFileSync(stateFile(target, id), "utf8")) as WorkflowRecord;
}

afterEach(async () => {
  for (const created of benches.splice(0)) {
    await created.harness.executor.shutdown();
    created.harness.cleanup();
  }
});

test("wachlarz z listy zadań wraca od razu, a wynik doręcza rdzeń", async () => {
  const target = bench();
  const receipt = target.harness.executor.submit("AgentWorkflow", { shape: "fanout", tasks: ["a", "b", "c"], name: "trzy" });
  expect(receipt.accepted).toBe(true);
  expect(receipt.id).toBe("work-1");
  expect(target.harness.channel.of("result")).toHaveLength(0);
  expect(target.agents.requests).toHaveLength(0);
  const event = await target.harness.channel.result(receipt.id);
  expect(event.state).toBe("done");
  expect(event.text.split("\n")[0]).toMatch(/^wf-1 done: 3\/3 agentów, 0\.30 USD, /);
  expect(event.text).toContain("[n2] wynik: a");
  expect(event.text).not.toContain("pominięto");
  expect(readFileSync(event.resultPath, "utf8")).toContain("wf-1 done");
  expect(event.resultPath.startsWith(target.harness.sessionDir)).toBe(true);
  expect(event.data).toMatchObject({ workflow_id: "wf-1", state: "done", agents: [1, 2, 3] });
  expect(target.agents.requests.map((request) => request.description)).toEqual(["wf-1/n2", "wf-1/n3", "wf-1/n4"]);
  expect(existsSync(stateFile(target, "wf-1"))).toBe(true);
});

test("potok przekazuje wynik poprzedniego kroku i wstawki", async () => {
  const target = bench();
  const tree = { steps: [{ id: "plan", task: "zaplanuj {{input}}" }, { id: "build", task: "wykonaj: {{previous}}" }, { task: "podsumuj {{node:plan}} oraz {{ previous }}" }] };
  const event = await call(target, { tree, input: "moduł X", defaults: { type: "wykonawca", model: "sonnet-5-5" } });
  expect(event.state).toBe("done");
  expect(target.agents.requests.map((request) => request.task)).toEqual([
    "zaplanuj moduł X",
    "wykonaj: wynik: zaplanuj moduł X",
    "podsumuj wynik: zaplanuj moduł X oraz wynik: wykonaj: wynik: zaplanuj moduł X",
  ]);
  expect(target.agents.requests.every((request) => request.type === "wykonawca" && request.model === "sonnet-5-5")).toBe(true);
});

test("nieudany krok potoku pomija dalsze kroki", async () => {
  const target = bench();
  target.agents.reply = (request) => (request.task === "b" ? { state: "error", result: "awaria" } : { result: "ok" });
  const event = await call(target, { shape: "pipeline", tasks: ["a", "b", "c", "d"] });
  expect(event.state).toBe("error");
  expect(event.isError).toBe(true);
  const lines = event.text.split("\n");
  expect(lines[0]).toMatch(/^wf-1 failed: 1\/4 agentów/);
  expect(lines[1]).toBe("nieudane: n3 (error)");
  expect(lines[2]).toBe("pominięte: 2");
  expect(target.agents.requests).toHaveLength(2);
  expect(readState(target, "wf-1").nodes.map((node) => node.state)).toEqual(["failed", "done", "failed", "skipped", "skipped"]);
});

test("wachlarz z min_success kończy się powodzeniem mimo jednej awarii", async () => {
  const target = bench();
  target.agents.reply = (request) => (request.task === "b" ? { state: "lost" } : { result: "ok" });
  const event = await call(target, { tree: { children: ["a", "b"], min_success: 1 } });
  expect(event.state).toBe("done");
  expect(event.text).toContain("nieudane: n3 (lost)");
  expect(event.text).toContain("udane 1/2, wymagane 1");
});

test("panel sędziów zatwierdza kworum i zatrzymuje zbędnych sędziów", async () => {
  const target = bench();
  target.agents.reply = (request) => {
    if (request.task.startsWith("wolny")) return null;
    return request.task.startsWith("sędzia") ? { result: "analiza\nWERDYKT: TAK\nzgodne", cost_usd: 0.2 } : { result: "artefakt" };
  };
  const tree = { steps: ["zrób", { id: "panel", judges: ["sędzia 1 {{previous}}", "sędzia 2", { id: "slow", task: "wolny" }] }, "wdroż"] };
  const event = await call(target, { tree });
  expect(event.state).toBe("done");
  expect(event.text).toContain("panel panel done — WERDYKT: TAK (2/3, kworum 2)");
  expect(event.text).toContain("slow agent stopped #4 — werdykt panelu rozstrzygnięty");
  expect(target.agents.stops).toEqual([{ number: 4, reason: "werdykt panelu rozstrzygnięty" }]);
  expect(target.agents.requests[1]?.task).toContain("sędzia 1 artefakt");
  expect(target.agents.requests[1]?.task).toContain("WERDYKT: TAK");
  expect(target.agents.requests[4]?.task).toBe("wdroż");
});

test("panel sędziów odrzuca i zatrzymuje potok", async () => {
  const target = bench();
  target.agents.reply = (request) => {
    if (request.task.startsWith("a")) return { result: "VERDICT: reject" };
    return request.task.startsWith("b") ? { result: "bez werdyktu" } : { result: "WERDYKT: TAK" };
  };
  const event = await call(target, { tree: { steps: [{ id: "p", judges: ["a", "b", "c"], quorum: 3, early_stop: false }, "po"] } });
  expect(event.state).toBe("error");
  expect(event.text).toContain("nieudane: p (WERDYKT: NIE (1/3, kworum 3))");
  expect(event.text).toContain("n2 agent done #1 — NIE");
  expect(event.text).toContain("n3 agent done #2 — brak werdyktu");
  expect(target.agents.requests).toHaveLength(3);
});

test("limit równoległości z wywołania i limit Operatora", async () => {
  const target = bench({ DANACO_TOOLS_AGENTS_WORKFLOW_MAX_PARALLEL: "3" });
  target.agents.reply = () => null;
  const receipt = target.harness.executor.submit("AgentWorkflow", { shape: "fanout", tasks: ["a", "b", "c", "d", "e"], max_parallel: 2 });
  await target.agents.started(2);
  expect(target.agents.running()).toEqual([1, 2]);
  target.agents.finish(1, { result: "a" });
  await target.agents.started(3);
  expect(target.agents.running()).toEqual([2, 3]);
  for (const number of [2, 3, 4, 5]) {
    await target.agents.started(number);
    target.agents.finish(number);
  }
  expect((await target.harness.channel.result(receipt.id)).state).toBe("done");
  expect(target.agents.peak).toBe(2);

  target.agents.reply = () => ({ result: "ok" });
  const capped = await call(target, { action: "plan", shape: "fanout", tasks: ["a", "b"], max_parallel: 50 });
  expect(capped.text.split("\n")[0]).toBe("plan: 2 agentów w 3 węzłach, równolegle do 3, budżet bez limitu");
});

test("limit równoległości wachlarza zagnieżdżonego", async () => {
  const target = bench();
  target.agents.reply = () => null;
  const receipt = target.harness.executor.submit("AgentWorkflow", { tree: { children: ["a", "b", "c"], max_parallel: 1 } });
  for (const number of [1, 2, 3]) {
    await target.agents.started(number);
    expect(target.agents.running()).toEqual([number]);
    target.agents.finish(number);
  }
  expect((await target.harness.channel.result(receipt.id)).state).toBe("done");
});

test("budżet łączny dzieli kwotę i pomija węzły po wyczerpaniu", async () => {
  const target = bench();
  target.agents.reply = () => ({ result: "ok", cost_usd: 0.5 });
  const event = await call(target, { shape: "pipeline", tasks: ["a", "b", "c", "d"], budget_usd: 1 });
  expect(target.agents.requests.map((request) => request.budget_usd)).toEqual([0.25, 0.1666]);
  expect(event.text.split("\n")[0]).toMatch(/^wf-1 budget: 2\/4 agentów, 1\.00\/1\.00 USD/);
  expect(event.text).toContain("n4 agent skipped — budżet workflow wyczerpany");
  expect(event.isError).toBe(true);

  const resumed = await call(target, { action: "resume", workflow_id: "wf-1" });
  expect(resumed.text).toStartWith("ERR budget_exhausted");
  target.agents.reply = () => ({ result: "ok", cost_usd: 0.1 });
  const extended = await call(target, { action: "resume", workflow_id: "wf-1", budget_usd: 2 });
  expect(extended.text.split("\n")[0]).toMatch(/^wf-1 done: 4\/4 agentów, 1\.20\/2\.00 USD/);
  expect(target.agents.requests[2]?.budget_usd).toBe(0.5);
});

test("budżet łączny: agenci równoległi dostają równe części, jak podaje plan", async () => {
  const target = bench();
  target.agents.reply = () => ({ result: "ok", cost_usd: 0.1 });
  const plan = await call(target, { action: "plan", shape: "fanout", tasks: ["a", "b"], budget_usd: 1 });
  expect(plan.text.split("\n")[0]).toContain("(0.50 USD na agenta bez własnego budżetu)");
  const event = await call(target, { shape: "fanout", tasks: ["a", "b"], budget_usd: 1 });
  expect(event.state).toBe("done");
  expect(target.agents.requests.map((request) => request.budget_usd)).toEqual([0.5, 0.5]);
});

test("budżet własny węzła i limit budżetu Operatora", async () => {
  const target = bench({ DANACO_TOOLS_AGENTS_WORKFLOW_BUDGET_USD: "0.6" });
  const event = await call(target, { tree: { steps: [{ task: "a", budget_usd: 0.5 }, { task: "b", budget_usd: 5 }] }, budget_usd: 9 });
  expect(event.state).toBe("done");
  expect(target.agents.requests.map((request) => request.budget_usd)).toEqual([0.5, 0.5]);
  const plan = await call(target, { action: "plan", shape: "fanout", tasks: ["a", "b"] });
  expect(plan.text.split("\n")[0]).toBe("plan: 2 agentów w 3 węzłach, równolegle do 4, budżet 0.60 USD (0.30 USD na agenta bez własnego budżetu)");
});

test("plan pokazuje drzewo bez uruchamiania agentów", async () => {
  const target = bench();
  const tree = { id: "root", steps: [{ id: "scan", task: "x", type: "rozpoznanie", budget_usd: 0.2, write_scope: ["/srv/a"] }, { children: ["a", "b"], max_parallel: 1 }, { judges: ["j"] }] };
  const event = await call(target, { action: "plan", tree });
  expect(event.text).toBe(
    ["plan: 4 agentów w 7 węzłach, równolegle do 4, budżet bez limitu", "root pipeline (3 kroki)", "  scan agent rozpoznanie 0.20 USD zakres /srv/a", "  n1 fanout (min. 2/2, równolegle do 1)", "    n2 agent", "    n3 agent", "  n4 panel (kworum 1/1)", "    n5 agent"].join("\n"),
  );
  expect(target.agents.requests).toHaveLength(0);
});

test("niepoprawne drzewo zwraca wszystkie naruszenia naraz", async () => {
  const target = bench({ DANACO_TOOLS_AGENTS_WORKFLOW_MAX_AGENTS: "5", DANACO_TOOLS_AGENTS_WORKFLOW_MAX_DEPTH: "3" });
  const tree = {
    kind: "fanout",
    extra: 1,
    min_success: 99,
    children: [
      { id: "a", task: "x {{node:brak}}", write_scope: ["/srv/app"], type: "zly" },
      { id: "a", task: "y", write_scope: ["/srv/app/src"], max_turns: 0 },
      { id: "Zły", task: "" },
      { kind: "nieznany" },
      7,
      { steps: [] },
      { judges: [{ steps: ["q"] }], early_stop: "tak" },
      { steps: [{ steps: [{ steps: ["głęboko"] }] }] },
      { id: "s", task: "z", write_scope: ["względna"] },
      { description: "bez zadania", kind: "agent" },
      "szósty",
    ],
  };
  const event = await call(target, { tree, defaults: { task: "nie", nieznane: 1 }, max_chars: 5000 });
  expect(event.text).toStartWith("ERR invalid_tree: Drzewo workflow niepoprawne: ");
  for (const fragment of [
    "defaults.task: nieznane pole",
    "defaults.nieznane: nieznane pole",
    "tree.extra: nieznane pole węzła fanout",
    "tree.min_success: liczba całkowita od 1 do",
    "tree.children[0].type: dozwolone: ogolny",
    "tree.children[1].id: powtórzony identyfikator a",
    "tree.children[1].max_turns: oczekiwano: liczba całkowita od 1",
    "tree.children[2].id: mała litera",
    "tree.children[2].task: oczekiwano: niepusty napis",
    "tree.children[3].kind: dozwolone: agent, fanout, pipeline, panel",
    "tree.children[4]: oczekiwano obiektu węzła",
    "tree.children[5].steps: wymagana niepusta lista węzłów",
    "judges: sędzią może być wyłącznie węzeł agenta",
    "early_stop: oczekiwano: wartość logiczna",
    "głębokość drzewa ponad 3",
    "write_scope: ścieżka bezwzględna zamiast względna",
    "tree.children[9].task: wymagane",
    "więcej niż 5 agentów (limit Operatora)",
    "kolizja zakresu zapisu agentów równoległych: a i a",
    "a.task: odwołanie {{node:brak}} do nieznanego węzła",
  ])
    expect(event.text).toContain(fragment);
  expect(target.agents.requests).toHaveLength(0);
});

test("błędy wejścia: tree i shape, brak tasks, nieznany workflow", async () => {
  const target = bench();
  expect((await call(target, { tree: { task: "a" }, shape: "fanout" })).text).toStartWith("ERR invalid_argument: Wymagane dokładnie jedno");
  expect((await call(target, {})).text).toStartWith("ERR invalid_argument: Wymagane dokładnie jedno");
  expect((await call(target, { shape: "panel" })).text).toStartWith("ERR invalid_argument: Parametr shape wymaga");
  expect((await call(target, { action: "status", workflow_id: "wf-9" })).text).toStartWith("ERR not_found: Brak workflow wf-9.");
  expect((await call(target, { action: "list" })).text).toBe("brak workflow w sesji");
  expect(target.harness.executor.submit("AgentWorkflow", { action: "status", workflow_id: "x" }).accepted).toBe(false);
  expect(target.harness.executor.submit("AgentWorkflow", { action: "list", tree: {} }).accepted).toBe(false);
});

test("polecenie stop zatrzymuje agentów, a resume kończy pozostałe węzły", async () => {
  const target = bench();
  target.agents.reply = (request) => (request.task === "a" ? { result: "a gotowe", cost_usd: 0.3 } : null);
  const receipt = target.harness.executor.submit("AgentWorkflow", { shape: "pipeline", tasks: ["a", "b", "c"] });
  await target.agents.started(2);
  const running = await call(target, { action: "status", workflow_id: "wf-1" });
  expect(running.text.split("\n")[0]).toMatch(/^wf-1 running: 1\/3 agentów/);
  expect((await call(target, { action: "list" })).text).toMatch(/^wf-1 running 1\/3 agentów 0\.30 USD$/);
  expect((await call(target, { action: "resume", workflow_id: "wf-1" })).text).toStartWith("ERR conflict: wf-1 działa w zadaniu work-1.");
  const stop = await call(target, { action: "stop", workflow_id: "wf-1", reason: "zmiana planu" });
  expect(stop.text).toBe("wf-1: zatrzymywanie; wynik doręczy zadanie work-1");
  const event = await target.harness.channel.result(receipt.id);
  expect(event.text.split("\n")[0]).toMatch(/^wf-1 stopped: 1\/3 agentów/);
  expect(target.agents.stops).toEqual([{ number: 2, reason: "zatrzymanie workflow" }]);
  expect((await call(target, { action: "stop", workflow_id: "wf-1" })).text).toBe("wf-1 stopped: przebieg już zakończony");

  target.agents.reply = (request) => ({ result: "wynik " + request.task });
  const resumed = await call(target, { action: "resume", workflow_id: "wf-1" });
  expect(resumed.text.split("\n")[0]).toMatch(/^wf-1 done: 3\/3 agentów/);
  expect(target.agents.requests.map((request) => request.task)).toEqual(["a", "b", "b", "c"]);
  expect(readState(target, "wf-1").runs).toBe(2);
  expect((await call(target, { action: "resume", workflow_id: "wf-1" })).text).toStartWith("ERR nothing_to_resume");
});

test("status, list, plan i stop są sterujące, a run i resume należą do puli agentów", async () => {
  const target = bench({ DANACO_TOOLS_CORE_WORK_POOL_LIMIT_AGENT: "1", DANACO_TOOLS_CORE_WORK_PARALLEL: "1" });
  target.agents.reply = (request) => (request.task === "a" ? null : { result: "wynik " + request.task });
  const first = target.harness.executor.submit("AgentWorkflow", { shape: "fanout", tasks: ["a"] });
  await target.agents.started(1);
  const queued = target.harness.executor.submit("AgentWorkflow", { shape: "fanout", tasks: ["b"] });
  expect(first.state).toBe("running");
  expect(queued.state).toBe("queued");
  expect(target.harness.executor.work(first.id ?? "")).toMatchObject({ pool: "agent", control: false });
  for (const input of [{ action: "status", workflow_id: "wf-1" }, { action: "list" }, { action: "plan", shape: "fanout", tasks: ["c"] }]) {
    const receipt = target.harness.executor.submit("AgentWorkflow", input);
    expect(receipt.state).toBe("running");
    expect(target.harness.executor.work(receipt.id ?? "")).toMatchObject({ control: true });
    expect((await target.harness.channel.result(receipt.id)).state).toBe("done");
  }
  const stop = target.harness.executor.submit("AgentWorkflow", { action: "stop", workflow_id: "wf-1" });
  expect(stop.state).toBe("running");
  expect((await target.harness.channel.result(stop.id)).text).toBe("wf-1: zatrzymywanie; wynik doręczy zadanie work-1");
  expect((await target.harness.channel.result(first.id)).text).toStartWith("wf-1 stopped");
  expect((await target.harness.channel.result(queued.id)).state).toBe("done");
  target.agents.reply = (request) => ({ result: "wynik " + request.task });
  const resumed = target.harness.executor.submit("AgentWorkflow", { action: "resume", workflow_id: "wf-1" });
  expect(target.harness.executor.work(resumed.id ?? "")).toMatchObject({ pool: "agent", control: false });
  await target.harness.channel.result(resumed.id);
});

test("zatrzymanie zadania w tle zatrzymuje workflow także bez potwierdzenia agenta", async () => {
  const target = bench({ DANACO_TOOLS_CORE_WORK_STOP_GRACE_MS: "20" });
  target.agents.reply = () => null;
  target.agents.ignoreStop = true;
  const receipt = target.harness.executor.submit("AgentWorkflow", { shape: "fanout", tasks: ["a", "b"], max_parallel: 1 });
  await target.agents.started(1);
  target.harness.executor.stop(String(receipt.id), "test");
  const event = await target.harness.channel.result(receipt.id);
  expect(event.state).toBe("stopped");
  expect(target.agents.stops.map((stop) => stop.number)).toEqual([1]);
  expect(target.agents.requests).toHaveLength(1);
  const record = readState(target, "wf-1");
  expect(record.state).toBe("stopped");
  expect(record.nodes.map((node) => node.state)).toEqual(["stopped", "stopped", "skipped"]);
});

test("rerun wykonuje ponownie wskazany węzeł i dolicza koszt poprzedniego przebiegu", async () => {
  const target = bench();
  await call(target, { tree: { steps: [{ id: "a", task: "a" }, { id: "b", task: "b {{previous}}" }] } });
  target.agents.reply = (request) => ({ result: "nowe " + request.task, cost_usd: 0.4 });
  const event = await call(target, { action: "resume", workflow_id: "wf-1", rerun: ["a"] });
  expect(event.text.split("\n")[0]).toMatch(/^wf-1 done: 2\/2 agentów, 0\.60 USD/);
  expect(target.agents.requests).toHaveLength(3);
  expect((await call(target, { action: "resume", workflow_id: "wf-1", rerun: ["zzz"] })).text).toStartWith("ERR not_found: Nieznane węzły w rerun: zzz.");
  const whole = await call(target, { action: "resume", workflow_id: "wf-1", rerun: ["n1"] });
  expect(whole.text.split("\n")[0]).toMatch(/^wf-1 done: 2\/2 agentów, 1\.40 USD/);
  const node = await call(target, { action: "status", workflow_id: "wf-1", node: "b" });
  expect(node.text).toBe("wf-1/b agent done #5 0.40 USD\ntury: 1\nnowe b nowe a");
  expect((await call(target, { action: "status", workflow_id: "wf-1", node: "x" })).text).toStartWith("ERR not_found");
});

test("przebieg przerwany jest oznaczony, a resume podłącza działającego agenta", async () => {
  const target = bench();
  await call(target, { shape: "pipeline", tasks: ["a", "b"] });
  const record = readState(target, "wf-1");
  record.state = "running";
  Object.assign(record.nodes[0] ?? {}, { state: "running" });
  Object.assign(record.nodes[2] ?? {}, { state: "running", agent: 7, result: "" });
  writeFileSync(stateFile(target, "wf-1"), JSON.stringify(record));
  target.agents.add(7);
  const status = await call(target, { action: "status", workflow_id: "wf-1" });
  expect(status.text.split("\n")[0]).toMatch(/^wf-1 interrupted: 1\/2 agentów/);
  expect(status.text).toContain("przebieg przerwany; polecenie resume kontynuuje");
  expect((await call(target, { action: "list" })).text).toStartWith("wf-1 interrupted");

  const receipt = target.harness.executor.submit("AgentWorkflow", { action: "resume", workflow_id: "wf-1" });
  target.agents.onSubscribe = () => queueMicrotask(() => target.agents.finish(7, { result: "dokończone", cost_usd: 0.2 }));
  const event = await target.harness.channel.result(receipt.id);
  expect(event.text.split("\n")[0]).toMatch(/^wf-1 done: 2\/2 agentów, 0\.30 USD/);
  expect(target.agents.requests).toHaveLength(2);
  expect(event.text).toContain("wynik:\ndokończone");
});

test("stop przebiegu przerwanego zatrzymuje zapisanych agentów", async () => {
  const target = bench();
  await call(target, { shape: "fanout", tasks: ["a"] });
  const record = readState(target, "wf-1");
  record.state = "running";
  Object.assign(record.nodes[1] ?? {}, { state: "running", agent: 5 });
  writeFileSync(stateFile(target, "wf-1"), JSON.stringify(record));
  target.agents.add(5);
  const event = await call(target, { action: "stop", workflow_id: "wf-1" });
  expect(event.text).toBe("wf-1 stopped: zatrzymano agentów #5");
  expect(target.agents.stops).toEqual([{ number: 5, reason: "zatrzymanie workflow" }]);
  expect(readState(target, "wf-1").state).toBe("stopped");
});

test("resume uruchamia agenta ponownie, gdy usługa agentów go nie zna", async () => {
  const target = bench();
  await call(target, { shape: "fanout", tasks: ["a"] });
  const record = readState(target, "wf-1");
  Object.assign(record, { state: "running" });
  Object.assign(record.nodes[0] ?? {}, { state: "running" });
  Object.assign(record.nodes[1] ?? {}, { state: "running", agent: 99 });
  writeFileSync(stateFile(target, "wf-1"), JSON.stringify(record));
  const event = await call(target, { action: "resume", workflow_id: "wf-1" });
  expect(event.state).toBe("done");
  expect(target.agents.requests).toHaveLength(2);
});

test("odmowa uprawnień, awaria startu agenta i brak usługi", async () => {
  const denied = bench({}, { overrides: { permission: async () => ({ behavior: "deny", reason: "tryb odczytu" }) } });
  expect((await call(denied, { shape: "fanout", tasks: ["a"] })).text).toBe("ERR permission_denied: Brak zgody na uruchomienie agentów workflow: tryb odczytu.");
  expect(denied.agents.requests).toHaveLength(0);

  const failing = bench();
  failing.agents.failStart = (request) => request.task === "b";
  const event = await call(failing, { shape: "fanout", tasks: ["a", "b"] });
  expect(event.text).toContain("nieudane: n3 (ERR internal: odmowa startu agenta)");

  const bare = createHarness(tools, { program: "agents" });
  benches.push({ harness: bare, agents: new AgentsStub() });
  const receipt = bare.executor.submit("AgentWorkflow", { shape: "fanout", tasks: ["a"] });
  expect((await bare.channel.result(receipt.id)).text).toStartWith("ERR service_missing");
});

test("agent nieznany po starcie daje węzeł nieudany", async () => {
  const target = bench();
  target.agents.reply = (_request, number) => {
    target.agents.snapshots.delete(number);
    return null;
  };
  const event = await call(target, { shape: "fanout", tasks: ["a"] });
  expect(event.text).toContain("nieudane: n2 (agent nieznany usłudze agentów)");
});

test("duży wynik zachowuje podsumowanie i wskazuje plik w katalogu sesji", async () => {
  const target = bench();
  target.agents.reply = () => ({ result: "x".repeat(5000), result_path: "/sesja/agent-1.txt" });
  const event = await call(target, { shape: "pipeline", tasks: ["a", "b {{previous}}"], handoff_chars: 300 });
  expect(event.text.split("\n")[0]).toMatch(/^wf-1 done: 2\/2 agentów/);
  expect(event.text).toMatch(/\[pominięto [0-9]+ zn\.; pełny wynik: \//);
  expect(event.omitted).toBeGreaterThan(0);
  expect(target.agents.requests[1]?.task).toHaveLength(2 + 300 + "\n[skrócono 4700 zn.; pełny wynik: /sesja/agent-1.txt]".length);
  const short = await call(target, { action: "status", workflow_id: "wf-1", max_chars: 120 });
  expect(short.text.length).toBeLessThan(120 + 200);
});

test("długi workflow dostaje timer i zdarzenia stanu z postępem", async () => {
  const clock = new ManualClock();
  const target = bench({}, { clock });
  target.agents.reply = () => null;
  const receipt = target.harness.executor.submit("AgentWorkflow", { shape: "fanout", tasks: ["a", "b"] });
  await target.agents.started(2);
  await settle();
  clock.advance(60_000);
  expect(target.harness.channel.of("timer")).toHaveLength(1);
  target.agents.finish(1, { cost_usd: 0.2 });
  await settle();
  clock.advance(60_000);
  const status = target.harness.channel.of("status").at(-1);
  expect(status?.text).toContain("wf-1: 1/2 agentów, działa: n3; 0.20 USD");
  target.agents.finish(2);
  expect((await target.harness.channel.result(receipt.id)).state).toBe("done");
});
