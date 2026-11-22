// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, expect, test } from "bun:test";
import { mkdirSync } from "node:fs";
import { join } from "node:path";
import { agentsHarness, task } from "./helpers.ts";
import type { AgentsHarness } from "./helpers.ts";

let harness: AgentsHarness;

afterEach(async () => {
  await harness.executor.shutdown();
  harness.cleanup();
});

function initRepository(directory: string): void {
  mkdirSync(directory, { recursive: true });
  const env = { ...process.env, GIT_AUTHOR_NAME: "Test", GIT_AUTHOR_EMAIL: "test@example.com", GIT_COMMITTER_NAME: "Test", GIT_COMMITTER_EMAIL: "test@example.com" };
  for (const args of [["init", "-q"], ["commit", "-q", "--allow-empty", "-m", "start"]]) Bun.spawnSync(["git", ...args], { cwd: directory, env });
}

test("AgentStop kończy turę wskazaną przez work_id, a wynik częściowy nadchodzi sam", async () => {
  harness = agentsHarness();
  const started = harness.submit("AgentStart", { task: task("FAKE:hang") });
  await harness.working(1);
  expect(harness.executor.work(started)?.note).toContain("#1 krok 1 0.00$ Bash: ls -la");
  const working = await harness.run("AgentResult", { number: 1 });
  expect(working.text).toStartWith("#1 working");
  expect(working.text).toContain("krok 1: Bash: ls -la");
  const stopped = await harness.run("AgentStop", { work_id: started });
  expect(stopped.text).toStartWith("#1 stopped");
  const partial = await harness.channel.result(started);
  expect(partial.state).toBe("stopped");
  expect(partial.text).toContain("#1 stopped");
  expect(partial.text).toContain("błąd: zatrzymano przez AgentStop");
  expect(partial.text).toContain("Wynik częściowy");
  const again = await harness.run("AgentStop", { number: 1 });
  expect(again.text).toContain("#1 stopped");
  expect(again.text).toContain("bez zmiany stanu");
  expect((await harness.run("AgentStop", { all: true })).text).toBe("Brak pracujących agentów.");
  expect((await harness.run("AgentStop", {})).text).toContain("ERR invalid_argument");
  const resumed = await harness.run("AgentSend", { number: 1, text: "Wróć do pracy" });
  expect(resumed.text).toStartWith("#1 finished");
});

test("AgentStop all zatrzymuje wszystkich pracujących i tworzy punkt kontrolny zmian poza rewizją", async () => {
  const checkpoints: unknown[] = [];
  const git = {
    checkpoint: (request: unknown) => {
      checkpoints.push(request);
      return { id: "cp-1" };
    },
  };
  harness = agentsHarness({}, { services: { git } });
  const repository = join(harness.sessionDir, "repo");
  initRepository(repository);
  harness.submit("AgentStart", { task: task("FAKE:write=brudny.txt FAKE:hang"), directory: repository });
  harness.submit("AgentStart", { task: task("FAKE:hang") });
  await harness.working(1);
  await harness.working(2);
  const stopped = await harness.run("AgentStop", { all: true });
  expect(stopped.text).toContain("#1 stopped");
  expect(stopped.text).toContain("#2 stopped");
  expect(stopped.text).toContain("poza rewizją: 1 plików (brudny.txt)");
  expect(stopped.text).toContain("punkt kontrolny: cp-1");
  expect(checkpoints).toEqual([{ directory: repository, label: "agent-1-stop" }]);
});

test("zatrzymanie bez usługi git podaje notę o pominiętym punkcie kontrolnym", async () => {
  harness = agentsHarness();
  const repository = join(harness.sessionDir, "repo");
  initRepository(repository);
  harness.submit("AgentStart", { task: task("FAKE:write=brudny.txt FAKE:hang"), directory: repository });
  await harness.working(1);
  const stopped = await harness.run("AgentStop", { numbers: [1] });
  expect(stopped.text).toContain("punkt kontrolny pominięty: brak usługi git");
});

test("interrupt przerywa krok i doręcza korektę, a jej wynik wraca z AgentSend", async () => {
  harness = agentsHarness();
  const started = harness.submit("AgentStart", { task: task("FAKE:hang") });
  await harness.working(1);
  const reply = await harness.run("AgentSend", { number: 1, text: "Zmień podejście", interrupt: true });
  const first = await harness.channel.result(started);
  expect(first.text).toContain("przerwano krok korektą z AgentSend");
  expect(reply.text).toStartWith("#1 finished");
  expect(reply.text).toContain("krok przerwany, wiadomość doręczona");
  expect(reply.text).toContain("resume Zmień podejście");
});

