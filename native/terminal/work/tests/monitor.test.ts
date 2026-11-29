// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, expect, test } from "bun:test";
import { readFileSync } from "node:fs";
import type { NoticeEvent } from "../../../core/index.ts";
import { ManualClock } from "../../../core/testing.ts";
import { createBench, settle } from "./helpers.ts";
import type { Bench } from "./helpers.ts";

let bench: Bench;
let clock: ManualClock;

afterEach(async () => {
  await bench.close();
});

function open(env: Record<string, string> = {}): void {
  clock = new ManualClock(Date.now());
  bench = createBench({ clock, env });
}

interface MonitorEvent {
  text: string;
  state: string;
}

/** Zdarzenia subskrypcji: typ `notice` rdzenia z tematem `subscription`, stan w danych zdarzenia. */
function monitorEvents(id: string): MonitorEvent[] {
  return (bench.channel.of("notice") as NoticeEvent[])
    .filter((event) => event.id === id && event.tool === "Monitor" && event.topic === "subscription")
    .map((event) => ({ text: event.text, state: (event.data as { state: string }).state }));
}

async function held(): Promise<string> {
  const id = bench.start("TestProbe", { action: "hold" });
  await settle();
  return id;
}

test("rejestracja subskrypcji kończy się przed zakończeniem obserwowanego zadania", async () => {
  open();
  const id = await held();
  const registration = await bench.call("Monitor", { work_id: id });
  expect(registration.state).toBe("done");
  expect(registration.text).toBe(registration.id + " obserwuje " + id + "; zdarzenia najwyżej co 30s");
  expect(bench.executor.work(id)?.state).toBe("running");
  expect(bench.channel.events.some((event) => event.type === "result" && event.id === id)).toBe(false);
});

test("nowe wiersze przychodzą zdarzeniami z ograniczeniem częstości, a koniec zadania od razu", async () => {
  open();
  const id = await held();
  bench.write(id, "sprzed subskrypcji\n");
  const subscription = (await bench.call("Monitor", { work_id: id })).id;
  bench.write(id, "pierwszy\n");
  clock.advance(500);
  expect(monitorEvents(subscription).map((event) => event.text)).toEqual(["pierwszy"]);
  bench.write(id, "drugi\nniepełny");
  clock.advance(5_000);
  expect(monitorEvents(subscription)).toHaveLength(1);
  bench.write(id, " wiersz\n");
  clock.advance(25_000);
  expect(monitorEvents(subscription).map((event) => event.text)).toEqual(["pierwszy", "drugi\nniepełny wiersz"]);
  expect(monitorEvents(subscription)[1]?.state).toBe("running");
  bench.write(id, "ostatni\n");
  await bench.call("Work", { action: "stop", work_id: id });
  await bench.channel.result(id);
  clock.advance(500);
  const last = monitorEvents(subscription).at(-1);
  expect(last?.state).toBe("done");
  expect(last?.text).toMatch(new RegExp("^ostatni\\n\\[" + id + " STOP \\S+\\]\\n\\[koniec subskrypcji " + subscription + ": zadanie zakończone; wierszy 5\\]$"));
  expect(bench.host.monitors.size).toBe(0);
});

test("wzorzec zawęża wiersze, a strumień błędów ma własny znacznik", async () => {
  open();
  const id = await held();
  const subscription = (await bench.call("Monitor", { work_id: id, pattern: "error", ignore_case: true, min_interval_s: 0 })).id;
  bench.write(id, "informacja\nERROR: dysk\n");
  bench.write(id, "error w stderr\ninne\n", "stderr");
  clock.advance(500);
  expect(monitorEvents(subscription).map((event) => event.text)).toEqual(["ERROR: dysk\n! error w stderr"]);
  const onlyErrors = (await bench.call("Monitor", { work_id: id, stream: "stderr", min_interval_s: 0 })).id;
  bench.write(id, "zwykły\n");
  bench.write(id, "awaria\n", "stderr");
  clock.advance(500);
  expect(monitorEvents(onlyErrors).map((event) => event.text)).toEqual(["! awaria"]);
});

