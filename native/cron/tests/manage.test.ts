// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, expect, test } from "bun:test";
import { existsSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { systemClock } from "../../core/index.ts";
import { cronHarness } from "./helpers.ts";
import type { CronHarness } from "./helpers.ts";

let active: CronHarness | null = null;

function open(options: Parameters<typeof cronHarness>[0] = {}): CronHarness {
  active = cronHarness(options);
  return active;
}

/** Tworzy potok nazwany; polecenie `cat` na nim trwa do chwili zapisu albo zatrzymania. */
function blocker(cron: CronHarness, name = "blokada"): { command: string; release(): void } {
  const path = join(cron.harness.sessionDir, name);
  Bun.spawnSync(["mkfifo", path]);
  return { command: "cat " + path, release: () => writeFileSync(path, "zwolniono\n") };
}

async function untilRunning(cron: CronHarness, id: string): Promise<string> {
  for (;;) {
    const listed = await cron.call("CronList", { format: "json", fields: ["id", "running"] });
    const row = (JSON.parse(listed.text) as Array<{ id: string; running: string | null }>).find((item) => item.id === id);
    const record = row?.running == null ? undefined : cron.harness.executor.work(row.running);
    if (record !== undefined && record.pids.length > 0) return record.id;
    await new Promise((resolve) => setImmediate(resolve));
  }
}

afterEach(async () => {
  await active?.close();
  active = null;
});

test("szczegóły zadania: wiersz stanu, akcja i ostatnie uruchomienia z plikiem wyjścia", async () => {
  const cron = open();
  await cron.call("CronCreate", { schedule: "every 1m", command: "echo a", confirm_command: true, max_runs: 9, overlap: "queue", deliver: "none" });
  for (let round = 1; round <= 6; round += 1) {
    cron.clock.advance(60_000);
    expect(await cron.outcomes("cron-1 #" + round + " ")).toHaveLength(1);
  }
  expect(cron.harness.channel.of("result").filter((event) => event.text.startsWith("cron-1 #"))).toHaveLength(0);
  const details = await cron.call("CronList", { id: "cron-1", max_chars: 4000 });
  const lines = details.text.split("\n");
  expect(lines[0]).toBe("cron-1 active every 1m następne 08:07 ostatnie 0 (6×)");
  expect(lines[1]).toBe("  polecenie: echo a (max 9×, limit 900 s, deliver none, overlap queue)");
  expect(lines).toHaveLength(7);
  expect(lines[2]).toMatch(/^ {2}08:06 termin OK \S+ m?s work-\d+ \/.+\.stdout$/);
  expect(lines[6]).toStartWith("  08:02 termin OK");
  expect((details.data as Array<{ history: unknown[] }>)[0]?.history).toHaveLength(5);
  expect((await cron.call("CronList", { id: "cron-7" })).text).toStartWith("ERR not_found");
});

test("wykaz: pola wybrane, postać json i filtr stanu", async () => {
  const cron = open();
  await cron.call("CronCreate", { schedule: "0 9 * * mon", message: "tydzień", name: "plan" });
  await cron.call("CronCreate", { at: "1h", message: "raz" });
  const fields = await cron.call("CronList", { fields: ["id", "state", "next_run"] });
  expect(fields.text).toBe("id=cron-1 state=active next_run=2027-01-18T09:00:00\nid=cron-2 state=active next_run=2027-01-15T09:00:00");
  const json = JSON.parse((await cron.call("CronList", { format: "json", state: "active" })).text) as Array<Record<string, unknown>>;
  expect(json).toHaveLength(2);
  expect(json[0]).toMatchObject({ id: "cron-1", name: "plan", schedule: "0 9 * * mon", action: "message", message: "tydzień", deliver: "always", overlap: "skip" });
  expect(JSON.parse((await cron.call("CronList", { format: "json", state: "expired" })).text)).toEqual([]);
  expect((await cron.call("CronList")).text).toBe("cron-1 [plan] active 0 9 * * mon następne 2027-01-18 09:00\ncron-2 active jednorazowo 09:00 następne 09:00");
});

test("usunięcie jednego zadania jest natychmiastowe, a Undo przywraca definicję", async () => {
  const cron = open();
  await cron.call("CronCreate", { schedule: "every 10m", message: "wraca" });
  const removed = await cron.call("CronDelete", { id: "cron-1" });
  expect(removed.text).toBe("usunięto cron-1 (op-1, przywraca Undo)");
  expect((await cron.call("CronList")).text).toBe("brak zadań");
  cron.clock.advance(600_000);
  expect(cron.harness.channel.of("result").filter((event) => event.text.startsWith("cron-1: "))).toHaveLength(0);
  expect((await cron.call("Undo")).isError).toBe(false);
  expect((await cron.call("CronList", { verbosity: "quiet" })).text).toBe("cron-1 active");
  cron.clock.advance(0);
  expect((await cron.delivered("cron-1: ")).text).toBe("cron-1: wraca");
  expect((await cron.call("CronList")).text).toStartWith("cron-1 active every 10m następne 08:20");
  cron.clock.advance(600_000);
  expect((await cron.delivered("cron-1: ")).text).toBe("cron-1: wraca");
  expect((await cron.call("CronCreate", { schedule: "every 10m", message: "nowe" })).text).toStartWith("cron-2 ");
});

test("usunięcie wielu zadań: podgląd z planem, potem wykonanie jedną operacją", async () => {
  const cron = open();
  for (const message of ["a", "b", "c"]) await cron.call("CronCreate", { schedule: "every 10m", message });
  const preview = await cron.call("CronDelete", { ids: ["cron-1", "cron-3"] });
  expect(preview.text).toBe("plan-1: podgląd usunięcia 2 zadań; wykonanie: plan_id=plan-1\n  cron-1 active every 10m następne 08:10\n  cron-3 active every 10m następne 08:10");
  expect((await cron.call("CronList", { verbosity: "quiet" })).text.split("\n")).toHaveLength(3);
  const executed = await cron.call("CronDelete", { plan_id: "plan-1" });
  expect(executed.text).toBe("usunięto 2: cron-1, cron-3 (op-1, przywraca Undo)");
  expect((await cron.call("CronList", { verbosity: "quiet" })).text).toBe("cron-2 active");
  expect((await cron.call("CronDelete", { plan_id: "plan-1" })).text).toStartWith("ERR plan_used");
});

test("plan usunięcia traci ważność po zmianie zadania; all=true zawsze wymaga podglądu", async () => {
  const cron = open();
  await cron.call("CronCreate", { schedule: "every 10m", message: "a" });
  const preview = await cron.call("CronDelete", { all: true });
  expect(preview.text).toStartWith("plan-1: podgląd usunięcia 1 zadań");
  await cron.call("CronDelete", { action: "pause", id: "cron-1" });
  expect((await cron.call("CronDelete", { plan_id: "plan-1" })).text).toStartWith("ERR plan_stale");
  expect((await cron.call("CronList", { verbosity: "quiet" })).text).toBe("cron-1 paused");
  await cron.call("CronDelete", { plan_id: (await cron.call("CronDelete", { all: true })).text.slice(0, 6) });
  expect((await cron.call("CronDelete", { all: true })).text).toBe("brak zadań");
});

test("wskazanie celu: dokładnie jedno z id, ids, all; brakujące zadania są wymieniane", async () => {
  const cron = open();
  await cron.call("CronCreate", { schedule: "every 10m", message: "a" });
  expect((await cron.call("CronDelete", {})).text).toContain("dokładnie jedno z pól id, ids, all");
  expect((await cron.call("CronDelete", { id: "cron-1", all: true })).text).toContain("dokładnie jedno");
  expect((await cron.call("CronDelete", { ids: ["cron-1", "cron-4", "cron-5"] })).text).toBe("ERR not_found: Brak zadań: cron-4, cron-5. Wykaz zadań zwraca CronList.");
  expect(existsSync(join(cron.harness.sessionDir, "native", "cron", "tasks", "cron-1.json"))).toBe(true);
});

test("pause wstrzymuje terminy, resume liczy następny od chwili wznowienia", async () => {
  const cron = open();
  await cron.call("CronCreate", { schedule: "every 10m", message: "a" });
  await cron.call("CronCreate", { schedule: "every 10m", message: "b", max_runs: 1 });
  cron.clock.advance(600_000);
  await cron.delivered("cron-2: ");
  const paused = await cron.call("CronDelete", { action: "pause", all: true });
  expect(paused.text).toBe("wstrzymano cron-1\nbez zmian (inny stan): cron-2");
  cron.clock.advance(3_600_000);
  expect(cron.harness.channel.of("result").filter((event) => event.text === "cron-1: a")).toHaveLength(1);
  expect((await cron.call("CronList", { state: "paused" })).text).toBe("cron-1 paused every 10m ostatnie 08:10 (1×)");
  const resumed = await cron.call("CronDelete", { action: "resume", ids: ["cron-1"] });
  expect(resumed.text).toBe("wznowiono cron-1 następne 09:20");
  expect((await cron.call("CronDelete", { action: "resume", id: "cron-1" })).text).toBe("bez zmian (inny stan): cron-1");
  cron.clock.advance(600_000);
  await cron.delivered("cron-1: ");
  expect((await cron.call("CronList", { state: "active" })).text).toBe("cron-1 active every 10m następne 09:30 ostatnie 09:20 (2×)");
});

test("overlap=skip pomija termin w czasie trwania poprzedniego uruchomienia", async () => {
  const cron = open();
  const gate = blocker(cron);
  await cron.call("CronCreate", { schedule: "30s", command: gate.command, confirm_command: true });
  cron.clock.advance(30_000);
  const work = await untilRunning(cron, "cron-1");
  expect((await cron.call("CronCreate", { action: "run", id: "cron-1" })).text).toStartWith("ERR busy");
  cron.clock.advance(30_000);
  const skipped = await cron.finished(cron.lastTick("cron-1"));
  expect(skipped.text).toBe("cron-1 pominięte: poprzednie uruchomienie trwa (" + work + ")");
  expect(skipped.record.delivered).toBe(false);
  expect((await cron.call("CronList")).text).toBe("cron-1 active every 30s następne 08:01:30 (1×) pominięte 1 trwa " + work);
  gate.release();
  expect((await cron.delivered("cron-1 #1 ")).text).toEndWith("\nzwolniono");
});

test("overlap=queue uruchamia jedno odłożone wykonanie zaraz po zakończeniu poprzedniego", async () => {
  const cron = open();
  const gate = blocker(cron);
  await cron.call("CronCreate", { schedule: "30s", command: gate.command, confirm_command: true, overlap: "queue" });
  cron.clock.advance(30_000);
  await untilRunning(cron, "cron-1");
  cron.clock.advance(60_000);
  await cron.finished(cron.lastTick("cron-1"));
  gate.release();
  await cron.delivered("cron-1 #1 ");
  cron.clock.advance(0);
  await untilRunning(cron, "cron-1");
  gate.release();
  expect((await cron.delivered("cron-1 #2 ")).text).toContain("zwolniono");
  expect((await cron.call("CronList")).text).toBe("cron-1 active every 30s następne 08:02 ostatnie 0 (2×)");
});

test("usunięcie zadania zatrzymuje jego działające uruchomienie", async () => {
  const cron = open();
  const gate = blocker(cron);
  await cron.call("CronCreate", { schedule: "30s", command: gate.command, confirm_command: true });
  cron.clock.advance(30_000);
  const work = await untilRunning(cron, "cron-1");
  const removed = await cron.call("CronDelete", { id: "cron-1" });
  expect(removed.text).toBe("usunięto cron-1 (op-1, przywraca Undo) zatrzymano " + work);
  const stopped = await cron.harness.channel.result(work);
  expect(stopped.state).toBe("stopped");
});

test("terminy spóźnione ponad próg nie są nadrabiane, a harmonogram wznawia się po starcie", async () => {
  const cron = open();
  await cron.call("CronCreate", { schedule: "every 10m", message: "wznowione" });
  await cron.call("CronCreate", { at: "5m", message: "przepadło" });
  await cron.reopen(3_600_000);
  cron.clock.advance(0);
  expect((await cron.outcomes("cron-")).map((outcome) => outcome.text).filter((text) => text.includes("pominięte"))).toEqual(["cron-1 pominięte: termin spóźniony ponad 120 s", "cron-2 pominięte: termin spóźniony ponad 120 s"]);
  expect((await cron.call("CronList")).text).toBe("cron-1 active every 10m następne 09:10 pominięte 1\ncron-2 expired jednorazowo 08:05 pominięte 1");
  cron.clock.advance(600_000);
  expect((await cron.delivered("cron-1: ")).text).toBe("cron-1: wznowione");
});

test("termin nieprzyjęty przez pełną kolejkę jest widoczny w szczegółach i ponawiany w granicy spóźnienia", async () => {
  const cron = open({ env: { DANACO_TOOLS_CORE_WORK_POOL_LIMIT_CRON: "1", DANACO_TOOLS_CORE_WORK_QUEUE_MAX: "1" } });
  const gate = blocker(cron);
  await cron.call("CronCreate", { schedule: "every 1h", command: gate.command, confirm_command: true });
  await cron.call("CronCreate", { schedule: "every 1m", message: "po kolejce" });
  const running = cron.harness.executor.submit("CronCreate", { action: "run", id: "cron-1" });
  const waiting = cron.harness.executor.submit("CronCreate", { action: "run", id: "cron-2" });
  expect([running.state, waiting.state]).toEqual(["running", "queued"]);
  cron.clock.advance(60_000);
  const details = await cron.call("CronList", { id: "cron-2" });
  expect(details.text).toContain("  ostatni termin nieprzyjęty: ERR queue_full");
  gate.release();
  await cron.delivered("cron-1 ręcznie ");
  expect((await cron.delivered("cron-2: ")).text).toBe("cron-2: po kolejce");
  cron.clock.advance(60_000);
  expect((await cron.delivered("cron-2: ")).text).toBe("cron-2: po kolejce");
  expect((await cron.call("CronList", { state: "active", fields: ["id", "run_count", "skipped"] })).text).toBe("id=cron-1 run_count=0 skipped=0\nid=cron-2 run_count=1 skipped=0");
});

test("limit czasu kończy uruchomienie stanem TIMEOUT", async () => {
  const cron = open({ clock: systemClock, env: { DANACO_TOOLS_CORE_WORK_STOP_GRACE_MS: "100" } });
  const gate = blocker(cron);
  await cron.call("CronCreate", { schedule: "every 1h", command: gate.command, confirm_command: true, timeout_s: 1 });
  const timed = await cron.call("CronCreate", { action: "run", id: "cron-1" });
  expect(timed.text).toMatch(/^cron-1 ręcznie TIMEOUT /);
  expect(timed.isError).toBe(true);
  expect((await cron.call("CronList", { id: "cron-1" })).text).toContain("ręcznie TIMEOUT");
});