test("wiadomość do pracującego agenta czeka na koniec tury i przepada po zatrzymaniu agenta", async () => {
  harness = agentsHarness();
  harness.submit("AgentStart", { task: task("FAKE:hang") });
  await harness.working(1);
  const queued = harness.submit("AgentSend", { number: 1, text: "Po turze zrób raport" });
  await Bun.sleep(50);
  expect(harness.executor.work(queued)?.state).toBe("running");
  await harness.run("AgentStop", { number: 1 });
  const outcome = await harness.channel.result(queued);
  expect(outcome.isError).toBe(true);
  expect(outcome.text).toContain("ERR stopped: Agent #1 został zatrzymany przed doręczeniem wiadomości.");
  expect(harness.record(1)?.state).toBe("stopped");
});

test("kolizja write_scope z pracującym agentem jest odmową z numerem agenta", async () => {
  harness = agentsHarness();
  const scope = join(harness.sessionDir, "projekt");
  mkdirSync(join(scope, "modul"), { recursive: true });
  harness.submit("AgentStart", { task: task("FAKE:hang"), write_scope: [scope] });
  await harness.working(1);
  const refused = await harness.run("AgentStart", { task: task(), write_scope: [join(scope, "modul")] });
  expect(refused.text).toContain("ERR scope_conflict");
  expect(refused.text).toContain("agenta #1");
  expect((await harness.run("AgentStart", { task: task(), write_scope: ["/"] })).text).toContain("zbyt ogólna");
  const listed = await harness.run("AgentList", {});
  expect(listed.text).toContain("#1 working ogolny");
  expect(listed.text).toContain("zapis=" + scope);
  expect(listed.text).toContain("razem 1, pracuje 1 z 5, koszt 0.00$");
});

test("limity Operatora: równoległość, głębokość, długość zadania, tury i budżet parametru", async () => {
  harness = agentsHarness({ DANACO_TOOLS_AGENTS_MAX_PARALLEL: "1", DANACO_TOOLS_AGENTS_MAX_TURNS: "10", DANACO_TOOLS_AGENTS_MAX_BUDGET_USD: "5" });
  expect((await harness.run("AgentStart", { task: "za krótkie" })).text).toContain("ERR invalid_argument: task");
  expect((await harness.run("AgentStart", { task: task(), max_turns: 11 })).text).toContain("ERR limit: max_turns");
  expect((await harness.run("AgentStart", { task: task(), budget_usd: 6 })).text).toContain("ERR limit: budget_usd");
  expect((await harness.run("AgentStart", { task: task(), directory: "wzgledny" })).text).toContain("ERR invalid_argument: directory");
  harness.submit("AgentStart", { task: task("FAKE:hang") });
  await harness.working(1);
  expect((await harness.run("AgentStart", { task: task() })).text).toContain("ERR limit: W sesji pracuje już 1 agentów (limit 1)");
  await harness.executor.shutdown();
  harness.cleanup();
  harness = agentsHarness({ DANACO_SUBAGENT: "1" });
  expect((await harness.run("AgentStart", { task: task() })).text).toContain("ERR permission_denied: Agent w tle nie uruchamia");
});

test("wznowienie respektuje limit równoległości i limit tur agenta", async () => {
  harness = agentsHarness({ DANACO_TOOLS_AGENTS_MAX_PARALLEL: "1" });
  await harness.run("AgentStart", { task: task(), max_turns: 3 });
  expect((await harness.run("AgentSend", { number: 1, text: "Jeszcze raz" })).text).toContain("ERR limit: Agent #1 wyczerpał limit 3 tur.");
  await harness.run("AgentStart", { task: task() });
  harness.submit("AgentStart", { task: task("FAKE:hang") });
  await harness.working(3);
  expect((await harness.run("AgentSend", { number: 2, text: "Jeszcze raz" })).text).toContain("ERR limit: W sesji pracuje już 1 agentów");
});

test("przekroczenie budżetu zatrzymuje agenta i doręcza wynik częściowy", async () => {
  harness = agentsHarness();
  const event = await harness.run("AgentStart", { task: task("FAKE:midcost=5"), budget_usd: 1 });
  expect(event.state).toBe("stopped");
  expect(event.text).toStartWith("#1 stopped");
  expect(event.text).toContain("przekroczono budżet 1.00$");
  expect(event.text).toContain("5.00$");
  expect((await harness.run("AgentSend", { number: 1, text: "Kontynuuj pracę" })).text).toContain("ERR budget: Agent #1 wyczerpał budżet");
});

