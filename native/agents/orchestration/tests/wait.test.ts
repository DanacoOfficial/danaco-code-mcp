// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, expect, test } from "bun:test";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { contextual } from "../../../core/index.ts";
import type { NoticeEvent, ResultEvent } from "../../../core/index.ts";
import { ManualClock, createHarness } from "../../../core/testing.ts";
import type { TestHarness } from "../../../core/testing.ts";
import { disarmSession } from "../barrier.ts";
import type { BarrierRecord } from "../barrier.ts";
import { tools } from "../index.ts";
import type { AgentsPort } from "../ports.ts";
import { AgentsStub } from "./stubs.ts";

interface Bench {
  harness: TestHarness;
  agents: AgentsStub;
  clock: ManualClock;
}

const benches: Bench[] = [];

function bench(env: Record<string, string> = {}, agents = new AgentsStub()): Bench {
  const clock = new ManualClock();
  const harness = createHarness(tools, { program: "agents", env, clock, services: { agents } });
  const created = { harness, agents, clock };
  benches.push(created);
  return created;
}

/** Zdarzenia rozstrzygnięcia barier doręczone dotąd kanałem. */
function notices(target: Bench): NoticeEvent[] {
  return target.harness.channel.of("notice") as NoticeEvent[];
}

/** Zdarzenie rozstrzygnięcia bariery zarejestrowanej wywołaniem o podanym identyfikatorze. */
async function closed(target: Bench, work: string): Promise<NoticeEvent> {
  return (await target.harness.channel.next((item) => item.type === "notice" && item.id === work)) as NoticeEvent;
}

async function call(target: Bench, input: Record<string, unknown>): Promise<ResultEvent> {
  const receipt = target.harness.executor.submit("AgentWait", input);
  expect(receipt.accepted).toBe(true);
  return target.harness.channel.result(receipt.id);
}

function results(target: Bench): ResultEvent[] {
  return target.harness.channel.of("result") as ResultEvent[];
}

function barrierFile(target: Bench, id: string): BarrierRecord {
  return JSON.parse(readFileSync(join(target.harness.sessionDir, "native", "agents", "wait", id + ".json"), "utf8")) as BarrierRecord;
}

afterEach(async () => {
  for (const created of benches.splice(0)) {
    await created.harness.executor.shutdown();
    created.harness.cleanup();
  }
});

test("rejestracja kończy się przed zakończeniem agentów, a spełnienie daje jedno zdarzenie", async () => {
  const target = bench();
  for (const number of [1, 2, 3]) target.agents.add(number);
  const receipt = target.harness.executor.submit("AgentWait", { agents: [1, 2, 3], label: "przegląd" });
  expect(receipt.state).not.toBe("rejected");
  const registered = await target.harness.channel.result(receipt.id);
  expect(target.agents.running()).toEqual([1, 2, 3]);
  expect(registered.state).toBe("done");
  expect(registered.text).toBe("wait-1 waiting (all): 0/3 zakończonych, przegląd; jedno zdarzenie nadejdzie samoczynnie po rozstrzygnięciu warunku");
  expect(registered.data).toEqual({ barrier_id: "wait-1", state: "waiting" });

  target.agents.finish(1, { result: "pierwszy gotowy\nszczegóły", cost_usd: 0.25 });
  target.agents.finish(2, { state: "error", result: "awaria kompilacji" });
  expect(results(target)).toHaveLength(1);
  target.clock.advance(125_000);
  target.agents.finish(3);
  const event = await closed(target, "work-1");
  expect(event.tool).toBe("AgentWait");
  expect(event.command).toBe("register");
  expect(event.topic).toBe("barrier");
  expect(event.data).toEqual({ barrier_id: "wait-1", state: "met", agents: [1, 2, 3] });
  expect(event.text).toBe(["wait-1 met (all): 3/3 zakończonych, po 2 min 5 s, przegląd", "#1 done 0.25 USD — pierwszy gotowy", "#2 error — awaria kompilacji", "#3 done"].join("\n"));
  expect(results(target)).toHaveLength(1);
  expect(barrierFile(target, "wait-1")).toMatchObject({ state: "met", delivery: "barrier", registered_by: "work-1" });
  expect(target.agents.listeners).toBe(0);
  target.agents.add(3);
  target.agents.finish(3);
  expect(notices(target)).toHaveLength(1);
  expect(target.harness.executor.works()).toHaveLength(1);
});

test("warunek any i count z M", async () => {
  const target = bench();
  for (const number of [1, 2, 3, 4]) target.agents.add(number);
  await call(target, { agents: [1, 2], mode: "any" });
  const counted = await call(target, { agents: [1, 2, 3, 4, 4], mode: "count", count: 3 });
  expect(counted.text).toStartWith("wait-2 waiting (3 z 4): 0/4 zakończonych");
  target.agents.finish(2);
  const any = await closed(target, "work-1");
  expect(any.text.split("\n")).toEqual(["wait-1 met (any): 1/2 zakończonych, po 0 ms", "#1 running", "#2 done"]);
  target.agents.finish(1);
  expect(notices(target)).toHaveLength(1);
  target.agents.finish(4, { state: "stopped" });
  const event = await closed(target, "work-2");
  expect(event.text.split("\n")[0]).toBe("wait-2 met (3 z 4): 3/4 zakończonych, po 0 ms");
});