test("subskrypcja wszystkich zadań oznacza wiersze identyfikatorem i obejmuje zadania późniejsze", async () => {
  open();
  const first = await held();
  const registration = await bench.call("Monitor", { min_interval_s: 0 });
  expect(registration.text).toStartWith(registration.id + " obserwuje " + first + ";");
  bench.write(first, "a\n");
  clock.advance(500);
  const second = await held();
  bench.write(second, "b\n");
  bench.write(second, "c\n", "stderr");
  clock.advance(1_000);
  expect(monitorEvents(registration.id).map((event) => event.text)).toEqual([first + " a", second + " b\n" + second + "! c"]);
  await bench.call("Work", { action: "stop", work_id: first });
  await bench.channel.result(first);
  clock.advance(500);
  expect(monitorEvents(registration.id).at(-1)?.state).toBe("running");
  await bench.call("Work", { action: "stop", work_id: second });
  await bench.channel.result(second);
  clock.advance(500);
  expect(monitorEvents(registration.id).at(-1)?.state).toBe("done");
});

test("pattern_stop doręcza wiersz trafienia od razu i kończy subskrypcję", async () => {
  open();
  const id = await held();
  const subscription = (await bench.call("Monitor", { work_id: id, pattern: "nigdy", pattern_stop: "listening on", min_interval_s: 600 })).id;
  bench.write(id, "start\nserver listening on :8080\npóźniejszy\n");
  clock.advance(500);
  const events = monitorEvents(subscription);
  expect(events).toHaveLength(1);
  expect(events[0]?.text).toBe("server listening on :8080\n[koniec subskrypcji " + subscription + ": trafienie pattern_stop; wierszy 1]");
  expect(events[0]?.state).toBe("done");
  expect(bench.executor.work(id)?.state).toBe("running");
  expect(bench.host.monitors.size).toBe(0);
});

test("cisza w wyjściu jest zgłaszana raz na okres bez wyjścia", async () => {
  open();
  const id = await held();
  const subscription = (await bench.call("Monitor", { work_id: id, on_silence_s: 60, min_interval_s: 0 })).id;
  clock.advance(59_000);
  expect(monitorEvents(subscription)).toHaveLength(0);
  clock.advance(2_000);
  expect(monitorEvents(subscription).map((event) => event.text)).toEqual(["[cisza 1m: " + id + "]"]);
  clock.advance(120_000);
  expect(monitorEvents(subscription)).toHaveLength(1);
  bench.write(id, "żyje\n");
  clock.advance(500);
  clock.advance(61_000);
  expect(monitorEvents(subscription).map((event) => event.text.split(":")[0])).toEqual(["[cisza 1m", "żyje", "[cisza 1m"]);
});

test("nadmiar wierszy i znaków jest zwijany do licznika ze ścieżką pełnego zapisu w sesji", async () => {
  open({ DANACO_TOOLS_CORE_RESULT_LIMIT: "400" });
  const id = await held();
  const subscription = (await bench.call("Monitor", { work_id: id, max_lines: 3 })).id;
  bench.write(id, Array.from({ length: 10 }, (_, index) => "wiersz " + index).join("\n") + "\n");
  clock.advance(500);
  const [event] = monitorEvents(subscription);
  const lines = event?.text.split("\n") ?? [];
  expect(lines[0]).toMatch(/^\(\+7 wierszy; pełny zapis: .+\.log\)$/);
  expect(lines.slice(1)).toEqual(["wiersz 7", "wiersz 8", "wiersz 9"]);
  const logPath = /pełny zapis: (.+)\)$/.exec(lines[0] ?? "")?.[1] ?? "";
  expect(logPath.startsWith(bench.sessionDir)).toBe(true);
  expect(readFileSync(logPath, "utf8").split("\n")).toHaveLength(11);
  const wide = (await bench.call("Monitor", { work_id: id, max_lines: 50, min_interval_s: 0 })).id;
  bench.write(id, Array.from({ length: 30 }, (_, index) => "długi wiersz numer " + index + " " + "x".repeat(40)).join("\n") + "\n");
  clock.advance(500);
  const text = monitorEvents(wide)[0]?.text ?? "";
  expect(text.length).toBeLessThanOrEqual(400);
  expect(text).toMatch(/^\(\+\d+ wierszy/);
  expect(text).toContain("numer 29");
  const single = (await bench.call("Monitor", { work_id: id, min_interval_s: 0 })).id;
  bench.write(id, "y".repeat(5000) + "\n");
  clock.advance(500);
  expect(monitorEvents(single)[0]?.text.length).toBeLessThanOrEqual(400);
});

