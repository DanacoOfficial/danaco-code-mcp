// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, expect, test } from "bun:test";
import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { ManualClock } from "../../core/testing.ts";
import type { TestHarness } from "../../core/testing.ts";
import type { AgentEntry, BudgetEntry, TaskEntry } from "../index.ts";
import { call, dispose, releaseAll, sessionHarness } from "./support.ts";

const TASKS: TaskEntry[] = [
  { id: "1", subject: "Zbuduj rdzeń", status: "completed", summary: "gotowe" },
  { id: "2", subject: "Napisz testy", status: "in_progress", assignee: "wykonawca" },
  { id: "3", subject: "Scal gałąź", status: "pending", blockedBy: ["2"] },
  { id: "4", subject: "Opisz zmiany", status: "pending", overdue: true },
];

const AGENTS: AgentEntry[] = [
  { number: 1, state: "working", type: "wykonawca", model: "model-a", task: "testy" },
  { number: 2, state: "waiting", needsDecision: true, task: "wybór biblioteki" },
  { number: 3, state: "done" },
];

const BUDGET: BudgetEntry = { spent: 1.5, limit: 6, unit: "USD" };

function services(): Record<string, unknown> {
  return { tasks: { list: () => TASKS, revision: () => "r1" }, agents: { list: () => AGENTS }, cost: { budget: () => BUDGET } };
}

let harness: TestHarness;

afterEach(async () => {
  await dispose(harness);
});

test("pusta sesja: wiersz rozstrzygający, liczniki work i katalog wyników w limicie znaków", async () => {
  harness = sessionHarness();
  const event = await call(harness, "Status");
  const lines = event.text.split("\n");
  expect(lines[0]).toMatch(/^etag=[0-9a-f]{12} uwaga=0$/);
  expect(event.text).toContain("work: running 0, queued 0");
  expect(event.text).toContain("results: $DANACO_SESSION/native/results (");
  expect((event.data as { results: { dir: string } }).results.dir).toBe(join(harness.sessionDir, "native", "results"));
  expect((await call(harness, "Status", { verbosity: "verbose" })).text).toContain("results: " + join(harness.sessionDir, "native", "results"));
  expect(event.text).not.toContain("tasks:");
  expect(event.text).not.toContain("agents:");
  expect(event.text.length).toBeLessThanOrEqual(1000);
  expect(event.omitted).toBe(0);
  expect(event.resultPath.startsWith(harness.sessionDir)).toBe(true);
});

test("podłączone interfejsy: liczniki zadań, agentów, budżet i pozycje wymagające uwagi", async () => {
  harness = sessionHarness({ services: services() });
  const event = await call(harness, "Status");
  const lines = event.text.split("\n");
  expect(lines[0]).toMatch(/ uwaga=2$/);
  expect(lines[1]).toBe("! agent #2 czeka na decyzję: wybór biblioteki");
  expect(lines[2]).toBe("! zadanie 3 zablokowane: Scal gałąź (czeka na 2)");
  expect(event.text).toContain("tasks: open 3, in_progress 1, blocked 1, ready 1, done 1, overdue 1");
  expect(event.text).toContain("agents: working 1, waiting 1, done 1");
  expect(event.text).toContain("budget: 1.5 / 6 USD (25%)");
  expect(event.text).toContain("warning: zadania po terminie: 1");
});

test("błąd zadania w tle trafia do pozycji wymagających uwagi i liczników aktywności", async () => {
  harness = sessionHarness();
  await call(harness, "SessionProbe", { mode: "fail" });
  await call(harness, "SessionProbe");
  await call(harness, "SessionProbe", { mode: "big" });
  const event = await call(harness, "Status", { activity_lines: 2 });
  expect(event.text).toContain("! work-1 SessionProbe error: awaria próbna");
  expect(event.text).toContain("work: running 0, queued 0, done 2, error 1");
  expect(event.text).toContain("activity: 3, errors 1, cut 1");
  expect(event.text.split("\n").filter((line) => line.startsWith("  ")).length).toBe(2);
  expect(event.text).toMatch(/ {2}\d\d:\d\d:\d\d SessionProbe ok \S+ 5000zn\(-\d+\) work-3/);
});

