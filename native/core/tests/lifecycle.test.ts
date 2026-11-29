// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, describe, expect, test } from "bun:test";
import { spawn } from "node:child_process";
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { Executor, defineCommandTool, processStamp } from "../index.ts";
import type { DeferredRequest, JsonSchemaProperty, ServiceProcessRecord, ServiceProcessRequest } from "../index.ts";
import { ManualClock, MemoryChannel, createHarness } from "../testing.ts";
import type { HarnessOptions, TestHarness } from "../testing.ts";
import { adminTool, openGate, quietTool, settled, tick, until } from "./closure-tools.ts";

const PREFIX = "DANACO_TOOLS_CORE_";
const DEAD_HOST = 2_000_000_000;
const lines: string[] = [];
const exits: ServiceProcessRecord[] = [];
const harnesses: TestHarness[] = [];

function text(name: string): JsonSchemaProperty {
  return { type: "string", description: "Parametr próbny " + name + ". Domyślnie brak." };
}

function whole(name: string): JsonSchemaProperty {
  return { type: "integer", minimum: 0, description: "Liczba próbna " + name + ". Domyślnie brak." };
}

const serviceTool = defineCommandTool({
  name: "TestService",
  description: "Narzędzie próbne procesów usługowych.",
  sideEffects: "exec",
  shared: { name: text("name") },
  commands: {
    start: {
      description: "uruchamia proces usługowy",
      properties: { script: text("script"), capture: text("capture"), idle_ms: whole("idle_ms"), program: text("program") },
      run: async (input, context) => {
        const script = input["script"];
        const request: ServiceProcessRequest = { name: String(input["name"]), argv: typeof input["program"] === "string" ? [input["program"]] : typeof script === "string" ? ["sh", "-c", script] : ["cat"] };
        if (typeof input["capture"] === "string") request.capture = input["capture"] as "all";
        if (typeof input["idle_ms"] === "number") request.idleMs = input["idle_ms"];
        const service = context.processes.start(request);
        const leave = service.subscribe({ data: () => undefined });
        leave();
        service.subscribe({
          line: (stream, line) => {
            lines.push(service.name + ":" + stream + ":" + line);
            if (line === "awaria") throw new Error("odbiorca zawiódł");
          },
          exit: (record) => exits.push(record),
        });
        return { text: String(service.pid) };
      },
    },
    send: {
      description: "pisze na wejście procesu usługowego",
      properties: { text: text("text"), close: { type: "boolean", description: "Czy zamknąć wejście. Domyślnie false." } },
      run: async (input, context) => {
        const service = context.processes.get(String(input["name"]));
        const written = service?.write(String(input["text"]) + "\n") ?? false;
        if (input["close"] === true) service?.closeInput();
        return { text: String(written) + " " + String(service?.info().state) };
      },
    },
    list: { description: "wykaz procesów usługowych", sideEffects: "read", run: async (_input, context) => ({ text: context.processes.list().map((item) => item.name + " " + item.state).join("\n") }) },
    stop: { description: "zatrzymuje proces usługowy", run: async (input, context) => ({ text: String(context.processes.stop(String(input["name"]), "koniec próby")) }) },
  },
});

const deferTool = defineCommandTool({
  name: "TestDefer",
  description: "Narzędzie próbne zadań odroczonych.",
  sideEffects: "exec",
  shared: { name: text("name") },
  commands: {
    set: {
      description: "ustawia zadanie odroczone",
      properties: { delay_ms: { type: "number", description: "Opóźnienie próbne. Domyślnie 0." }, every_ms: whole("every_ms"), runs: whole("runs"), text: text("text"), target: text("target"), delivery: text("delivery") },
      run: async (input, context) => {
        const target = typeof input["target"] === "string" ? input["target"] : "TestDefer";
        const request: DeferredRequest = { name: String(input["name"]), delayMs: typeof input["delay_ms"] === "number" ? input["delay_ms"] : 0, tool: target, input: target === "TestDefer" ? { action: "echo", text: input["text"] } : {} };
        if (typeof input["every_ms"] === "number") request.everyMs = input["every_ms"];
        if (typeof input["runs"] === "number") request.runs = input["runs"];
        if (typeof input["delivery"] === "string") request.delivery = input["delivery"] as "none";
        const record = context.deferred.set(request);
        return { text: record.name + " " + record.dueAt + " " + String(context.deferred.get(record.name)?.setBy) + " " + context.deferred.list().length };
      },
    },
    echo: { description: "zwraca tekst", properties: { text: text("text") }, run: async (input) => ({ text: "echo " + String(input["text"]) }) },
    cancel: { description: "anuluje zadanie odroczone", run: async (input, context) => ({ text: String(context.deferred.cancel(String(input["name"]))) }) },
  },
});

