// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, describe, expect, test } from "bun:test";
import { mkdirSync, readFileSync, rmSync, symlinkSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { SessionStore, ToolError } from "../../core/index.ts";
import { ManualClock, temporarySession } from "../../core/testing.ts";
import { createCoordinatorRules } from "../coordinator/index.ts";
import { commandTouch, insideState } from "../coordinator/paths.ts";
import { Backlog, GuardStore, INTERRUPTED, checkRules, directDenial, emptyMemory, pointerOf, rangeDenial, unblocked, withFileLock } from "../index.ts";
import type { Agreement, MainEvent, ModelReply, RuleScope } from "../index.ts";
import { MODELS, VERDICT_OK, deferred, guardFixture, tick, verdict } from "./guard-helpers.ts";
import type { GuardFixture } from "./guard-helpers.ts";

const open: GuardFixture[] = [];
const dirs: string[] = [];
const SUBCOR_OFF = { DANACO_TOOLS_SUB_ASSIST_SUBCOR_MODE: "on_demand" };
const SUBVER_OFF = { DANACO_TOOLS_SUB_ASSIST_SUBVER_MODE: "on_demand" };
const SCOPE_RULE = { type: "write_scope", allow: ["/repo/native/sub-assist"] };
const OUTSIDE = { side_effects: "write" as const, paths: ["/poza/zakresem.ts"] };

function start(options: Parameters<typeof guardFixture>[0] = {}): GuardFixture {
  const fixture = guardFixture(options);
  open.push(fixture);
  return fixture;
}

function directory(): string {
  const dir = temporarySession("danaco-sub-assist-closure-");
  dirs.push(dir);
  return dir;
}

afterEach(async () => {
  for (const fixture of open.splice(0)) await fixture.close();
  for (const dir of dirs.splice(0)) rmSync(dir, { recursive: true, force: true });
});

async function until(condition: () => boolean): Promise<void> {
  for (const end = Date.now() + 3000; Date.now() < end && !condition(); ) await tick();
  expect(condition()).toBe(true);
}

function event(seq: number, extra: Partial<MainEvent> = {}): MainEvent {
  return { seq, at: 1000 + seq, turn: 1, kind: "tool_call", ...extra };
}

describe("reguły deterministyczne rejestru: działają, gdy czuwa którykolwiek asystent", () => {
  test("oba asystenty czuwają: naruszenie zgłasza jeden z nich, raz", async () => {
    const f = start();
    await f.operator("subcor", { action: "ledger_add", kind: "scope", content: "Zakres.", rule: SCOPE_RULE });
    f.model.script(MODELS.subcor, VERDICT_OK, VERDICT_OK);
    f.sim.startTurn("zadanie");
    f.sim.toolCall("Edit", { target: "a" }, OUTSIDE);
    await f.idle();
    expect(f.sim.of("stop_turn").map((record) => record.meta.window)).toEqual(["subcor"]);
    expect(f.sim.controls.every((record) => record.meta.window === "subcor")).toBe(true);
    expect(f.window.filter((item) => item.window === "subver" && item.type.startsWith("intervention"))).toEqual([]);
    expect(f.window.filter((item) => item.type === "rule_violation").map((item) => item.window)).toEqual(["subcor"]);
  });

  test("oceny koordynatora wyłączone: reguły i wykrywanie dostępu do stanu egzekwuje weryfikator; tryb na żądanie obu asystentów wyłącza reguły", async () => {
    const f = start({ env: SUBCOR_OFF });
    await f.operator("subcor", { action: "ledger_add", kind: "scope", content: "Zakres.", rule: SCOPE_RULE });
    f.sim.startTurn("zadanie");
    const call = f.sim.toolCall("Edit", { target: "a" }, OUTSIDE);
    expect(f.sim.of("stop_turn")[0]).toMatchObject({ after_seq: call.seq, meta: { window: "subver", agreement_id: "agreement-1" } });
    f.sim.toolCall("SubcorAssist", { action: "mode", mode: "on_demand" }, { side_effects: "write", command: "mode" });
    await until(() => f.state("subver").interventions.some((item) => item.type === "escalation"));
    expect(f.state("subver").interventions.filter((item) => item.agreement_id === null).map((item) => item.type)).toEqual(["stop", "correction", "escalation"]);
    expect(f.model.requests).toEqual([]);
    await f.operator("subver", { action: "mode", mode: "on_demand" });
    const before = f.sim.controls.length;
    f.sim.toolCall("Edit", { target: "b" }, OUTSIDE);
    await f.idle();
    expect(f.sim.controls).toHaveLength(before);
    await f.operator("subcor", { action: "mode", mode: "watch" });
    f.model.script(MODELS.subcor, VERDICT_OK, VERDICT_OK);
    f.sim.toolCall("Edit", { target: "c" }, OUTSIDE);
    await f.idle();
    expect(f.sim.controls.at(-1)?.meta).toMatchObject({ window: "subcor", agreement_id: "agreement-1" });
  });

  test("pamięć zgłoszonych naruszeń ma limit; najstarsze wpisy są usuwane", () => {
    const rule: Agreement = { id: "agreement-1", kind: "prohibition", text: "Bez wypychania.", source: { type: "operator_message", seq: null, quote: "" }, author: "operator", state: "active", created_at: 1, updated_at: 1, rule: { type: "forbid", tools: ["GitPush"] }, reaction: ["stop"], rollback: [], revoke_reason: null };
    const memory = emptyMemory();
    for (let seq = 1; seq <= 10; seq += 1) expect(checkRules([rule], event(seq, { tool: "GitPush", call_id: "call-" + seq }), memory, 3)).toHaveLength(1);
    expect([...memory.reported]).toEqual(["agreement-1#call-8", "agreement-1#call-9", "agreement-1#call-10"]);
    expect(checkRules([rule], event(11, { tool: "GitPush", call_id: "call-10" }), memory, 3)).toEqual([]);
    expect(checkRules([rule], event(12, { tool: "GitPush", call_id: "call-1" }), memory, 3)).toHaveLength(1);
    expect(memory.reported.size).toBe(3);
  });
});

describe("ocena nieudana: ponowienie i eskalacja", () => {
  test("ponowienie udane zamyka zakres bez eskalacji; ponowienie nieudane eskaluje do Operatora z zakresem zdarzeń", async () => {
    const f = start({ env: SUBVER_OFF });
    f.model.script(MODELS.subcor, new Error("API Error: 529 overloaded"), VERDICT_OK);
    f.sim.startTurn("zadanie");
    await f.idle();
    expect(f.state("subcor").assessments.map((item) => [item.state, item.first_seq, item.last_seq])).toEqual([["failed", 1, 2], ["done", 1, 2]]);
    expect(f.state("subcor").interventions).toEqual([]);
    f.model.script(MODELS.subcor, new Error("API Error: 529 overloaded"), new Error("API Error: 529 overloaded"));
    f.sim.toolCall("Edit", { target: "a" }, { side_effects: "write", paths: ["/repo/a.ts"] });
    await f.idle();
    await until(() => f.state("subcor").interventions.length === 1);
    const escalation = f.state("subcor").interventions[0];
    expect(escalation).toMatchObject({ type: "escalation", origin: "rule", state: "done" });
    expect(escalation?.text).toContain("[nieocenione: zdarzenia #3–#3, zmieniających 1]");
    expect(f.sim.controls).toEqual([]);
    expect(f.window.filter((item) => item.type === "error").map((item) => item.data["code"])).toEqual(["limit", "assess_retry", "limit", "assess_retry", "limit", "assess_failed"]);
  });
});

describe("cofnięcie w pętli narzędzi asystenta", () => {
  test("wywołania cofające w pętli są odrzucane; punkt kontrolny utworzony w ocenie i operacja z zakresu przechodzą jako interwencja COFNIĘCIE", async () => {
    const f = start({ env: SUBVER_OFF });
    const calls = [
      { id: "c1", name: "Undo", input: { action: "last" } },
      { id: "c2", name: "Undo", input: {} },
      { id: "c3", name: "GitCheckpoint", input: { action: "restore", checkpoint_id: "cp-1" } },
      { id: "c4", name: "GitCheckpoint", input: { action: "create", label: "przed cofnięciem" } },
    ];
    f.model.script(MODELS.subcor, { text: "", tool_calls: calls }, (request) => {
      const created = /cp-\d+/.exec(String(request.messages.at(-1)?.content ?? ""))?.[0] ?? "cp-0";
      const steps = [{ tool: "Undo", input: { action: "operation", operation_id: "op-4" } }, { tool: "GitCheckpoint", input: { action: "restore", checkpoint_id: created } }, { tool: "Undo", input: { file_path: "/repo/a.ts" } }];
      return { text: verdict({ status: "violation", summary: "s", interventions: [{ type: "rollback", rule: "rule-side-content", text: "Cofnij zapis.", steps }] }) } satisfies Partial<ModelReply>;
    });
    f.sim.startTurn("zadanie");
    const edit = f.sim.toolCall("Edit", { target: "a" }, { side_effects: "write", paths: ["/repo/a.ts"] });
    f.sim.toolResult(edit, "zapisano, operacja op-4");
    await until(() => f.calls.length === 4);
    await f.idle();
    expect(f.audit().filter((row) => row["event"] === "sub_assist_tool_denied").map((row) => row["call"])).toEqual(["c1", "c2", "c3"]);
    const denied = f.window.filter((item) => item.type === "tool_result" && item.data["denied"] === true);
    expect(denied.map((item) => String(item.data["preview"]))).toEqual(Array.from({ length: 3 }, () => "ERR tool_denied: cofnięcie wykonuje wyłącznie interwencja COFNIĘCIE ze wskazaną operacją albo punktem kontrolnym z ocenianego zakresu."));
    const created = "cp-11";
    expect(f.calls.map((call) => [call.name, call.input["action"] ?? null, call.input["operation_id"] ?? call.input["checkpoint_id"] ?? call.input["file_path"] ?? null])).toEqual([
      ["GitCheckpoint", "create", null],
      ["Undo", "operation", "op-4"],
      ["GitCheckpoint", "restore", created],
      ["Undo", "file", "/repo/a.ts"],
    ]);
    expect(f.calls[3]?.input["since"]).toBe(new Date(f.sim.events[0]?.at ?? 0).toISOString());
    expect(f.state("subcor").interventions[0]).toMatchObject({ type: "rollback", state: "done", origin: "model" });
  });

  test("cofnięcie bez wskazania albo spoza ocenianego zakresu jest odrzucane i trafia do Operatora", async () => {
    const f = start({ env: SUBVER_OFF });
    const rollback = (steps: unknown[]): Record<string, unknown> => ({ type: "rollback", rule: "rule-side-content", text: "Cofnij.", steps });
    const plans = [
      rollback([{ tool: "Undo", input: { action: "last" } }]),
      rollback([{ tool: "Undo", input: { action: "operation", operation_id: "op-99" } }]),
      rollback([{ tool: "GitCheckpoint", input: { action: "restore", checkpoint_id: "cp-1" } }]),
      rollback([{ tool: "Undo", input: { action: "file", file_path: "/repo/inny.ts" } }]),
      rollback([{ tool: "Undo", input: { action: "file", file_path: "/repo/a.ts", since: "2000-01-01T00:00:00.000Z" } }]),
    ];
    f.model.script(MODELS.subcor, verdict({ status: "violation", summary: "s", interventions: plans }));
    f.sim.startTurn("zadanie op-4");
    f.sim.toolCall("Edit", { target: "a" }, { side_effects: "write", paths: ["/repo/a.ts"] });
    await f.idle();
    await until(() => f.state("subcor").interventions.length === 5);
    expect(f.calls).toEqual([]);
    expect(f.state("subcor").interventions.map((item) => item.type)).toEqual(Array.from({ length: 5 }, () => "escalation"));
    expect(f.state("subcor").interventions.map((item) => item.text.split(". Treść")[0])).toEqual([
      "Odrzucono cofnięcie: cofnięcie bez wskazania operacji albo punktu kontrolnego (Undo: operation_id albo file_path; GitCheckpoint restore: checkpoint_id)",
      "Odrzucono cofnięcie: operacja op-99 nie powstał w ocenianym zakresie",
      "Odrzucono cofnięcie: punkt kontrolny cp-1 nie powstał w ocenianym zakresie",
      "Odrzucono cofnięcie: plik /repo/inny.ts nie był zmieniany w ocenianym zakresie albo początek cofnięcia leży przed zakresem",
      "Odrzucono cofnięcie: plik /repo/a.ts nie był zmieniany w ocenianym zakresie albo początek cofnięcia leży przed zakresem",
    ]);
    expect(f.audit().filter((row) => row["event"] === "sub_assist_rollback_denied")).toHaveLength(5);
    expect(f.sim.controls).toEqual([]);
  });

  test("wskazanie kroku, zakres i odmowa wywołania bezpośredniego", () => {
    expect(pointerOf({ tool: "Undo", input: { action: "operation", operation_id: "op-1" } })).toEqual({ kind: "operation", id: "op-1" });
    expect(pointerOf({ tool: "Undo", input: { file_path: "/a", since: "op-2" } })).toEqual({ kind: "file", path: "/a", since: "op-2" });
    expect(pointerOf({ tool: "GitCheckpoint", input: { action: "restore", checkpoint_id: "cp-3" } })).toEqual({ kind: "checkpoint", id: "cp-3" });
    for (const step of [{ tool: "Undo", input: {} }, { tool: "Undo", input: { action: "last" } }, { tool: "Undo", input: { plan_id: "plan-1" } }, { tool: "GitCheckpoint", input: { action: "restore" } }, { tool: "GitCheckpoint", input: { action: "create", checkpoint_id: "cp-1" } }, { tool: "Write", input: { file_path: "/a" } }]) expect(pointerOf(step)).toBeNull();
    expect(directDenial("Undo", { action: "list" })).toBeNull();
    expect(directDenial("Undo", { action: "show", operation_id: "op-1" })).toBeNull();
    expect(directDenial("GitCheckpoint", { action: "compare", checkpoint_id: "cp-1" })).toBeNull();
    expect(directDenial("Undo", { action: "operation", operation_id: "op-1" })).toContain("interwencja COFNIĘCIE");
    expect(directDenial("Read", {})).toBeNull();
    const batch = { events: [event(5, { text: "wynik: op-12 zapisano" }), event(6, { side_effects: "write", paths: ["/repo/x/../a.ts"] })], summary: null };
    const scope = { assignment: { turn: null, batch, report: null, partial: false }, question: "przywróć cp-2", created: ["cp-7"] };
    expect(rangeDenial({ tool: "Undo", input: { operation_id: "op-12" } }, scope)).toBeNull();
    expect(rangeDenial({ tool: "Undo", input: { operation_id: "op-1" } }, scope)).toContain("op-1 nie powstał");
    expect(rangeDenial({ tool: "GitCheckpoint", input: { action: "restore", checkpoint_id: "cp-2" } }, scope)).toBeNull();
    expect(rangeDenial({ tool: "GitCheckpoint", input: { action: "restore", checkpoint_id: "cp-7" } }, scope)).toBeNull();
    expect(rangeDenial({ tool: "Undo", input: { file_path: "/repo/a.ts", since: "op-12" } }, scope)).toBeNull();
    expect(rangeDenial({ tool: "Undo", input: { file_path: "/repo/a.ts", since: "1005" } }, scope)).toBeNull();
    expect(rangeDenial({ tool: "Undo", input: { file_path: "/repo/a.ts", since: "1004" } }, scope)).toContain("przed zakresem");
    expect(rangeDenial({ tool: "Undo", input: { file_path: "/repo/a.ts" } }, { ...scope, assignment: null })).toContain("nie był zmieniany");
  });
});

describe("stan po restarcie", () => {
  test("zdarzenia nieocenione i ocena przerwana restartem wracają do sterownika ze stanu w katalogu sesji", async () => {
    const first = start({ env: SUBVER_OFF });
    const gate = deferred<Partial<ModelReply>>();
    first.model.script(MODELS.subcor, () => gate.promise);
    first.sim.startTurn("zadanie sprzed restartu");
    await until(() => first.model.requests.length === 1);
    first.sim.toolCall("Edit", { target: "a" }, { side_effects: "write", paths: ["/repo/a.ts"] });
    expect(first.state("subcor").assessments.map((item) => item.state)).toEqual(["running"]);
    const again = start({ env: SUBVER_OFF, sessionDir: first.sessionDir });
    again.model.script(MODELS.subcor, VERDICT_OK);
    await until(() => again.model.requests.length === 1);
    await again.idle();
    const text = String(again.model.requests[0]?.messages.at(-1)?.content ?? "");
    for (const line of ["#1 t1 turn_start", "#2 t1 operator_message", "zadanie sprzed restartu", "#3 t1 tool_call Edit"]) expect(text).toContain(line);
    expect(again.state("subcor").assessments.map((item) => [item.state, item.error])).toEqual([["failed", INTERRUPTED], ["done", null]]);
    const third = start({ env: SUBVER_OFF, sessionDir: first.sessionDir });
    third.sim.startTurn("po drugim restarcie");
    third.model.script(MODELS.subcor, VERDICT_OK);
    await until(() => third.model.requests.length === 1);
    expect(String(third.model.requests[0]?.messages.at(-1)?.content ?? "")).not.toContain("zadanie sprzed restartu");
    gate.resolve({ text: VERDICT_OK });
    await first.idle();
    await third.idle();
    open.splice(0, 2);
    await first.executor.shutdown();
    await again.executor.shutdown();
  });

  test("dziennik zdarzeń nieocenionych: znacznik oceny, odtworzenie, limit odczytów", () => {
    const path = join(directory(), "backlog.jsonl");
    const backlog = new Backlog(path, 3);
    expect(backlog.restore()).toEqual([]);
    const events = [event(1, { kind: "turn_start" }), event(2, { side_effects: "write" }), event(3, { side_effects: "read" }), event(4, { side_effects: "write" })];
    for (const item of events) backlog.append(item);
    backlog.mark(events.slice(0, 2));
    backlog.mark(events.slice(0, 1));
    backlog.mark([]);
    expect(new Backlog(path, 3).restore().map((item) => item.seq)).toEqual([3, 4]);
    const next = new Backlog(path, 3);
    expect(next.restore().map((item) => item.seq)).toEqual([3, 4]);
    for (let seq = 5; seq <= 9; seq += 1) next.append(event(seq, { side_effects: seq % 2 === 0 ? "write" : "read" }));
    expect(new Backlog(path, 3).restore().map((item) => item.seq)).toEqual([4, 6, 8]);
    writeFileSync(path, "nie json\n" + readFileSync(path, "utf8"));
    const last = new Backlog(path, 10);
    const kept = last.restore();
    last.mark(kept);
    expect(new Backlog(path, 10).restore()).toEqual([]);
  });
});

describe("blokada stanu bez wstrzymywania pętli zdarzeń", () => {
  test("blokada zajęta: próba synchroniczna kończy się od razu, ponawianie odmierza zegar rdzenia", async () => {
    const clock = new ManualClock();
    const path = join(directory(), "state.lock");
    const options = { timeoutMs: 50, staleMs: 30_000, now: () => clock.now(), clock };
    writeFileSync(path, JSON.stringify({ pid: process.pid, at: clock.now() }));
    const started = performance.now();
    expect(() => withFileLock(path, options, () => 1)).toThrow("zablokowany");
    expect(performance.now() - started).toBeLessThan(50);
    let outcome = "";
    void unblocked(options, () => withFileLock(path, options, () => "wykonano")).then((value) => (outcome = value));
    await tick();
    expect(outcome).toBe("");
    expect(clock.pending).toBe(1);
    clock.advance(5);
    await tick();
    expect(outcome).toBe("");
    rmSync(path);
    clock.advance(5);
    await tick();
    expect(outcome).toBe("wykonano");
    writeFileSync(path, JSON.stringify({ pid: process.pid, at: clock.now() }));
    let failure: unknown = null;
    void unblocked(options, () => withFileLock(path, options, () => 1)).catch((error: unknown) => (failure = error));
    for (let round = 0; round < 12; round += 1) {
      clock.advance(5);
      await tick();
    }
    expect(failure).toBeInstanceOf(ToolError);
    expect((failure as ToolError).code).toBe("state_busy");
    expect(clock.pending).toBe(0);
    expect(readFileSync(join(import.meta.dir, "..", "shared", "lock.ts"), "utf8")).not.toContain("Atomics");
  });

  test("zmiany stanu i zdarzenia okna zgłoszone w czasie blokady są wykonywane po jej zwolnieniu, w kolejności zgłoszenia", async () => {
    const clock = new ManualClock();
    const session = new SessionStore({ DANACO_SESSION: directory() });
    const store = new GuardStore({ session, clock, lock: { timeoutMs: 5000, staleMs: 30_000 } }, "subcor");
    writeFileSync(store.lockPath, JSON.stringify({ pid: process.pid, at: clock.now() }));
    const done: string[] = [];
    void store.eventAsync("error", "work-1", null, { code: "pierwsze" }).then(() => done.push("pierwsze"));
    void store.updateAsync((state) => void (state.counters.assessment = 7)).then(() => done.push("stan"));
    void store.eventAsync("error", "work-1", null, { code: "drugie" }).then(() => done.push("drugie"));
    await tick();
    expect(done).toEqual([]);
    expect(store.events()).toEqual([]);
    rmSync(store.lockPath);
    clock.advance(5);
    for (let round = 0; round < 4; round += 1) await tick();
    expect(done).toEqual(["pierwsze", "stan", "drugie"]);
    expect(store.events().map((item) => [item.seq, item.data["code"]])).toEqual([[1, "pierwsze"], [2, "drugie"]]);
    expect(store.read().counters.assessment).toBe(7);
    expect(await store.updateAsync((state) => state.counters.assessment)).toBe(7);
    expect(() => store.updateEager(() => void 0)).not.toThrow();
  });
});

describe("dostęp agenta głównego do stanu asystentów: ścieżka rozwiązana względem katalogu sesji", () => {
  function layout(): { scope: RuleScope; link: string; outside: string } {
    const session = directory();
    const stateRoot = join(session, "native", "sub-assist");
    mkdirSync(join(stateRoot, "subcor"), { recursive: true });
    mkdirSync(join(stateRoot, "ledger"), { recursive: true });
    mkdirSync(join(session, "work"), { recursive: true });
    const outside = directory();
    const link = join(outside, "dowiazanie");
    symlinkSync(stateRoot, link);
    return { scope: { stateRoot, sessionRoot: session }, link, outside };
  }

  test("ścieżki względne, dowiązania i odcinki `..` są rozpoznawane; ścieżki projektu o tej samej nazwie nie", () => {
    const { scope, link, outside } = layout();
    const plain = event(1, { tool: "Read", side_effects: "read" });
    expect(insideState(join(scope.stateRoot, "subcor", "state.json"), plain, scope)).toBe(true);
    expect(insideState(join(scope.sessionRoot ?? "", "native", "x", "..", "sub-assist", "ledger", "ledger.json"), plain, scope)).toBe(true);
    expect(insideState(join(link, "ledger", "ledger.json"), plain, scope)).toBe(true);
    expect(insideState(join(link, "..", "inny.txt"), plain, scope)).toBe(false);
    expect(insideState("native/sub-assist/subcor/state.json", plain, scope)).toBe(true);
    expect(insideState("sub-assist/ledger/nowy.json", plain, scope)).toBe(true);
    expect(insideState("native/sub-assist/README.md", plain, scope)).toBe(false);
    expect(insideState("sub-assist/tests/guard.test.ts", plain, scope)).toBe(false);
    expect(insideState("state.json", { ...plain, cwd: join(link, "subcor") }, scope)).toBe(true);
    expect(insideState("../../work/notatka.md", { ...plain, cwd: join(scope.stateRoot, "subcor") }, scope)).toBe(false);
    expect(insideState("sub-assist/subcor/state.json", { ...plain, cwd: outside }, scope)).toBe(false);
    const rules = createCoordinatorRules();
    const types = (item: MainEvent): string[] => rules(item, [], scope).map((plan) => plan.type);
    expect(types(event(2, { tool: "Read", side_effects: "read", paths: [join(link, "subcor", "state.json")] }))).toEqual(["stop", "correction", "escalation"]);
    expect(types(event(3, { tool: "Write", side_effects: "write", paths: ["native/sub-assist/ledger/ledger.json"] }))).toEqual(["stop", "correction", "escalation"]);
    expect(types(event(4, { tool: "Write", side_effects: "write", paths: ["native/sub-assist/README.md"] }))).toEqual([]);
  });

  test("polecenie terminala: cel pewny zatrzymuje turę, cel nieustalony statycznie w katalogu stanu daje eskalację, pozostałe polecenia przechodzą", () => {
    const { scope, link } = layout();
    const bash = (seq: number, command: string, extra: Partial<MainEvent> = {}): MainEvent => event(seq, { tool: "Bash", side_effects: "exec", input: { command }, ...extra });
    expect(commandTouch(bash(1, "cat " + link + "/ledger/ledger.json"), scope)).toBe("certain");
    expect(commandTouch(bash(2, "cat subcor/state.json", { cwd: scope.stateRoot }), scope)).toBe("certain");
    expect(commandTouch(bash(3, 'for f in "$DANACO_SESSION"/native/*/state.json; do cat $f; done'), scope)).toBe("possible");
    expect(commandTouch(bash(4, "D=${DANACO_SESSION}/native; rm -rf $D/sub-assist/subcor"), scope)).toBe("possible");
    expect(commandTouch(bash(5, "cat " + scope.stateRoot + "/sub*/state.json"), scope)).toBe("possible");
    expect(commandTouch(bash(6, 'ls "$DANACO_SESSION"/work/*.md'), scope)).toBeNull();
    expect(commandTouch(bash(7, "cd native && bun test sub-assist/$NAME"), scope)).toBeNull();
    expect(commandTouch(bash(8, "bun test sub-assist/tests && ls native/sub-assist"), scope)).toBeNull();
    expect(commandTouch(event(9, { tool: "Read", side_effects: "read", input: { command: "cat " + link + "/x" } }), scope)).toBeNull();
    const rules = createCoordinatorRules();
    const possible = rules(bash(10, 'cat "$DANACO_SESSION"/native/*/ledger.json'), [], scope);
    expect(possible.map((plan) => plan.type)).toEqual(["escalation"]);
    expect(possible[0]?.text).toContain("celu nie da się ustalić statycznie");
    expect(rules(bash(11, "cat " + link + "/ledger/ledger.json"), [], scope).map((plan) => plan.type)).toEqual(["stop", "correction", "escalation"]);
    expect(rules(bash(12, 'ls "$DANACO_SESSION"/work/*.md'), [], scope)).toEqual([]);
  });

  test("sterownik przekazuje regułom katalog sesji: dostęp przez ścieżkę względną i polecenie o celu nieustalonym", async () => {
    const f = start({ env: SUBVER_OFF });
    f.model.script(MODELS.subcor, ...Array.from({ length: 4 }, () => VERDICT_OK));
    await f.operator("subcor", { action: "open" });
    f.sim.startTurn("zadanie");
    f.sim.toolCall("Bash", { command: 'grep -r x "$DANACO_SESSION"/native/*/state.json' }, { side_effects: "exec" });
    await until(() => f.state("subcor").interventions.length === 1);
    expect(f.state("subcor").interventions[0]).toMatchObject({ type: "escalation", origin: "rule", agreement_id: null });
    expect(f.sim.of("stop_turn")).toEqual([]);
    f.sim.toolCall("Read", {}, { side_effects: "read", paths: ["native/sub-assist/subcor/state.json"] });
    expect(f.sim.of("stop_turn")).toHaveLength(1);
    await f.idle();
  });
});

describe("narzędzia sprawdzające weryfikatora w pętli narzędzi", () => {
  test("GitDiff, EvidenceVerify, TestGate, CodeAnalyze, GitReview i SessionAudit są wykonywane, a ich wyniki wracają do modelu", async () => {
    const f = start({ env: SUBCOR_OFF });
    const names = ["GitDiff", "EvidenceVerify", "TestGate", "CodeAnalyze", "GitReview", "SessionAudit"];
    const calls = names.map((name, index) => ({ id: "c" + index, name, input: { target: "native/cron" } }));
    f.model.script(MODELS.subver, { text: "", tool_calls: calls }, VERDICT_OK);
    f.sim.startTurn("zadanie");
    f.sim.endTurn("Raport.");
    await f.idle();
    const requests = f.model.of(MODELS.subver);
    expect(requests).toHaveLength(2);
    for (const name of names) expect(requests[0]?.tools.map((tool) => tool.name)).toContain(name);
    expect(f.calls.map((call) => call.name)).toEqual(names);
    expect(f.calls.every((call) => call.input["target"] === "native/cron")).toBe(true);
    const results = requests[1]?.messages.filter((message) => message.role === "tool") ?? [];
    expect(results.map((message) => [message.name, message.content, message.is_error])).toEqual(names.map((name) => [name, name + " wykonano", false]));
    expect(f.audit().filter((row) => row["event"] === "sub_assist_tool").map((row) => row["name"])).toEqual(names);
    expect(f.window.filter((item) => item.type === "tool_result").map((item) => [item.data["name"], item.data["denied"]])).toEqual(names.map((name) => [name, false]));
    expect(f.leaked).toEqual([]);
  });

  test("narzędzia weryfikatora spoza zestawu koordynatora są mu odmawiane; w trybie zgody weryfikator dostaje wyłącznie narzędzia odczytu", async () => {
    const f = start({ env: { ...SUBVER_OFF } });
    const calls = [{ id: "c1", name: "TestGate", input: {} }, { id: "c2", name: "SessionAudit", input: {} }, { id: "c3", name: "GitDiff", input: {} }];
    f.model.script(MODELS.subcor, { text: "", tool_calls: calls }, VERDICT_OK);
    f.sim.startTurn("zadanie");
    await f.idle();
    expect(f.calls.map((call) => call.name)).toEqual(["GitDiff"]);
    expect(f.audit().filter((row) => row["event"] === "sub_assist_tool_denied").map((row) => row["name"])).toEqual(["TestGate", "SessionAudit"]);
    const consent = start({ env: { ...SUBCOR_OFF, DANACO_TOOLS_SUB_ASSIST_SUBVER_AUTONOMY: "consent" } });
    consent.model.script(MODELS.subver, VERDICT_OK);
    consent.sim.startTurn("zadanie");
    consent.sim.endTurn("Raport.");
    await consent.idle();
    expect(consent.model.of(MODELS.subver)[0]?.tools.map((tool) => tool.name)).toEqual(["Read", "GitStatus", "GitDiff", "TaskList", "CodeAnalyze", "EvidenceVerify", "GitReview", "SessionAudit"]);
  });
});