test("limit subskrypcji, wykaz i anulowanie", async () => {
  open({ DANACO_TOOLS_TERMINAL_MONITOR_MAX: "2" });
  const id = await held();
  expect((await bench.call("Monitor", { action: "list" })).text).toBe("brak subskrypcji");
  const first = (await bench.call("Monitor", { work_id: id, pattern: "abc" })).id;
  const second = (await bench.call("Monitor", {})).id;
  const third = await bench.call("Monitor", { work_id: id });
  expect(third.text).toStartWith("ERR limit_exceeded: Osiągnięto limit 2 aktywnych subskrypcji.");
  const list = await bench.call("Monitor", { action: "list" });
  expect(list.text.split("\n")).toEqual([first + " obserwuje " + id + " /abc/: zdarzeń 0, wierszy 0, 0s", second + " obserwuje wszystkie: zdarzeń 0, wierszy 0, 0s"]);
  expect((await bench.call("Monitor", { action: "cancel", subscription_id: first })).text).toBe("anulowano " + first);
  expect((await bench.call("Monitor", { action: "cancel", subscription_id: first })).text).toStartWith("ERR not_found");
  expect((await bench.call("Monitor", { action: "cancel" })).text).toStartWith("ERR invalid_argument");
  expect((await bench.call("Monitor", { action: "cancel", all: true })).text).toBe("anulowano subskrypcji: 1");
  bench.write(id, "po anulowaniu\n");
  clock.advance(1_000);
  expect(bench.channel.events.filter((event) => event.tool === "Monitor" && event.type !== "result")).toHaveLength(0);
  expect(bench.host.monitors.size).toBe(0);
});

test("zaległe wiersze w potwierdzeniu oraz błędy celu i wzorca", async () => {
  open();
  const id = await held();
  bench.write(id, "a1\nb2\na3\n");
  bench.write(id, "a4\n", "stderr");
  const registration = await bench.call("Monitor", { work_id: id, pattern: "^a", backlog: 2 });
  expect(registration.text.split("\n").slice(1)).toEqual(["a3", "! a4"]);
  expect((await bench.call("Monitor", { work_id: id, pattern: "(" })).text).toStartWith("ERR invalid_argument: pattern");
  expect((await bench.call("Monitor", { work_id: "work-99" })).text).toStartWith("ERR not_found");
  await bench.call("Work", { action: "stop", work_id: id });
  await bench.channel.result(id);
  expect((await bench.call("Monitor", { work_id: id })).text).toStartWith("ERR not_running: Zadanie " + id + " nie działa");
  expect((await bench.call("Monitor", {})).text).toStartWith("ERR not_running: Brak działających zadań");
});

test("bez usługi wykonawcy Monitor oddaje stan bieżący z notą", async () => {
  clock = new ManualClock(Date.now());
  bench = createBench({ clock, withoutHost: true });
  const id = await held();
  bench.write(id, "jeden\ndwa\n");
  const snapshot = await bench.call("Monitor", { max_lines: 1 });
  expect(snapshot.text).toBe("subskrypcja niedostępna (brak usługi work); stan bieżący:\n" + id + " dwa");
  expect((await bench.call("Monitor", { action: "list" })).text).toBe("brak subskrypcji");
  expect((await bench.call("Monitor", { action: "cancel", all: true })).text).toStartWith("ERR service_missing");
});

test("wyjście rzeczywistego procesu dochodzi zdarzeniem bez żadnego wywołania pośredniego", async () => {
  bench = createBench({ env: { DANACO_TOOLS_TERMINAL_MONITOR_POLL_MS: "20" } });
  const id = bench.start("TestProbe", { action: "spawn", argv: ["sh", "-c", "echo start; sleep 0.2; echo serwer gotowy; exec sleep 30"] });
  await settle();
  const subscription = (await bench.call("Monitor", { work_id: id, pattern_stop: "gotowy", pattern: "gotowy" })).id;
  const event = await bench.channel.next((item) => item.type === "notice" && item.id === subscription && (item.data as { state: string }).state === "done");
  await bench.channel.result(subscription);
  expect(bench.channel.of("result").filter((item) => item.id === subscription)).toHaveLength(1);
  expect(event.text).toStartWith("serwer gotowy\n[koniec subskrypcji " + subscription + ": trafienie pattern_stop");
  expect(bench.executor.work(id)?.state).toBe("running");
  await bench.call("Work", { action: "stop", work_id: id, signal: "KILL" });
  expect((await bench.channel.result(id)).state).toBe("stopped");
});
