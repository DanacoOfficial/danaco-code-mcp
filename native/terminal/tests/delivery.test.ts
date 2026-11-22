// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, expect, test } from "bun:test";
import { readFileSync } from "node:fs";
import { eventHeading, isFinished } from "../../core/index.ts";
import type { WorkRecord } from "../../core/index.ts";
import { ManualClock } from "../../core/testing.ts";
import { parseRequest } from "../request.ts";
import { readTerminalSettings } from "../settings.ts";
import { createBench } from "./helpers.ts";
import type { Bench } from "./helpers.ts";

let bench: Bench;

afterEach(async () => {
  await bench.close();
});

/** Odczekuje zakończenie zadania bez zdarzenia doręczenia; pomoc wyłącznie testowa. */
async function finished(id: string): Promise<WorkRecord> {
  for (;;) {
    const record = bench.harness.executor.work(id);
    if (record !== undefined && isFinished(record) && record.delivered !== null) return record;
    await new Promise((resolve) => setTimeout(resolve, 5));
  }
}

function start(tool: string, input: Record<string, unknown>): string {
  const receipt = bench.harness.executor.submit(tool, input);
  if (!receipt.accepted || receipt.id === null) throw new Error(receipt.text);
  return receipt.id;
}

test("notify=none nie wysyła zdarzenia końcowego, a wynik zostaje w pliku sesji i rekordzie zadania", async () => {
  bench = createBench();
  const id = start("Bash", { command: "echo cicho", notify: "none" });
  const record = await finished(id);
  expect(record).toMatchObject({ state: "done", delivery: "none", delivered: false, exitCode: 0 });
  expect(readFileSync(record.resultPath, "utf8")).toMatch(/^OK \S+ 1L\ncicho$/);
  expect(bench.harness.channel.events.filter((event) => event.id === id)).toEqual([]);
});

test("notify=error wysyła zdarzenie tylko dla wyniku innego niż powodzenie", async () => {
  bench = createBench();
  const quiet = await finished(start("Bash", { command: "true", notify: "error" }));
  expect(quiet).toMatchObject({ state: "done", delivery: "error", delivered: false });
  const failed = await bench.bash("echo zle >&2; (exit 4)", { notify: "error" });
  expect(failed.text).toMatch(/^EXIT 4 \S+ 1L stderr=1L\nzle$/);
  expect(bench.harness.channel.of("result").map((event) => event.id)).toEqual([failed.id]);
});

test("odrzucenie i alarm strażnicy przychodzą także przy notify=none", async () => {
  bench = createBench();
  const rejected = await bench.bash("sleep 5", { notify: "none" });
  expect(rejected.text).toMatch(/^ERR waiting_command: /);
  const created = await bench.bash("echo x > istniejacy.txt");
  expect(created.text).toMatch(/^OK /);
  const again = await bench.bash("echo y > istniejacy.txt", { notify: "none" });
  expect(again.text).toMatch(/^!!! ALARM/);
});

test("ustawienie Operatora podaje domyślne doręczanie, a parametr je zmienia", async () => {
  bench = createBench({ env: { DANACO_TOOLS_TERMINAL_NOTIFY: "error" } });
  const quiet = await finished(start("Bash", { command: "true" }));
  expect(quiet.delivered).toBe(false);
  const loud = await bench.bash("true", { notify: "exit" });
  expect(loud.text).toMatch(/^OK /);
});

test("kod wyjścia i sygnał polecenia trafiają do rekordu zadania i nagłówka zdarzenia", async () => {
  bench = createBench();
  const failed = await bench.bash("exit 7");
  expect(bench.harness.executor.work(failed.id)).toMatchObject({ exitCode: 7, signal: null });
  expect(failed.exitCode).toBe(7);
  expect(eventHeading(failed)).toContain("kod 7");
  const killed = await bench.bash("kill -KILL $$");
  expect(killed.text).toMatch(/^SIG KILL /);
  expect(bench.harness.executor.work(killed.id)).toMatchObject({ exitCode: null, signal: "SIGKILL" });
  const json = await bench.bash("exit 2", { format: "json" });
  expect(bench.harness.executor.work(json.id)?.exitCode).toBe(2);
});

test("timer_interval_s ustawia okres zdarzeń stanu jednego polecenia w granicach Operatora", async () => {
  const clock = new ManualClock(Date.now());
  bench = createBench({ clock });
  const id = start("Bash", { command: "bash dlugie.sh", timer_interval_s: 15 });
  while ((bench.harness.executor.work(id)?.pids.length ?? 0) === 0) await new Promise((resolve) => setTimeout(resolve, 5));
  clock.advance(60_000);
  expect(bench.harness.channel.of("timer").filter((event) => event.id === id)).toHaveLength(1);
  clock.advance(15_000);
  clock.advance(15_000);
  expect(bench.harness.channel.of("status").filter((event) => event.id === id)).toHaveLength(2);
  bench.harness.executor.stop(id, "test");
  await bench.harness.channel.result(id);
  const settings = readTerminalSettings({ DANACO_TOOLS_TERMINAL_TIMER_INTERVAL_MIN_S: "20" });
  const context = { settings: bench.harness.executor.settings } as Parameters<typeof parseRequest>[1];
  const low = parseRequest({ command: "true", timer_interval_s: 5 }, context, settings);
  expect(low.timerIntervalMs).toBe(20_000);
  expect(low.clamped).toEqual(["timer_interval_s=20"]);
  expect(parseRequest({ command: "true", timer_interval_s: 90 }, context, settings).timerIntervalMs).toBe(90_000);
  const high = parseRequest({ command: "true", timer_interval_s: 86_400 }, context, settings);
  expect(high.timerIntervalMs).toBe(600_000);
  expect(high.clamped).toEqual(["timer_interval_s=600"]);
  expect(parseRequest({ command: "true" }, context, settings).timerIntervalMs).toBeUndefined();
});
