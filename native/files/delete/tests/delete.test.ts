// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, expect, test } from "bun:test";
import { chmodSync, existsSync, lstatSync, mkdirSync, readFileSync, realpathSync, rmSync, statSync, symlinkSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import type { PermissionDecision, ResultEvent } from "../../../core/index.ts";
import { createHarness, temporarySession } from "../../../core/testing.ts";
import type { TestHarness } from "../../../core/testing.ts";
import { ALARM_MARK } from "../../../safety/index.ts";
import { tools } from "../index.ts";

interface Bench {
  harness: TestHarness;
  root: string;
  file(relative: string, content?: string): string;
  call(input: Record<string, unknown>): Promise<ResultEvent>;
  planId(input: Record<string, unknown>): Promise<string>;
}

const opened: { harness: TestHarness; root: string }[] = [];

function createBench(env: Record<string, string> = {}, permission?: () => Promise<PermissionDecision>): Bench {
  const root = realpathSync(temporarySession("danaco-delete-work-"));
  const harness = createHarness(tools, { program: "files", env: { DANACO_TOOLS_CORE_RESULT_LIMIT: "20000", ...env }, overrides: permission === undefined ? { cwd: root } : { cwd: root, permission } });
  opened.push({ harness, root });
  const call = async (input: Record<string, unknown>): Promise<ResultEvent> => {
    const receipt = harness.executor.submit("Delete", input);
    if (!receipt.accepted) throw new Error(receipt.text);
    return harness.channel.result(receipt.id);
  };
  return {
    harness,
    root,
    call,
    file(relative, content = "treść\n") {
      const path = join(root, relative);
      mkdirSync(dirname(path), { recursive: true });
      writeFileSync(path, content);
      return path;
    },
    async planId(input) {
      const event = await call(input);
      const id = /plan-\d+/.exec(event.text)?.[0];
      if (id === undefined) throw new Error("brak planu: " + event.text);
      return id;
    },
  };
}

function operationId(event: ResultEvent): string {
  return /op-\d+/.exec(event.text)?.[0] ?? "";
}

afterEach(async () => {
  for (const item of opened.splice(0)) {
    await item.harness.executor.shutdown();
    item.harness.cleanup();
    rmSync(item.root, { recursive: true, force: true });
  }
});

test("podgląd niczego nie usuwa, wykonanie przenosi do kosza, restore przywraca", async () => {
  const bench = createBench();
  const path = bench.file("notes.txt", "alfa\n");
  const preview = await bench.call({ paths: ["notes.txt"] });
  expect(preview.text).toStartWith("PODGLĄD plan-1: usunięcie do kosza sesji — pozycji 1, plików 1, 5 B");
  expect(preview.text).toContain("brak pozostałych odwołań");
  expect(existsSync(path)).toBe(true);
  const applied = await bench.call({ action: "apply", plan_id: "plan-1" });
  expect(applied.isError).toBe(false);
  expect(applied.text).toStartWith("op-1 usunięto do kosza sesji: pozycji 1");
  expect(applied.text).toContain("Delete action=restore operation_id=op-1");
  expect(existsSync(path)).toBe(false);
  const listed = await bench.call({ action: "list" });
  expect(listed.text).toContain("Kosz sesji: pozycji 1");
  expect(listed.text).toContain("op-1");
  expect(listed.text).toContain(path);
  const restored = await bench.call({ action: "restore", operation_id: "op-1" });
  expect(restored.text).toContain("przywrócono z kosza sesji: pozycji 1 (op-1)");
  expect(readFileSync(path, "utf8")).toBe("alfa\n");
  expect((await bench.call({ action: "list" })).text).toBe("Kosz sesji jest pusty.");
  expect((await bench.call({ action: "list", restored: true })).text).toContain("[przywrócono: op-2]");
  expect((await bench.call({ action: "restore", operation_id: "op-1" })).text).toStartWith("Bez zmian");
});

test("usunięte pozycje leżą wyłącznie w katalogu sesji", async () => {
  const bench = createBench();
  bench.file("a.bin", "x");
  await bench.call({ action: "apply", plan_id: await bench.planId({ paths: ["a.bin"] }) });
  const trash = join(bench.harness.sessionDir, "native", "safety", "operations", "op-1", "trash-0", "a.bin");
  expect(readFileSync(trash, "utf8")).toBe("x");
});

test("wykonanie bez planu i z nieznanym planem jest odrzucane", async () => {
  const bench = createBench();
  bench.file("a.txt");
  const receipt = bench.harness.executor.submit("Delete", { action: "apply" });
  expect(receipt.accepted).toBe(false);
  const unknown = await bench.call({ action: "apply", plan_id: "plan-9" });
  expect(unknown.text).toStartWith("ERR plan_not_found");
  const direct = bench.harness.executor.submit("Delete", { action: "apply", paths: ["a.txt"] });
  expect(direct.accepted).toBe(false);
  expect(existsSync(join(bench.root, "a.txt"))).toBe(true);
});

test("plan traci ważność po zmianie pliku i jest jednorazowy", async () => {
  const bench = createBench();
  const path = bench.file("a.txt", "jeden\n");
  const stale = await bench.planId({ paths: ["a.txt"] });
  writeFileSync(path, "dwa\n");
  const refused = await bench.call({ action: "apply", plan_id: stale });
  expect(refused.text).toStartWith("ERR plan_stale");
  expect(refused.text).toContain(path);
  expect(existsSync(path)).toBe(true);
  const fresh = await bench.planId({ paths: ["a.txt"] });
  expect((await bench.call({ action: "apply", plan_id: fresh })).isError).toBe(false);
  expect((await bench.call({ action: "apply", plan_id: fresh })).text).toStartWith("ERR plan_used");
});

test("pozostawione odwołania dają alarm i wstrzymują usunięcie do potwierdzenia", async () => {
  const bench = createBench();
  const helper = bench.file("src/helper.ts", "export const value = 1;\n");
  bench.file("src/app.ts", 'import { value } from "./helper";\nconsole.log(value);\n');
  bench.file("README.md", "Moduł `src/helper.ts` liczy wartość.\n");
  bench.file("src/other.ts", "const helper = 2; // przypadkowa zbieżność nazwy\n");
  const preview = await bench.call({ paths: ["src/helper.ts"] });
  expect(preview.text).toStartWith(ALARM_MARK);
  expect(preview.text).toContain("odwołanie w src/app.ts (w. 1): miejsce użycia");
  expect(preview.text).toContain("odwołanie w README.md");
  expect(preview.text).not.toContain("other.ts");
  expect(preview.text).toContain("Kontrola kompletności: pozostałe odwołania do „helper.ts”: 2");
  const blocked = await bench.call({ action: "apply", plan_id: "plan-1" });
  expect(blocked.isError).toBe(true);
  expect(blocked.text).toStartWith(ALARM_MARK);
  expect(existsSync(helper)).toBe(true);
  const partial = await bench.call({ action: "apply", plan_id: "plan-1", intended: ["src/app.ts"] });
  expect(partial.text).toStartWith(ALARM_MARK);
  expect(partial.text).not.toContain("src/app.ts (w. 1)");
  const applied = await bench.call({ action: "apply", plan_id: "plan-1", intended: ["src/app.ts", "README.md"] });
  expect(applied.isError).toBe(false);
  expect(applied.text).toContain("pozostałe odwołania do „helper.ts”: 2");
  expect(existsSync(helper)).toBe(false);
});

test("kontrolę odwołań wyłącza parametr oraz ustawienie Operatora", async () => {
  const bench = createBench();
  bench.file("src/helper.ts");
  bench.file("src/app.ts", 'import "./helper";\n');
  const preview = await bench.call({ paths: ["src/helper.ts"], check_references: false });
  expect(preview.text).toStartWith("PODGLĄD");
  expect(preview.text).toContain("Kontrola kompletności: wyłączona.");
  const operator = createBench({ DANACO_TOOLS_FILES_DELETE_REFERENCES: "0" });
  operator.file("src/helper.ts");
  operator.file("src/app.ts", 'import "./helper";\n');
  expect((await operator.call({ paths: ["src/helper.ts"] })).text).toContain("Kontrola kompletności: wyłączona.");
});

test("katalog niepusty wymaga recursive, a przywrócenie odtwarza zawartość", async () => {
  const bench = createBench();
  bench.file("build/a.js", "a");
  bench.file("build/deep/b.js", "bb");
  mkdirSync(join(bench.root, "empty"));
  const refused = await bench.call({ paths: ["build"] });
  expect(refused.text).toStartWith("ERR recursive_required");
  expect((await bench.call({ paths: ["empty"] })).text).toStartWith("PODGLĄD");
  const preview = await bench.call({ paths: ["build", "build/a.js"], recursive: true, check_references: false });
  expect(preview.text).toContain("pozycji 1, plików 2, 3 B");
  expect(preview.text).toContain("katalog " + join(bench.root, "build") + " (plików 2, 3 B)");
  const applied = await bench.call({ action: "apply", plan_id: /plan-\d+/.exec(preview.text)?.[0] });
  expect(existsSync(join(bench.root, "build"))).toBe(false);
  await bench.call({ action: "restore", operation_id: operationId(applied) });
  expect(readFileSync(join(bench.root, "build/deep/b.js"), "utf8")).toBe("bb");
});

test("ścieżki chronione i niedozwolone są odrzucane", async () => {
  const bench = createBench();
  bench.file(".env", "KLUCZ=1\n");
  bench.file("conf/.env", "KLUCZ=1\n");
  bench.file("conf/app.json", "{}");
  mkdirSync(join(bench.root, ".git"));
  expect((await bench.call({ paths: [".env"] })).text).toStartWith("ERR protected_path");
  expect((await bench.call({ paths: ["conf"], recursive: true })).text).toStartWith("ERR protected_path");
  expect((await bench.call({ paths: ["."], recursive: true })).text).toContain("katalog roboczy");
  expect((await bench.call({ paths: [dirname(bench.root)], recursive: true })).text).toStartWith("ERR refused_path");
  expect((await bench.call({ paths: [".git"] })).text).toStartWith("ERR protected_path");
  expect((await bench.call({ paths: [bench.harness.sessionDir], recursive: true })).text).toContain("katalog sesji");
  expect((await bench.call({ paths: [join(bench.harness.sessionDir, "native")], recursive: true })).text).toContain("katalog sesji");
  expect((await bench.call({ paths: ["/"], recursive: true })).text).toStartWith("ERR refused_path");
  expect(existsSync(join(bench.root, "conf/app.json"))).toBe(true);
});

test("wzorce nazw, nieistniejące ścieżki i tryb skip", async () => {
  const bench = createBench();
  bench.file("logs/a.log");
  bench.file("logs/b.log");
  bench.file("logs/keep.txt");
  const missing = await bench.call({ paths: ["nope.txt"] });
  expect(missing.text).toStartWith("ERR not_found");
  expect((await bench.call({ paths: ["*.zip"] })).text).toStartWith("ERR not_found");
  expect((await bench.call({ paths: ["nope.txt"], on_missing: "skip" })).text).toStartWith("Bez zmian");
  expect((await bench.call({ paths: ["brak/*.log"], on_missing: "skip" })).text).toStartWith("Bez zmian");
  const preview = await bench.call({ paths: ["logs/*.log", "nope.txt"], on_missing: "skip", check_references: false });
  expect(preview.text).toContain("pozycji 2, plików 2");
  expect(preview.text).toContain("pominięto nieistniejące: nope.txt");
  await bench.call({ action: "apply", plan_id: /plan-\d+/.exec(preview.text)?.[0] });
  expect(existsSync(join(bench.root, "logs/a.log"))).toBe(false);
  expect(existsSync(join(bench.root, "logs/keep.txt"))).toBe(true);
});

test("przywrócenie wybranych pozycji, konflikt i wymuszenie", async () => {
  const bench = createBench();
  const first = bench.file("a.txt", "a\n");
  const second = bench.file("b.txt", "b\n");
  const applied = await bench.call({ action: "apply", plan_id: await bench.planId({ paths: ["a.txt", "b.txt"], check_references: false }) });
  const id = operationId(applied);
  expect((await bench.call({ action: "restore", operation_id: id, paths: ["c.txt"] })).text).toStartWith("ERR not_in_trash");
  const one = await bench.call({ action: "restore", operation_id: id, paths: ["a.txt"] });
  expect(one.isError).toBe(false);
  expect(existsSync(first)).toBe(true);
  expect(existsSync(second)).toBe(false);
  expect((await bench.call({ action: "list" })).text).toContain("Kosz sesji: pozycji 1");
  writeFileSync(second, "nowa\n");
  expect((await bench.call({ action: "restore", operation_id: id })).text).toStartWith("ERR conflict");
  expect(readFileSync(second, "utf8")).toBe("nowa\n");
  const forced = await bench.call({ action: "restore", operation_id: id, force: true });
  expect(forced.isError).toBe(false);
  expect(readFileSync(second, "utf8")).toBe("b\n");
});

test("restore odrzuca operację bez usunięć", async () => {
  const bench = createBench();
  bench.file("a.txt");
  const applied = await bench.call({ action: "apply", plan_id: await bench.planId({ paths: ["a.txt"] }) });
  const restored = await bench.call({ action: "restore", operation_id: operationId(applied) });
  const undoOperation = /^op-\d+/.exec(restored.text)?.[0];
  expect((await bench.call({ action: "restore", operation_id: undoOperation })).text).toStartWith("ERR not_deletion");
});

test("limity Operatora: liczba plików, rozmiar i katalogi dozwolone", async () => {
  const bench = createBench({ DANACO_TOOLS_FILES_DELETE_MAX_ENTRIES: "2" });
  for (const name of ["a", "b", "c"]) bench.file("many/" + name);
  bench.file("x1");
  bench.file("x2");
  bench.file("x3");
  expect((await bench.call({ paths: ["many"], recursive: true })).text).toStartWith("ERR too_large");
  expect((await bench.call({ paths: ["x1", "x2", "x3"] })).text).toStartWith("ERR too_large");
  const bytes = createBench({ DANACO_TOOLS_FILES_DELETE_MAX_BYTES: "4" });
  bytes.file("big.bin", "0123456789");
  expect((await bytes.call({ paths: ["big.bin"] })).text).toStartWith("ERR too_large");
  const scoped = createBench({ DANACO_TOOLS_FILES_DELETE_ROOTS: "/nonexistent-root" });
  scoped.file("a.txt");
  expect((await scoped.call({ paths: ["a.txt"] })).text).toContain("poza katalogami dozwolonymi przez Operatora");
  const allowed = createBench();
  allowed.harness.env["DANACO_TOOLS_FILES_DELETE_ROOTS"] = join(allowed.root, "tmp");
  allowed.file("tmp/a.txt");
  allowed.file("b.txt");
  expect((await allowed.call({ paths: ["tmp/a.txt"] })).text).toStartWith("PODGLĄD");
  expect((await allowed.call({ paths: ["b.txt"] })).text).toStartWith("ERR refused_path");
});

test("dowiązanie jest usuwane bez naruszenia celu", async () => {
  const bench = createBench();
  const target = bench.file("data/real.txt", "dane\n");
  const link = join(bench.root, "link.txt");
  symlinkSync(target, link);
  const preview = await bench.call({ paths: ["link.txt"], check_references: false });
  expect(preview.text).toContain("dowiązanie " + link);
  await bench.call({ action: "apply", plan_id: /plan-\d+/.exec(preview.text)?.[0] });
  expect(() => lstatSync(link)).toThrow();
  expect(readFileSync(target, "utf8")).toBe("dane\n");
});

test("brak zgody zatrzymuje usunięcie i przywrócenie", async () => {
  let allow = false;
  const bench = createBench({}, async () => (allow ? { behavior: "allow" } : { behavior: "deny", reason: "odmowa testowa" }));
  const path = bench.file("a.txt");
  const plan = await bench.planId({ paths: ["a.txt"] });
  const denied = await bench.call({ action: "apply", plan_id: plan });
  expect(denied.text).toStartWith("ERR permission_denied");
  expect(denied.text).toContain("odmowa testowa");
  expect(existsSync(path)).toBe(true);
  allow = true;
  const applied = await bench.call({ action: "apply", plan_id: plan });
  allow = false;
  expect((await bench.call({ action: "restore", operation_id: operationId(applied) })).text).toStartWith("ERR permission_denied");
  expect(existsSync(path)).toBe(false);
});

test("wykaz kosza ogranicza liczbę pozycji", async () => {
  const bench = createBench();
  for (const name of ["a.txt", "b.txt", "c.txt"]) {
    bench.file(name);
    await bench.call({ action: "apply", plan_id: await bench.planId({ paths: [name], check_references: false }) });
  }
  const listed = await bench.call({ action: "list", limit: 2 });
  expect(listed.text).toContain("Kosz sesji: pozycji 3");
  expect(listed.text).toContain("… oraz 1 starszych");
});

test("wynik domyślny mieści się w limicie 1000 znaków, a pełny trafia do pliku sesji", async () => {
  const bench = createBench({ DANACO_TOOLS_CORE_RESULT_LIMIT: "1000" });
  for (let index = 0; index < 40; index += 1) bench.file("src/module" + String(index) + ".ts", 'import "./shared";\n');
  bench.file("src/shared.ts");
  const preview = await bench.call({ paths: ["src/shared.ts"] });
  expect(preview.text).toStartWith(ALARM_MARK);
  expect(preview.omitted).toBeGreaterThan(0);
  expect(preview.text).toContain("Wykonanie: Delete action=apply plan_id=plan-1");
  expect(preview.resultPath.startsWith(join(bench.harness.sessionDir, "native", "results"))).toBe(true);
  expect(readFileSync(preview.resultPath, "utf8")).toContain("PODGLĄD plan-1");
});

test("przywrócenie odtwarza bajty pliku ze znacznikiem BOM i końcami CRLF, prawa pliku oraz dowiązanie", async () => {
  const bench = createBench();
  const bytes = Buffer.concat([Buffer.from("\uFEFFa\r\nb\r\n", "utf8"), Buffer.from([0x00, 0xff, 0xfe])]);
  const path = join(bench.root, "data", "a.bin");
  mkdirSync(dirname(path), { recursive: true });
  writeFileSync(path, bytes);
  chmodSync(path, 0o751);
  const target = bench.file("data/real.txt", "dane\r\n");
  const link = join(bench.root, "data", "link.txt");
  symlinkSync(target, link);
  const plan = await bench.planId({ paths: ["data"], recursive: true, check_references: false });
  expect((await bench.call({ action: "apply", plan_id: plan })).isError).toBe(false);
  expect(existsSync(path)).toBe(false);
  expect((await bench.call({ action: "restore", operation_id: "op-1" })).text).toContain("przywrócono z kosza sesji");
  expect(readFileSync(path).equals(bytes)).toBe(true);
  expect(statSync(path).mode & 0o777).toBe(0o751);
  expect(lstatSync(link).isSymbolicLink()).toBe(true);
  expect(readFileSync(link, "utf8")).toBe("dane\r\n");
});
