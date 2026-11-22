// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, expect, test } from "bun:test";
import { readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import type { ResultEvent } from "../../../core/index.ts";
import { ManualClock, createHarness } from "../../../core/testing.ts";
import type { HarnessOptions, TestHarness } from "../../../core/testing.ts";
import type { DispatchRecord } from "../dispatcher.ts";
import { tools } from "../index.ts";
import { AgentsStub, TasksStub, settle } from "./stubs.ts";

interface Bench {
  harness: TestHarness;
  agents: AgentsStub;
  tasks: TasksStub;
}

const benches: Bench[] = [];

function bench(env: Record<string, string> = {}, extra: Partial<HarnessOptions> = {}): Bench {
  const agents = new AgentsStub();
  const tasks = new TasksStub();
  const harness = createHarness(tools, { program: "tasks", env, services: { agents, tasks }, ...extra });
  const created = { harness, agents, tasks };
  benches.push(created);
  return created;
}

async function call(target: Bench, input: Record<string, unknown>): Promise<ResultEvent> {
  const receipt = target.harness.executor.submit("TaskDispatch", input);
  expect(receipt.accepted).toBe(true);
  return target.harness.channel.result(receipt.id);
}

function stateFile(target: Bench, id: string): string {
  return join(target.harness.sessionDir, "native", "tasks", "dispatch", id + ".json");
}

function readState(target: Bench, id: string): DispatchRecord {
  return JSON.parse(readFileSync(stateFile(target, id), "utf8")) as DispatchRecord;
}

afterEach(async () => {
  for (const created of benches.splice(0)) {
    await created.harness.executor.shutdown();
    created.harness.cleanup();
  }
});

test("limit agentów Operatora 0 bez max_agents oznacza brak limitu", async () => {
  const target = bench({ DANACO_TOOLS_TASKS_DISPATCH_MAX_AGENTS: "0" });
  target.tasks.add("1");
  target.tasks.add("2");
  target.tasks.add("3");
  const unlimited = await call(target, {});
  expect(unlimited.text.split("\n")[0]).toStartWith("dispatch-1 plan: 3 do przekazania, 0 odroczone");
  const limited = await call(target, { max_agents: 2 });
  expect(limited.text.split("\n")[0]).toStartWith("dispatch-2 plan: 2 do przekazania, 1 odroczone");
});

test("plan wybiera gotowe zadania według priorytetu i podaje powód każdego odroczenia", async () => {
  const target = bench({ DANACO_TOOLS_TASKS_DISPATCH_MAX_AGENTS: "3" });
  target.agents.add(9, { write_scope: ["/srv/zajete"] });
  target.agents.add(8, { write_scope: ["/srv/t2"], state: "done" });
  target.tasks.add("1", { priority: "low" });
  target.tasks.add("2", { priority: "urgent", subject: "pilne", budget_usd: 0.5 });
  target.tasks.add("3", { write_scope: [] });
  target.tasks.add("4", { write_scope: ["/srv/t2/src"] });
  target.tasks.add("5", { write_scope: ["/srv/zajete/a"] });
  target.tasks.add("6", { owner: "ktoś" });
  target.tasks.add("7", { write_scope: ["wzgledna"] });
  target.tasks.add("10", { priority: "high" });
  target.tasks.add("11", { blocked_by: ["1"] });
  target.tasks.add("12", { status: "completed" });
  target.tasks.add("13", { priority: "low" });
  const event = await call(target, { max_agents: 9, max_chars: 4000 });
  expect(event.state).toBe("done");
  expect(event.text.split("\n")).toEqual([
    "dispatch-1 plan: 3 do przekazania, 6 odroczone, budżet 0.50 USD",
    '#2 urgent "pilne" zakres /srv/t2 0.50 USD',
    '#10 high "zadanie 10" zakres /srv/t10',
    '#1 low "zadanie 1" zakres /srv/t1',
    "odroczone: #3 brak write_scope; #4 kolizja zakresu z zadaniem #2; #5 kolizja zakresu z agentem #9; #6 przypisane: ktoś; #7 write_scope względny: wzgledna; #13 limit agentów (3)",
    "wykonanie: action=run plan_id=dispatch-1",
  ]);
  expect(event.data).toMatchObject({ plan_id: "dispatch-1", selected: ["2", "10", "1"] });
  expect(target.agents.requests).toHaveLength(0);
  expect(target.tasks.changes).toHaveLength(0);

  const listed = await call(target, { action: "plan", tasks: ["11", "12", "99", "1"] });
  expect(listed.text.split("\n")).toEqual([
    "dispatch-2 plan: 1 do przekazania, 3 odroczone",
    '#1 low "zadanie 1" zakres /srv/t1',
    "odroczone: #11 nie jest gotowe (status pending); #12 nie jest gotowe (status completed); #99 nie istnieje",
    "wykonanie: action=run plan_id=dispatch-2",
  ]);
});

test("wykonanie planu wraca od razu, przypisuje zadania i doręcza rozliczenie", async () => {
  const target = bench();
  target.tasks.add("1", { subject: "moduł A", description: "Zbuduj A.", done_when: "testy przechodzą", budget_usd: 0.4 });
  target.tasks.add("2");
  await call(target, { type: "wykonawca", model: "sonnet-5-5", instructions: "Bez zmian w API.", budget_usd: 0.2, worktree: true });
  const receipt = target.harness.executor.submit("TaskDispatch", { action: "run", plan_id: "dispatch-1" });
  expect(receipt.accepted).toBe(true);
  expect(target.harness.channel.of("result")).toHaveLength(1);
  expect(target.agents.requests).toHaveLength(0);
  const event = await target.harness.channel.result(receipt.id);
  expect(event.state).toBe("done");
  expect(event.text.split("\n")).toEqual(["dispatch-1 done: 2 przekazane (2 review), 0 odroczone, 0.20 USD", "#1 → #1 review 0.10 USD — zrobione", "#2 → #2 review 0.10 USD — zrobione"]);
  expect(event.data).toMatchObject({ dispatch_id: "dispatch-1", state: "done", agents: [1, 2] });
  expect(readFileSync(event.resultPath, "utf8")).toContain("dispatch-1 done");
  expect(target.agents.requests[0]).toEqual({
    type: "wykonawca",
    model: "sonnet-5-5",
    worktree: true,
    task: ["Zadanie #1: moduł A", "Zbuduj A.", "Kryterium ukończenia: testy przechodzą", "Zakres zapisu (jedyne katalogi zmian): /srv/t1", "Budżet: 0.40 USD", "Bez zmian w API.", "Zakończ odpowiedź wierszem „WYNIK: WYKONANE” albo „WYNIK: NIEWYKONANE” i jednym zdaniem uzasadnienia."].join("\n"),
    description: "zadanie #1: moduł A",
    tasks: ["1"],
    write_scope: ["/srv/t1"],
    budget_usd: 0.4,
  });
  expect(target.agents.requests[1]?.budget_usd).toBe(0.2);
  expect(target.tasks.changes[0]).toEqual({ id: "1", change: { status: "in_progress", owner: "1", note: "przekazane agentowi #1 (dispatch-1)" } });
  expect(target.tasks.get("1")).toMatchObject({ status: "in_progress", owner: "1" });
  expect(target.tasks.changes.at(-1)).toEqual({ id: "2", change: { note: "dispatch-1: review" } });
  expect((await call(target, { action: "run", plan_id: "dispatch-1" })).text).toStartWith("ERR stale_plan: Plan dispatch-1 został już wykonany (done).");
});

test("plan traci ważność po zmianie zadań, a plan_id wyklucza parametry wyboru", async () => {
  const target = bench();
  target.tasks.add("1");
  target.tasks.add("2");
  await call(target, {});
  target.tasks.update({ taskId: "2", status: "cancelled" });
  const stale = await call(target, { action: "run", plan_id: "dispatch-1" });
  expect(stale.text).toStartWith("ERR stale_plan: Plan dispatch-1 stracił ważność: zbiór gotowych zadań, zakres albo budżet uległy zmianie (teraz: #1).");
  expect(target.agents.requests).toHaveLength(0);
  expect((await call(target, { action: "run", plan_id: "dispatch-1", tags: ["x"] })).text).toBe("ERR invalid_argument: Parametr plan_id wyklucza parametry wyboru: tags.");
  expect((await call(target, { action: "run", plan_id: "dispatch-7" })).text).toStartWith("ERR not_found: Brak planu dispatch-7.");
  expect(target.harness.executor.submit("TaskDispatch", { action: "run", plan_id: "x" }).accepted).toBe(false);
  expect(target.harness.executor.submit("TaskDispatch", { action: "status", tags: ["a"] }).accepted).toBe(false);
});

test("rozliczenie według deklaracji agenta i stanu tury", async () => {
  const target = bench({ DANACO_TOOLS_TASKS_DISPATCH_MAX_AGENTS: "6" });
  for (const id of ["1", "2", "3", "4", "5", "6"]) target.tasks.add(id);
  target.agents.failStart = (request) => request.tasks?.[0] === "6";
  target.agents.reply = (request, number) => {
    const id = request.tasks?.[0];
    if (id === "1") return { result: "gotowe\nWYNIK: WYKONANE — testy zielone", cost_usd: 0.3, result_path: "/sesja/a1.txt" };
    if (id === "2") return { result: "wynik: niewykonane, brak dostępu" };
    if (id === "3") return { result: "coś zrobiłem" };
    if (id === "4") return { state: "error", result: "awaria" };
    target.agents.snapshots.delete(number);
    return null;
  };
  const event = await call(target, { action: "run", on_done: "complete", max_agents: 6, max_chars: 3000 });
  expect(event.state).toBe("error");
  expect(event.isError).toBe(true);
  expect(event.text.split("\n")).toEqual([
    "dispatch-1 failed: 6 przekazane (1 completed, 3 blocked, 1 review, 1 failed), 0 odroczone, 0.30 USD",
    "#1 → #1 completed 0.30 USD — gotowe",
    "#2 → #2 blocked — agent zgłosił NIEWYKONANE; wynik: niewykonane, brak dostępu",
    "#3 → #3 review — brak deklaracji wyniku; coś zrobiłem",
    "#4 → #4 blocked — agent: error; awaria",
    "#5 → #5 blocked — agent nieznany usłudze agentów",
    "#6 → brak agenta failed — ERR internal: odmowa startu agenta",
  ]);
  expect(["1", "2", "3", "4", "5", "6"].map((id) => target.tasks.get(id)?.status)).toEqual(["completed", "blocked", "in_progress", "blocked", "blocked", "pending"]);
  expect(target.tasks.get("6")?.owner).toBe("");
  expect(readState(target, "dispatch-1").assignments[0]).toMatchObject({ result_path: "/sesja/a1.txt", wave: 1, state: "completed" });
});

test("kolejne fale przekazują zadania odblokowane zamknięciem poprzednich", async () => {
  const target = bench({ DANACO_TOOLS_TASKS_DISPATCH_MAX_WAVES: "2" });
  target.tasks.add("1");
  target.tasks.add("2", { blocked_by: ["1"] });
  target.tasks.add("3", { blocked_by: ["2"] });
  target.tasks.add("4", { blocked_by: ["3"] });
  expect((await call(target, { action: "run", waves: 3 })).text).toStartWith("ERR invalid_argument: Parametr waves powyżej 1 wymaga on_done=complete.");
  const event = await call(target, { action: "run", waves: 9, on_done: "complete", tasks: ["1", "2", "3"] });
  expect(event.text.split("\n")).toEqual([
    "dispatch-1 done: 2 przekazane (2 completed), 1 odroczone, 0.20 USD, 2 fale",
    "#1 → #1 completed 0.10 USD — zrobione",
    "#2 → #2 completed 0.10 USD — zrobione",
    "odroczone: #3 nie jest gotowe (status pending)",
  ]);
  expect(readState(target, "dispatch-1").assignments.map((entry) => entry.wave)).toEqual([1, 2]);
  const rest = await call(target, { action: "run", waves: 2, on_done: "complete" });
  expect(rest.text.split("\n")[0]).toBe("dispatch-2 done: 2 przekazane (2 completed), 0 odroczone, 0.20 USD, 2 fale");
  const none = await call(target, { action: "run" });
  expect(none.text).toBe("dispatch-3 done: 0 przekazane, 0 odroczone");
  expect(none.isError).toBe(false);
});

test("budżet zadania, budżet łączny i limity Operatora", async () => {
  const target = bench({ DANACO_TOOLS_TASKS_DISPATCH_BUDGET_USD_MAX: "0.5", DANACO_TOOLS_TASKS_DISPATCH_BUDGET_TOTAL_USD: "1" });
  target.tasks.add("1", { budget_usd: 0.3 });
  target.tasks.add("2", { budget_usd: 2 });
  target.tasks.add("3");
  target.tasks.add("4", { budget_usd: 0.1 });
  const plan = await call(target, { budget_total_usd: 5 });
  expect(plan.text.split("\n")).toEqual([
    "dispatch-1 plan: 3 do przekazania, 1 odroczone, budżet 0.90 USD z 1.00 USD",
    '#1 normal "zadanie 1" zakres /srv/t1 0.30 USD',
    '#2 normal "zadanie 2" zakres /srv/t2 0.50 USD',
    '#4 normal "zadanie 4" zakres /srv/t4 0.10 USD',
    "odroczone: #3 budżet łączny wyczerpany",
    "wykonanie: action=run plan_id=dispatch-1",
  ]);

  const open = bench();
  open.tasks.add("1");
  open.tasks.add("2", { budget_usd: 0.2 });
  const limited = await call(open, { budget_total_usd: 0.5 });
  expect(limited.text).toContain("odroczone: #1 brak budżetu zadania przy limicie łącznym");
  expect((await call(open, { budget_total_usd: 0.5, budget_usd: 0.25 })).text.split("\n")[0]).toBe("dispatch-2 plan: 2 do przekazania, 0 odroczone, budżet 0.45 USD z 0.50 USD");
});

test("filtry, zakres domyślny i typ tylko do odczytu", async () => {
  const target = bench();
  target.tasks.add("1", { tags: ["api"], priority: "high", write_scope: [] });
  target.tasks.add("2", { tags: ["ui"], write_scope: [] });
  target.tasks.add("3", { tags: ["api", "ui"], priority: "low", write_scope: [] });
  expect((await call(target, { tags: ["api"], min_priority: "normal", type: "rozpoznanie" })).text.split("\n")).toEqual(["dispatch-1 plan: 1 do przekazania, 0 odroczone", '#1 high "zadanie 1" bez zapisu', "wykonanie: action=run plan_id=dispatch-1"]);
  const scoped = await call(target, { tags: ["ui"], default_scope: ["/srv/wspolny"] });
  expect(scoped.text).toContain('#2 normal "zadanie 2" zakres /srv/wspolny');
  expect(scoped.text).toContain("odroczone: #3 kolizja zakresu z zadaniem #2");
  const event = await call(target, { action: "run", plan_id: "dispatch-1" });
  expect(event.state).toBe("done");
  expect(target.agents.requests[0]?.write_scope).toBeUndefined();
  expect(target.agents.requests[0]?.task).toContain("Zadanie bez zmian w plikach.");
});

test("polecenie stop zatrzymuje agentów i zwalnia zadania", async () => {
  const target = bench();
  target.tasks.add("1");
  target.tasks.add("2");
  target.agents.reply = (request) => (request.tasks?.[0] === "1" ? { result: "WYNIK: WYKONANE", cost_usd: 0.2 } : null);
  const receipt = target.harness.executor.submit("TaskDispatch", { action: "run" });
  await target.agents.started(2);
  await settle();
  const status = await call(target, { action: "status", dispatch_id: "dispatch-1" });
  expect(status.text.split("\n")[0]).toBe("dispatch-1 running: 2 przekazane (1 review, 1 running), 0 odroczone, 0.20 USD");
  expect((await call(target, { action: "status" })).text).toBe("dispatch-1 running: 2 przekazane (1 review, 1 running), 0 odroczone, 0.20 USD");
  expect((await call(target, { action: "stop", dispatch_id: "dispatch-1" })).text).toBe("dispatch-1: zatrzymywanie; wynik doręczy zadanie work-1");
  const event = await target.harness.channel.result(receipt.id);
  expect(event.text.split("\n")).toEqual([
    "dispatch-1 stopped: 2 przekazane (1 review, 1 released), 0 odroczone, 0.20 USD",
    "#1 → #1 review 0.20 USD — WYNIK: WYKONANE",
    "#2 → #2 released — zatrzymanie przekazania zadań",
  ]);
  expect(target.agents.stops).toEqual([{ number: 2, reason: "zatrzymanie przekazania zadań" }]);
  expect(target.tasks.get("2")).toMatchObject({ status: "pending", owner: "" });
  expect((await call(target, { action: "stop", dispatch_id: "dispatch-1" })).text).toBe("dispatch-1 stopped: przekazanie nie działa");
  expect((await call(target, { action: "stop", dispatch_id: "dispatch-5" })).text).toStartWith("ERR not_found: Brak przekazania dispatch-5.");
});

test("zatrzymanie zadania w tle zwalnia zadania przed startem kolejnych agentów", async () => {
  const target = bench();
  target.tasks.add("1");
  target.agents.reply = () => null;
  const receipt = target.harness.executor.submit("TaskDispatch", { action: "run" });
  await target.agents.started(1);
  await settle();
  target.harness.executor.stop(String(receipt.id), "test");
  const event = await target.harness.channel.result(receipt.id);
  expect(event.state).toBe("stopped");
  expect(readState(target, "dispatch-1")).toMatchObject({ state: "stopped", assignments: [{ state: "released" }] });
  expect(target.tasks.get("1")?.status).toBe("pending");
});

test("przekazanie przerwane jest oznaczone i daje się zatrzymać", async () => {
  const target = bench();
  expect((await call(target, { action: "status" })).text).toBe("brak przekazań w sesji");
  target.tasks.add("1");
  await call(target, { action: "run" });
  const record = readState(target, "dispatch-1");
  record.state = "running";
  Object.assign(record.assignments[0] ?? {}, { state: "running", agent: 4 });
  record.assignments.push({ ...(record.assignments[0] as DispatchRecord["assignments"][number]), task: "1", agent: null });
  writeFileSync(stateFile(target, "dispatch-1"), JSON.stringify(record));
  target.agents.add(4);
  expect((await call(target, { action: "status", dispatch_id: "dispatch-1" })).text).toStartWith("dispatch-1 interrupted: 2 przekazane (2 running)");
  const event = await call(target, { action: "stop", dispatch_id: "dispatch-1" });
  expect(event.text).toBe("dispatch-1 stopped: zwolniono zadania #1, #1");
  expect(target.agents.stops).toEqual([{ number: 4, reason: "zatrzymanie przekazania zadań" }]);
  expect(target.tasks.get("1")).toMatchObject({ status: "pending", owner: "" });
});

test("polecenia status, list i stop są sterujące, a run należy do puli agentów", async () => {
  const target = bench({ DANACO_TOOLS_CORE_WORK_POOL_LIMIT_AGENT: "1" });
  target.tasks.add("1");
  target.tasks.add("2", { blocked_by: ["1"] });
  target.agents.reply = () => null;
  const first = target.harness.executor.submit("TaskDispatch", { action: "run" });
  await target.agents.started(1);
  await settle();
  const second = target.harness.executor.submit("TaskDispatch", { action: "run" });
  expect([first.state, second.state]).toEqual(["running", "queued"]);
  expect(target.harness.executor.work(String(first.id))).toMatchObject({ pool: "agent", control: false });
  const listed = target.harness.executor.submit("TaskDispatch", { action: "list" });
  expect(listed.state).toBe("running");
  expect(target.harness.executor.work(String(listed.id))).toMatchObject({ control: true });
  expect((await target.harness.channel.result(listed.id)).text).toBe("dispatch-1 running: 1 przekazane (1 running), 0 odroczone");
  expect((await call(target, { action: "status", dispatch_id: "dispatch-1" })).text).toStartWith("dispatch-1 running");
  target.agents.reply = () => ({ result: "WYNIK: WYKONANE" });
  const stopping = target.harness.executor.submit("TaskDispatch", { action: "stop", dispatch_id: "dispatch-1" });
  expect(target.harness.executor.work(String(stopping.id))).toMatchObject({ control: true });
  expect((await target.harness.channel.result(first.id)).text).toStartWith("dispatch-1 stopped");
  expect((await target.harness.channel.result(second.id)).text).toStartWith("dispatch-2 ");
});

test("polecenie resume rozlicza agentów przerwanego przekazania i prowadzi dalsze fale", async () => {
  const target = bench();
  target.tasks.add("1");
  target.tasks.add("2", { blocked_by: ["1"] });
  target.agents.reply = (request) => (request.tasks?.[0] === "1" ? null : { result: "WYNIK: WYKONANE", cost_usd: 0.1 });
  const first = target.harness.executor.submit("TaskDispatch", { action: "run", on_done: "complete", waves: 2 });
  await target.agents.started(1);
  await settle();
  expect((await call(target, { action: "resume", dispatch_id: "dispatch-1" })).text).toStartWith("ERR invalid_state: Przekazanie dispatch-1 nie jest przerwane (running).");
  const saved = readFileSync(stateFile(target, "dispatch-1"), "utf8");
  target.harness.executor.stop(String(first.id), "test");
  await target.harness.channel.result(first.id);
  target.agents.add(1);
  target.tasks.update({ taskId: "1", status: "in_progress", owner: "1" });
  const foreign = { ...(JSON.parse(saved) as DispatchRecord), pid: process.ppid };
  writeFileSync(stateFile(target, "dispatch-1"), JSON.stringify(foreign));
  expect((await call(target, { action: "status", dispatch_id: "dispatch-1" })).text).toStartWith("dispatch-1 running");
  expect((await call(target, { action: "resume", dispatch_id: "dispatch-1" })).text).toStartWith("ERR invalid_state");
  writeFileSync(stateFile(target, "dispatch-1"), saved);
  expect((await call(target, { action: "list" })).text).toStartWith("dispatch-1 interrupted");
  const resumed = target.harness.executor.submit("TaskDispatch", { action: "resume", dispatch_id: "dispatch-1" });
  await settle();
  target.agents.finish(1, { result: "WYNIK: WYKONANE", cost_usd: 0.2 });
  const event = await target.harness.channel.result(resumed.id);
  expect(event.text.split("\n")).toEqual(["dispatch-1 done: 2 przekazane (2 completed), 0 odroczone, 0.30 USD, 2 fale", "#1 → #1 completed 0.20 USD — WYNIK: WYKONANE", "#2 → #2 completed 0.10 USD — WYNIK: WYKONANE"]);
  expect(readState(target, "dispatch-1")).toMatchObject({ state: "done", work: String(resumed.id) });
  expect(["1", "2"].map((id) => target.tasks.get(id)?.status)).toEqual(["completed", "completed"]);
  expect((await call(target, { action: "resume", dispatch_id: "dispatch-1" })).text).toStartWith("ERR invalid_state: Przekazanie dispatch-1 nie jest przerwane (done).");
});

test("błąd listy zadań nie przerywa przekazania, a odrzucone zamknięcie zostawia zadanie do przeglądu", async () => {
  const target = bench();
  target.tasks.add("1");
  target.tasks.add("2");
  target.tasks.add("3");
  target.tasks.refuse = (change) => {
    if (change.taskId === "1" && change.status === "completed") return "Zamknięcie zadania #1 wymaga aktualnego dowodu.";
    return change.taskId === "2" && change.status === "in_progress" ? "magazyn zajęty" : null;
  };
  target.agents.reply = (request) => (request.tasks?.[0] === "3" ? { result: "WYNIK: NIEWYKONANE" } : { result: "WYNIK: WYKONANE" });
  const event = await call(target, { action: "run", on_done: "complete" });
  expect(event.text.split("\n")).toEqual([
    "dispatch-1 failed: 3 przekazane (1 review, 1 completed, 1 blocked), 0 odroczone",
    "#1 → #1 review — zamknięcie odrzucone: ERR internal: Zamknięcie zadania #1 wymaga aktualnego dowodu.; WYNIK: WYKONANE",
    "#2 → #2 completed — WYNIK: WYKONANE",
    "#3 → #3 blocked — agent zgłosił NIEWYKONANE; WYNIK: NIEWYKONANE",
  ]);
  expect(target.tasks.get("1")?.status).toBe("in_progress");
  expect(target.tasks.changes.filter((entry) => entry.id === "1").at(-1)?.change.note).toStartWith("dispatch-1: review — zamknięcie odrzucone");
});

test("równoległe wykonania dostają różne identyfikatory, a plan wykonuje się raz", async () => {
  const gates: Array<() => void> = [];
  const permission = (): Promise<{ behavior: "allow" }> => new Promise((resolve) => gates.push(() => resolve({ behavior: "allow" })));
  const target = bench({}, { overrides: { permission } });
  target.tasks.add("1");
  target.tasks.add("2");
  await call(target, { tasks: ["1"] });
  const runs = [{ action: "run", plan_id: "dispatch-1" }, { action: "run", plan_id: "dispatch-1" }, { action: "run", tasks: ["2"] }].map((input) => target.harness.executor.submit("TaskDispatch", input));
  await settle();
  expect(gates).toHaveLength(3);
  for (const open of gates) open();
  const texts = await Promise.all(runs.map(async (receipt) => (await target.harness.channel.result(receipt.id)).text.split("\n")[0]));
  expect(texts).toEqual(["dispatch-1 done: 1 przekazane (1 review), 0 odroczone, 0.10 USD", "ERR stale_plan: Plan dispatch-1 został już wykonany przez inne wywołanie. Polecenie plan tworzy nowy plan.", "dispatch-2 done: 1 przekazane (1 review), 0 odroczone, 0.10 USD"]);
  expect(target.agents.requests).toHaveLength(2);
});

test("odmowa uprawnień i brak usług", async () => {
  const denied = bench({}, { overrides: { permission: async () => ({ behavior: "ask" }) } });
  denied.tasks.add("1");
  expect((await call(denied, { action: "run" })).text).toBe("ERR permission_denied: Brak zgody na przekazanie zadań agentom.");
  expect(denied.agents.requests).toHaveLength(0);
  const refused = bench({}, { overrides: { permission: async () => ({ behavior: "deny", reason: "tryb odczytu" }) } });
  refused.tasks.add("1");
  expect((await call(refused, { action: "run" })).text).toBe("ERR permission_denied: Brak zgody na przekazanie zadań agentom: tryb odczytu.");

  const bare = createHarness(tools, { program: "tasks" });
  benches.push({ harness: bare, agents: new AgentsStub(), tasks: new TasksStub() });
  const receipt = bare.executor.submit("TaskDispatch", {});
  expect((await bare.channel.result(receipt.id)).text).toStartWith("ERR service_missing");
});

test("długie przekazanie dostaje timer i stan z postępem, a duży wynik zachowuje nagłówek", async () => {
  const clock = new ManualClock();
  const target = bench({ DANACO_TOOLS_TASKS_DISPATCH_MAX_AGENTS: "40" }, { clock });
  for (let id = 1; id <= 30; id += 1) target.tasks.add(String(id), { subject: "długi temat zadania numer " + id });
  target.agents.reply = () => null;
  const receipt = target.harness.executor.submit("TaskDispatch", { action: "run" });
  await target.agents.started(30);
  await settle();
  clock.advance(60_000);
  expect(target.harness.channel.of("timer")).toHaveLength(1);
  for (let number = 1; number <= 29; number += 1) target.agents.finish(number, { result: "opis wykonanej pracy numer " + number + "\nWYNIK: WYKONANE" });
  await settle();
  clock.advance(60_000);
  expect(target.harness.channel.of("status").at(-1)?.text).toContain("dispatch-1: 29/30 zakończone, działa: #30→#30");
  target.agents.finish(30, { result: "WYNIK: WYKONANE" });
  const event = await target.harness.channel.result(receipt.id);
  expect(event.text.split("\n")[0]).toBe("dispatch-1 done: 30 przekazane (30 review), 0 odroczone");
  expect(event.text).toMatch(/\[pominięto [0-9]+ zn\.; pełny wynik: \//);
  expect(event.resultPath.startsWith(target.harness.sessionDir)).toBe(true);
});