test("unchanged_since potwierdza brak zmian, a własne wywołania pulpitu nie zmieniają etagu", async () => {
  harness = sessionHarness({ services: services() });
  const first = await call(harness, "Status");
  const etag = (first.data as { etag: string }).etag;
  const second = await call(harness, "Status", { unchanged_since: etag });
  expect(second.text).toBe("bez zmian etag=" + etag);
  await call(harness, "SessionProbe");
  const third = await call(harness, "Status", { unchanged_since: etag });
  expect(third.text.startsWith("etag=")).toBe(true);
  expect((third.data as { etag: string }).etag).not.toBe(etag);
});

test("sections zawęża pulpit, a nieznana sekcja jest odrzucana przy przyjęciu", async () => {
  harness = sessionHarness({ services: services() });
  const event = await call(harness, "Status", { sections: ["work", "agents"] });
  expect(event.text).toContain("work:");
  expect(event.text).toContain("agents:");
  expect(event.text).not.toContain("tasks:");
  expect(event.text).not.toContain("results:");
  expect(event.text.split("\n")[0]).toMatch(/uwaga=1$/);
  const receipt = harness.executor.submit("Status", { sections: ["jobs"] });
  expect(receipt.accepted).toBe(false);
  expect(receipt.text).toContain("ERR invalid_argument");
});

test("verbosity quiet daje jeden wiersz, verbose dodaje wykazy pozycji", async () => {
  harness = sessionHarness({ services: services() });
  const quiet = await call(harness, "Status", { verbosity: "quiet" });
  expect(quiet.text).toMatch(/^etag=[0-9a-f]+ uwaga=2 tasks=3\/1 work=0\+0 agents=1\/1$/);
  const verbose = await call(harness, "Status", { verbosity: "verbose" });
  expect(verbose.text).toContain("  2 in_progress Napisz testy @wykonawca");
  expect(verbose.text).toContain("  #1 working wykonawca model-a testy");
  expect(verbose.text).toContain("  #2 waiting wybór biblioteki");
});

test("format json zwraca obiekt pulpitu, fields wybiera pola, plik status.json leży w katalogu sesji", async () => {
  harness = sessionHarness({ services: services() });
  const whole = await call(harness, "Status", { format: "json", max_chars: 20000 });
  const parsed = JSON.parse(whole.text) as Record<string, unknown>;
  expect(Object.keys(parsed)).toEqual(expect.arrayContaining(["etag", "attention", "tasks", "work", "agents", "budget", "results", "warnings"]));
  const picked = await call(harness, "Status", { format: "json", fields: ["tasks.open", "work.running", "brak"] });
  expect(JSON.parse(picked.text)).toEqual({ tasks: { open: 3 }, work: { running: 0 } });
  const file = join(harness.sessionDir, "native", "session", "status.json");
  expect(existsSync(file)).toBe(true);
  expect((JSON.parse(readFileSync(file, "utf8")) as { session: string }).session).not.toBe("");
});

test("zadanie długie z timerem jest w sekcji timers i w wykazie work", async () => {
  const clock = new ManualClock();
  harness = sessionHarness({ clock });
  const receipt = harness.executor.submit("SessionProbe", { mode: "hold" });
  await Bun.sleep(5);
  clock.advance(61_000);
  const event = await call(harness, "Status", { verbosity: "verbose", sections: ["work", "timers"] });
  expect(event.text).toContain("work: running 1, queued 0, timers 1");
  expect(event.text).toContain("timers: 1");
  expect(event.text).toContain("  " + receipt.id + " SessionProbe running 1m1s trwa próba");
  releaseAll();
  await harness.channel.result(receipt.id);
});

test("sekcja changes liczy operacje magazynu zmian możliwe do cofnięcia", async () => {
  harness = sessionHarness();
  const target = join(harness.sessionDir, "plik.txt");
  await call(harness, "SessionProbe", { mode: "edit", path: target });
  const event = await call(harness, "Status", { sections: ["changes"], verbosity: "verbose" });
  expect(event.text).toContain("changes: operacji 1, plików 1 (+2 −0), do cofnięcia 1; ostatnia op-1 SessionProbe");
  expect(event.text).toContain("  op-1 SessionProbe +2 −0 zmiana próbna");
  const data = event.data as { changes: { operations: number } };
  expect(data.changes.operations).toBe(1);
});

