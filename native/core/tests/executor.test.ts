// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, describe, expect, test } from "bun:test";
import { spawn } from "node:child_process";
import { existsSync, mkdirSync, readFileSync, rmSync, symlinkSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { Executor, ToolRegistry, parseMetrics, verifyAudit } from "../index.ts";
import type { ResultEvent, StatusEvent, TimerEvent } from "../index.ts";
import { ManualClock, MemoryChannel, createHarness, temporarySession } from "../testing.ts";
import type { HarnessOptions, TestHarness } from "../testing.ts";
import { sampleControl, sampleReader, sampleTool } from "./sample-tool.ts";
import type { Release } from "./sample-tool.ts";

const TOOLS = [sampleTool, sampleReader, sampleControl];
const harnesses: TestHarness[] = [];

interface Hold {
  release: Release;
  open(): void;
}

function holdService(): Hold {
  let open: () => void = () => undefined;
  const released = new Promise<void>((resolve) => {
    open = resolve;
  });
  return { release: { released }, open };
}

function harness(options: HarnessOptions = {}): TestHarness {
  const created = createHarness(TOOLS, options);
  harnesses.push(created);
  return created;
}

afterEach(async () => {
  for (const item of harnesses.splice(0)) {
    await item.executor.shutdown();
    item.cleanup();
  }
});

describe("wykonawca w tle", () => {
  test("wywołanie wraca natychmiast przy długim zadaniu, a wynik przychodzi zdarzeniem", async () => {
    const hold = holdService();
    const h = harness({ services: { release: hold.release } });
    const before = performance.now();
    const receipt = h.executor.submit("TestSample", { action: "hold" });
    const elapsed = performance.now() - before;
    expect(receipt).toMatchObject({ accepted: true, id: "work-1", state: "running", text: "work-1", command: "hold" });
    expect(elapsed).toBeLessThan(50);
    expect(h.channel.events).toHaveLength(0);
    expect(h.executor.work("work-1")?.state).toBe("running");
    hold.open();
    const event = await h.channel.result(receipt.id);
    expect(event).toMatchObject({ type: "result", id: "work-1", tool: "TestSample", state: "done", text: "zwolniono", isError: false, omitted: 0 });
    expect(h.executor.work("work-1")).toMatchObject({ state: "done", chars: 9 });
  });

  test("narzędzie nie startuje przed zwróceniem potwierdzenia", async () => {
    const h = harness();
    const receipt = h.executor.submit("TestSample", { action: "echo", text: "a" });
    expect(h.channel.events).toHaveLength(0);
    expect((await h.channel.result(receipt.id)).text).toBe("a");
  });

  test("interfejs publiczny nie zawiera oczekiwania na zadanie", () => {
    const names = Object.getOwnPropertyNames(Executor.prototype);
    expect(names.filter((name) => /wait|await|join|sync|block|poll/i.test(name))).toEqual([]);
    const expected = ["assistantMessage", "attach", "auditPath", "cancelDeferred", "catalog", "catalogMeasure", "compacted", "configure", "constructor", "deferred", "definitions", "describe", "forget", "load", "metrics", "metricsPath", "onSignal", "operatorMessage", "prioritize", "services", "setSignal", "shutdown", "stop", "stopService", "submit", "tools", "work", "works"];
    expect(names.sort()).toEqual(expected);
  });

  test("limit domyślny 1000 znaków, pełny wynik w katalogu sesji, ścieżka i liczba pominiętych", async () => {
    const h = harness();
    const receipt = h.executor.submit("TestSample", { action: "echo", text: "x", repeat: 2500 });
    const event = await h.channel.result(receipt.id);
    const expectedPath = join(h.executor.session.root, "results", "work-1.txt");
    expect(event.omitted).toBe(1500);
    expect(event.chars).toBe(2500);
    expect(event.resultPath).toBe(expectedPath);
    expect(event.text).toBe("x".repeat(1000) + "\n[pominięto 1500 zn.; pełny wynik: " + expectedPath + "]");
    expect(expectedPath.startsWith(h.executor.session.dir + "/")).toBe(true);
    expect(readFileSync(expectedPath, "utf8")).toBe("x".repeat(2500));
  });

  test("limit nadpisany w wywołaniu parametrem wspólnym i nazwą zgodną z MCP", async () => {
    const h = harness();
    const short = await h.channel.result(h.executor.submit("TestSample", { action: "echo", text: "abcdefghij", max_chars: 4 }).id);
    expect(short.text.startsWith("abcd\n[pominięto 6 zn.; pełny wynik: /")).toBe(true);
    const whole = await h.channel.result(h.executor.submit("TestSample", { action: "echo", text: "y", repeat: 3000, max_chars: 5000 }).id);
    expect(whole.text).toBe("y".repeat(3000));
    expect(existsSync(whole.resultPath)).toBe(true);
    const file = join(h.sessionDir, "note.txt");
    writeFileSync(file, "0123456789");
    const read = await h.channel.result(h.executor.submit("TestSampleRead", { file_path: file, max_output_chars: 3 }).id);
    expect(read.text.startsWith("012\n[pominięto 7 zn.")).toBe(true);
    const capped = harness({ env: { DANACO_TOOLS_CORE_RESULT_LIMIT: "5", DANACO_TOOLS_CORE_RESULT_LIMIT_MAX: "8" } });
    expect((await capped.channel.result(capped.executor.submit("TestSample", { action: "echo", text: "0123456789" }).id)).omitted).toBe(5);
    expect((await capped.channel.result(capped.executor.submit("TestSample", { action: "echo", text: "0123456789", max_chars: 99 }).id)).omitted).toBe(2);
  });

  test("zapis pełnego wyniku poza katalog sesji przez dowiązanie jest błędem", async () => {
    const h = harness();
    const foreign = temporarySession("danaco-native-foreign-");
    const target = join(foreign, "captured.txt");
    symlinkSync(target, join(h.executor.session.root, "results", "work-1.txt"));
    const event = await h.channel.result(h.executor.submit("TestSample", { action: "echo", text: "sekretna treść" }).id);
    expect(existsSync(target)).toBe(false);
    expect(event.resultPath).toBe("");
    expect(event.text).toContain("ERR outside_session");
    rmSync(foreign, { recursive: true, force: true });
  });

  test("katalog sesji jest wymagany", () => {
    const registry = new ToolRegistry();
    expect(() => new Executor({ registry, env: {} })).toThrow("DANACO_SESSION");
    expect(() => new Executor({ registry, env: { DANACO_SESSION: "wzgledna" } })).toThrow("DANACO_SESSION");
    expect(() => new Executor({ registry, env: { DANACO_SESSION: "/nie/istnieje/sesja" } })).toThrow("nie istnieje");
  });

  test("wywołanie niepoprawne jest odrzucane w potwierdzeniu bez zadania", () => {
    const h = harness();
    expect(h.executor.submit("Nieznane", {})).toMatchObject({ accepted: false, id: null, state: "rejected", error: { code: "unknown_tool" } });
    expect(h.executor.submit("TestSample", { action: "echo" }).text).toBe("ERR invalid_argument: text: wymagane");
    expect(h.executor.submit("TestSample", {}).text).toBe("ERR invalid_argument: action: wymagane");
    expect(h.executor.submit("TestSample", { action: "nic" }).text).toContain("dozwolone: echo, run, hold, fail");
    expect(h.executor.submit("TestSample", { action: "hold", text: "x" }).text).toBe("ERR invalid_argument: text: nieznane pole");
    expect(h.executor.submit("TestSample", "tekst").error?.code).toBe("invalid_argument");
    expect(h.executor.works()).toHaveLength(0);
    expect(h.executor.metrics().rejected).toBe(6);
  });

  test("błąd narzędzia jest doręczany jako wynik z kodem", async () => {
    const h = harness();
    const coded = await h.channel.result(h.executor.submit("TestSample", { action: "fail" }).id);
    expect(coded).toMatchObject({ state: "error", isError: true, text: "ERR sample_failure: Błąd wzorcowy. Popraw wejście." });
    const plain = await h.channel.result(h.executor.submit("TestSample", { action: "fail", plain: true }).id);
    expect(plain.text).toBe("ERR internal: awaria wzorcowa");
    const missing = await h.channel.result(h.executor.submit("TestSample", { action: "hold" }).id);
    expect(missing.text).toContain("ERR service_missing");
  });
});

describe("timer długich zadań", () => {
  test("po progu rejestruje timer, wysyła zdarzenia stanu i zdarzenie zakończenia", async () => {
    const hold = holdService();
    const clock = new ManualClock();
    const h = harness({ clock, services: { release: hold.release } });
    const receipt = h.executor.submit("TestSample", { action: "hold", note: "etap 2 z 5" });
    await new Promise((resolve) => setImmediate(resolve));
    clock.advance(59_999);
    expect(h.channel.events).toHaveLength(0);
    clock.advance(1);
    const timer = h.channel.events[0] as TimerEvent;
    expect(timer).toMatchObject({ type: "timer", id: "work-1", elapsedMs: 60_000, intervalMs: 60_000 });
    expect(timer.text).toBe("work-1 TestSample hold: działa 1 min 0 s; wynik zostanie doręczony samoczynnie, stan co 1 min 0 s.");
    expect(h.executor.work("work-1")?.timer).toBe(true);
    clock.advance(120_000);
    const statuses = h.channel.of("status") as StatusEvent[];
    expect(statuses).toHaveLength(2);
    expect(statuses[1]).toMatchObject({ state: "running", elapsedMs: 180_000, note: "etap 2 z 5" });
    expect(statuses[1]?.text).toBe("work-1 TestSample hold: działa 3 min 0 s; etap 2 z 5");
    hold.open();
    const done = await h.channel.result(receipt.id);
    expect(done.durationMs).toBe(180_000);
    expect(clock.pending).toBe(0);
    clock.advance(600_000);
    expect(h.channel.events).toHaveLength(4);
  });

  test("próg i okres są konfigurowalne, a krótkie zadanie nie rejestruje timera", async () => {
    const hold = holdService();
    const clock = new ManualClock();
    const env = { DANACO_TOOLS_CORE_WORK_TIMER_THRESHOLD_MS: "500", DANACO_TOOLS_CORE_WORK_TIMER_INTERVAL_MS: "100" };
    const h = harness({ clock, env, services: { release: hold.release } });
    const quick = await h.channel.result(h.executor.submit("TestSample", { action: "echo", text: "a" }).id);
    expect(h.executor.work(quick.id)?.timer).toBe(false);
    h.executor.submit("TestSample", { action: "hold" });
    clock.advance(700);
    expect(h.channel.events.map((event) => event.type)).toEqual(["result", "timer", "status", "status"]);
    hold.open();
  });
});

describe("kolejka, priorytety i zatrzymanie", () => {
  test("limit równoległości kolejkuje, a priorytet Operatora decyduje o kolejności", async () => {
    const hold = holdService();
    const env = { DANACO_TOOLS_CORE_WORK_PARALLEL: "1", DANACO_TOOLS_CORE_WORK_PRIORITY_TESTSAMPLEREAD: "5" };
    const h = harness({ env, services: { release: hold.release } });
    const file = join(h.sessionDir, "a.txt");
    writeFileSync(file, "plik");
    const first = h.executor.submit("TestSample", { action: "hold" });
    const second = h.executor.submit("TestSample", { action: "echo", text: "drugi" });
    const third = h.executor.submit("TestSampleRead", { file_path: file });
    expect([first.state, second.state, third.state]).toEqual(["running", "queued", "queued"]);
    expect(second.text).toBe("work-2 (kolejka: 1)");
    expect(h.executor.prioritize("work-2", 1)).toBe(true);
    expect(h.executor.prioritize("work-1", 1)).toBe(false);
    hold.open();
    await h.channel.result(second.id);
    expect(h.channel.of("result").map((event) => event.id)).toEqual(["work-1", "work-3", "work-2"]);
  });

  test("limit na narzędzie, zmiana limitów przez Operatora i pełna kolejka", async () => {
    const hold = holdService();
    const env = { DANACO_TOOLS_CORE_WORK_PARALLEL_TESTSAMPLE: "1", DANACO_TOOLS_CORE_WORK_QUEUE_MAX: "1" };
    const h = harness({ env, services: { release: hold.release } });
    h.executor.submit("TestSample", { action: "hold" });
    expect(h.executor.submit("TestSample", { action: "hold" }).state).toBe("queued");
    expect(h.executor.submit("TestSample", { action: "hold" }).error?.code).toBe("queue_full");
    h.executor.configure({ parallelPerTool: { TESTSAMPLE: 2 } });
    expect(h.executor.work("work-2")?.state).toBe("running");
    hold.open();
    await h.channel.result("work-2");
  });

  test("narzędzie sterujące pomija kolejkę i zatrzymuje zadanie działające oraz oczekujące", async () => {
    const hold = holdService();
    const h = harness({ env: { DANACO_TOOLS_CORE_WORK_PARALLEL: "1" }, services: { release: hold.release } });
    h.executor.submit("TestSample", { action: "hold" });
    h.executor.submit("TestSample", { action: "echo", text: "czeka" });
    const listing = await h.channel.result(h.executor.submit("TestSampleControl", { action: "list" }).id);
    expect(listing.text).toBe("work-1 running\nwork-2 queued\nwork-3 running");
    const queuedStop = await h.channel.result(h.executor.submit("TestSampleControl", { action: "stop", work_id: "work-2" }).id);
    expect(queuedStop.text).toBe("work-2 zatrzymywane");
    expect(await h.channel.result("work-2")).toMatchObject({ state: "stopped", isError: true });
    h.executor.submit("TestSampleControl", { action: "stop", work_id: "work-1" });
    expect(await h.channel.result("work-1")).toMatchObject({ state: "stopped", text: "przerwano" });
    const absent = await h.channel.result(h.executor.submit("TestSampleControl", { action: "stop", work_id: "work-99" }).id);
    expect(absent).toMatchObject({ state: "error", text: "ERR not_found: brak zadania work-99" });
    expect(h.executor.stop("work-1")).toEqual({ id: "work-1", found: true, stopping: false, state: "stopped" });
  });

  test("zatrzymanie kończy proces potomny wraz z grupą", async () => {
    const h = harness({ env: { DANACO_TOOLS_CORE_WORK_STOP_GRACE_MS: "200" } });
    const receipt = h.executor.submit("TestSample", { action: "run", argv: ["/bin/sh", "-c", "echo start; exec /bin/sleep 30"] });
    await waitForPid(h, "work-1");
    const pid = h.executor.work("work-1")?.pids[0] ?? 0;
    expect(h.executor.stop("work-1", "test").stopping).toBe(true);
    const event = await h.channel.result(receipt.id);
    expect(event.state).toBe("stopped");
    expect(event.text).toContain("start");
    expect(() => process.kill(pid, 0)).toThrow();
  });

  test("zadanie ignorujące zatrzymanie jest rozliczane po karencji", async () => {
    const clock = new ManualClock();
    const stubborn = { ...sampleTool, name: "TestStubborn", run: () => new Promise<never>(() => undefined) };
    const h = createHarness([stubborn], { clock, env: { DANACO_TOOLS_CORE_WORK_STOP_GRACE_MS: "100" } });
    harnesses.push(h);
    const receipt = h.executor.submit("TestStubborn", { action: "hold" });
    await new Promise((resolve) => setImmediate(resolve));
    h.executor.stop("work-1", "limit");
    clock.advance(449);
    expect(h.channel.events).toHaveLength(0);
    clock.advance(1);
    expect(await h.channel.result(receipt.id)).toMatchObject({ state: "stopped", text: "Zatrzymano: limit." });
  });

  test("zamknięcie zatrzymuje wszystkie zadania", async () => {
    const hold = holdService();
    const h = harness({ env: { DANACO_TOOLS_CORE_WORK_PARALLEL: "1" }, services: { release: hold.release } });
    h.executor.submit("TestSample", { action: "hold" });
    h.executor.submit("TestSample", { action: "hold" });
    await h.executor.shutdown();
    expect(h.executor.works().map((item) => item.state)).toEqual(["stopped", "stopped"]);
  });

  test("po zamknięciu wywołanie jest odrzucane kodem session_closed bez zapisu w usuniętym katalogu sesji", async () => {
    const h = harness();
    await h.executor.shutdown();
    rmSync(h.sessionDir, { recursive: true, force: true });
    const receipt = h.executor.submit("TestSample", { action: "echo", text: "po zamknięciu" });
    expect(receipt).toMatchObject({ accepted: false, id: null, state: "rejected", error: { code: "session_closed" } });
    await new Promise((resolve) => setTimeout(resolve, 20));
    expect(existsSync(h.sessionDir)).toBe(false);
    expect(h.channel.events).toEqual([]);
  });
});

async function waitForPid(h: TestHarness, id: string): Promise<void> {
  while ((h.executor.work(id)?.pids.length ?? 0) === 0) await new Promise((resolve) => setTimeout(resolve, 5));
}

describe("procesy potomne, strażnica i dzienniki", () => {
  test("proces potomny: wyjście w pliku sesji, wiersze jako notatki, limit czasu", async () => {
    const h = harness();
    const ok = await h.channel.result(h.executor.submit("TestSample", { action: "run", argv: ["/bin/sh", "-c", "printf 'a\\nb\\n'; echo err >&2"] }).id);
    expect(ok).toMatchObject({ state: "done", text: "a\nb\nerr" });
    const stdoutPath = (ok.data as { stdoutPath: string }).stdoutPath;
    expect(stdoutPath).toBe(join(h.executor.session.root, "work", "work-1.1.stdout"));
    expect(readFileSync(stdoutPath, "utf8")).toBe("a\nb\n");
    expect(["b", "err"]).toContain(h.executor.work("work-1")?.note ?? "");
    const failed = await h.channel.result(h.executor.submit("TestSample", { action: "run", argv: ["/bin/sh", "-c", "exit 3"] }).id);
    expect(failed).toMatchObject({ state: "error", text: "EXIT 3" });
    const timed = await h.channel.result(h.executor.submit("TestSample", { action: "run", argv: ["/bin/sleep", "30"], timeout_s: 0.05 }).id);
    expect(timed.text).toBe("TIMEOUT");
    const absent = await h.channel.result(h.executor.submit("TestSample", { action: "run", argv: ["/nie/ma/programu"] }).id);
    expect(absent.text).toContain("ERR spawn_failed");
  });

  test("strażnica odrzuca ścieżkę chronioną, a wynik jest maskowany", async () => {
    const h = harness();
    mkdirSync(join(h.sessionDir, ".ssh"));
    writeFileSync(join(h.sessionDir, ".ssh", "config"), "x");
    const denied = await h.channel.result(h.executor.submit("TestSampleRead", { file_path: join(h.sessionDir, ".ssh", "config") }).id);
    expect(denied.text).toBe("ERR protected_path: Ścieżka chroniona: dostęp odrzucony przez politykę.");
    const file = join(h.sessionDir, "config.txt");
    writeFileSync(file, "API_TOKEN=abcdefghijklmnopqrstuvwxyz0123\nport=8080\n");
    const read = await h.channel.result(h.executor.submit("TestSampleRead", { file_path: file }).id);
    expect(read.text).toBe("API_TOKEN=[ZAMASKOWANO: wartość poświadczenia]\nport=8080\n");
    expect(readFileSync(read.resultPath, "utf8")).not.toContain("abcdefghijklmnop");
    const unmasked = harness({ env: { DANACO_TOOLS_CORE_MASK_RESULTS: "0" } });
    const raw = await unmasked.channel.result(unmasked.executor.submit("TestSampleRead", { file_path: file }).id);
    expect(raw.text).toContain("abcdefghijklmnop");
  });

  test("dziennik audytu ma nienaruszony łańcuch skrótów, a pomiary obejmują każde wywołanie", async () => {
    const h = harness();
    await h.channel.result(h.executor.submit("TestSample", { action: "echo", text: "x", repeat: 1500 }).id);
    await h.channel.result(h.executor.submit("TestSample", { action: "fail" }).id);
    h.executor.submit("Nieznane", {});
    const audit = readFileSync(h.executor.auditPath, "utf8");
    expect(h.executor.auditPath).toBe(join(h.executor.session.root, "audit.jsonl"));
    expect(verifyAudit(audit)).toEqual({ ok: true, records: 5, brokenAt: null });
    expect(audit.split("\n").filter(Boolean).map((line) => (JSON.parse(line) as { event: string }).event)).toEqual(["accept", "finish", "accept", "finish", "reject"]);
    expect(verifyAudit(audit.replace('"state":"error"', '"state":"done"')).brokenAt).toBe(4);
    const metrics = parseMetrics(readFileSync(h.executor.metricsPath, "utf8"));
    expect(metrics).toHaveLength(2);
    expect(metrics[0]).toMatchObject({ id: "work-1", tool: "TestSample", command: "echo", state: "done", chars: 1500, omitted: 500 });
    expect(metrics[0]?.totalMs).toBeGreaterThanOrEqual(0);
    const summary = h.executor.metrics();
    expect(summary).toMatchObject({ calls: 2, errors: 1, rejected: 1, chars: 1500 + 50 });
    expect(summary.byTool["TestSample"]?.calls).toBe(2);
  });

  test("kanał podłączony później otrzymuje zaległe zdarzenia, a błąd kanału nie przerywa pracy", async () => {
    const sessionDir = temporarySession();
    const registry = new ToolRegistry();
    registry.registerAll("core", TOOLS);
    const executor = new Executor({ registry, env: { DANACO_SESSION: sessionDir }, cwd: sessionDir });
    executor.submit("TestSample", { action: "echo", text: "wcześniej" });
    await new Promise((resolve) => setTimeout(resolve, 20));
    const channel = new MemoryChannel();
    executor.attach(channel);
    expect((channel.events[0] as ResultEvent).text).toBe("wcześniej");
    executor.attach({
      deliver: () => {
        throw new Error("kanał zerwany");
      },
    });
    executor.submit("TestSample", { action: "echo", text: "później" });
    await new Promise((resolve) => setTimeout(resolve, 20));
    expect(readFileSync(executor.auditPath, "utf8")).toContain("delivery_failed");
    expect(executor.tools().map((tool) => tool.name)).toEqual(["TestSample", "TestSampleControl", "TestSampleRead"]);
    expect(executor.tools()[0]?.input_schema.properties["max_chars"]?.description).toContain("Domyślnie 1000");
    await executor.shutdown();
    rmSync(sessionDir, { recursive: true, force: true });
  });

  test("stan zadań jest trwały: numeracja trwa, a zadania martwego procesu są zgłaszane jako utracone", async () => {
    const h = harness();
    await h.channel.result(h.executor.submit("TestSample", { action: "echo", text: "a" }).id);
    const workDirectory = join(h.executor.session.root, "work");
    const orphan = { ...h.executor.work("work-1"), id: "work-7", state: "running", host: 2_000_000_000, pids: [], endedAt: null };
    writeFileSync(join(workDirectory, "work-7.json"), JSON.stringify(orphan));
    const channel = new MemoryChannel();
    const second = new Executor({ registry: h.registry, env: h.env, channel });
    expect(channel.events[0]).toMatchObject({ type: "result", id: "work-7", state: "lost", isError: true });
    expect(second.work("work-7")?.state).toBe("lost");
    expect(second.submit("TestSample", { action: "echo", text: "b" }).id).toBe("work-8");
    await channel.result("work-8");
    expect(second.stop("work-7")).toMatchObject({ found: true, stopping: false, state: "lost" });
    writeFileSync(join(workDirectory, "work-9.json"), JSON.stringify({ ...orphan, id: "work-9", host: process.ppid }));
    expect(second.stop("work-9")).toMatchObject({ found: true, stopping: false, state: "running" });
    const child = spawn("/bin/sleep", ["30"], { detached: true, stdio: "ignore" });
    const exited = new Promise((resolve) => child.on("exit", (_code, signal) => resolve(signal)));
    writeFileSync(join(workDirectory, "work-10.json"), JSON.stringify({ ...orphan, id: "work-10", host: process.ppid, pids: [child.pid, 2_000_000_001] }));
    expect(second.stop("work-10")).toMatchObject({ found: true, stopping: true, state: "running" });
    expect(await exited).toBe("SIGTERM");
    expect(second.stop("work-404")).toEqual({ id: "work-404", found: false, stopping: false, state: null });
    expect(second.work("inne")).toBeUndefined();
  });
});