test("termin zamyka barierę stanem expired z bieżącym stanem agentów", async () => {
  const target = bench();
  target.agents.add(1);
  target.agents.add(2);
  const registered = await call(target, { agents: [1, 2], deadline_s: 600 });
  expect(registered.text).toStartWith("wait-1 waiting (all): 0/2 zakończonych, termin za 10 min 0 s;");
  target.agents.finish(1);
  target.clock.advance(599_000);
  expect(notices(target)).toHaveLength(0);
  target.clock.advance(1_000);
  const event = await closed(target, "work-1");
  expect(event.text.split("\n")).toEqual(["wait-1 expired (all): 1/2 zakończonych, po 10 min 0 s", "#1 done", "#2 running"]);
  target.agents.finish(2);
  expect(notices(target)).toHaveLength(1);
});

test("success_only zamyka barierę stanem unreachable, gdy warunek nie może się spełnić", async () => {
  const target = bench();
  target.agents.add(1);
  target.agents.add(2);
  await call(target, { agents: [1, 2], success_only: true });
  target.agents.finish(1, { state: "error", result: "błąd" });
  const event = await closed(target, "work-1");
  expect(event.data).toMatchObject({ state: "unreachable" });
  expect((await call(target, { action: "status", barrier_id: "wait-1" })).isError).toBe(true);
  expect(event.text.split("\n")[0]).toBe("wait-1 unreachable (all, tylko udane): 1/2 zakończonych, po 0 ms");
  await call(target, { agents: [2], mode: "any", success_only: true });
  target.agents.finish(2);
  const met = await closed(target, "work-3");
  expect(met.text.split("\n")[0]).toBe("wait-2 met (any, tylko udane): 1/1 zakończonych, po 0 ms");
});

test("warunek spełniony przy rejestracji nie daje osobnego zdarzenia", async () => {
  const target = bench();
  target.agents.add(1, { state: "done", result: "gotowe" });
  target.agents.add(2);
  const event = await call(target, { agents: [1, 2], mode: "any" });
  expect(event.text.split("\n")).toEqual(["wait-1 met (any): 1/2 zakończonych, po 0 ms", "#1 done — gotowe", "#2 running", "warunek rozstrzygnięty przy rejestracji; osobne zdarzenie nie nadejdzie"]);
  target.agents.finish(2);
  expect(notices(target)).toHaveLength(0);
  expect(barrierFile(target, "wait-1").delivery).toBe("work-1");
});

test("bez parametru agents bariera obejmuje wszystkich działających agentów", async () => {
  const target = bench();
  target.agents.add(1, { state: "done" });
  target.agents.add(2);
  target.agents.add(3);
  await call(target, {});
  expect(barrierFile(target, "wait-1").agents).toEqual([2, 3]);
  target.agents.finish(2);
  target.agents.finish(3);
  expect((await call(target, {})).text).toStartWith("ERR no_agents");
});

test("status, list i cancel", async () => {
  const target = bench();
  target.agents.add(1);
  expect((await call(target, { action: "list" })).text).toBe("brak czynnych barier");
  expect((await call(target, { action: "list", all: true })).text).toBe("brak barier w sesji");
  await call(target, { agents: [1], deadline_s: 60 });
  await call(target, { agents: [1], mode: "any" });
  expect((await call(target, { action: "status", barrier_id: "wait-1" })).text).toBe("wait-1 waiting (all): 0/1 zakończonych, termin za 1 min 0 s\n#1 running");
  expect((await call(target, { action: "list" })).text.split("\n")).toHaveLength(2);
  expect((await call(target, { action: "cancel", barrier_id: "wait-1" })).text).toBe("wait-1 cancelled: zdarzenie nie nadejdzie");
  expect((await call(target, { action: "cancel", barrier_id: "wait-1" })).text).toBe("wait-1 cancelled: bariera już rozstrzygnięta");
  target.clock.advance(120_000);
  expect(notices(target)).toHaveLength(0);
  expect((await call(target, { action: "list" })).text).toStartWith("wait-2 waiting (any)");
  expect((await call(target, { action: "list", all: true })).text.split("\n")[0]).toStartWith("wait-1 cancelled (all)");
  expect((await call(target, { action: "status", barrier_id: "wait-7" })).text).toStartWith("ERR not_found: Brak bariery wait-7.");
  expect((await call(target, { action: "cancel", barrier_id: "wait-7" })).text).toStartWith("ERR not_found");
});

