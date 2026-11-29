// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, describe, expect, test } from "bun:test";
import { existsSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { DEFAULTS, Executor, ToolError, auditDigest, AUDIT_GENESIS, eventHeading, hasOperatorRole, mask, maskMarker, maskResult, parseMetrics, readSettings, requireOperator } from "../index.ts";
import type { NoticeEvent, OperatorEvent, ResultEvent } from "../index.ts";
import { ManualClock, MemoryChannel, createHarness } from "../testing.ts";
import type { HarnessOptions, TestHarness } from "../testing.ts";
import { adminTool, agentTool, flowTool, openGate, quietTool, settled, tick } from "./closure-tools.ts";

const TOOLS = [flowTool, agentTool, adminTool, quietTool];
const PREFIX = "DANACO_TOOLS_CORE_";
const harnesses: TestHarness[] = [];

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

describe("znacznik sterujący polecenia i pule równoległości", () => {
  test("polecenie sterujące nie stoi w kolejce za długim poleceniem tego samego narzędzia", async () => {
    const hold = openGate();
    const h = harness({ env: { [PREFIX + "WORK_PARALLEL"]: "1" }, services: { gate: hold.gate } });
    expect(h.executor.submit("TestFlow", { action: "run" }).state).toBe("running");
    expect(h.executor.submit("TestFlow", { action: "run" })).toMatchObject({ state: "queued", text: "work-2 (kolejka: 1)" });
    const status = h.executor.submit("TestFlow", { action: "status" });
    expect(status.state).toBe("running");
    expect((await h.channel.result(status.id)).text).toBe("stan 3");
    expect(h.executor.work("work-1")?.state).toBe("running");
    expect(h.executor.work("work-2")?.state).toBe("queued");
    expect(h.executor.work(status.id ?? "")).toMatchObject({ control: true, pool: "" });
    expect(h.executor.work("work-1")?.control).toBe(false);
    hold.open();
  });

  test("integrator wskazuje wywołania sterujące bez zmiany narzędzia", async () => {
    const hold = openGate();
    const h = harness({ env: { [PREFIX + "WORK_PARALLEL"]: "1" }, services: { gate: hold.gate }, overrides: { control: ["TestFlow.role", "TestAdmin"] } });
    h.executor.submit("TestFlow", { action: "run" });
    expect(h.executor.submit("TestFlow", { action: "role" }).state).toBe("running");
    expect(h.executor.submit("TestAdmin", {}, { role: "operator" }).state).toBe("running");
    expect(h.executor.submit("TestFlow", { action: "guarded" }).state).toBe("queued");
    hold.open();
  });

  test("zadania puli długiej nie zajmują limitu wspólnego i mają własny limit", async () => {
    const hold = openGate();
    const h = harness({ env: { [PREFIX + "WORK_PARALLEL"]: "1", [PREFIX + "WORK_POOL_LIMIT_AGENT"]: "2" }, services: { gate: hold.gate } });
    expect(h.executor.settings.pools).toEqual({ AGENT: 2 });
    expect(h.executor.submit("TestAgent", {}).state).toBe("running");
    expect(h.executor.submit("TestAgent", {}).state).toBe("running");
    expect(h.executor.submit("TestAgent", {}).state).toBe("queued");
    expect(h.executor.submit("TestFlow", { action: "run" }).state).toBe("running");
    expect(h.executor.submit("TestFlow", { action: "role" }).state).toBe("queued");
    expect(h.executor.work("work-1")?.pool).toBe("agent");
    expect(h.executor.work("work-4")?.pool).toBe("");
    h.executor.configure({ pools: { AGENT: 3 } });
    expect(h.executor.work("work-3")?.state).toBe("running");
    hold.open();
    await h.channel.result("work-5");
  });

  test("pulę przydziela Operator zmienną i integrator opcją; pula bez wpisu ma limit domyślny", async () => {
    const hold = openGate();
    const env = { [PREFIX + "WORK_PARALLEL"]: "1", [PREFIX + "WORK_POOL_LIMIT"]: "1", [PREFIX + "WORK_POOL_TOOL_TESTFLOW_RUN"]: "Long", [PREFIX + "WORK_POOL_TOOL_TESTADMIN"]: "nie poprawna" };
    const h = harness({ env, services: { gate: hold.gate }, overrides: { pools: { "TestFlow.guarded": "side", TestQuiet: "side" } } });
    expect(h.executor.settings).toMatchObject({ poolLimit: 1, toolPools: { TESTFLOW_RUN: "long" } });
    expect(h.executor.submit("TestFlow", { action: "run" }).state).toBe("running");
    expect(h.executor.submit("TestFlow", { action: "run" }).state).toBe("queued");
    expect(h.executor.work("work-1")?.pool).toBe("long");
    expect(h.executor.submit("TestQuiet", { action: "hold" }).state).toBe("running");
    expect(h.executor.work("work-3")?.pool).toBe("side");
    expect(h.executor.submit("TestFlow", { action: "guarded" }).state).toBe("queued");
    expect(h.executor.work("work-4")?.pool).toBe("side");
    expect(h.executor.submit("TestFlow", { action: "role" }).state).toBe("running");
    expect(readSettings({}).lostForeign).toBe("mark");
    hold.open();
  });
});

describe("rola Operatora i wiadomość Operatora", () => {
  test("rolę nadaje wyłącznie wywołujący kod, nigdy wejście narzędzia", async () => {
    const h = harness();
    const denied = h.executor.submit("TestFlow", { action: "admin" });
    expect(denied).toMatchObject({ accepted: false, id: null, state: "rejected", text: "ERR operator_required: Polecenie admin wymaga roli Operatora." });
    expect(h.executor.submit("TestAdmin", {}).text).toBe("ERR operator_required: Narzędzie TestAdmin wymaga roli Operatora.");
    expect(h.executor.works()).toEqual([]);
    expect(h.executor.submit("TestFlow", { action: "admin", role: "operator" }).text).toBe("ERR invalid_argument: role: nieznane pole");
    const granted = h.executor.submit("TestFlow", { action: "admin" }, { role: "operator" });
    expect((await h.channel.result(granted.id)).text).toBe("rola operator");
    expect(h.executor.work(granted.id ?? "")?.role).toBe("operator");
    const plain = h.executor.submit("TestFlow", { action: "role" });
    expect((await h.channel.result(plain.id)).text).toBe("null");
    expect(h.executor.work(plain.id ?? "")?.role).toBeNull();
    expect((await h.channel.result(h.executor.submit("TestAdmin", {}, { role: "operator" }).id)).text).toBe("operator");
    const audit = readFileSync(h.executor.auditPath, "utf8");
    expect(audit).toContain('"code":"operator_required"');
    expect(audit).toContain('"role":"operator"');
  });

  test("kontrola roli w trakcie pracy zgłasza ten sam błąd co odrzucenie w potwierdzeniu", async () => {
    const h = harness();
    const refused = await h.channel.result(h.executor.submit("TestFlow", { action: "guarded" }).id);
    expect(refused).toMatchObject({ state: "error", text: "ERR operator_required: Polecenie guarded wymaga roli Operatora. Dostępne jest polecenie role." });
    expect((await h.channel.result(h.executor.submit("TestFlow", { action: "guarded" }, { role: "operator" }).id)).text).toBe("dopuszczono");
    expect(hasOperatorRole({ call: { id: "work-1", tool: "X", command: null, role: null } })).toBe(false);
    expect(hasOperatorRole({ call: { id: "work-1", tool: "X", command: null, role: "operator" } })).toBe(true);
    expect(() => requireOperator({ call: { id: "work-1", tool: "Stat", command: null, role: null } })).toThrow(ToolError);
  });

  test("wiadomość Operatora ma własny typ zdarzenia i nie jest wynikiem narzędzia", () => {
    const h = harness();
    const token = "ghp_" + "a1".repeat(18);
    h.executor.operatorMessage({ id: "prompt-3", text: "Wdróż z kluczem " + token, tool: "PromptQuery", command: "release", messagePath: "/sesja/prompt-3.txt", data: { remaining: 2 } });
    h.executor.operatorMessage({ id: "prompt-4", text: "Druga" });
    const events = h.channel.of("operator") as OperatorEvent[];
    expect(events).toHaveLength(2);
    expect(events[0]).toMatchObject({ type: "operator", id: "prompt-3", tool: "PromptQuery", command: "release", text: "Wdróż z kluczem " + token, messagePath: "/sesja/prompt-3.txt", data: { remaining: 2 } });
    expect(events[1]).toMatchObject({ tool: "Operator", command: null, messagePath: "", chars: 5 });
    expect(events[1]?.data).toBeUndefined();
    expect(eventHeading(events[0] as OperatorEvent)).toBe("Operator prompt-3");
    expect(h.channel.of("result")).toEqual([]);
    expect(readFileSync(h.executor.auditPath, "utf8")).toContain('"event":"operator_message","id":"prompt-3"');
  });
});

describe("wyciszenie doręczenia", () => {
  test("wynik cichy nie daje zdarzenia, a plik wyniku i rekord powstają", async () => {
    const h = harness();
    const receipt = h.executor.submit("TestQuiet", { action: "silent" });
    const record = await settled(h.executor, receipt.id);
    expect(record).toMatchObject({ state: "done", delivered: false, chars: 11 });
    expect(readFileSync(record.resultPath, "utf8")).toBe("cichy wynik");
    expect(record.resultPath.startsWith(h.executor.session.root + "/results/")).toBe(true);
    expect(h.channel.events).toEqual([]);
    expect(parseMetrics(readFileSync(h.executor.metricsPath, "utf8"))[0]).toMatchObject({ chars: 11, delivered: 0 });
    expect(readFileSync(h.executor.auditPath, "utf8")).toContain('"silent":true');
  });

  test("tryb error doręcza wyłącznie wynik błędny, tryb none niczego", async () => {
    const h = harness();
    const quiet = await settled(h.executor, h.executor.submit("TestQuiet", { action: "mode", mode: "error" }).id);
    expect(quiet).toMatchObject({ state: "done", delivery: "error", delivered: false });
    const loud = await h.channel.result(h.executor.submit("TestQuiet", { action: "mode", mode: "error", fail: true }).id);
    expect(loud).toMatchObject({ state: "error", text: "tryb error" });
    expect(h.executor.work(loud.id)?.delivered).toBe(true);
    const none = await settled(h.executor, h.executor.submit("TestQuiet", { action: "mode", mode: "none", fail: true }).id);
    expect(none).toMatchObject({ state: "error", delivered: false });
    expect(existsSync(none.resultPath)).toBe(true);
    const wrong = await h.channel.result(h.executor.submit("TestQuiet", { action: "mode", mode: "czasem" }).id);
    expect(wrong.text).toBe("ERR invalid_argument: delivery: dozwolone: all, error, none");
    expect(h.channel.of("result")).toHaveLength(2);
  });

  test("wyciszenie nadane przez wywołującego i odrzucenie wartości spoza listy", async () => {
    const h = harness();
    const receipt = h.executor.submit("TestFlow", { action: "role" }, { delivery: "none" });
    expect(await settled(h.executor, receipt.id)).toMatchObject({ delivery: "none", delivered: false, state: "done" });
    expect(h.channel.events).toEqual([]);
    const rejected = h.executor.submit("TestFlow", { action: "role" }, { delivery: "czasem" as "none" });
    expect(rejected).toMatchObject({ accepted: false, text: "ERR invalid_argument: delivery: dozwolone: all, error, none" });
  });

  test("żaden tryb nie wycisza timera i stanu długiego zadania; tryb none wycisza tylko wynik", async () => {
    const clock = new ManualClock();
    const hold = openGate();
    const h = harness({ clock, services: { gate: hold.gate } });
    const silent = h.executor.submit("TestQuiet", { action: "hold" }, { delivery: "none" });
    const errors = h.executor.submit("TestQuiet", { action: "hold" }, { delivery: "error" });
    clock.advance(60_000);
    clock.advance(60_000);
    expect(h.channel.of("timer").map((event) => event.id).sort()).toEqual([silent.id ?? "", errors.id ?? ""].sort());
    expect(h.channel.of("status").map((event) => event.id).sort()).toEqual([silent.id ?? "", errors.id ?? ""].sort());
    expect(h.executor.work(silent.id ?? "")?.timer).toBe(true);
    hold.open();
    await settled(h.executor, errors.id);
    await settled(h.executor, silent.id);
    expect(h.channel.of("result")).toEqual([]);
  });
});

describe("kod wyjścia, sygnał i zadania utracone", () => {
  test("rekord i zdarzenie niosą kod wyjścia oraz sygnał ostatniego procesu", async () => {
    const h = harness();
    const exited = await h.channel.result(h.executor.submit("TestQuiet", { action: "exit", script: "exit 3" }).id);
    expect(exited).toMatchObject({ text: "kod 3", exitCode: 3, signal: null });
    expect(h.executor.work(exited.id)).toMatchObject({ exitCode: 3, signal: null });
    expect(eventHeading(exited)).toContain("[done, kod 3, ");
    const killed = await h.channel.result(h.executor.submit("TestQuiet", { action: "exit", script: "kill -TERM $$" }).id);
    expect(killed).toMatchObject({ exitCode: null, signal: "SIGTERM" });
    expect(h.executor.work(killed.id)).toMatchObject({ exitCode: null, signal: "SIGTERM" });
    const own = await h.channel.result(h.executor.submit("TestQuiet", { action: "code" }).id);
    expect(own).toMatchObject({ exitCode: 7, signal: "SIGUSR1" });
    const none = await h.channel.result(h.executor.submit("TestFlow", { action: "role" }).id);
    expect("exitCode" in none).toBe(false);
    expect(h.executor.work(none.id)).toMatchObject({ exitCode: null, signal: null });
    expect(eventHeading(none)).toContain("[done, ");
    const saved = JSON.parse(readFileSync(join(h.executor.session.root, "work", exited.id + ".json"), "utf8")) as Record<string, unknown>;
    expect(saved).toMatchObject({ exitCode: 3, origin: "", delivery: "all", delivered: true });
  });

  test("zdarzenie lost bez oznaczenia dostaje wyłącznie zlecający; zadanie obce jest oznaczone", async () => {
    const h = harness({ overrides: { origin: "cli-a" } });
    expect(h.executor.origin).toBe("cli-a");
    await h.channel.result(h.executor.submit("TestFlow", { action: "role" }).id);
    const template = { ...h.executor.work("work-1"), state: "running", host: 2_000_000_000, endedAt: null, delivered: null };
    expect(template.origin).toBe("cli-a");
    const directory = join(h.executor.session.root, "work");
    writeFileSync(join(directory, "work-5.json"), JSON.stringify({ ...template, id: "work-5" }));
    writeFileSync(join(directory, "work-6.json"), JSON.stringify({ ...template, id: "work-6", origin: "cli-b" }));
    const legacy: Record<string, unknown> = { ...template, id: "work-7" };
    for (const key of ["origin", "exitCode", "signal", "role", "pool", "control", "delivery", "delivered"]) delete legacy[key];
    writeFileSync(join(directory, "work-7.json"), JSON.stringify(legacy));
    const channel = new MemoryChannel();
    const second = new Executor({ registry: h.registry, env: h.env, channel, origin: "cli-a" });
    const events = channel.of("result") as ResultEvent[];
    expect(events.map((event) => [event.id, event.state, event.foreign ?? false])).toEqual([["work-5", "lost", false], ["work-6", "lost", true], ["work-7", "lost", true]]);
    expect(events[0]?.text).toBe("ERR lost: zadanie work-5 (TestFlow) utracone po zakończeniu procesu, który je prowadził.");
    expect(events[1]?.text).toBe("ERR lost: zadanie work-6 (TestFlow) utracone po zakończeniu procesu, który je prowadził (PID 2000000000); zadanie obce, nie zlecił go odbiorca tego zdarzenia: zlecający cli-b.");
    expect(events[2]?.text).toContain("zlecający nieustalony");
    expect(second.work("work-7")).toMatchObject({ state: "lost", origin: "", delivery: "all", exitCode: null });
    await second.shutdown();
  });

  test("ustawienie skip nie doręcza zadań obcych, a stan lost zapisuje", async () => {
    const h = harness({ overrides: { origin: "cli-a" } });
    await h.channel.result(h.executor.submit("TestFlow", { action: "role" }).id);
    const template = { ...h.executor.work("work-1"), state: "running", host: 2_000_000_000, endedAt: null };
    const directory = join(h.executor.session.root, "work");
    writeFileSync(join(directory, "work-5.json"), JSON.stringify({ ...template, id: "work-5" }));
    writeFileSync(join(directory, "work-6.json"), JSON.stringify({ ...template, id: "work-6", origin: "cli-b" }));
    const channel = new MemoryChannel();
    const env = { ...h.env, [PREFIX + "WORK_LOST_FOREIGN"]: "skip", [PREFIX + "ORIGIN"]: "cli-a" };
    const second = new Executor({ registry: h.registry, env, channel });
    expect(second.origin).toBe("cli-a");
    expect(channel.events.map((event) => event.id)).toEqual(["work-5"]);
    expect(second.work("work-6")?.state).toBe("lost");
    expect(readFileSync(second.auditPath, "utf8")).toContain('"event":"lost","work":"work-6","tool":"TestFlow","foreign":true,"silent":true');
    await second.shutdown();
  });
});

describe("powiadomienie, timer zadania i wejście procesu", () => {
  test("zdarzenie notice jest maskowane i ucinane do limitu z plikiem w katalogu sesji", async () => {
    const h = harness({ env: { [PREFIX + "RESULT_LIMIT"]: "60" } });
    const token = "ghp_" + "b2".repeat(18);
    const receipt = h.executor.submit("TestQuiet", { action: "notice", text: "bariera " + token, topic: "barrier" });
    await h.channel.result(receipt.id);
    const notice = h.channel.of("notice")[0] as NoticeEvent;
    expect(notice).toMatchObject({ type: "notice", id: receipt.id, tool: "TestQuiet", command: "notice", topic: "barrier", text: "bariera [ZAMASKOWANO: token dostawcy]", omitted: 0, noticePath: "" });
    expect(notice.data).toEqual({ secret: "bariera [ZAMASKOWANO: token dostawcy]" });
    expect(eventHeading(notice)).toBe(receipt.id + " TestQuiet notice [barrier]");
    const long = h.executor.submit("TestQuiet", { action: "notice", text: "x".repeat(200) });
    await h.channel.result(long.id);
    const cut = h.channel.of("notice")[1] as NoticeEvent;
    const path = join(h.executor.session.root, "results", long.id + ".notice-1.txt");
    expect(cut).toMatchObject({ topic: "", chars: 200, omitted: 140, noticePath: path });
    expect(cut.text).toBe("x".repeat(60) + "\n[pominięto 140 zn.; pełny wynik: " + path + "]");
    expect(readFileSync(path, "utf8")).toBe("x".repeat(200));
    expect(cut.data).toBeUndefined();
    expect(eventHeading(cut)).toBe(long.id + " TestQuiet notice [notice]");
  });

  test("próg i okres timera jednego zadania zmienia samo zadanie", async () => {
    const clock = new ManualClock();
    const hold = openGate();
    const h = harness({ clock, services: { gate: hold.gate } });
    const fast = h.executor.submit("TestQuiet", { action: "retime", threshold_ms: 5_000, interval_ms: 2_000 });
    const plain = h.executor.submit("TestQuiet", { action: "hold" });
    await tick();
    clock.advance(5_000);
    expect(h.channel.of("timer")).toMatchObject([{ id: fast.id, intervalMs: 2_000 }]);
    clock.advance(4_000);
    expect(h.channel.of("status").map((event) => event.id)).toEqual([fast.id ?? "", fast.id ?? ""]);
    clock.advance(51_000);
    expect(h.channel.of("timer").map((event) => event.id)).toEqual([fast.id ?? "", plain.id ?? ""]);
    hold.open();
    await h.channel.result(plain.id);
  });

  test("zmiana okresu po przekroczeniu progu i odrzucenie wartości niepoprawnej", async () => {
    const clock = new ManualClock();
    const hold = openGate();
    const h = harness({ clock, services: { gate: hold.gate } });
    const receipt = h.executor.submit("TestQuiet", { action: "retime" });
    clock.advance(60_000);
    expect(h.executor.work(receipt.id ?? "")?.timer).toBe(true);
    const late = h.executor.submit("TestQuiet", { action: "retime", interval_ms: 1_000 });
    clock.advance(60_000);
    await tick();
    clock.advance(1_000);
    expect(h.channel.of("status").filter((event) => event.id === late.id)).toHaveLength(1);
    const wrong = await h.channel.result(h.executor.submit("TestQuiet", { action: "retime", threshold_ms: 0 }).id);
    expect(wrong.text).toBe("ERR invalid_argument: timer: wymagana liczba całkowita ms, najmniej 1");
    hold.open();
    await h.channel.result(receipt.id);
  });

  test("uchwyt onStart pisze na wejście procesu etapami", async () => {
    const h = harness();
    const event = await h.channel.result(h.executor.submit("TestQuiet", { action: "stream" }).id);
    expect(event).toMatchObject({ state: "done", text: "a\nb\n", exitCode: 0 });
  });

  test("rekord zakończony można usunąć z pamięci po usunięciu pliku stanu", async () => {
    const hold = openGate();
    const h = harness({ services: { gate: hold.gate } });
    const done = await h.channel.result(h.executor.submit("TestFlow", { action: "role" }).id);
    const running = h.executor.submit("TestFlow", { action: "run" });
    expect(h.executor.forget(running.id ?? "")).toBe(false);
    expect(h.executor.forget("work-404")).toBe(false);
    rmSync(join(h.executor.session.root, "work", done.id + ".json"));
    expect(h.executor.works().map((record) => record.id)).toEqual([done.id, running.id ?? ""]);
    expect(h.executor.forget(done.id)).toBe(true);
    expect(h.executor.works().map((record) => record.id)).toEqual([running.id ?? ""]);
    hold.open();
  });
});

describe("reguły strażnicy, skrót dziennika i znaczniki maskowania", () => {
  test("kontekst udostępnia reguły strażnicy bez czytania kodu rdzenia", async () => {
    const h = harness({ env: { DANACO_TOOLS_FILES_PATHS_PROTECTED: "/srv/tajne" } });
    const event = await h.channel.result(h.executor.submit("TestQuiet", { action: "rules", max_chars: 5000 }).id);
    const rules = JSON.parse(event.text) as Record<string, unknown>;
    expect(rules).toMatchObject({ roots: ["/srv/tajne"], external: false, repositorySegments: [".git"], trees: ["/root", "/etc/danaco/secrets"] });
    expect(rules["segments"]).toContain(".ssh");
    expect(rules["names"]).toContain(".env");
    const external = harness({ overrides: { secrets: { file: "/x", secretPath: () => false } } });
    const narrowed = JSON.parse((await external.channel.result(external.executor.submit("TestQuiet", { action: "rules", max_chars: 5000 }).id)).text) as Record<string, unknown>;
    expect(narrowed).toMatchObject({ external: true, segments: [".gnupg"], names: [], trees: [], prefixes: [] });
  });

  test("skrót wiersza dziennika jest dostępny programom", async () => {
    const h = harness();
    await h.channel.result(h.executor.submit("TestFlow", { action: "role" }).id);
    let previous = AUDIT_GENESIS;
    for (const line of readFileSync(h.executor.auditPath, "utf8").split("\n").filter((item) => item !== "")) {
      const { hash, ...body } = JSON.parse(line) as Record<string, unknown>;
      expect(hash).toBe(auditDigest(previous, JSON.stringify(body)));
      previous = String(hash);
    }
    expect(previous).not.toBe(AUDIT_GENESIS);
  });

  test("znaczniki maskowania są po polsku, niosą rodzaj i nie nakładają się przy ponownym maskowaniu", () => {
    expect(maskMarker()).toBe("[ZAMASKOWANO]");
    expect(maskMarker("private key")).toBe("[ZAMASKOWANO: klucz prywatny]");
    expect(maskMarker("ciasteczko")).toBe("[ZAMASKOWANO: ciasteczko]");
    const command = "tool --pass" + "word " + "abcdefgh12345678";
    const [once, kinds] = maskResult(command, DEFAULTS);
    expect(once).toBe("tool --pass" + "word [ZAMASKOWANO: hasło w poleceniu]");
    expect(kinds).toEqual(["password in command"]);
    expect(maskResult(once, DEFAULTS)).toEqual([once, []]);
    expect(mask(once, DEFAULTS)).toBe(once);
    const note = mask("SEC" + "RET=abcdefgh", DEFAULTS);
    expect(note).toBe("SEC" + "RET=[ZAMASKOWANO: wartość poświadczenia]");
    expect(mask(note, DEFAULTS)).toBe(note);
    expect(maskResult(note, DEFAULTS)[0]).toBe(note);
  });
});