const TOOLS = [serviceTool, deferTool, quietTool, adminTool];

function harness(options: HarnessOptions = {}): TestHarness {
  const created = createHarness(TOOLS, options);
  harnesses.push(created);
  return created;
}

function alive(pid: number): boolean {
  try {
    process.kill(pid, 0);
    return true;
  } catch {
    return false;
  }
}

async function call(h: TestHarness, tool: string, input: Record<string, unknown>): Promise<string> {
  return (await h.channel.result(h.executor.submit(tool, input).id)).text;
}

function serviceState(h: TestHarness, name: string): ServiceProcessRecord | undefined {
  return h.executor.services().find((item) => item.name === name);
}

afterEach(async () => {
  lines.length = 0;
  exits.length = 0;
  for (const item of harnesses.splice(0)) {
    await item.executor.shutdown();
    item.cleanup();
  }
});

describe("proces usługowy żyjący dłużej niż zadanie", () => {
  test("proces trwa po zakończeniu zadania, a kolejne zadania piszą do niego i odbierają wyjście", async () => {
    const h = harness();
    const before = performance.now();
    const receipt = h.executor.submit("TestService", { action: "start", name: "echo-1", capture: "all" });
    expect(performance.now() - before).toBeLessThan(50);
    const started = await h.channel.result(receipt.id);
    const pid = Number(started.text);
    expect(h.executor.work(started.id)?.state).toBe("done");
    expect(alive(pid)).toBe(true);
    const record = serviceState(h, "echo-1");
    expect(record).toMatchObject({ name: "echo-1", program: "cat", pid, host: process.pid, state: "running", tool: "TestService", work: started.id, endedAt: null });
    const directory = join(h.executor.session.root, "services");
    expect(record?.stdoutPath).toBe(join(directory, "echo-1.stdout"));
    expect(record?.stderrPath).toBe(join(directory, "echo-1.stderr"));
    expect(JSON.parse(readFileSync(join(directory, "echo-1.json"), "utf8"))).toMatchObject({ pid, state: "running" });
    expect(await call(h, "TestService", { action: "send", name: "echo-1", text: "pierwszy" })).toBe("true running");
    expect(await call(h, "TestService", { action: "send", name: "echo-1", text: "drugi" })).toBe("true running");
    await until(() => lines.length === 2, "dwa wiersze wyjścia");
    expect(lines).toEqual(["echo-1:stdout:pierwszy", "echo-1:stdout:drugi"]);
    expect(await call(h, "TestService", { action: "list" })).toBe("echo-1 running");
    expect(await call(h, "TestService", { action: "stop", name: "echo-1" })).toBe("true");
    await until(() => exits.length === 1, "koniec procesu");
    expect(exits[0]).toMatchObject({ name: "echo-1", state: "stopped", signal: "SIGTERM", reason: "koniec próby" });
    expect(alive(pid)).toBe(false);
    expect(readFileSync(join(directory, "echo-1.stdout"), "utf8")).toBe("pierwszy\ndrugi\n");
    expect(serviceState(h, "echo-1")).toMatchObject({ state: "stopped", exitCode: null });
    expect(await call(h, "TestService", { action: "send", name: "echo-1", text: "po końcu" })).toBe("false undefined");
    expect(await call(h, "TestService", { action: "stop", name: "echo-1" })).toBe("false");
    const audit = readFileSync(h.executor.auditPath, "utf8");
    for (const event of ["service_start", "service_stop", "service_exit"]) expect(audit).toContain('"event":"' + event + '"');
  });

  test("proces kończący się sam ma kod wyjścia, a domyślnie zapisywany jest tylko strumień błędów", async () => {
    const h = harness();
    await call(h, "TestService", { action: "start", name: "krotki", script: "echo wynik; echo awaria; printf reszta; echo blad >&2; exit 4" });
    await until(() => exits.length === 1, "koniec procesu");
    expect(exits[0]).toMatchObject({ state: "exited", exitCode: 4, signal: null, stdoutPath: "" });
    expect(lines.sort()).toEqual(["krotki:stderr:blad", "krotki:stdout:awaria", "krotki:stdout:reszta", "krotki:stdout:wynik"]);
    expect(readFileSync(exits[0]?.stderrPath ?? "", "utf8")).toBe("blad\n");
    expect(existsSync(join(h.executor.session.root, "services", "krotki.stdout"))).toBe(false);
    await call(h, "TestService", { action: "start", name: "krotki", script: "exit 0", capture: "none" });
    await until(() => exits.length === 2, "ponowny start tej samej nazwy");
    expect(exits[1]).toMatchObject({ exitCode: 0, stderrPath: "" });
  });

  test("nazwa zajęta, nazwa niepoprawna, brak programu i limit są błędami bez oczekiwania", async () => {
    const h = harness({ env: { [PREFIX + "SERVICE_MAX"]: "1" } });
    await call(h, "TestService", { action: "start", name: "jeden" });
    expect(await call(h, "TestService", { action: "start", name: "jeden" })).toContain("ERR service_exists: Proces usługowy jeden już działa");
    expect(await call(h, "TestService", { action: "start", name: "dwa" })).toBe("ERR service_limit: Osiągnięto limit procesów usługowych (1).");
    expect(await call(h, "TestService", { action: "start", name: "../poza" })).toBe("ERR invalid_argument: name: niepoprawna nazwa procesu usługowego");
    expect(await call(h, "TestService", { action: "start", name: "pusty", program: "" })).toBe("ERR invalid_argument: argv: wymagany program");
    expect(await call(h, "TestService", { action: "start", name: "bezczynny", idle_ms: 0 })).toBe("ERR invalid_argument: idleMs: wymagana liczba dodatnia");
    h.executor.configure({ serviceMax: 2 });
    expect(await call(h, "TestService", { action: "start", name: "brak", program: "/nie/ma/takiego/programu" })).toContain("ERR spawn_failed: Nie udało się uruchomić procesu usługowego brak");
    expect(h.executor.stopService("jeden", "porządek")).toBe(true);
    await until(() => serviceState(h, "jeden")?.state === "stopped", "zatrzymanie przez wykonawcę");
    expect(h.executor.stopService("nieznany")).toBe(false);
  });

  test("bezczynność zatrzymuje proces, a aktywność przesuwa termin", async () => {
    const clock = new ManualClock();
    const h = harness({ clock });
    await call(h, "TestService", { action: "start", name: "leniwy", idle_ms: 1_000 });
    clock.advance(500);
    expect(await call(h, "TestService", { action: "send", name: "leniwy", text: "ruch", close: false })).toBe("true running");
    await until(() => lines.length === 1, "odpowiedź procesu");
    clock.advance(600);
    expect(serviceState(h, "leniwy")?.state).toBe("running");
    clock.advance(600);
    await until(() => exits.length === 1, "zatrzymanie po bezczynności");
    expect(exits[0]).toMatchObject({ state: "stopped", reason: "bezczynność 1000 ms" });
  });

  test("zamknięcie wejścia kończy proces czytający, a zamknięcie sesji zatrzymuje pozostałe", async () => {
    const h = harness();
    await call(h, "TestService", { action: "start", name: "czyta" });
    const pid = Number(await call(h, "TestService", { action: "start", name: "trwa", script: "sleep 30" }));
    expect(await call(h, "TestService", { action: "send", name: "czyta", text: "ostatni", close: true })).toContain("true");
    await until(() => exits.length === 1, "koniec po zamknięciu wejścia");
    expect(exits[0]).toMatchObject({ name: "czyta", state: "exited", exitCode: 0 });
    await h.executor.shutdown();
    expect(alive(pid)).toBe(false);
    expect(serviceState(h, "trwa")).toMatchObject({ state: "stopped", reason: "zamknięcie sesji" });
  });

  test("procesy po martwym gospodarzu są kończone i oznaczane jako utracone, obcy PID zostaje nietknięty", async () => {
    const h = harness();
    const child = spawn("/bin/sleep", ["30"], { detached: true, stdio: "ignore" });
    const exited = new Promise((resolve) => child.on("exit", (_code, signal) => resolve(signal)));
    const pid = child.pid ?? 0;
    const base = { program: "sleep", host: DEAD_HOST, state: "running", startedAt: 1, endedAt: null, exitCode: null, signal: null, tool: "TestService", work: "work-1", stdoutPath: "", stderrPath: "", reason: "" };
    const directory = join(h.executor.session.root, "services");
    writeFileSync(join(directory, "sierota.json"), JSON.stringify({ ...base, name: "sierota", pid, stamp: processStamp(pid) }));
    writeFileSync(join(directory, "obcy.json"), JSON.stringify({ ...base, name: "obcy", pid: process.pid, stamp: "inny-znacznik" }));
    writeFileSync(join(directory, "zywy.json"), JSON.stringify({ ...base, name: "zywy", host: process.ppid, pid: process.pid, stamp: "inny-znacznik" }));
    writeFileSync(join(directory, "zepsuty.json"), "{");
    expect(processStamp(pid)).not.toBe("");
    expect(processStamp(DEAD_HOST)).toBe("");
    const second = new Executor({ registry: h.registry, env: h.env, channel: new MemoryChannel() });
    expect(await exited).toBe("SIGTERM");
    const states = Object.fromEntries(second.services().map((item) => [item.name, item.state]));
    expect(states).toEqual({ obcy: "lost", sierota: "lost", zywy: "running" });
    expect(second.stopService("zywy")).toBe(false);
    expect(readFileSync(second.auditPath, "utf8")).toContain('"event":"service_lost","service":"sierota"');
    await second.shutdown();
  });

  test("proces innego żywego gospodarza zatrzymuje sygnał do jego grupy", async () => {
    const h = harness();
    const child = spawn("/bin/sleep", ["30"], { detached: true, stdio: "ignore" });
    const exited = new Promise((resolve) => child.on("exit", (_code, signal) => resolve(signal)));
    const pid = child.pid ?? 0;
    const record = { name: "sasiad", program: "sleep", pid, host: process.ppid, state: "running", startedAt: 1, endedAt: null, exitCode: null, signal: null, tool: "TestService", work: "work-1", stdoutPath: "", stderrPath: "", reason: "", stamp: processStamp(pid) };
    writeFileSync(join(h.executor.session.root, "services", "sasiad.json"), JSON.stringify(record));
    expect(await call(h, "TestService", { action: "start", name: "sasiad" })).toContain("ERR service_exists");
    expect(h.executor.stopService("sasiad")).toBe(true);
    expect(await exited).toBe("SIGTERM");
  });
});