test("błędy rejestracji i limity Operatora", async () => {
  const target = bench({ DANACO_TOOLS_AGENTS_WAIT_MAX_ACTIVE: "1", DANACO_TOOLS_AGENTS_WAIT_DEADLINE_MAX_S: "30" });
  target.agents.add(1);
  expect((await call(target, { agents: [1, 8, 9] })).text).toBe("ERR not_found: Brak agentów: #8, #9.");
  expect((await call(target, { agents: [1], count: 1 })).text).toStartWith("ERR invalid_argument: Parametr count wymaga mode=count.");
  expect((await call(target, { agents: [1], mode: "count" })).text).toStartWith("ERR invalid_argument: Warunek count wymaga parametru count.");
  expect((await call(target, { agents: [1], mode: "count", count: 2 })).text).toStartWith("ERR invalid_argument: Parametr count (2) przekracza liczbę agentów (1).");
  expect(target.harness.executor.submit("AgentWait", { agents: [] }).accepted).toBe(false);
  expect((await call(target, { agents: [1] })).text).toContain("termin za 30.0 s");
  expect((await call(target, { agents: [1], deadline_s: 20 })).text).toStartWith("ERR limit: Liczba czynnych barier osiągnęła limit Operatora (1).");
  await call(target, { action: "cancel", barrier_id: "wait-1" });
  expect((await call(target, { agents: [1], deadline_s: 500 })).text).toContain("termin za 30.0 s");
});

test("bariera zapisana w sesji jest uzbrajana ponownie po ponownym uruchomieniu procesu", async () => {
  const first = bench();
  first.agents.add(1);
  first.agents.add(2);
  await call(first, { agents: [1, 2], deadline_s: 100 });
  await call(first, { agents: [2], deadline_s: 5 });
  await call(first, { agents: [1], mode: "any" });

  const agents = new AgentsStub();
  agents.add(1, { state: "done", result: "po restarcie" });
  agents.add(2);
  const clock = new ManualClock(first.clock.now() + 10_000);
  expect(disarmSession(first.harness.sessionDir)).toBe(3);
  expect(first.agents.listeners).toBe(0);
  const second = createHarness(tools, { program: "agents", clock, services: { agents }, overrides: { env: { ...first.harness.env } } });
  const restarted = { harness: second, agents, clock };
  benches.push(restarted);
  const receipt = second.executor.submit("AgentWait", { action: "list" });
  const list = await second.channel.result(receipt.id);
  expect(list.text).toStartWith("wait-1 waiting (all): 1/2 zakończonych, termin za 1 min 30 s");
  expect(notices(restarted).map((event) => (event.data as { barrier_id: string; state: string }).barrier_id + " " + (event.data as { state: string }).state)).toEqual(["wait-2 expired", "wait-3 met"]);
  agents.finish(2);
  expect(notices(restarted)).toHaveLength(3);
  const delivered = notices(restarted).find((event) => event.text.startsWith("wait-1 met"));
  expect(delivered?.text.split("\n")[1]).toBe("#1 done — po restarcie");
  expect(notices(first)).toHaveLength(0);
});

test("kolejne polecenia nie uzbrajają tej samej bariery ponownie, gdy usługa agentów powstaje dla każdego wywołania", async () => {
  const agents = new AgentsStub();
  const perCall = contextual((): AgentsPort => ({
    start: (request) => agents.start(request),
    get: (number) => agents.get(number),
    list: () => agents.list(),
    stop: (number, reason) => agents.stop(number, reason),
    subscribe: (listener) => agents.subscribe(listener),
  }));
  const clock = new ManualClock();
  const target = { harness: createHarness(tools, { program: "agents", clock, services: { agents: perCall } }), agents, clock };
  benches.push(target);
  target.agents.add(1);
  await call(target, { agents: [1] });
  await call(target, { action: "list" });
  await call(target, { action: "status", barrier_id: "wait-1" });
  expect(target.agents.listeners).toBe(1);
  target.agents.finish(1);
  expect(notices(target)).toHaveLength(1);
});

test("bariery dwóch sesji w jednym procesie są rozdzielone", async () => {
  const first = bench();
  const second = bench();
  first.agents.add(1);
  second.agents.add(1);
  await call(first, { agents: [1] });
  await call(second, { agents: [1] });
  second.agents.finish(1);
  expect(notices(second)).toHaveLength(1);
  expect(notices(first)).toHaveLength(0);
  expect(barrierFile(first, "wait-1").state).toBe("waiting");
  expect(disarmSession(first.harness.sessionDir)).toBe(1);
});

test("bariera działa bez usługi wykonawcy, a brak usługi agentów odrzuca rejestrację", async () => {
  const target = bench();
  target.agents.add(1);
  expect((await call(target, { agents: [1] })).text).toStartWith("wait-1 waiting");
  target.agents.finish(1);
  expect((await closed(target, "work-1")).text).toStartWith("wait-1 met");
  const harness = createHarness(tools, { program: "agents" });
  benches.push({ harness, agents: new AgentsStub(), clock: new ManualClock() });
  const receipt = harness.executor.submit("AgentWait", { agents: [1] });
  expect((await harness.channel.result(receipt.id)).text).toStartWith("ERR service_missing");
});
