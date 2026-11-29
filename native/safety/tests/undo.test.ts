// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, beforeEach, expect, test } from "bun:test";
import { existsSync, mkdirSync, readFileSync, realpathSync, rmSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { SessionStore, checkNames } from "../../core/index.ts";
import type { PermissionDecision, ResultEvent } from "../../core/index.ts";
import { createHarness, temporarySession } from "../../core/testing.ts";
import type { TestHarness } from "../../core/testing.ts";
import { openSafety, tools } from "../index.ts";
import type { Safety } from "../index.ts";

let harness: TestHarness;
let safety: Safety;
let root: string;
let decision: PermissionDecision;

beforeEach(() => {
  decision = { behavior: "allow" };
  harness = createHarness(tools, { program: "safety", overrides: { permission: async () => decision } });
  root = realpathSync(temporarySession("danaco-safety-undo-"));
  let tick = 1_800_000_000_000;
  safety = openSafety({ session: new SessionStore({ DANACO_SESSION: harness.sessionDir }), clock: { now: () => (tick += 1000) }, call: { id: "work-9", tool: "Edit", command: null } });
});

afterEach(async () => {
  await harness.executor.shutdown();
  harness.cleanup();
  rmSync(root, { recursive: true, force: true });
});

function file(name: string, content: string): string {
  const path = join(root, name);
  writeFileSync(path, content);
  return path;
}

async function call(input: Record<string, unknown>): Promise<ResultEvent> {
  const receipt = harness.executor.submit("Undo", input);
  expect(receipt.accepted).toBe(true);
  return harness.channel.result(receipt.id);
}

test("definicja: nazwa i parametry przechodzą kontrolę nazw rdzenia", () => {
  expect(checkNames({ safety: [...tools] })).toEqual([]);
  expect(tools.map((tool) => tool.name)).toEqual(["Undo"]);
  expect(Object.keys(tools[0]?.commands?.entries ?? {})).toEqual(["last", "operation", "file", "list", "show"]);
});

test("pusty dziennik: wykaz i cofnięcie", async () => {
  expect((await call({ action: "list" })).text).toBe("Brak operacji w tej sesji.");
  const event = await call({});
  expect(event.isError).toBe(true);
  expect(event.text).toContain("ERR nothing_to_undo");
});

test("cofnięcie ostatniej operacji jednego pliku wykonuje się od razu i jest tanie w znakach", async () => {
  const path = file("a.txt", "v1\n");
  safety.changes.begin({ summary: "zmiana" }).write(path, "v2\n").commit();
  const event = await call({});
  expect(event.text).toBe("op-2: cofnięto op-1, plików 1\n  przywrócenie treści " + path);
  expect(event.data).toEqual({ operation: "op-2", undone: ["op-1"], files: [path] });
  expect(readFileSync(path, "utf8")).toBe("v1\n");
  const list = await call({ action: "list" });
  expect(list.text.split("\n")).toHaveLength(2);
  expect(list.text).toContain("op-2 ");
  expect(list.text).toContain(" Undo " + path + " — cofnięcie op-1");
  expect(list.text).toContain("op-1 ");
  expect(list.text).toContain(" Edit " + path + " [cofnięta: op-2] — zmiana");
});

test("operacja wieloplikowa: podgląd z planem, wykonanie z plan_id, plan jednorazowy", async () => {
  const first = file("a.txt", "a1\n");
  const second = file("b.txt", "b1\n");
  safety.changes.begin({ summary: "dwa pliki" }).write(first, "a2\n").write(second, "b2\n").commit();
  const preview = await call({ action: "operation", operation_id: "op-1" });
  expect(preview.text).toBe("PODGLĄD plan-1: cofnięcie op-1, plików 2\n  przywrócenie treści " + second + "\n  przywrócenie treści " + first + "\nWykonanie: Undo z plan_id=plan-1 (plan traci ważność po zmianie plików).");
  expect(readFileSync(first, "utf8")).toBe("a2\n");
  const done = await call({ plan_id: "plan-1" });
  expect(done.text.startsWith("op-2: cofnięto op-1, plików 2")).toBe(true);
  expect(readFileSync(first, "utf8")).toBe("a1\n");
  expect(readFileSync(second, "utf8")).toBe("b1\n");
  expect((await call({ plan_id: "plan-1" })).text).toContain("ERR plan_used");
});

test("plan traci ważność po zmianie plików", async () => {
  const first = file("a.txt", "a1\n");
  const second = file("b.txt", "b1\n");
  safety.changes.begin({ summary: "dwa" }).write(first, "a2\n").write(second, "b2\n").commit();
  await call({ dry_run: true });
  writeFileSync(second, "obce\n");
  const event = await call({ plan_id: "plan-1" });
  expect(event.text).toContain("ERR plan_stale");
  expect(event.text).toContain(second);
  expect(readFileSync(first, "utf8")).toBe("a2\n");
});

test("usunięcie: cofnięcie przywraca z kosza; cofnięcie utworzenia jest dwukrokowe", async () => {
  const removed = file("a.txt", "treść\n");
  safety.changes.begin({ summary: "usunięcie", tool: "Delete" }).remove(removed).commit();
  const restored = await call({});
  expect(restored.text).toBe("op-2: cofnięto op-1, plików 1\n  przywrócenie z kosza sesji " + removed);
  expect(readFileSync(removed, "utf8")).toBe("treść\n");
  const created = join(root, "nowy.txt");
  safety.changes.begin({ summary: "utworzenie", tool: "Write" }).write(created, "n\n").commit();
  const preview = await call({});
  expect(preview.text).toContain("PODGLĄD plan-1: cofnięcie op-3, plików 1\n  usunięcie do kosza sesji " + created);
  expect(existsSync(created)).toBe(true);
  await call({ plan_id: "plan-1" });
  expect(existsSync(created)).toBe(false);
  expect((await call({ action: "list", deleted: true, limit: 1 })).text).toContain("… oraz 1 starszych (parametr limit)");
});

test("konflikt: odmowa, podgląd z konfliktem i wymuszenie", async () => {
  const path = file("a.txt", "v1\n");
  safety.changes.begin({ summary: "1" }).write(path, "v2\n").commit();
  safety.changes.begin({ summary: "2", tool: "Write" }).write(path, "v3\n").commit();
  const refused = await call({ action: "operation", operation_id: "op-1" });
  expect(refused.isError).toBe(true);
  expect(refused.text).toContain("ERR conflict: Plik zmienił się po operacji: " + path + " — zmieniony później przez op-2 (Write).");
  expect(readFileSync(path, "utf8")).toBe("v3\n");
  const preview = await call({ action: "operation", operation_id: "op-1", dry_run: true });
  expect(preview.text).toContain("  KONFLIKT " + path + " — zmieniony później przez op-2 (Write)");
  expect(preview.text).toContain("Konflikt wstrzymuje cofnięcie");
  const forced = await call({ action: "operation", operation_id: "op-1", force: true });
  expect(forced.text).toContain("  nadpisano późniejszą zmianę: " + path);
  expect(readFileSync(path, "utf8")).toBe("v1\n");
});

test("zmiany pliku od momentu: łańcuch operacji i uwaga o pozostałych plikach operacji wieloplikowej", async () => {
  const path = file("a.txt", "v1\n");
  const other = file("b.txt", "b1\n");
  safety.changes.begin({ summary: "1" }).write(path, "v2\n").write(other, "b2\n").commit();
  safety.changes.begin({ summary: "2" }).write(path, "v3\n").commit();
  const event = await call({ action: "file", file_path: path, since: "op-1" });
  expect(event.text).toBe("op-3: cofnięto op-1, op-2, plików 1\n  przywrócenie treści " + path + "\n  uwaga: op-1 obejmuje także pliki pozostawione bez zmian: " + other);
  expect(readFileSync(path, "utf8")).toBe("v1\n");
  expect(readFileSync(other, "utf8")).toBe("b2\n");
  expect((await call({ action: "file", file_path: path })).text).toContain("ERR nothing_to_undo");
  expect((await call({ action: "list", file_path: other })).text.split("\n")).toHaveLength(1);
});

test("szczegóły operacji z różnicą; operacja wycofana samoczynnie", async () => {
  const path = file("a.txt", "v1\n");
  const transaction = safety.changes.begin({ summary: "zmiana" }).write(path, "v2\n");
  transaction.commit();
  const shown = await call({ action: "show", operation_id: "op-1" });
  expect(shown.text).toContain(" Edit " + path + " — zmiana\n  zmieniono " + path + " +1 −1\n--- " + path);
  expect(shown.text).toContain("-v1\n+v2");
  transaction.rollback("błąd składni w wierszu 2");
  const rolled = await call({ action: "show", operation_id: "op-1" });
  expect(rolled.text).toContain("[wycofana samoczynnie]");
  expect(rolled.text).toContain("  przyczyna wycofania: błąd składni w wierszu 2");
  expect((await call({ action: "show", operation_id: "op-7" })).text).toContain("ERR not_found");
  safety.changes.begin({ summary: "" }).write(path, "v3\n").commit();
  await call({});
  const undoShown = await call({ action: "show", operation_id: "op-3" });
  expect(undoShown.text).toContain("  cofa: op-2");
  expect((await call({ action: "show", operation_id: "op-2" })).text).toContain("[cofnięto: op-3]");
});

test("częściowe cofnięcie w wykazie, brak zgody i ścieżka chroniona", async () => {
  const path = file("a.txt", "v1\n");
  const other = file("b.txt", "b1\n");
  safety.changes.begin({ summary: "dwa" }).write(path, "v2\n").write(other, "b2\n").commit();
  decision = { behavior: "deny", reason: "tryb tylko do odczytu" };
  const denied = await call({ action: "file", file_path: path });
  expect(denied.text).toContain("ERR permission_denied: Brak zgody na cofnięcie zmian: tryb tylko do odczytu.");
  expect(readFileSync(path, "utf8")).toBe("v2\n");
  decision = { behavior: "ask" };
  expect((await call({ action: "file", file_path: path })).text).toContain("ERR permission_denied: Brak zgody na cofnięcie zmian.");
  decision = { behavior: "allow" };
  await call({ action: "file", file_path: path });
  expect((await call({ action: "list" })).text).toContain("[częściowo cofnięta: op-2]");
  mkdirSync(join(root, ".ssh"));
  const secret = join(root, ".ssh", "config");
  expect((await call({ action: "file", file_path: secret })).text).toContain("ERR protected_path");
  const rejected = harness.executor.submit("Undo", { action: "operation" });
  expect(rejected.accepted).toBe(false);
});