describe("zadania odroczone i okresowe na zegarze rdzenia", () => {
  test("zadanie odroczone uruchamia się po zakończeniu wywołania, które je ustawiło", async () => {
    const clock = new ManualClock();
    const h = harness({ clock });
    const set = await h.channel.result(h.executor.submit("TestDefer", { action: "set", name: "ttl-vm-1", delay_ms: 5_000, text: "stop" }).id);
    expect(set.text).toBe("ttl-vm-1 " + (clock.now() + 5_000) + " TestDefer 1");
    expect(h.executor.deferred()).toMatchObject([{ name: "ttl-vm-1", tool: "TestDefer", input: { action: "echo", text: "stop" }, everyMs: null, runsLeft: null, delivery: "all", host: process.pid, work: set.id, fired: 0 }]);
    expect(existsSync(join(h.executor.session.root, "deferred", "ttl-vm-1.json"))).toBe(true);
    clock.advance(4_999);
    expect(h.executor.works()).toHaveLength(1);
    clock.advance(1);
    expect(h.executor.works()).toHaveLength(2);
    const fired = await h.channel.result("work-2");
    expect(fired).toMatchObject({ tool: "TestDefer", command: "echo", text: "echo stop", state: "done" });
    expect(h.executor.work("work-2")?.role).toBeNull();
    expect(h.executor.deferred()).toEqual([]);
    expect(existsSync(join(h.executor.session.root, "deferred", "ttl-vm-1.json"))).toBe(false);
    const audit = readFileSync(h.executor.auditPath, "utf8");
    expect(audit).toContain('"event":"deferred_set","deferred":"ttl-vm-1"');
    expect(audit).toContain('"event":"deferred_fire","deferred":"ttl-vm-1","target":"TestDefer","work":"work-2","accepted":true');
  });

  test("zadanie okresowe powtarza się zadaną liczbę razy, a wyciszone nie daje zdarzeń", async () => {
    const clock = new ManualClock();
    const h = harness({ clock });
    await call(h, "TestDefer", { action: "set", name: "okres", delay_ms: 1_000, every_ms: 2_000, runs: 3, text: "tik", delivery: "none" });
    clock.advance(1_000);
    expect(h.executor.deferred()).toMatchObject([{ fired: 1, runsLeft: 2, lastWork: "work-2", lastError: null, dueAt: clock.now() + 2_000 }]);
    clock.advance(2_000);
    clock.advance(2_000);
    clock.advance(10_000);
    expect(h.executor.deferred()).toEqual([]);
    for (const id of ["work-2", "work-3", "work-4"]) expect(await settled(h.executor, id)).toMatchObject({ state: "done", delivery: "none", delivered: false });
    expect(h.executor.works()).toHaveLength(4);
    expect(h.channel.of("result")).toHaveLength(1);
  });

  test("anulowanie, zastąpienie i długi termin odliczany etapami", async () => {
    const clock = new ManualClock();
    const h = harness({ clock });
    await call(h, "TestDefer", { action: "set", name: "a", delay_ms: 1_000, text: "pierwsze" });
    await call(h, "TestDefer", { action: "set", name: "a", delay_ms: 3_000, text: "drugie" });
    await call(h, "TestDefer", { action: "set", name: "b", delay_ms: 1_000, text: "anulowane" });
    await call(h, "TestDefer", { action: "set", name: "c", delay_ms: 3_000_000_000, text: "odległe" });
    expect(await call(h, "TestDefer", { action: "cancel", name: "b" })).toBe("true");
    expect(await call(h, "TestDefer", { action: "cancel", name: "b" })).toBe("false");
    expect(await call(h, "TestDefer", { action: "cancel", name: "../x" })).toBe("false");
    expect(h.executor.cancelDeferred("nieznane")).toBe(false);
    const before = h.executor.works().length;
    clock.advance(2_999);
    expect(h.executor.works()).toHaveLength(before);
    clock.advance(1);
    expect((await h.channel.result("work-" + (before + 1))).text).toBe("echo drugie");
    clock.advance(2_147_483_647);
    expect(h.executor.works()).toHaveLength(before + 1);
    expect(h.executor.deferred().map((item) => item.name)).toEqual(["c"]);
    clock.advance(1_000_000_000);
    expect((await h.channel.result("work-" + (before + 2))).text).toBe("echo odległe");
  });

  test("ustawienie jest sprawdzane od razu: zakres, narzędzie, schemat, rola i limit", async () => {
    const h = harness({ clock: new ManualClock(), env: { [PREFIX + "DEFERRED_MAX"]: "1", [PREFIX + "DEFERRED_MIN_INTERVAL_MS"]: "500" } });
    expect(await call(h, "TestDefer", { action: "set", name: "zła nazwa", delay_ms: 1.5, every_ms: 499, runs: 0, delivery: "czasem" })).toBe(
      "ERR invalid_argument: name: niepoprawna nazwa zadania odroczonego; delayMs: wymagana liczba całkowita nieujemna; everyMs: najmniej 500; runs: najmniej 1; delivery: dozwolone: all, error, none",
    );
    expect(await call(h, "TestDefer", { action: "set", name: "x", target: "TestBrak" })).toBe("ERR unknown_tool: Narzędzie TestBrak nie jest zarejestrowane.");
    expect(await call(h, "TestDefer", { action: "set", name: "x", target: "TestService" })).toBe("ERR invalid_argument: action: wymagane");
    expect(await call(h, "TestDefer", { action: "set", name: "x", target: "TestAdmin" })).toBe("ERR operator_required: Narzędzie TestAdmin wymaga roli Operatora.");
    expect(h.executor.deferred()).toEqual([]);
    expect(await call(h, "TestDefer", { action: "set", name: "x", delay_ms: 60_000, text: "a" })).toContain("x ");
    expect(await call(h, "TestDefer", { action: "set", name: "x", delay_ms: 90_000, text: "b" })).toContain("x ");
    expect(await call(h, "TestDefer", { action: "set", name: "y", delay_ms: 60_000, text: "c" })).toBe("ERR deferred_limit: Osiągnięto limit zadań odroczonych (1).");
    expect(h.executor.cancelDeferred("x")).toBe(true);
    expect(h.executor.deferred()).toEqual([]);
  });

  test("odrzucone uruchomienie okresowe zostaje zapisane w rekordzie", async () => {
    const clock = new ManualClock();
    const hold = openGate();
    const h = harness({ clock, env: { [PREFIX + "WORK_PARALLEL"]: "1", [PREFIX + "WORK_QUEUE_MAX"]: "0" }, services: { gate: hold.gate } });
    await call(h, "TestDefer", { action: "set", name: "okres", delay_ms: 1_000, every_ms: 1_000, text: "tik" });
    h.executor.submit("TestQuiet", { action: "hold" });
    clock.advance(1_000);
    expect(h.executor.deferred()).toMatchObject([{ fired: 1, lastWork: null, lastError: "ERR queue_full: Kolejka zadań w tle jest pełna (0)." }]);
    hold.open();
    await h.channel.result("work-2");
    clock.advance(1_000);
    expect((await h.channel.result("work-3")).text).toBe("echo tik");
  });

  test("po wznowieniu sesji zaległe zadania martwego gospodarza są przejmowane, a zamknięcie zatrzymuje odliczania", async () => {
    const clock = new ManualClock();
    const h = harness({ clock });
    const directory = join(h.executor.session.root, "deferred");
    const base = { tool: "TestDefer", input: { action: "echo", text: "zaległe" }, dueAt: clock.now() - 10, everyMs: null, runsLeft: null, delivery: "all", setBy: "TestDefer", work: "work-9", fired: 0, lastWork: null, lastError: null };
    writeFileSync(join(directory, "stare.json"), JSON.stringify({ ...base, name: "stare", host: DEAD_HOST }));
    writeFileSync(join(directory, "cudze.json"), JSON.stringify({ ...base, name: "cudze", host: process.ppid }));
    writeFileSync(join(directory, "zepsute.json"), "{");
    const channel = new MemoryChannel();
    const second = new Executor({ registry: h.registry, env: h.env, channel, clock });
    expect(second.deferred().map((item) => [item.name, item.host])).toEqual([["cudze", process.ppid], ["stare", process.pid]]);
    clock.advance(0);
    expect((await channel.result("work-1")).text).toBe("echo zaległe");
    expect(second.deferred().map((item) => item.name)).toEqual(["cudze"]);
    writeFileSync(join(directory, "cudze.json"), JSON.stringify({ ...base, name: "cudze", host: DEAD_HOST, dueAt: clock.now() + 1_000 }));
    const third = new Executor({ registry: h.registry, env: h.env, channel: new MemoryChannel(), clock });
    expect(third.deferred()).toMatchObject([{ name: "cudze", host: process.pid }]);
    await third.shutdown();
    await tick();
    clock.advance(5_000);
    expect(third.works().map((item) => item.id)).toEqual(["work-1"]);
    expect(existsSync(join(directory, "cudze.json"))).toBe(true);
    await second.shutdown();
  });
});

