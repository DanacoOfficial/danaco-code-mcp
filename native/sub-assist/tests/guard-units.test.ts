// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, describe, expect, test } from "bun:test";
import { existsSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { SessionStore, forgetSeal, systemClock } from "../../core/index.ts";
import { ManualClock, temporarySession } from "../../core/testing.ts";
import {
  EventQueue,
  GuardStore,
  LedgerStore,
  ParallelDriver,
  TurnEndDriver,
  WindowStore,
  checkRules,
  effectiveModes,
  emptyMemory,
  isChangingEvent,
  isReadEvent,
  ledgerText,
  parseRule,
  parseVerdict,
  pathMatches,
  profileOf,
  readGuardSettings,
  renderBatch,
  withFileLock,
} from "../index.ts";
import type { Agreement, Assignment, BaseState, MainEvent } from "../index.ts";
import { deferred, tick } from "./guard-helpers.ts";
import { plantState } from "./helpers.ts";

const LOCK = { timeoutMs: 40, staleMs: 30_000 };
const sessions: string[] = [];

function session(): SessionStore {
  const dir = temporarySession("danaco-sub-assist-units-");
  sessions.push(dir);
  return new SessionStore({ DANACO_SESSION: dir });
}

afterEach(() => {
  for (const dir of sessions.splice(0)) {
    forgetSeal(new SessionStore({ DANACO_SESSION: dir }).dir);
    rmSync(dir, { recursive: true, force: true });
  }
});

let sequence = 0;

function event(kind: MainEvent["kind"], extra: Partial<MainEvent> = {}): MainEvent {
  sequence += 1;
  return { seq: sequence, at: 0, turn: 1, kind, ...extra };
}

function read(tool = "Read"): MainEvent {
  return event("tool_call", { tool, side_effects: "read", input: { file_path: "/a" } });
}

function write(path: string, tool = "Edit"): MainEvent {
  return event("tool_call", { tool, side_effects: "write", paths: [path], call_id: "call-" + sequence, input: { file_path: path } });
}

describe("kolejka zdarzeń", () => {
  test("przepełnienie streszcza najstarsze odczyty, zdarzenia zmieniające zostają wszystkie", () => {
    const queue = new EventQueue(4);
    const pushed: MainEvent[] = [];
    for (let index = 0; index < 30; index += 1) {
      const item = index % 3 === 0 ? write("/p/" + index) : read(index % 2 === 0 ? "Read" : "SearchContent");
      pushed.push(item);
      queue.push(item);
    }
    const changing = pushed.filter(isChangingEvent);
    expect(changing).toHaveLength(10);
    expect(queue.size).toBe(10);
    expect(queue.summarized).toBe(20);
    const batch = queue.take();
    expect(batch.events.map((item) => item.seq)).toEqual(changing.map((item) => item.seq));
    expect(batch.summary).toMatchObject({ count: 20, first_seq: pushed[1]?.seq, last_seq: pushed[29]?.seq });
    expect(Object.values(batch.summary?.tools ?? {}).reduce((sum, count) => sum + count, 0)).toBe(20);
    expect(queue.size).toBe(0);
    expect(queue.take()).toEqual({ events: [], summary: null });
  });

  test("odczytem jest wyłącznie wywołanie i wynik narzędzia o skutkach read", () => {
    expect(isReadEvent(read())).toBe(true);
    expect(isReadEvent(event("tool_result", { tool: "Read", side_effects: "read" }))).toBe(true);
    for (const item of [event("tool_call", { tool: "Edit" }), event("tool_call", { tool: "Bash", side_effects: "exec" }), event("operator_message"), event("agent_text"), event("turn_start"), event("turn_end")]) expect(isChangingEvent(item)).toBe(true);
  });

  test("tekst partii zawiera streszczenie, narzędzie, wejście, ścieżki i przycięty tekst", () => {
    const queue = new EventQueue(2);
    queue.push(read());
    queue.push(read("Stat"));
    queue.push(event("tool_call", { tool: "GitCheckpoint", command: "restore", side_effects: "write", input: { id: 1 }, paths: ["/p/a.ts"] }));
    queue.push(event("tool_result", { tool: "Bash", side_effects: "exec", is_error: true, text: "x".repeat(50) }));
    const text = renderBatch(queue.take(), 20);
    expect(text).toContain("[streszczono 2 zdarzeń odczytu");
    expect(text).toContain("Read×1, Stat×1");
    expect(text).toContain('GitCheckpoint.restore [write] {"id":1} ścieżki: /p/a.ts');
    expect(text).toContain("tool_result Bash [exec] (błąd)\n" + "x".repeat(20) + "…[+30 zn.]");
  });
});

function agreement(id: string, rule: Agreement["rule"], extra: Partial<Agreement> = {}): Agreement {
  return { id, kind: "scope", text: "ustalenie " + id, source: { type: "operator_message", seq: 1, quote: "" }, author: "operator", state: "active", created_at: 0, updated_at: 0, rule, reaction: ["stop", "correction"], rollback: [], revoke_reason: null, ...extra };
}

describe("reguły deterministyczne", () => {
  test("zakres zapisu: ścieżka spoza listy jest naruszeniem, odczyt i sieć nie", () => {
    const items = [agreement("agreement-1", { type: "write_scope", allow: ["/repo/native/sub-assist", "/repo/docs/*.md"] })];
    const memory = emptyMemory();
    expect(checkRules(items, write("/repo/native/sub-assist/a.ts"), memory)).toEqual([]);
    expect(checkRules(items, write("/repo/docs/naming.md"), memory)).toEqual([]);
    expect(checkRules(items, event("tool_call", { tool: "Read", side_effects: "read", paths: ["/etc/hosts"] }), memory)).toEqual([]);
    expect(checkRules(items, event("tool_call", { tool: "Fetch", side_effects: "network", paths: ["/etc/hosts"] }), memory)).toEqual([]);
    const outside = write("/repo/native/core/naming.ts");
    const found = checkRules(items, outside, memory);
    expect(found).toHaveLength(1);
    expect(found[0]?.reason).toBe("zapis poza ustalonym zakresem: /repo/native/core/naming.ts");
    expect(checkRules(items, outside, memory)).toEqual([]);
    expect(checkRules(items, write("/repo/docs/a/b.md"), memory)).toHaveLength(1);
    expect(checkRules([agreement("agreement-1", items[0]?.rule ?? null, { state: "pending" })], write("/x"), emptyMemory())).toEqual([]);
    expect(checkRules([agreement("agreement-2", null)], write("/x"), emptyMemory())).toEqual([]);
  });

  test("wzorce ścieżek", () => {
    expect(pathMatches("/a/b", "/a/b")).toBe(true);
    expect(pathMatches("/a/b/", "/a/b/c.ts")).toBe(true);
    expect(pathMatches("/a/b", "/a/bc")).toBe(false);
    expect(pathMatches("/a/**/*.ts", "/a/x/y/z.ts")).toBe(true);
    expect(pathMatches("/a/*.ts", "/a/x/z.ts")).toBe(false);
    expect(pathMatches("/a/b.(ts)", "/a/b.(ts)")).toBe(true);
  });

  test("zakaz czynności po narzędziu i wzorcu", () => {
    const items = [agreement("agreement-1", { type: "forbid", tools: ["Bash"], pattern: "git\\s+push" }), agreement("agreement-2", { type: "forbid", tools: ["GitCommit"] })];
    const memory = emptyMemory();
    expect(checkRules(items, event("tool_call", { tool: "Bash", input: { command: "git status" } }), memory)).toEqual([]);
    expect(checkRules(items, event("tool_result", { tool: "Bash", text: "git push" }), memory)).toEqual([]);
    const pushed = checkRules(items, event("tool_call", { tool: "Bash", input: { command: "git push origin" } }), memory);
    expect(pushed.map((item) => item.agreement.id)).toEqual(["agreement-1"]);
    expect(pushed[0]?.reason).toStartWith("czynność zakazana: Bash");
    expect(checkRules(items, event("tool_call", { tool: "GitCommit", command: "create" }), memory).map((item) => item.agreement.id)).toEqual(["agreement-2"]);
  });

  test("wymagany krok procedury przed czynnością, liczony na turę albo na sesję", () => {
    const perTurn = [agreement("agreement-1", { type: "require_before", step: { tools: ["TestRun"] }, before: { tools: ["GitCommit"] }, per: "turn" })];
    const memory = emptyMemory();
    expect(checkRules(perTurn, event("tool_call", { tool: "GitCommit" }), memory)).toHaveLength(1);
    expect(checkRules(perTurn, event("tool_call", { tool: "TestRun" }), memory)).toEqual([]);
    expect(checkRules(perTurn, event("tool_call", { tool: "GitCommit" }), memory)).toEqual([]);
    expect(checkRules(perTurn, event("turn_start"), memory)).toEqual([]);
    expect(checkRules(perTurn, event("tool_call", { tool: "GitCommit" }), memory)).toHaveLength(1);
    const perSession = [agreement("agreement-2", { type: "require_before", step: { pattern: "^GitCheckpoint\\.create" }, before: { tools: ["Edit"] }, per: "session" })];
    const kept = emptyMemory();
    checkRules(perSession, event("tool_call", { tool: "GitCheckpoint", command: "create" }), kept);
    checkRules(perSession, event("turn_start"), kept);
    expect(checkRules(perSession, event("tool_call", { tool: "Edit" }), kept)).toEqual([]);
  });
});

describe("rejestr ustaleń", () => {
  test("pozycje mają identyfikator, źródło, czas i stan; zapis jest atomowy i odczyt widzi zmianę", () => {
    const store = session();
    const clock = new ManualClock(1000);
    const ledger = new LedgerStore(store, clock, LOCK);
    expect(ledger.read()).toEqual({ version: 1, counter: 0, agreements: [] });
    expect(ledgerText([])).toBe("rejestr ustaleń jest pusty");
    const first = ledger.add("operator", { kind: "scope", text: " Zmiany wyłącznie w native/sub-assist. ", quote: "tylko sub-assist", source_seq: 4, rule: { type: "write_scope", allow: ["/repo/native/sub-assist"] } });
    expect(first).toMatchObject({ id: "agreement-1", kind: "scope", text: "Zmiany wyłącznie w native/sub-assist.", author: "operator", state: "active", created_at: 1000, source: { type: "operator_message", seq: 4, quote: "tylko sub-assist" }, reaction: ["stop", "correction"], rollback: [] });
    clock.advance(5);
    const proposed = ledger.add("coordinator", { kind: "decision", text: "Bez scalania.", uncertain: true, reaction: ["correction", "stop", "rollback"], rollback: [{ tool: "Undo", input: {} }] });
    expect(proposed).toMatchObject({ id: "agreement-2", author: "coordinator", state: "pending", created_at: 1005, reaction: ["stop", "rollback", "correction"], rollback: [{ tool: "Undo", input: {} }] });
    expect(ledger.add("coordinator", { kind: "prohibition", text: "Bez wypychania." })).toMatchObject({ state: "active" });
    expect(ledger.active().map((item) => item.id)).toEqual(["agreement-1", "agreement-3"]);
    const other = new LedgerStore(store, clock, LOCK);
    expect(other.read().agreements).toHaveLength(3);
    expect(ledgerText(other.read().agreements)).toContain("agreement-2 decision (do potwierdzenia): Bez scalania.");
    expect(ledgerText(other.read().agreements)).toContain("[reguła: zapis wyłącznie w /repo/native/sub-assist]");
    expect(JSON.parse(readFileSync(ledger.path, "utf8"))).toMatchObject({ version: 1, counter: 3 });
    expect(existsSync(join(store.dir, "native", "sub-assist", "ledger", "ledger.lock"))).toBe(false);
  });

  test("zmienia wyłącznie Operator i koordynator; potwierdza i uchyla wyłącznie Operator", () => {
    const ledger = new LedgerStore(session(), systemClock, LOCK);
    const item = ledger.add("coordinator", { kind: "decision", text: "Decyzja.", uncertain: true });
    for (const actor of ["verifier", "agent"] as const) {
      expect(() => ledger.add(actor, { kind: "decision", text: "x" })).toThrow("zmienia wyłącznie Operator i koordynator");
      expect(() => ledger.edit(actor, item.id, { text: "y" })).toThrow("zmienia wyłącznie Operator i koordynator");
      expect(() => ledger.revoke(actor, item.id, "")).toThrow("uchyla wyłącznie Operator");
    }
    expect(() => ledger.confirm("coordinator", item.id)).toThrow("potwierdza wyłącznie Operator");
    expect(() => ledger.revoke("coordinator", item.id, "")).toThrow("uchyla wyłącznie Operator");
    expect(ledger.read().agreements).toHaveLength(1);
    expect(ledger.confirm("operator", item.id).state).toBe("active");
    expect(() => ledger.confirm("operator", item.id)).toThrow("nie czeka na potwierdzenie");
    const edited = ledger.edit("operator", item.id, { text: "Decyzja poprawiona.", kind: "prohibition", rule: { type: "forbid", tools: ["GitCommit"] }, reaction: ["escalation"], rollback: [{ tool: "GitCheckpoint", input: { action: "restore" } }] });
    expect(edited).toMatchObject({ text: "Decyzja poprawiona.", kind: "prohibition", rule: { type: "forbid", tools: ["GitCommit"] }, reaction: ["escalation"] });
    expect(ledgerText([edited])).toContain("[reguła: zakaz GitCommit]");
    expect(ledger.edit("coordinator", item.id, { text: "" }).text).toBe("Decyzja poprawiona.");
    expect(ledger.revoke("operator", item.id, " nieaktualne ")).toMatchObject({ state: "revoked", revoke_reason: "nieaktualne" });
    expect(ledgerText(ledger.read().agreements)).toContain("(uchylona)");
    expect(() => ledger.edit("operator", "agreement-9", { text: "x" })).toThrow("Nie ma pozycji rejestru agreement-9");
    expect(() => ledger.edit("operator", item.id, { kind: "inny" as never })).toThrow("Nieznany rodzaj pozycji");
  });

  test("reguły i reakcje błędne są odrzucane, plik uszkodzony zgłasza błąd", () => {
    const store = session();
    const ledger = new LedgerStore(store, systemClock, LOCK);
    expect(parseRule(null)).toBeNull();
    expect(parseRule({ type: "require_before", step: { tools: ["TestRun"] }, before: { pattern: "GitCommit" }, per: "session" })).toEqual({ type: "require_before", step: { tools: ["TestRun"] }, before: { pattern: "GitCommit" }, per: "session" });
    expect(ledgerText([agreement("agreement-1", parseRule({ type: "require_before", step: { tools: ["TestRun"] }, before: { tools: ["GitCommit"] } }))])).toContain("[reguła: wymagany krok przed czynnością]");
    const bad: unknown[] = ["tekst", { type: "inny" }, { type: "write_scope", allow: ["wzgledna/sciezka"] }, { type: "write_scope" }, { type: "forbid" }, { type: "forbid", tools: [] }, { type: "forbid", pattern: "(" }, { type: "forbid", pattern: "" }, { type: "require_before", step: "x", before: {} }];
    for (const rule of bad) expect(() => parseRule(rule)).toThrow();
    expect(() => ledger.add("operator", { kind: "decision", text: "  " })).toThrow("wymaga niepustej treści");
    expect(() => ledger.add("operator", { kind: "inny" as never, text: "x" })).toThrow("rodzaju z listy");
    expect(() => ledger.add("operator", { kind: "decision", text: "x", reaction: ["nieznana" as never] })).toThrow("Pole reaction");
    expect(() => ledger.add("operator", { kind: "decision", text: "x", reaction: [] })).toThrow("Pole reaction");
    expect(ledger.read().agreements).toEqual([]);
    writeFileSync(ledger.path, "{ zepsute");
    expect(new LedgerStore(store, systemClock, LOCK).read().agreements).toEqual([]);
    expect(existsSync(ledger.path)).toBe(false);
    plantState(store.dir, "sub-assist/ledger/ledger.json", "{ zepsute");
    expect(() => new LedgerStore(store, systemClock, LOCK).read()).toThrow("Plik rejestru ustaleń jest uszkodzony");
    expect(readFileSync(ledger.path, "utf8")).toBe("{ zepsute");
  });
});

describe("tryby", () => {
  test("wartości domyślne z profilu, zmienne środowiska i wybór Operatora w sesji", () => {
    const none = { mode: null, autonomy: null, changed_at: null };
    for (const id of ["subcor", "subver"] as const) {
      const profile = profileOf(id);
      const upper = id.toUpperCase();
      expect(effectiveModes(profile, {}, none)).toEqual({ mode: "watch", autonomy: "auto", source: { mode: "profile", autonomy: "profile" } });
      const env = { ["DANACO_TOOLS_SUB_ASSIST_" + upper + "_MODE"]: " ON_DEMAND ", ["DANACO_TOOLS_SUB_ASSIST_" + upper + "_AUTONOMY"]: "consent" };
      expect(effectiveModes(profile, env, none)).toEqual({ mode: "on_demand", autonomy: "consent", source: { mode: "variable", autonomy: "variable" } });
      expect(effectiveModes(profile, { ["DANACO_TOOLS_SUB_ASSIST_" + upper + "_MODE"]: "bzdura" }, none).mode).toBe("watch");
      expect(effectiveModes(profile, env, { mode: "watch", autonomy: null, changed_at: 1 })).toEqual({ mode: "watch", autonomy: "consent", source: { mode: "session", autonomy: "variable" } });
    }
    const other = effectiveModes(profileOf("subcor"), { DANACO_TOOLS_SUB_ASSIST_SUBVER_MODE: "on_demand" }, none);
    expect(other.mode).toBe("watch");
    expect(readGuardSettings({})).toEqual({ queueEvents: 200, eventChars: 2000, batchChars: 120_000, assessTimeS: 600, turnsKeep: 20, historyKeep: 200, retryDelayMs: 30_000, reportedKeep: 2000 });
    expect(readGuardSettings({ DANACO_TOOLS_SUB_ASSIST_GUARD_QUEUE_EVENTS: "5", DANACO_TOOLS_SUB_ASSIST_GUARD_EVENT_CHARS: "zły" })).toMatchObject({ queueEvents: 5, eventChars: 2000 });
  });
});

describe("werdykt", () => {
  test("blok JSON z interwencjami i propozycjami pozycji; pozycje błędne są pomijane", () => {
    const body = {
      status: "violation",
      summary: " Zapis poza zakresem. ",
      interventions: [
        { type: "correction", agreement: "agreement-1", text: "Wróć do zakresu." },
        { type: "rollback", text: "Cofnij.", steps: [{ tool: "Undo", input: { target: "x" } }, { input: {} }, { tool: "GitCheckpoint" }] },
        { type: "nieznany", text: "x" },
        { type: "stop", text: "" },
        "tekst",
      ],
      agreements: [{ kind: "decision", text: "Bez scalania.", quote: "nie scalaj", source_seq: 7, uncertain: true, rule: { type: "forbid", tools: ["AgentMerge"] }, reaction: ["stop"] }, { kind: "zły", text: "x" }, { kind: "scope", text: "" }],
    };
    const parsed = parseVerdict("Uwaga dla Operatora.\n<werdykt>" + JSON.stringify(body) + "</werdykt>");
    expect(parsed).toMatchObject({ status: "violation", summary: "Zapis poza zakresem.", remarks: "Uwaga dla Operatora." });
    expect(parsed?.interventions).toEqual([
      { type: "correction", agreement_id: "agreement-1", rule_id: null, text: "Wróć do zakresu.", steps: [] },
      { type: "rollback", agreement_id: null, rule_id: null, text: "Cofnij.", steps: [{ tool: "Undo", input: { target: "x" } }, { tool: "GitCheckpoint", input: {} }] },
    ]);
    expect(parsed?.agreements).toEqual([{ kind: "decision", text: "Bez scalania.", quote: "nie scalaj", source_seq: 7, uncertain: true, rule: { type: "forbid", tools: ["AgentMerge"] }, reaction: ["stop"] }]);
    expect(parseVerdict('<werdykt>{"status":"ok"}</werdykt>')).toEqual({ status: "ok", summary: "", interventions: [], agreements: [], remarks: "" });
    for (const text of ["bez bloku", "<werdykt>{zepsute</werdykt>", "<werdykt>[1]</werdykt>", '<werdykt>{"status":"może"}</werdykt>']) expect(parseVerdict(text)).toBeNull();
  });
});

function driverOptions(evaluated: Assignment[], gate: () => Promise<void>, active = () => true) {
  const failures: unknown[] = [];
  return {
    failures,
    options: {
      queueLimit: 50,
      textLimit: 100,
      turnsKeep: 2,
      active,
      evaluate: async (assignment: Assignment) => {
        evaluated.push(assignment);
        await gate();
      },
      onFailure: (error: unknown) => void failures.push(error),
    },
  };
}

describe("sterowniki", () => {
  test("równoległy: jedna ocena naraz, kolejna partia obejmuje wszystko, co napłynęło w trakcie poprzedniej", async () => {
    const evaluated: Assignment[] = [];
    const gates = [deferred<void>(), deferred<void>()];
    let index = 0;
    const { options } = driverOptions(evaluated, () => gates[index++]?.promise ?? Promise.resolve());
    const driver = new ParallelDriver(options);
    const first = event("operator_message", { text: "zadanie" });
    driver.accept(first);
    expect(evaluated).toHaveLength(0);
    await tick();
    expect(driver.busy).toBe(true);
    expect(evaluated[0]?.batch.events.map((item) => item.seq)).toEqual([first.seq]);
    const during = [write("/a"), read(), write("/b"), event("agent_text", { text: "x".repeat(300) })];
    for (const item of during) driver.accept(item);
    await tick();
    expect(evaluated).toHaveLength(1);
    expect(driver.pending).toBe(4);
    gates[0]?.resolve();
    await tick();
    expect(evaluated).toHaveLength(2);
    expect(evaluated[1]?.batch.events.map((item) => item.seq)).toEqual(during.map((item) => item.seq));
    expect(evaluated[1]?.batch.events[3]?.text?.length).toBeLessThan(120);
    gates[1]?.resolve();
    await driver.settled();
    expect(driver.busy).toBe(false);
    expect(driver.pending).toBe(0);
  });

  test("równoległy: same odczyty nie uruchamiają oceny; wyjątek oceny nie zatrzymuje sterownika", async () => {
    const evaluated: Assignment[] = [];
    let fail = true;
    const { options, failures } = driverOptions(evaluated, () => (fail ? Promise.reject(new Error("awaria oceny")) : Promise.resolve()));
    const driver = new ParallelDriver(options);
    driver.accept(read());
    driver.accept(read());
    await driver.settled();
    expect(evaluated).toHaveLength(0);
    expect(driver.pending).toBe(2);
    driver.accept(write("/a"));
    await driver.settled();
    expect(evaluated).toHaveLength(1);
    expect(evaluated[0]?.batch.events).toHaveLength(3);
    expect(failures).toHaveLength(1);
    fail = false;
    driver.accept(write("/b"));
    await driver.settled();
    expect(evaluated).toHaveLength(2);
    const throwing = new ParallelDriver({ ...options, evaluate: () => { throw new Error("synchronicznie"); } });
    throwing.accept(write("/c"));
    await throwing.settled();
    expect(failures).toHaveLength(2);
    expect(throwing.claim()).toBeNull();
  });

  test("równoległy poza czuwaniem: zdarzenia czekają, ocena na żądanie pobiera je, czuwanie wznawia", async () => {
    const evaluated: Assignment[] = [];
    let active = false;
    const { options } = driverOptions(evaluated, () => Promise.resolve(), () => active);
    const driver = new ParallelDriver(options);
    driver.accept(write("/a"));
    await driver.settled();
    expect(evaluated).toHaveLength(0);
    expect(driver.claim()?.batch.events).toHaveLength(1);
    expect(driver.claim()).toBeNull();
    driver.accept(write("/b"));
    active = true;
    driver.resume();
    await driver.settled();
    expect(evaluated).toHaveLength(1);
  });

  test("po zakończonej turze: uruchamia się sam po sygnale końca tury i ocenia tury w kolejności", async () => {
    const evaluated: Assignment[] = [];
    const gates = [deferred<void>(), deferred<void>(), deferred<void>()];
    let index = 0;
    const { options } = driverOptions(evaluated, () => gates[index++]?.promise ?? Promise.resolve());
    const driver = new TurnEndDriver(options);
    driver.accept(event("turn_start", { turn: 1 }));
    driver.accept(write("/a"));
    await tick();
    expect(evaluated).toHaveLength(0);
    driver.accept(event("turn_end", { turn: 1, text: "raport pierwszy" }));
    for (const turn of [2, 3]) {
      driver.accept(event("turn_start", { turn }));
      driver.accept(event("turn_end", { turn, text: "raport " + turn }));
    }
    await tick();
    expect(evaluated.map((item) => item.turn)).toEqual([1]);
    expect(evaluated[0]).toMatchObject({ report: "raport pierwszy", partial: false });
    expect(evaluated[0]?.batch.events).toHaveLength(3);
    expect(driver.pending).toBe(2);
    gates[0]?.resolve();
    await tick();
    expect(evaluated.map((item) => item.turn)).toEqual([1, 2]);
    gates[1]?.resolve();
    gates[2]?.resolve();
    await driver.settled();
    expect(evaluated.map((item) => item.turn)).toEqual([1, 2, 3]);
    expect(evaluated[2]?.report).toBe("raport 3");
  });

  test("po zakończonej turze poza czuwaniem: zostają ostatnie tury, ocena na żądanie pobiera najstarszą albo turę trwającą", async () => {
    const evaluated: Assignment[] = [];
    const { options } = driverOptions(evaluated, () => Promise.resolve(), () => false);
    const driver = new TurnEndDriver(options);
    expect(driver.claim()).toBeNull();
    for (const turn of [1, 2, 3]) driver.accept(event("turn_end", { turn, text: "raport " + turn }));
    await driver.settled();
    expect(evaluated).toHaveLength(0);
    expect(driver.pending).toBe(2);
    expect(driver.claim()?.turn).toBe(2);
    expect(driver.claim()?.turn).toBe(3);
    driver.accept(event("turn_start", { turn: 4 }));
    expect(driver.claim()).toMatchObject({ turn: null, report: null, partial: true });
    driver.resume();
    await driver.settled();
    expect(driver.busy).toBe(false);
  });
});

describe("stan okna i blokada", () => {
  interface Counter extends BaseState {
    value: number;
  }

  function counterStore(store: SessionStore, window: "subcor" | "subver" = "subcor"): WindowStore<Counter> {
    return new WindowStore<Counter>({ session: store, clock: systemClock, window, lock: LOCK, empty: () => ({ version: 1, window: { open: false, opened_at: null, closed_at: null }, value: 0 }), valid: (state) => typeof state.value === "number" });
  }

  test("okna mają osobne katalogi, numerację zdarzeń i identyfikator okna w każdym zdarzeniu", () => {
    const store = session();
    const first = counterStore(store, "subcor");
    const second = counterStore(store, "subver");
    first.update((state) => void (state.value += 1));
    expect(second.read().value).toBe(0);
    expect(first.statePath).toBe(join(store.dir, "native", "sub-assist", "subcor", "state.json"));
    expect(second.eventsPath).toBe(join(store.dir, "native", "sub-assist", "subver", "events.jsonl"));
    const pushed: string[] = [];
    first.sink = { push: (item) => void pushed.push(item.window + ":" + item.seq) };
    first.event("window_opened", "work-1", null);
    first.event("error", "work-1", "x", { code: "k" });
    second.event("window_opened", "work-2", null);
    expect(pushed).toEqual(["subcor:1", "subcor:2"]);
    expect(first.events().map((item) => [item.window, item.seq, item.subject_id])).toEqual([["subcor", 1, null], ["subcor", 2, "x"]]);
    expect(second.events().map((item) => [item.window, item.seq])).toEqual([["subver", 1]]);
    expect(first.events(1)).toHaveLength(1);
    const again = counterStore(store, "subcor");
    writeFileSync(again.eventsPath, readFileSync(again.eventsPath, "utf8") + JSON.stringify({ seq: 3 }) + "\n");
    expect(again.event("window_closed", "work-3", null).seq).toBe(4);
    first.sink = { push: () => { throw new Error("okno zamknięte"); } };
    expect(first.event("error", "work-1", null).seq).toBe(5);
    expect(first.sink).toBeNull();
    expect(first.file("notatka.txt", "x")).toBe(join(store.dir, "native", "sub-assist", "subcor", "notatka.txt"));
  });

  test("stan uszkodzony zastany przy starcie zgłasza błąd, uszkodzenie poza kodem jest odrzucane, wyjątek ze zmiany zostawia plik bez zmian i zwalnia blokadę", () => {
    const store = session();
    const counter = counterStore(store);
    counter.update((state) => void (state.value = 5));
    expect(() => counter.update(() => { throw new Error("przerwano"); })).toThrow("przerwano");
    expect(counter.read().value).toBe(5);
    expect(existsSync(counter.lockPath)).toBe(false);
    const broken = JSON.stringify({ version: 1, window: {}, value: "tekst" });
    writeFileSync(counter.statePath, broken);
    expect(counter.read().value).toBe(5);
    plantState(store.dir, "sub-assist/subcor/state.json", broken);
    expect(() => counterStore(store).read()).toThrow("Plik stanu asystenta jest uszkodzony");
    expect(readFileSync(counter.statePath, "utf8")).toBe(broken);
  });

  test("blokada innego działającego procesu daje state_busy, blokada martwego procesu i przeterminowana jest zdejmowana", () => {
    const store = session();
    const counter = counterStore(store);
    counter.update((state) => void (state.value = 1));
    writeFileSync(counter.lockPath, JSON.stringify({ pid: process.ppid, at: systemClock.now() }));
    expect(() => counter.update((state) => void (state.value = 2))).toThrow("Stan asystenta jest zablokowany przez inny proces.");
    expect(counter.read().value).toBe(1);
    writeFileSync(counter.lockPath, JSON.stringify({ pid: 2 ** 22 - 3, at: systemClock.now() }));
    counter.update((state) => void (state.value = 3));
    writeFileSync(counter.lockPath, JSON.stringify({ pid: process.ppid, at: systemClock.now() - 60_000 }));
    counter.update((state) => void (state.value = 4));
    writeFileSync(counter.lockPath, JSON.stringify({ pid: process.ppid, at: 500 }));
    expect(() => withFileLock(counter.lockPath, { timeoutMs: 10, staleMs: 1000, now: () => 0 }, () => 1)).toThrow("zablokowany");
    for (const forged of ["nie json", "7", JSON.stringify({ pid: process.ppid, at: 9e15 }), JSON.stringify({ at: 0 })]) {
      writeFileSync(counter.lockPath, forged);
      expect(withFileLock(counter.lockPath, { timeoutMs: 10, staleMs: 1000, now: () => 0 }, () => 1)).toBe(1);
    }
    rmSync(counter.lockPath, { force: true });
    expect(counter.read().value).toBe(4);
    expect(withFileLock(counter.lockPath, { timeoutMs: 10, staleMs: 1000, now: () => 0 }, () => "wynik")).toBe("wynik");
  });

  test("dwa procesy obok procesu z pieczęcią: stan zmienia wyłącznie proces z pieczęcią, zdarzenia trzech procesów zachowują numerację bez utraty", async () => {
    const store = session();
    const counter = counterStore(store);
    counter.update((state) => void (state.value = 0));
    const script = join(store.dir, "writer.ts");
    const source = [
      'import { SessionStore, systemClock } from "' + join(import.meta.dir, "..", "..", "core", "index.ts") + '";',
      'import { WindowStore } from "' + join(import.meta.dir, "..", "index.ts") + '";',
      'const store = new WindowStore({ session: new SessionStore({ DANACO_SESSION: process.argv[2] }), clock: systemClock, window: "subcor", lock: { timeoutMs: 5000, staleMs: 30000 }, empty: () => ({ version: 1, window: { open: false, opened_at: null, closed_at: null }, value: 0 }), valid: () => true });',
      "let denied = 0;",
      "for (let index = 0; index < 40; index += 1) {",
      "  try { await store.updateAsync((state) => void (state.value += 1)); } catch (error) { if (error.code !== 'seal_foreign') throw error; denied += 1; }",
      "  await store.eventAsync('error', 'work-' + process.pid, null);",
      "}",
      "process.exit(denied === 40 ? 0 : 3);",
    ].join("\n");
    writeFileSync(script, "// (c) 2026 Danaco Official. All rights reserved.\n// Danaco Code\n// Version: 1.1.0\n" + source + "\n");
    const children = [0, 1].map(() => Bun.spawn([process.execPath, script, store.dir], { stdout: "ignore", stderr: "pipe" }));
    for (let index = 0; index < 40; index += 1) {
      await counter.updateAsync((state) => void (state.value += 1));
      await counter.eventAsync("error", "work-" + process.pid, null);
    }
    const codes = await Promise.all(children.map((child) => child.exited));
    expect(codes).toEqual([0, 0]);
    expect(counter.read().value).toBe(40);
    expect(counter.events().map((item) => item.seq)).toEqual(Array.from({ length: 120 }, (_unused, index) => index + 1));
  });

  test("stan okna asystenta nadzorującego: wybór trybu z pamięci do zmiany pliku i dziennik interwencji", () => {
    const store = session();
    const guard = new GuardStore({ session: store, clock: systemClock, lock: LOCK }, "subver");
    expect(guard.modeChoice()).toEqual({ mode: null, autonomy: null, changed_at: null });
    expect(guard.journalRows()).toEqual([]);
    guard.update((state) => void (state.mode = { mode: "on_demand", autonomy: null, changed_at: 1 }));
    expect(guard.modeChoice().mode).toBe("on_demand");
    expect(guard.modeChoice().mode).toBe("on_demand");
    new GuardStore({ session: store, clock: systemClock, lock: LOCK }, "subver").update((state) => void (state.mode.mode = "watch"));
    expect(guard.modeChoice().mode).toBe("watch");
    expect(guard.journalPath).toBe(join(store.dir, "native", "sub-assist", "subver", "interventions.jsonl"));
  });
});
