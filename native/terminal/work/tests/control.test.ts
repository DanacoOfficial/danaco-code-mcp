// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, expect, test } from "bun:test";
import { existsSync, readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
import { ChangeStore } from "../../../safety/index.ts";
import { ManualClock } from "../../../core/testing.ts";
import { createBench, settle } from "./helpers.ts";
import type { Bench } from "./helpers.ts";

let bench: Bench;

afterEach(async () => {
  await bench.close();
});

async function pidsOf(id: string): Promise<number[]> {
  for (let attempt = 0; attempt < 200; attempt += 1) {
    const pids = bench.executor.work(id)?.pids ?? [];
    if (pids.length > 0) return pids;
    await Bun.sleep(10);
  }
  throw new Error("proces zadania " + id + " nie wystartował");
}

function processState(pid: number): string {
  return readFileSync("/proc/" + pid + "/stat", "utf8").split(") ")[1]?.[0] ?? "";
}

test("zatrzymanie jednego zadania wraca od razu, a wynik zadania przychodzi zdarzeniem", async () => {
  bench = createBench();
  const id = bench.start("TestProbe", { action: "hold" });
  await settle();
  const stop = await bench.call("Work", { action: "stop", work_id: id });
  expect(stop.text).toBe("zatrzymywane (TERM): " + id);
  expect((await bench.channel.result(id)).state).toBe("stopped");
  expect(bench.decisions.at(-1)?.target).toBe("stop " + id);
  const again = await bench.call("Work", { action: "stop", work_id: id });
  expect(again.text).toBe(id + " już zakończone");
});

test("zatrzymanie wszystkich zadań i zadań jednego narzędzia jednym wywołaniem", async () => {
  bench = createBench();
  expect((await bench.call("Work", { action: "stop", all: true })).text).toBe("brak zadań do zatrzymania");
  expect((await bench.call("Work", { action: "stop" })).text).toStartWith("ERR invalid_argument: stop wymaga");
  const first = bench.start("TestProbe", { action: "hold" });
  const second = bench.start("TestProbe", { action: "hold" });
  await settle();
  expect((await bench.call("Work", { action: "stop", tool: "Bash" })).text).toBe("brak zadań do zatrzymania");
  const stop = await bench.call("Work", { action: "stop", all: true });
  expect(stop.text).toBe("zatrzymywane (TERM): " + first + " " + second);
  expect((await bench.channel.result(first)).state).toBe("stopped");
  expect((await bench.channel.result(second)).state).toBe("stopped");
  const third = bench.start("TestProbe", { action: "hold" });
  await settle();
  expect((await bench.call("Work", { action: "stop", tool: "TestProbe" })).text).toBe("zatrzymywane (TERM): " + third);
  expect((await bench.call("Work", { action: "stop", work_ids: [first, third] })).text).toContain(first + " już zakończone");
});

test("odmowa zgody nie zatrzymuje zadania", async () => {
  bench = createBench({ permission: (request) => (request.target?.startsWith("stop") === true ? { behavior: "deny", reason: "zakaz" } : { behavior: "allow" }) });
  const id = bench.start("TestProbe", { action: "hold" });
  await settle();
  const stop = await bench.call("Work", { action: "stop", work_id: id });
  expect(stop.text).toBe("ERR permission_denied: Brak zgody na stop " + id + ": zakaz.");
  expect(bench.executor.work(id)?.state).toBe("running");
});

test("sygnał KILL kończy proces zadania bez karencji", async () => {
  bench = createBench();
  const id = bench.start("TestProbe", { action: "spawn", argv: ["sleep", "30"] });
  const [pid] = await pidsOf(id);
  const stop = await bench.call("Work", { action: "stop", work_id: id, signal: "KILL" });
  expect(stop.text).toBe("zatrzymywane (KILL): " + id);
  expect((await bench.channel.result(id)).state).toBe("stopped");
  expect(existsSync("/proc/" + pid)).toBe(false);
});

test("sygnał INT ze zwłoką: proces ignorujący sygnał zatrzymuje rdzeń po grace_s", async () => {
  bench = createBench({ env: { DANACO_TOOLS_CORE_WORK_STOP_GRACE_MS: "100" } });
  const polite = bench.start("TestProbe", { action: "spawn", argv: ["sleep", "30"] });
  const stubborn = bench.start("TestProbe", { action: "spawn", argv: ["sh", "-c", "trap '' INT; sleep 30"] });
  await pidsOf(polite);
  await pidsOf(stubborn);
  await Bun.sleep(100);
  await bench.call("Work", { action: "stop", work_ids: [polite, stubborn], signal: "INT", grace_s: 0.2 });
  expect((await bench.channel.result(polite)).state).toBe("error");
  expect((await bench.channel.result(stubborn)).state).toBe("stopped");
});

test("ponowienie uruchamia zapisane wywołanie jako nowe zadanie", async () => {
  bench = createBench();
  await bench.call("TestProbe", { action: "echo", text: "wynik" });
  const rerun = await bench.call("Work", { action: "rerun", work_id: "work-1" });
  expect(rerun.text).toBe("work-3 (ponowienie work-1, TestProbe)");
  expect((await bench.channel.result("work-3")).text).toBe("wynik");
  const control = await bench.call("Work", { action: "rerun", work_id: rerun.id });
  expect(control.text).toStartWith("ERR rerun_unavailable: Wywołań narzędzia Work");
  const direct = bench.executor.submit("TestProbe", { action: "echo", text: "x" });
  await bench.channel.result(direct.id);
  const unknown = await bench.call("Work", { action: "rerun", work_id: String(direct.id) });
  expect(unknown.text).toStartWith("ERR rerun_unavailable: Brak zapisanego wejścia");
});

test("wejście wywołania przetrwa utratę pamięci, a wejście z sekretem nie trafia na dysk", async () => {
  bench = createBench();
  await bench.call("TestProbe", { action: "echo", text: "trwałe" });
  await bench.call("TestProbe", { action: "echo", text: "Authorization: Bearer abcdefghijklmnopqrstuvwxyz0123456789" });
  bench.host.forget(["work-1", "work-2"]);
  expect(bench.host.recorded("work-1")).toEqual({ tool: "TestProbe", input: { action: "echo", text: "trwałe" } });
  expect(bench.host.recorded("work-2")).toBeUndefined();
});

test("polecenia zależne od usługi wykonawcy zgłaszają jej brak, a podstawowe działają", async () => {
  bench = createBench({ withoutHost: true });
  await bench.call("TestProbe", { action: "echo", text: "a" });
  expect((await bench.call("Work", {})).text).toBe("work-1 DONE TestProbe:echo 0s");
  expect((await bench.call("Work", { action: "rerun", work_id: "work-1" })).text).toStartWith("ERR service_missing: Ponowienie wymaga usługi work");
  expect((await bench.call("Work", { action: "pause" })).text).toStartWith("ERR service_missing");
  expect((await bench.call("Work", { action: "resume" })).text).toBe("nic do wznowienia");
  expect((await bench.call("Work", { action: "limits" })).text).toStartWith("równoległość 8 (działa 0, kolejka 0/256)");
  expect((await bench.call("Work", { action: "timers", interval_s: 5 })).text).toStartWith("ERR service_missing");
});

test("wstrzymanie kolejki, priorytet zadania oczekującego i wznowienie", async () => {
  bench = createBench();
  expect((await bench.call("Work", { action: "pause" })).text).toBe("kolejka wstrzymana");
  expect((await bench.call("Work", { action: "pause" })).text).toBe("kolejka była już wstrzymana");
  const queued = bench.start("TestProbe", { action: "echo", text: "po wznowieniu", description: "po wznowieniu" });
  const list = await bench.call("Work", {});
  expect(list.text.split("\n")).toEqual(["PAUSED: start zadań z kolejki wstrzymany", queued + " QUEUE TestProbe:echo 0s po wznowieniu"]);
  expect((await bench.call("Work", { action: "limits" })).text).toStartWith("równoległość PAUSED (działa 0, kolejka 1/256)");
  expect((await bench.call("Work", { action: "limits", parallel: 3 })).text).toStartWith("ERR paused");
  expect((await bench.call("Work", { action: "priority", work_id: queued, priority: 7 })).text).toBe(queued + " priorytet 7");
  expect(bench.executor.work(queued)?.priority).toBe(7);
  expect((await bench.call("Work", { action: "resume" })).text).toBe("kolejka wznowiona");
  expect((await bench.channel.result(queued)).text).toBe("po wznowieniu");
  expect((await bench.call("Work", { action: "resume" })).text).toBe("kolejka nie była wstrzymana");
  expect((await bench.call("Work", { action: "priority", work_id: queued, priority: 1 })).text).toStartWith("ERR not_queued");
});

test("wstrzymanie i wznowienie procesów zadania sygnałami STOP i CONT", async () => {
  bench = createBench();
  const id = bench.start("TestProbe", { action: "spawn", argv: ["sleep", "30"] });
  const [pid] = await pidsOf(id);
  const pause = await bench.call("Work", { action: "pause", work_id: id });
  expect(pause.text).toBe("procesy wstrzymane: " + id);
  expect(processState(pid ?? 0)).toBe("T");
  expect((await bench.call("Work", { action: "status", work_id: id, verbosity: "quiet" })).text).toContain("wstrzymane");
  const resume = await bench.call("Work", { action: "resume", work_id: id });
  expect(resume.text).toBe("procesy wznowione: " + id);
  expect(processState(pid ?? 0)).not.toBe("T");
  const all = await bench.call("Work", { action: "pause", all: true });
  expect(all.text).toBe("kolejka wstrzymana; procesy wstrzymane: " + id);
  expect((await bench.call("Work", { action: "resume" })).text).toBe("kolejka wznowiona; procesy wznowione: " + id);
  const held = bench.start("TestProbe", { action: "hold" });
  await settle();
  expect((await bench.call("Work", { action: "pause", work_id: held })).text).toStartWith("ERR not_running");
  await bench.call("Work", { action: "stop", all: true, signal: "KILL" });
});

test("limity: odczyt, zmiana za zgodą Operatora i odmowa przy sterowaniu wyłączonym", async () => {
  bench = createBench();
  const changed = await bench.call("Work", { action: "limits", parallel: 2, queue_max: 10, tool: "Bash", tool_parallel: 1, tool_priority: 5 });
  expect(changed.text.split("\n")).toEqual(["równoległość 2 (działa 0, kolejka 0/10)", "timer po 1m, stan co 1m; wynik 1000 zn. (najwyżej 200000)", "równoległość narzędzi: BASH 1", "priorytety narzędzi: BASH 5"]);
  expect(bench.executor.settings.parallel).toBe(2);
  expect(bench.decisions.at(-1)?.target).toBe("operator:limits");
  const audit = readFileSync(bench.executor.auditPath, "utf8");
  expect(audit).toContain('"event":"operator"');
  await bench.close();
  bench = createBench({ env: { DANACO_TOOLS_TERMINAL_WORK_OPERATOR_CONTROL: "off" } });
  expect((await bench.call("Work", { action: "limits", parallel: 2 })).text).toBe("ERR operator_only: Polecenie limits jest zastrzeżone dla Operatora.");
  expect((await bench.call("Work", { action: "pause" })).text).toStartWith("ERR operator_only");
  expect(bench.executor.settings.parallel).toBe(8);
});

test("timery długich zadań są widoczne, a próg i okres sterowalne", async () => {
  const clock = new ManualClock();
  bench = createBench({ clock });
  const id = bench.start("TestProbe", { action: "hold" });
  await settle();
  clock.advance(20_000);
  expect((await bench.call("Work", { action: "timers" })).text).toBe("próg 1m, okres 1m\n" + id + " TestProbe 20s timer za 40s");
  clock.advance(50_000);
  expect(bench.channel.of("timer")).toHaveLength(1);
  expect((await bench.call("Work", { action: "timers" })).text).toBe("próg 1m, okres 1m\n" + id + " TestProbe 1m10s timer czynny, stan za 50s");
  const changed = await bench.call("Work", { action: "timers", threshold_s: 30, interval_s: 15, tool: "Bash" });
  expect(changed.text).toBe("próg 30s, okres 15s");
  clock.advance(50_000);
  clock.advance(15_000);
  expect(bench.channel.of("status").length).toBeGreaterThanOrEqual(2);
});

test("sesje terminala pochodzą z usługi programu terminala", async () => {
  bench = createBench();
  expect((await bench.call("Work", { action: "sessions" })).text).toBe("wykaz sesji terminala niedostępny (brak usługi terminal)");
  bench.services["terminal"] = { sessions: () => [{ name: "main", pid: 41, cwd: "/srv/app", busy: true, work_id: "work-7" }, { name: "aux", pid: null, cwd: "/tmp", busy: false, work_id: null }] };
  expect((await bench.call("Work", { action: "sessions" })).text).toBe("main 41 BUSY work-7 /srv/app\naux - IDLE /tmp");
  bench.services["terminal"] = { sessions: () => [] };
  expect((await bench.call("Work", { action: "sessions" })).text).toBe("brak sesji terminala");
});

test("usuwanie zakończonych zadań: podgląd z planem, wykonanie do kosza sesji, plan jednorazowy", async () => {
  bench = createBench();
  expect((await bench.call("Work", { action: "purge" })).text).toBe("brak zakończonych zadań do usunięcia");
  const spawned = await bench.call("TestProbe", { action: "spawn", argv: ["echo", "wyjście"] });
  await bench.call("TestProbe", { action: "echo", text: "b" });
  const held = bench.start("TestProbe", { action: "hold" });
  await settle();
  const workDirectory = join(bench.sessionDir, "native", "work");
  const preview = await bench.call("Work", { action: "purge", tool: "TestProbe" });
  const planId = (preview.data as { plan_id: string }).plan_id;
  expect(preview.text).toStartWith(planId + ": do kosza sesji 2 zadań (work-2…work-3), ");
  expect(preview.text).toContain("wykonanie: action=purge plan_id=" + planId);
  expect(preview.text).toContain("- work-2 DONE TestProbe:spawn");
  expect(existsSync(join(workDirectory, spawned.id + ".json"))).toBe(true);
  const done = await bench.call("Work", { action: "purge", plan_id: planId });
  expect(done.text).toMatch(/^usunięto do kosza sesji: 2 zadań, \d+ plików; cofnięcie: Undo operacji op-\d+$/);
  const remaining = readdirSync(workDirectory).filter((name) => name.startsWith(spawned.id + "."));
  expect(remaining).toEqual([]);
  expect(existsSync(spawned.resultPath)).toBe(false);
  expect(bench.host.recorded(spawned.id)).toBeUndefined();
  expect(bench.executor.works().map((record) => record.id)).not.toContain(spawned.id);
  const list = await bench.call("Work", { state: "all" });
  expect(list.text).toStartWith(held + " RUN");
  expect(list.text).not.toContain(spawned.id + " ");
  expect((await bench.call("Work", { action: "status", work_id: spawned.id })).text).toStartWith("ERR not_found");
  expect((await bench.call("Work", { action: "purge", plan_id: planId })).text).toStartWith("ERR plan_used");
  const operation = (done.data as { operation: string }).operation;
  const host = { session: bench.executor.session, clock: { now: () => Date.now() } };
  new ChangeStore(host).undo({ kind: "operation", id: operation });
  expect(existsSync(join(workDirectory, spawned.id + ".json"))).toBe(true);
  expect(existsSync(spawned.resultPath)).toBe(true);
  expect((await bench.call("Work", { action: "status", work_id: spawned.id, verbosity: "quiet" })).text).toStartWith(spawned.id + " DONE TestProbe:spawn");
  expect((await bench.call("Work", { state: "finished", tool: "TestProbe" })).text).toContain(spawned.id + " DONE");
});

test("rola Operatora nadana przez rdzeń zastępuje pytanie o zgodę i działa przy sterowaniu wyłączonym", async () => {
  bench = createBench({ env: { DANACO_TOOLS_TERMINAL_WORK_OPERATOR_CONTROL: "off" } });
  const receipt = bench.executor.submit("Work", { action: "limits", parallel: 3 }, { role: "operator" });
  const event = await bench.channel.result(receipt.id ?? "");
  expect(event.text).toStartWith("równoległość 3 ");
  expect(bench.executor.settings.parallel).toBe(3);
  expect(bench.decisions.filter((decision) => decision.target === "operator:limits")).toHaveLength(0);
  expect(readFileSync(bench.executor.auditPath, "utf8")).toContain('"action":"limits","role":true');
  expect(() => bench.start("Work", { action: "limits", parallel: 2, role: "operator" })).toThrow(/role/);
  expect(bench.executor.settings.parallel).toBe(3);
});

test("plan usunięcia traci ważność po zmianie stanu zadania, a filtr wieku zawęża wybór", async () => {
  const clock = new ManualClock();
  bench = createBench({ clock });
  await bench.call("TestProbe", { action: "echo", text: "a" });
  clock.advance(100_000);
  await bench.call("TestProbe", { action: "echo", text: "b" });
  const old = await bench.call("Work", { action: "purge", older_than_s: 60 });
  expect(old.text).toContain("1 zadań (work-1)");
  expect((await bench.call("Work", { action: "purge", work_ids: ["work-2"] })).text).toContain("1 zadań (work-2)");
  const record = bench.executor.work("work-1");
  bench.executor.session.write("work/work-1.json", JSON.stringify({ ...record, note: "zmiana" }));
  const stale = await bench.call("Work", { action: "purge", plan_id: (old.data as { plan_id: string }).plan_id });
  expect(stale.text).toStartWith("ERR plan_stale");
});