describe("sygnały okresowe Code CLI", () => {
  test("sygnał zgłasza nazwę odbiorcom bez wywołania narzędzia, a narzędzie go nie zastępuje i nie anuluje", async () => {
    const clock = new ManualClock();
    const h = createHarness([deferTool], { clock });
    harnesses.push(h);
    const fired: string[] = [];
    const detach = h.executor.onSignal((name) => void fired.push(name));
    const record = h.executor.setSignal({ name: "okres-1", delayMs: 60_000, everyMs: 60_000 });
    expect(record).toMatchObject({ name: "okres-1", tool: "", signal: true, everyMs: 60_000, delivery: "none", setBy: "code-cli" });
    expect(existsSync(join(h.executor.session.root, "deferred", "okres-1.json"))).toBe(true);
    clock.advance(59_999);
    expect(fired).toEqual([]);
    clock.advance(1);
    clock.advance(60_000);
    expect(fired).toEqual(["okres-1", "okres-1"]);
    expect(h.executor.works()).toEqual([]);
    expect(h.executor.deferred()).toMatchObject([{ name: "okres-1", fired: 2, dueAt: clock.now() + 60_000 }]);
    const replaced = await h.channel.result(h.executor.submit("TestDefer", { action: "set", name: "okres-1", delay_ms: 0, text: "x" }).id);
    expect(replaced.text).toStartWith("ERR invalid_argument: name: nazwa zajęta przez sygnał okresowy Code CLI");
    expect((await h.channel.result(h.executor.submit("TestDefer", { action: "cancel", name: "okres-1" }).id)).text).toBe("false");
    expect(h.executor.deferred().map((item) => item.name)).toEqual(["okres-1"]);
    detach();
    clock.advance(60_000);
    expect(fired).toHaveLength(2);
    expect(() => h.executor.setSignal({ name: "zła nazwa", delayMs: 0, everyMs: 60_000 })).toThrow("name: niepoprawna nazwa");
    expect(() => h.executor.setSignal({ name: "okres-2", delayMs: 0, everyMs: 1 })).toThrow("everyMs: najmniej");
    expect(h.executor.cancelDeferred("okres-1")).toBe(true);
    expect(existsSync(join(h.executor.session.root, "deferred", "okres-1.json"))).toBe(false);
  });
});