test("budżet sesji Operatora blokuje start po wyczerpaniu i jest widoczny w wykazie", async () => {
  harness = agentsHarness({ DANACO_TOOLS_AGENTS_BUDGET_USD_TOTAL: "1" });
  await harness.run("AgentStart", { task: task("FAKE:cost=0.6") });
  const listed = await harness.run("AgentList", {});
  expect(listed.text).toContain("koszt 0.60$, budżet pozostały 0.40$");
  const second = await harness.run("AgentStart", { task: task("FAKE:midcost=0.7") });
  expect(second.text).toContain("przekroczono budżet 0.40$");
  expect((await harness.run("AgentStart", { task: task() })).text).toContain("ERR budget: Budżet agentów sesji jest wyczerpany");
});

test("AgentList filtruje stany i zwija agentów bez zmian od poprzedniego wykazu", async () => {
  harness = agentsHarness();
  expect((await harness.run("AgentList", {})).text).toBe("Brak agentów w tej sesji.");
  await harness.run("AgentStart", { task: task(), description: "pierwszy cel" });
  await harness.run("AgentStart", { task: task("FAKE:error") });
  const first = await harness.run("AgentList", {});
  expect(first.text).toContain("#1 finished ogolny");
  expect(first.text).toContain("pierwszy cel");
  expect(first.text).toContain("#2 failed ogolny");
  const second = await harness.run("AgentList", {});
  expect(second.text).toBe("bez zmian od poprzedniego wykazu: #1 finished, #2 failed\nrazem 2, pracuje 0 z 5, koszt 0.50$");
  expect((await harness.run("AgentList", { state: "failed" })).text).toStartWith("#2 failed");
  expect((await harness.run("AgentList", { state: "ready" })).text).toStartWith("#1 finished");
  expect((await harness.run("AgentList", { state: "working" })).text).toStartWith("Brak agentów w stanie working.");
  expect(harness.executor.submit("AgentList", { wait_s: 3 }).accepted).toBe(false);
  expect(harness.executor.submit("AgentResult", { number: 1, wait_s: 3 }).accepted).toBe(false);
});

test("odmowa bramki uprawnień zatrzymuje uruchomienie agenta", async () => {
  harness = agentsHarness({}, { overrides: { permission: async () => ({ behavior: "deny", reason: "polityka" }) } });
  const event = await harness.run("AgentStart", { task: task() });
  expect(event.text).toContain("ERR permission_denied: Brak zgody na wywołanie AgentStart: polityka.");
  expect(harness.record(1)).toBeNull();
});

test("podpowiedź braku wskazania agenta wymienia wyłącznie parametry wywołanego narzędzia", async () => {
  harness = agentsHarness();
  const stop = await harness.run("AgentStop", {});
  expect(stop.text).toContain("ERR invalid_argument: Brak wskazania agenta.");
  expect(stop.text).toContain("Podaj number, numbers, work_id albo all.");
  const send = await harness.run("AgentSend", { text: "Podaj stan pracy" });
  expect(send.text).toContain("ERR invalid_argument: Brak wskazania agenta.");
  expect(send.text).toContain("Podaj number, numbers albo work_id.");
  expect(send.text).not.toContain("all");
  const result = await harness.run("AgentResult", {});
  expect(result.text).toContain("ERR invalid_argument: Brak wskazania agenta.");
  expect(result.text).toContain("Podaj number albo work_id.");
  expect(result.text).not.toContain("numbers");
});

test("AgentStop i AgentSend sumują wskazania number, numbers i work_id, a AgentResult odrzuca dwóch agentów", async () => {
  harness = agentsHarness();
  harness.submit("AgentStart", { task: task("FAKE:hang") });
  harness.submit("AgentStart", { task: task("FAKE:hang") });
  const third = harness.submit("AgentStart", { task: task("FAKE:hang") });
  await harness.working(1);
  await harness.working(2);
  await harness.working(3);
  const single = await harness.run("AgentResult", { number: 1, work_id: third });
  expect(single.text).toContain("ERR invalid_argument: Wskazania number i work_id dotyczą różnych agentów.");
  const stopped = await harness.run("AgentStop", { number: 1, numbers: [2], work_id: third });
  expect(stopped.text.split("\n").filter((line) => /^#\d+ stopped/.test(line))).toHaveLength(3);
  for (const number of [1, 2, 3]) expect(harness.record(number)?.state).toBe("stopped");
  const sent = await harness.run("AgentSend", { number: 1, numbers: [2, 1], work_id: third, text: "Dokończ pracę" });
  for (const number of [1, 2, 3]) expect(sent.text).toContain("#" + String(number) + " finished");
});
