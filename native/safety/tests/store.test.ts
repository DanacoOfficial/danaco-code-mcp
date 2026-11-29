// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, beforeEach, expect, test } from "bun:test";
import { chmodSync, existsSync, mkdirSync, readFileSync, readdirSync, rmSync, statSync, symlinkSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { ToolError } from "../../core/index.ts";
import { fingerprint, moveEntry, onRestored, openSafety } from "../index.ts";
import type { Safety } from "../index.ts";
import { createWorkspace } from "./helpers.ts";
import type { Workspace } from "./helpers.ts";

let space: Workspace;
let safety: Safety;

beforeEach(() => {
  space = createWorkspace();
  safety = openSafety(space.host);
});

afterEach(() => space.cleanup());

function codeOf(action: () => unknown): string {
  try {
    action();
  } catch (failure) {
    return failure instanceof ToolError ? failure.code : "other";
  }
  return "none";
}

test("transakcja: migawka, dziennik, różnica i zapis wyłącznie w katalogu sesji", () => {
  const path = space.file("a.txt", "jeden\ndwa\n");
  chmodSync(path, 0o640);
  const record = safety.changes.begin({ summary: "zmiana a" }).write(path, "jeden\nDWA\n").commit();
  expect(record).toMatchObject({ id: "op-1", tool: "Edit", work: "work-1", state: "committed", summary: "zmiana a" });
  const change = record?.files[0];
  expect(change).toMatchObject({ path, action: "modify", added: 1, removed: 1, undoneBy: null });
  expect(readFileSync(change?.snapshot ?? "", "utf8")).toBe("jeden\ndwa\n");
  expect(change?.snapshot?.startsWith(join(space.sessionDir, "native", "safety", "operations", "op-1"))).toBe(true);
  expect(statSync(path).mode & 0o777).toBe(0o640);
  expect(safety.changes.diff("op-1")).toContain("-dwa\n+DWA\n");
  const journal = readFileSync(join(safety.changes.root, "journal.jsonl"), "utf8").trim().split("\n").map((line) => JSON.parse(line) as { id: string; event: string });
  expect(journal).toMatchObject([{ id: "op-1", event: "commit" }]);
  expect(space.host.audits).toEqual([{ event: "safety_commit", operation: "op-1", files: 1 }]);
  expect(readdirSync(space.root)).toEqual(["a.txt"]);
});

test("transakcja: zapis bez różnic nie tworzy operacji; zamknięta transakcja odrzuca kolejne kroki", () => {
  const path = space.file("a.txt", "x");
  const transaction = safety.changes.begin({ summary: "nic" }).write(path, "x");
  expect(transaction.paths).toEqual([path]);
  expect(transaction.commit()).toBeNull();
  expect(safety.changes.list()).toEqual([]);
  expect(codeOf(() => transaction.commit())).toBe("transaction_closed");
  expect(codeOf(() => transaction.write(path, "y"))).toBe("transaction_closed");
  expect(codeOf(() => transaction.rollback("x"))).toBe("transaction_closed");
});

test("transakcja wieloplikowa: wszystko albo nic przy błędzie w trakcie", () => {
  const first = space.file("a.txt", "a1");
  const directory = space.path("katalog");
  mkdirSync(directory);
  const created = space.path("nowy/b.txt");
  const transaction = safety.changes.begin({ summary: "trzy pliki" }).write(first, "a2").write(created, "b").write(directory, "nie da się");
  expect(codeOf(() => transaction.commit())).toBe("is_directory");
  expect(space.read("a.txt")).toBe("a1");
  expect(existsSync(created)).toBe(false);
  expect(safety.changes.list()).toEqual([]);
  expect(codeOf(() => safety.changes.begin({ summary: "brak" }).write(first, "a3").remove(space.path("nie-ma")).commit())).toBe("not_found");
  expect(space.read("a.txt")).toBe("a1");
});

test("transakcja: błąd systemu plików wycofuje wcześniejsze zmiany", () => {
  const first = space.file("a.txt", "a1");
  const blocker = space.file("plik", "x");
  expect(codeOf(() => safety.changes.begin({ summary: "awaria" }).write(first, "a2").write(join(blocker, "pod", "c.txt"), "c").commit())).toBe("write_failed");
  expect(space.read("a.txt")).toBe("a1");
});

test("wycofanie wykonanej transakcji przywraca treść, usuwa pliki utworzone i wraca wpisy z kosza", () => {
  const modified = space.file("a.txt", "stara");
  const removed = space.file("b.txt", "do kosza");
  const created = space.path("c.txt");
  const transaction = safety.changes.begin({ summary: "mieszana" }).write(modified, "nowa").remove(removed).write(created, "nowy");
  const record = transaction.commit();
  expect(record?.files.map((file) => file.action)).toEqual(["modify", "delete", "create"]);
  expect(existsSync(removed)).toBe(false);
  expect(readFileSync(record?.files[1]?.trash ?? "", "utf8")).toBe("do kosza");
  const rolledBack = transaction.rollback("błąd składni");
  expect(rolledBack).toMatchObject({ state: "rolled_back", reason: "błąd składni" });
  expect(space.read("a.txt")).toBe("stara");
  expect(space.read("b.txt")).toBe("do kosza");
  expect(existsSync(created)).toBe(false);
  expect(codeOf(() => safety.changes.undo({ kind: "operation", id: "op-1" }))).toBe("nothing_to_undo");
  expect(safety.changes.last()).toBeUndefined();
});

test("cofnięcie ostatniej operacji i kolejne cofnięcia idą wstecz; cofnięcie cofnięcia ponawia", () => {
  const path = space.file("a.txt", "v1");
  safety.changes.begin({ summary: "1" }).write(path, "v2").commit();
  safety.changes.begin({ summary: "2" }).write(path, "v3").commit();
  const first = safety.changes.undo({ kind: "last" }, { tool: "Undo" });
  expect(first.operation).toMatchObject({ id: "op-3", tool: "Undo", undoes: ["op-2"] });
  expect(space.read("a.txt")).toBe("v2");
  expect(safety.changes.get("op-2").files[0]?.undoneBy).toBe("op-3");
  const second = safety.changes.undo({ kind: "last" });
  expect(second.plan.operations).toEqual(["op-1"]);
  expect(space.read("a.txt")).toBe("v1");
  expect(codeOf(() => safety.changes.undo({ kind: "last" }))).toBe("nothing_to_undo");
  expect(codeOf(() => safety.changes.undo({ kind: "operation", id: "op-1" }))).toBe("nothing_to_undo");
  const redo = safety.changes.undo({ kind: "operation", id: "op-4" });
  expect(redo.operation?.undoes).toEqual(["op-4"]);
  expect(space.read("a.txt")).toBe("v2");
  expect(safety.changes.get("op-1").files[0]?.undoneBy).toBeNull();
  expect(safety.changes.last()?.id).toBe("op-1");
});

test("cofnięcie operacji wieloplikowej z utworzeniem i usunięciem", () => {
  const modified = space.file("a.txt", "a1");
  const removed = space.file("dir/b.txt", "b1");
  const created = space.path("c.txt");
  safety.changes.begin({ summary: "wiele" }).write(modified, "a2").remove(space.path("dir")).write(created, "c1").commit();
  expect(existsSync(space.path("dir"))).toBe(false);
  const plan = safety.changes.planUndo({ kind: "last" });
  expect(plan.steps.map((step) => step.restore)).toEqual(["remove", "revive", "write"]);
  const outcome = safety.changes.undo({ kind: "last" });
  expect(space.read("a.txt")).toBe("a1");
  expect(readFileSync(removed, "utf8")).toBe("b1");
  expect(existsSync(created)).toBe(false);
  expect(outcome.operation?.files.map((file) => file.action)).toEqual(["delete", "create", "modify"]);
  safety.changes.undo({ kind: "operation", id: outcome.operation?.id ?? "" });
  expect(space.read("a.txt")).toBe("a2");
  expect(existsSync(space.path("dir"))).toBe(false);
  expect(space.read("c.txt")).toBe("c1");
});

test("konflikt: plik zmieniony później przez inną operację albo poza dziennikiem", () => {
  const path = space.file("a.txt", "v1");
  safety.changes.begin({ summary: "1" }).write(path, "v2").commit();
  safety.changes.begin({ summary: "2", tool: "Write" }).write(path, "v3").commit();
  const plan = safety.changes.planUndo({ kind: "operation", id: "op-1" });
  expect(plan.conflicts).toEqual([{ path, reason: "zmieniony później przez op-2 (Write)" }]);
  expect(codeOf(() => safety.changes.undo({ kind: "operation", id: "op-1" }))).toBe("conflict");
  expect(space.read("a.txt")).toBe("v3");
  writeFileSync(path, "ręcznie");
  expect(safety.changes.planUndo({ kind: "last" }).conflicts[0]?.reason).toBe("zmieniony poza dziennikiem operacji");
  const forced = safety.changes.undo({ kind: "last" }, { force: true });
  expect(space.read("a.txt")).toBe("v2");
  expect(readFileSync(forced.operation?.files[0]?.snapshot ?? "", "utf8")).toBe("ręcznie");
});

test("cofnięcie zmian pliku od wskazanego momentu obejmuje łańcuch operacji", () => {
  const path = space.file("a.txt", "v1");
  const other = space.file("b.txt", "b1");
  safety.changes.begin({ summary: "1" }).write(path, "v2").commit();
  const second = safety.changes.begin({ summary: "2" }).write(path, "v3").write(other, "b2").commit();
  safety.changes.begin({ summary: "3" }).write(path, "v4").commit();
  const outcome = safety.changes.undo({ kind: "file", path, since: "op-2" });
  expect(outcome.plan.operations).toEqual(["op-2", "op-3"]);
  expect(space.read("a.txt")).toBe("v2");
  expect(space.read("b.txt")).toBe("b2");
  expect(safety.changes.get("op-2").files.map((file) => file.undoneBy)).toEqual(["op-4", null]);
  expect(codeOf(() => safety.changes.undo({ kind: "file", path, since: "op-2" }))).toBe("nothing_to_undo");
  safety.changes.undo({ kind: "file", path });
  expect(space.read("a.txt")).toBe("v1");
  expect(codeOf(() => safety.changes.planUndo({ kind: "file", path, since: "kiedyś" }))).toBe("invalid_argument");
  expect(safety.changes.list({ path }).map((record) => record.id)).toEqual(["op-5", "op-4", "op-3", "op-2", "op-1"]);
  expect(safety.changes.list({ path: other }).map((record) => record.id)).toEqual(["op-2"]);
  expect(second?.at).toBeGreaterThan(0);
});

test("cofnięcie zmian pliku: moment jako czas, plik utworzony i usunięty w sesji, konflikt łańcucha", () => {
  const path = space.path("nowy.txt");
  const created = safety.changes.begin({ summary: "utworzenie" }).write(path, "n1").commit();
  safety.changes.begin({ summary: "zmiana" }).write(path, "n2").commit();
  expect(codeOf(() => safety.changes.planUndo({ kind: "file", path, since: "nie-data" }))).toBe("invalid_argument");
  expect(safety.changes.planUndo({ kind: "file", path, since: new Date((created?.at ?? 0) + 1).toISOString() }).operations).toEqual(["op-2"]);
  expect(safety.changes.planUndo({ kind: "file", path, since: created?.at ?? 0 }).operations).toEqual(["op-1", "op-2"]);
  writeFileSync(path, "obce");
  expect(safety.changes.planUndo({ kind: "file", path }).conflicts).toHaveLength(1);
  writeFileSync(path, "n2");
  safety.changes.begin({ summary: "usunięcie" }).remove(path).commit();
  const plan = safety.changes.planUndo({ kind: "file", path });
  expect(plan.steps).toMatchObject([{ restore: "none" }]);
  expect(safety.changes.undo({ kind: "file", path }).operation).toBeNull();
  expect(safety.changes.get("op-3").files[0]?.undoneBy).toBe("bez-zmian");
});

test("kosz sesji: usunięty plik wraca z kosza; zajęta ścieżka pliku jest nadpisywana z migawką, katalogu — odrzucana", () => {
  const file = space.file("a.txt", "treść");
  const directory = space.path("d");
  space.file("d/x.txt", "x");
  safety.changes.begin({ summary: "usuń plik" }).remove(file).commit();
  safety.changes.begin({ summary: "usuń katalog" }).remove(directory).commit();
  expect(safety.changes.list({ deleted: true }).map((record) => record.id)).toEqual(["op-2", "op-1"]);
  expect(safety.changes.list({ limit: 1 }).map((record) => record.id)).toEqual(["op-2"]);
  writeFileSync(file, "nowa");
  expect(safety.changes.planUndo({ kind: "operation", id: "op-1" }).conflicts).toHaveLength(1);
  safety.changes.undo({ kind: "operation", id: "op-1" }, { force: true });
  expect(space.read("a.txt")).toBe("treść");
  mkdirSync(directory);
  expect(codeOf(() => safety.changes.planUndo({ kind: "operation", id: "op-2" }))).toBe("conflict");
  rmSync(directory, { recursive: true });
  safety.changes.undo({ kind: "operation", id: "op-2" });
  expect(space.read("d/x.txt")).toBe("x");
  expect(codeOf(() => safety.changes.begin({ summary: "x" }).revive(file, "/nie/ma").commit())).toBe("conflict");
  expect(codeOf(() => safety.changes.begin({ summary: "x" }).revive(space.path("wolna"), "/nie/ma").commit())).toBe("not_found");
});

test("dowiązanie symboliczne: zapis trafia do pliku docelowego", () => {
  const target = space.file("cel.txt", "c1");
  const link = space.path("link.txt");
  symlinkSync(target, link);
  const record = safety.changes.begin({ summary: "przez dowiązanie" }).write(link, "c2").commit();
  expect(record?.files[0]?.path).toBe(target);
  expect(space.read("cel.txt")).toBe("c2");
});

test("treść binarna: migawka i cofnięcie bez różnicy tekstowej", () => {
  const path = space.path("b.bin");
  writeFileSync(path, new Uint8Array([0, 1, 2]));
  safety.changes.begin({ summary: "bin" }).write(path, new Uint8Array([0, 9])).commit();
  expect(safety.changes.diff("op-1")).toContain("Treść binarna albo zbyt duża");
  safety.changes.undo({ kind: "last" });
  expect([...readFileSync(path)]).toEqual([0, 1, 2]);
});

test("identyfikatory operacji: ciągłość po ponownym otwarciu i przy równoległych magazynach", () => {
  const path = space.file("a.txt", "1");
  safety.changes.begin({ summary: "1" }).write(path, "2").commit();
  const other = openSafety(space.host);
  const parallel = openSafety(space.host);
  expect(other.changes.begin({ summary: "2" }).write(path, "3").commit()?.id).toBe("op-2");
  expect(parallel.changes.begin({ summary: "3" }).write(path, "4").commit()?.id).toBe("op-3");
  expect(safety.changes.begin({ summary: "4" }).write(path, "5").commit()?.id).toBe("op-4");
  expect(codeOf(() => safety.changes.get("op-99"))).toBe("not_found");
  expect(codeOf(() => safety.changes.get("../x"))).toBe("not_found");
  mkdirSync(join(safety.changes.root, "operations", "op-50"));
  expect(safety.changes.list()).toHaveLength(4);
});

test("obserwacja polecenia zewnętrznego: zmiany, usunięcia i utworzenia trafiają do dziennika i dają się cofnąć", () => {
  const edited = space.file("src/a.txt", "a1\n");
  const deleted = space.file("src/sub/b.txt", "b1\n");
  space.file("src/c.txt", "c1\n");
  const created = space.path("out.txt");
  const observation = safety.changes.observe([space.path("src"), created], { tool: "Bash", summary: "sed -i i rm" });
  expect(observation.tracked).toBe(4);
  writeFileSync(edited, "a2\n");
  rmSync(space.path("src/sub"), { recursive: true });
  writeFileSync(created, "nowy\n");
  const record = observation.finish();
  expect(record?.tool).toBe("Bash");
  expect(record?.files.map((file) => file.action + " " + file.path)).toEqual(["modify " + edited, "delete " + deleted, "create " + created]);
  expect(safety.changes.diff(record?.id ?? "")).toContain("-a1\n+a2\n");
  expect(codeOf(() => observation.finish())).toBe("transaction_closed");
  safety.changes.undo({ kind: "last" });
  expect(space.read("src/a.txt")).toBe("a1\n");
  expect(space.read("src/sub/b.txt")).toBe("b1\n");
  expect(existsSync(created)).toBe(false);
});

test("obserwacja: brak zmian nie tworzy operacji; limity wykazują pliki pominięte; porzucenie usuwa migawki", () => {
  space.file("a.txt", "a");
  space.file("b.txt", "bb");
  space.host.env["DANACO_TOOLS_SAFETY_OBSERVE_MAX_FILES"] = "1";
  const limited = safety.changes.observe([space.root], { summary: "limit" });
  expect(limited.tracked).toBe(1);
  expect(limited.incomplete).toEqual([space.path("b.txt")]);
  expect(limited.finish()).toBeNull();
  space.host.env["DANACO_TOOLS_SAFETY_OBSERVE_MAX_FILES"] = "10";
  space.host.env["DANACO_TOOLS_SAFETY_OBSERVE_MAX_BYTES"] = "1";
  const bytes = safety.changes.observe([space.root], { summary: "bajty" });
  expect(bytes.incomplete).toEqual([space.path("b.txt")]);
  bytes.discard();
  expect(readdirSync(join(safety.changes.root, "operations"))).toEqual([]);
});

test("plany dwukrokowe: wykonanie jednorazowe, unieważnienie po zmianie plików, ważność, narzędzie", () => {
  const path = space.file("a.txt", "a");
  const directory = space.path("d");
  space.file("d/x.txt", "x");
  const plan = safety.plans.create({ tool: "Delete", kind: "delete", summary: "usuń", files: [path, directory, space.path("brak")], payload: { paths: [path] } });
  expect(plan.id).toBe("plan-1");
  expect(safety.plans.peek<{ paths: string[] }>("plan-1").payload.paths).toEqual([path]);
  expect(codeOf(() => safety.plans.redeem("plan-1", "Edit"))).toBe("plan_mismatch");
  expect(safety.plans.redeem<{ paths: string[] }>("plan-1", "Delete").payload.paths).toEqual([path]);
  expect(codeOf(() => safety.plans.redeem("plan-1", "Delete"))).toBe("plan_used");
  expect(codeOf(() => safety.plans.peek("plan-9"))).toBe("plan_not_found");
  expect(codeOf(() => safety.plans.peek("../x"))).toBe("plan_not_found");
  const stale = safety.plans.create({ tool: "Delete", kind: "delete", summary: "usuń", files: [path, directory], payload: null });
  expect(stale.id).toBe("plan-2");
  space.file("d/y.txt", "y");
  expect(safety.plans.changed(stale)).toEqual([directory]);
  expect(codeOf(() => safety.plans.redeem(stale.id, "Delete"))).toBe("plan_stale");
  space.host.env["DANACO_TOOLS_SAFETY_PLAN_TTL_S"] = "1";
  const short = safety.plans.create({ tool: "Delete", kind: "delete", summary: "krótki", files: [path], payload: null });
  expect(codeOf(() => safety.plans.redeem(short.id, "Delete"))).toBe("plan_expired");
  space.host.env["DANACO_TOOLS_SAFETY_PLAN_TTL_S"] = "zła";
  const kept = safety.plans.create({ tool: "Delete", kind: "delete", summary: "domyślny", files: [path], payload: null });
  expect(kept.expiresAt - kept.createdAt).toBe(900_000);
  writeFileSync(path, "zmieniony");
  expect(codeOf(() => safety.plans.redeem(kept.id, "Delete"))).toBe("plan_stale");
  expect(fingerprint(space.path("brak"))).toBe("brak");
  symlinkSync("/nie/ma", space.path("martwe"));
  expect(fingerprint(space.path("martwe"))).toBe("inny");
});

test("przeniesienie między systemami plików: kopia drzewa i usunięcie źródła", () => {
  space.file("zrodlo/a.txt", "a");
  space.file("zrodlo/pod/b.txt", "b");
  const refused = (): void => {
    throw Object.assign(new Error("cross-device link not permitted"), { code: "EXDEV" });
  };
  moveEntry(space.path("zrodlo"), space.path("cel/kopia"), refused);
  expect(space.exists("zrodlo")).toBe(false);
  expect(space.read("cel/kopia/a.txt")).toBe("a");
  expect(space.read("cel/kopia/pod/b.txt")).toBe("b");
  const failing = (): void => {
    throw Object.assign(new Error("brak dostępu"), { code: "EACCES" });
  };
  expect(() => moveEntry(space.path("cel/kopia/a.txt"), space.path("inny.txt"), failing)).toThrow("brak dostępu");
  expect(space.exists("cel/kopia/a.txt")).toBe(true);
});

test("cofnięcie powiadamia zarejestrowanych odbiorców o przywróconych ścieżkach", () => {
  const path = space.file("stan.json", "{}\n");
  safety.changes.begin({ summary: "zmiana", tool: "Write" }).write(path, "{\"a\":1}\n").commit();
  const seen: Array<{ paths: readonly string[]; operation: string | null }> = [];
  const release = onRestored((paths, operation) => void seen.push({ paths, operation }));
  safety.changes.undo({ kind: "last" });
  expect(seen).toEqual([{ paths: [path], operation: "op-2" }]);
  release();
  safety.changes.undo({ kind: "operation", id: "op-2" });
  expect(seen).toHaveLength(1);
  expect(space.read("stan.json")).toBe("{\"a\":1}\n");
});

test("przywrócenie katalogu na zajętą ścieżkę podaje sposób zwolnienia ścieżki", () => {
  space.file("dane/a.txt", "a");
  safety.changes.begin({ summary: "usunięcie", tool: "Delete" }).remove(space.path("dane")).commit();
  mkdirSync(space.path("dane"));
  try {
    safety.changes.planUndo({ kind: "last" });
    throw new Error("brak odmowy");
  } catch (failure) {
    expect(failure).toBeInstanceOf(ToolError);
    expect((failure as ToolError).hint).toBe("Usuń bieżący katalog narzędziem Delete (trafi do kosza sesji), a następnie powtórz Undo.");
  }
});