test("błąd interfejsu daje ostrzeżenie zamiast błędu narzędzia", async () => {
  const failing = {
    tasks: {
      list: () => {
        throw new Error("magazyn niedostępny");
      },
    },
    agents: { list: () => Promise.reject(new Error("brak połączenia")) },
    cost: {
      budget: () => {
        throw new Error("brak danych");
      },
    },
  };
  harness = sessionHarness({ services: failing });
  const event = await call(harness, "Status");
  expect(event.isError).toBe(false);
  expect(event.text).toContain("warning: zadania: błąd odczytu (magazyn niedostępny)");
  expect(event.text).toContain("warning: agenci: błąd odczytu (brak połączenia)");
  expect(event.text).toContain("warning: budżet: błąd odczytu (brak danych)");
});

test("budżet bez limitu i ukryte pozycje wymagające uwagi", async () => {
  const many: AgentEntry[] = [1, 2, 3, 4, 5].map((number) => ({ number, state: "waiting", needsDecision: true }));
  harness = sessionHarness({ services: { agents: { list: () => many }, cost: { budget: () => ({ spent: 2, limit: null, unit: "USD" }) } } });
  const event = await call(harness, "Status");
  expect(event.text.split("\n")[0]).toMatch(/uwaga=5$/);
  expect(event.text).toContain("! … +2");
  expect(event.text).toContain("budget: 2 / bez limitu");
});

test("ustawienia Operatora: wyłączenie narzędzia i górna granica activity_lines", async () => {
  harness = sessionHarness({ env: { DANACO_TOOLS_SESSION_STATUS_ENABLED: "0" } });
  const disabled = await call(harness, "Status");
  expect(disabled.text).toContain("ERR disabled");
  await dispose(harness);
  harness = sessionHarness({ env: { DANACO_TOOLS_SESSION_ACTIVITY_LINES_MAX: "5" } });
  const over = await call(harness, "Status", { activity_lines: 6 });
  expect(over.isError).toBe(false);
  expect(over.text.split("\n").at(-1)).toBe("activity_lines: 6 obniżono do limitu Operatora 5");
  expect((over.data as { activity_lines: number }).activity_lines).toBe(5);
  const within = await call(harness, "Status", { activity_lines: 5 });
  expect(within.text).not.toContain("obniżono");
  const none = await call(harness, "Status", { activity_lines: 0, sections: ["activity"] });
  expect(none.isError).toBe(false);
});

test("pulpit dużej sesji mieści wiersz rozstrzygający i liczniki w 1000 znaków", async () => {
  harness = sessionHarness({ services: services() });
  for (let index = 0; index < 40; index += 1) await call(harness, index % 4 === 0 ? "TestProbe" : "SessionProbe", { mode: index % 5 === 0 ? "fail" : "ok" });
  const event = await call(harness, "Status", { activity_lines: 50, verbosity: "verbose" });
  expect(event.text.split("\n")[0]).toMatch(/^etag=[0-9a-f]+ uwaga=10$/);
  expect(event.omitted).toBeGreaterThan(0);
  expect(event.text).toContain("tasks: open 3");
  expect(event.text).toContain("work: running 0, queued 0, done 32, error 8");
  expect(event.text).toContain("pełny wynik: " + event.resultPath);
  expect(readFileSync(event.resultPath, "utf8")).toContain("results: ");
});

test("sekcja activity liczy zadania zakończone kodem wyjścia różnym od zera", async () => {
  harness = sessionHarness();
  await call(harness, "SessionProbe", { mode: "exit" });
  const event = await call(harness, "Status", { sections: ["activity"], activity_lines: 1 });
  expect(event.text).toContain("activity: 1, exited 1");
  expect(event.text).toMatch(/SessionProbe ok \S+ \d+zn work-1 exit=3$/);
});
