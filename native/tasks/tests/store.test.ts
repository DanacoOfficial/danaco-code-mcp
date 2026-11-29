// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, beforeEach, expect, test } from "bun:test";
import { existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { ToolError } from "../../core/index.ts";
import type { SessionAccess } from "../../core/index.ts";
import { ManualClock, temporarySession } from "../../core/testing.ts";
import { createTasksService } from "../api.ts";
import { criticalPath, findCycle, pickNext } from "../graph.ts";
import { readTasksSettings } from "../model.ts";
import type { TaskMap, TaskRecord } from "../model.ts";
import { applyCreate } from "../mutations.ts";
import { dueEpoch } from "../render.ts";
import { openStore } from "../runtime.ts";
import { requireTask, startMark } from "../store.ts";
import type { StoreHost } from "../store.ts";

let directory: string;
let host: StoreHost;
const LIMITS = { max: 500, historyKeep: 2 };

/** Zaślepka dostępu do katalogu sesji o układzie rdzenia. */
function sessionAccess(root: string, failingWrite = false): SessionAccess {
  const native = join(root, "native");
  return {
    dir: root,
    id: "sesja-testowa",
    area(program) {
      mkdirSync(join(native, program), { recursive: true });
      return join(native, program);
    },
    path: (...segments) => join(native, ...segments),
    write(relative, text) {
      if (failingWrite) throw new Error("dysk pełny");
      mkdirSync(join(native, relative, ".."), { recursive: true });
      writeFileSync(join(native, relative), text);
      return join(native, relative);
    },
  };
}

beforeEach(() => {
  directory = temporarySession();
  host = { session: sessionAccess(directory), clock: new ManualClock(), env: {} };
});

afterEach(() => rmSync(directory, { recursive: true, force: true }));

function create(subjects: string[]): void {
  const store = openStore(host);
  store.mutate((state, now) => applyCreate(state, subjects.map((subject) => ({ subject, blockedBy: [], blocks: [] })), false, LIMITS, now));
}

test("zmiana bez różnic nie podnosi rewizji, wyjątek nie zapisuje niczego", () => {
  const store = openStore(host);
  create(["A"]);
  expect(store.read().rev).toBe(1);
  const idle = store.mutate(() => "nic");
  expect(idle.changed).toBe(false);
  expect(store.read().rev).toBe(1);
  expect(() =>
    store.mutate((state) => {
      delete state.tasks["1"];
      throw new ToolError("test", "przerwano");
    }),
  ).toThrow("przerwano");
  expect(requireTask(store.read(), "1").subject).toBe("A");
  expect(() => requireTask(store.read(), "2")).toThrow("Brak zadania #2.");
  expect(existsSync(store.path + ".lock")).toBe(false);
});

test("odczyt korzysta z kopii w pamięci i wykrywa zmianę pliku przez inny proces", () => {
  const store = openStore(host);
  create(["A"]);
  const first = store.read();
  expect(store.read()).toBe(first);
  const text = readFileSync(store.path, "utf8").replace('"subject":"A"', '"subject":"Zmienione poza procesem"');
  writeFileSync(store.path, text);
  expect(requireTask(openStore(host).read(), "1").subject).toBe("Zmienione poza procesem");
});

test("uszkodzony plik stanu jest odkładany z ostrzeżeniem", () => {
  const store = openStore(host);
  create(["A"]);
  writeFileSync(store.path, "{to nie jest json");
  expect(store.read().rev).toBe(0);
  expect(existsSync(store.path + ".corrupt")).toBe(true);
  expect(store.takeWarnings()[0]).toContain("uszkodzony plik stanu odłożono");
  writeFileSync(store.path, '{"rev":"x"}');
  expect(store.read().next).toBe(1);
  writeFileSync(store.path, '{"rev":1,"next":2,"tasks":null,"trash":[]}');
  expect(Object.keys(store.read().tasks)).toHaveLength(0);
});

test("porzucona blokada jest przejmowana, blokada żywego procesu daje błąd busy", () => {
  host = { ...host, env: { DANACO_TOOLS_TASKS_LOCK_WAIT_MS: "20" } };
  const store = openStore(host);
  create(["A"]);
  writeFileSync(store.path + ".lock", "999999999");
  create(["B"]);
  expect(Object.keys(store.read().tasks)).toHaveLength(2);
  writeFileSync(store.path + ".lock", "");
  expect(() => store.mutate(() => null)).toThrow("Magazyn zadań jest zajęty");
  writeFileSync(store.path + ".lock", "1");
  expect(() => store.mutate(() => null)).toThrow("Magazyn zadań jest zajęty");
  rmSync(store.path + ".lock");
});

test("blokada po procesie o tym samym numerze i innym znaczniku startu jest przejmowana", () => {
  host = { ...host, env: { DANACO_TOOLS_TASKS_LOCK_WAIT_MS: "20" } };
  const store = openStore(host);
  const mark = startMark(process.ppid);
  expect(mark).not.toBe("");
  writeFileSync(store.path + ".lock", String(process.ppid) + " " + mark);
  expect(() => store.mutate(() => null)).toThrow("Magazyn zadań jest zajęty");
  writeFileSync(store.path + ".lock", String(process.ppid) + " 1");
  create(["A"]);
  expect(existsSync(store.path + ".lock")).toBe(false);
  expect(readTasksSettings({}).lockWaitMs).toBe(250);
});

test("usługa tasks nie zamyka zadania ze sprawdzalnym kryterium bez kontroli dowodu", () => {
  const service = createTasksService(host);
  openStore(host).mutate((state, now) => applyCreate(state, [{ subject: "A", blockedBy: [], blocks: [], done_when: { evidence: "testy" } }], false, LIMITS, now));
  expect(() => service.update("1", { status: "completed" })).toThrow("Zamknięcie zadania #1 wymaga aktualnego dowodu.");
  expect(service.update("1", { status: "in_progress", owner: "7" }).rev).toBe(2);
  expect(service.get("1")).toMatchObject({ status: "in_progress", owner: "7" });
  const relaxed = createTasksService({ ...host, env: { DANACO_TOOLS_TASKS_REQUIRE_EVIDENCE: "0" } });
  expect(relaxed.update("1", { status: "completed" }).rev).toBe(3);
});

test("zmiana pliku stanu poza magazynem odświeża tablicę przy pierwszym odczycie", () => {
  const store = openStore(host);
  create(["A"]);
  const before = readFileSync(store.path, "utf8");
  create(["B"]);
  const board = join(directory, "native", "tasks", "tasks.md");
  expect(readFileSync(board, "utf8")).toContain("2. B");
  writeFileSync(store.path, before + " ");
  expect(Object.keys(openStore(host).read().tasks)).toEqual(["1"]);
  expect(readFileSync(board, "utf8")).not.toContain("2. B");
});

test("historia zadania i kosz są ograniczane ustawieniami", () => {
  host = { ...host, env: { DANACO_TOOLS_TASKS_TRASH_KEEP: "1", DANACO_TOOLS_TASKS_MAX: "zła wartość" } };
  const service = createTasksService(host);
  create(["A"]);
  for (const progress of [10, 20, 30]) service.update("1", { progress });
  const view = service.get("#1") as { history: unknown[]; rev: number };
  expect(view.rev).toBe(4);
  expect(view.history.length).toBeLessThanOrEqual(50);
  const store = openStore(host);
  expect(store.settings.max).toBe(500);
  store.mutate((state) => {
    const task = state.tasks["1"] as TaskRecord;
    state.trash.push({ task, deletedAt: 0, dependents: [], children: [], plan: "plan-1" }, { task, deletedAt: 1, dependents: [], children: [], plan: "plan-2" });
  });
  expect(store.read().trash.map((entry) => entry.plan)).toEqual(["plan-2"]);
  expect(readTasksSettings({ DANACO_TOOLS_TASKS_DEDUPE: "tak", DANACO_TOOLS_TASKS_AUTO_UNBLOCK: "off" })).toMatchObject({ dedupe: true, autoUnblock: false });
});

test("usługa tasks udostępnia odczyt i zmianę statusu oraz przypisania", () => {
  const service = createTasksService(host);
  expect(service.rev()).toBe(0);
  expect(service.get("1")).toBeNull();
  create(["A", "B"]);
  openStore(host).mutate((state) => {
    (state.tasks["2"] as TaskRecord).blockedBy = ["1"];
  });
  expect(service.ready()).toEqual(["1"]);
  expect(service.list().map((task) => task["id"])).toEqual(["1", "2"]);
  const outcome = service.update("1", { status: "completed", owner: "agent-2", done_summary: "ok", comment: "zamknięte przez agenta" });
  expect(outcome.unblocked).toEqual(["2"]);
  expect(service.get("1")).toMatchObject({ status: "completed", owner: "agent-2", done_summary: "ok", blocks: ["2"] });
  expect(() => service.update("9", { status: "completed" })).toThrow("Brak zadań: #9.");
  expect(readFileSync(join(directory, "native", "tasks", "tasks.md"), "utf8")).toContain("~~A~~");
});

test("błąd zapisu tablicy nie cofa zmiany i trafia do ostrzeżeń", () => {
  host = { ...host, session: sessionAccess(directory, true) };
  const store = openStore(host);
  const outcome = store.mutate((state, now) => applyCreate(state, [{ subject: "A", blockedBy: [], blocks: [] }], false, LIMITS, now));
  expect(outcome.changed).toBe(true);
  expect(outcome.warnings).toEqual(["tablica tasks.md nie została zapisana: dysk pełny"]);
});

function record(id: string, extra: Partial<TaskRecord> = {}): TaskRecord {
  return { id, subject: "Z" + id, description: "", status: "pending", priority: "normal", tags: [], blockedBy: [], created: 0, updated: 0, rev: 1, grev: 1, history: [], ...extra };
}

test("graf: cykl, wybór następnego zadania i ścieżka krytyczna", () => {
  const tasks: TaskMap = { "1": record("1", { blockedBy: ["3"] }), "2": record("2", { blockedBy: ["1"] }), "3": record("3", { blockedBy: ["2", "77"] }) };
  expect(findCycle(tasks)).toEqual(["1", "3", "2", "1"]);
  const chain: TaskMap = {
    "1": record("1", { due: "2026-12-01" }),
    "2": record("2", { due: "2026-11-20" }),
    "3": record("3", { blockedBy: ["1"] }),
    "4": record("4", { blockedBy: ["3"], status: "blocked" }),
    "5": record("5", { status: "completed" }),
  };
  expect(findCycle(chain)).toBeNull();
  expect(pickNext(chain)?.task.id).toBe("2");
  expect(pickNext({ "1": record("1"), "2": record("2", { priority: "high" }) })?.reason).toBe("priorytet high, gotowych 2");
  expect(criticalPath(chain)).toEqual({ ids: ["1", "3", "4"], minutes: 0 });
  expect(dueEpoch("zła data")).toBeNull();
  expect(dueEpoch("2026-11-20 10:00")).toBe(Date.parse("2026-11-20T10:00:00Z"));
});
