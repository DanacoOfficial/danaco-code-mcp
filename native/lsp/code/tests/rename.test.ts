// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, expect, test } from "bun:test";
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { ALARM_MARK } from "../../../safety/index.ts";
import { closeBenches, createBench, languageStub, planOf } from "./support.ts";
import type { Bench } from "./support.ts";

const MATH = "export function total(values: number[]): number {\n  return values.reduce((sum, value) => sum + value, 0);\n}\n\nexport function mean(values: number[]): number {\n  return total(values) / values.length;\n}\n";
const APP = 'import { total } from "./math.ts";\n\n// total liczy sumę\nexport const label = "total";\nexport const result = total([1, 2]);\nexport const totalCount = 2;\n';
const SPEC = 'import { total } from "../src/math.ts";\n\nexport const checked = total([3]) === 3;\n';

function project(bench: Bench): void {
  bench.file("package.json", "{}\n");
  bench.file("src/math.ts", MATH);
  bench.file("src/app.ts", APP);
  bench.file("tests/math.test.ts", SPEC);
  bench.file("README.md", "Funkcja `total` sumuje wartości.\n");
}

afterEach(closeBenches);

test("zmiana semantyczna obejmuje definicję, importy i użycia jedną operacją po podglądzie", async () => {
  const stub = languageStub();
  const bench = createBench({ services: { lsp: stub } });
  project(bench);
  const preview = await bench.call("CodeRename", { file: "src/math.ts", symbol: "total", new_name: "sumAll" });
  expect(preview.text).toStartWith("PODGLĄD plan-1: total → sumAll, plików 3, zmian 6 (serwer języka: stub-ls)");
  expect(preview.text).toContain("  src/app.ts 2");
  expect(preview.text).toContain("-export function total(values: number[]): number {");
  expect(preview.text).toContain("+export function sumAll(values: number[]): number {");
  expect(preview.text).toContain("pozostałe odwołania do „total”: 3");
  expect(preview.text).toContain("dokumentacja: " + bench.path("README.md") + ":1");
  expect(bench.read("src/math.ts")).toBe(MATH);
  expect(stub.calls[0]).toMatchObject({ file: bench.path("src/math.ts"), line: 1, column: 17, newName: "sumAll", root: bench.root, timeoutMs: 20000 });
  const applied = await bench.call("CodeRename", { action: "apply", plan_id: "plan-1" });
  expect(applied.isError).toBe(false);
  expect(applied.text).toStartWith("op-1 total → sumAll: plików 3, zmian 6");
  expect(applied.text).toContain("Cofnięcie: Undo action=operation operation_id=op-1");
  expect(applied.text).toContain("[komentarz]");
  expect(bench.read("src/math.ts")).toBe(MATH.replaceAll("total", "sumAll"));
  expect(bench.read("src/app.ts")).toBe('import { sumAll } from "./math.ts";\n\n// total liczy sumę\nexport const label = "total";\nexport const result = sumAll([1, 2]);\nexport const totalCount = 2;\n');
  expect(bench.read("tests/math.test.ts")).toBe(SPEC.replaceAll("total", "sumAll"));
  const undone = await bench.call("Undo", { action: "operation", operation_id: "op-1" });
  const undoPlan = planOf(undone);
  await bench.call("Undo", { action: "operation", operation_id: "op-1", plan_id: undoPlan });
  expect(bench.read("src/math.ts")).toBe(MATH);
  expect(bench.read("src/app.ts")).toBe(APP);
});

test("pełna różnica trafia do pliku sesji, a próbkę ogranicza diff_lines", async () => {
  const bench = createBench({ services: { lsp: languageStub() } });
  project(bench);
  const preview = await bench.call("CodeRename", { file: "src/math.ts", symbol: "total", new_name: "sumAll", diff_lines: 2 });
  const diffPath = join(bench.harness.sessionDir, "native", "lsp", "rename", "plan-1.diff");
  expect(preview.text).toContain("pełna: " + diffPath);
  expect(readFileSync(diffPath, "utf8")).toContain("+export const result = sumAll([1, 2]);");
  expect(preview.text).not.toContain("+export const result = sumAll([1, 2]);");
  const silent = await bench.call("CodeRename", { file: "src/math.ts", symbol: "total", new_name: "sumAll", diff_lines: 0 });
  expect(silent.text).not.toContain("--- src/math.ts");
});

test("wykonanie wymaga planu, plan jest jednorazowy i traci ważność po zmianie pliku", async () => {
  const bench = createBench({ services: { lsp: languageStub() } });
  project(bench);
  expect(bench.harness.executor.submit("CodeRename", { action: "apply" }).accepted).toBe(false);
  expect(bench.harness.executor.submit("CodeRename", { action: "apply", file: "src/math.ts", new_name: "x" }).accepted).toBe(false);
  expect((await bench.call("CodeRename", { action: "apply", plan_id: "plan-7" })).text).toStartWith("ERR plan_not_found");
  const stale = planOf(await bench.call("CodeRename", { file: "src/math.ts", symbol: "total", new_name: "sumAll" }));
  writeFileSync(bench.path("src/app.ts"), APP + "// dopisek\n");
  const refused = await bench.call("CodeRename", { action: "apply", plan_id: stale });
  expect(refused.text).toStartWith("ERR plan_stale");
  expect(refused.text).toContain(bench.path("src/app.ts"));
  expect(bench.read("src/math.ts")).toBe(MATH);
  const fresh = planOf(await bench.call("CodeRename", { file: "src/math.ts", symbol: "total", new_name: "sumAll" }));
  expect((await bench.call("CodeRename", { action: "apply", plan_id: fresh })).isError).toBe(false);
  expect((await bench.call("CodeRename", { action: "apply", plan_id: fresh })).text).toStartWith("ERR plan_used");
});

test("bez serwera języka zamienia cały identyfikator w kodzie i oznacza analizę tekstową", async () => {
  const bench = createBench();
  project(bench);
  bench.file("notes/total.py", "total = 1\n");
  const preview = await bench.call("CodeRename", { file: "src/math.ts", line: 1, column: 18, new_name: "sumAll" });
  expect(preview.text).toStartWith("PODGLĄD plan-1: total → sumAll, plików 3, zmian 6 (analiza tekstowa bez serwera języka");
  await bench.call("CodeRename", { action: "apply", plan_id: "plan-1" });
  expect(bench.read("src/app.ts")).toContain("// total liczy sumę");
  expect(bench.read("src/app.ts")).toContain('label = "total"');
  expect(bench.read("src/app.ts")).toContain("totalCount = 2");
  expect(bench.read("src/app.ts")).toContain("sumAll([1, 2])");
  expect(bench.read("notes/total.py")).toBe("total = 1\n");
});

test("include_comments i include_strings rozszerzają zamianę", async () => {
  const bench = createBench({ services: { lsp: languageStub() } });
  project(bench);
  const preview = await bench.call("CodeRename", { file: "src/math.ts", symbol: "total", new_name: "sumAll", include_comments: true, include_strings: true });
  expect(preview.text).toContain("plików 3, zmian 8");
  await bench.call("CodeRename", { action: "apply", plan_id: planOf(preview) });
  expect(bench.read("src/app.ts")).toContain("// sumAll liczy sumę");
  expect(bench.read("src/app.ts")).toContain('label = "sumAll"');
  const text = createBench();
  project(text);
  const second = await text.call("CodeRename", { file: "src/math.ts", symbol: "total", new_name: "sumAll", analysis: "text", include_comments: true });
  expect(second.text).toContain("zmian 7");
});

test("plik poza zakresem wstrzymuje wykonanie alarmem do potwierdzenia", async () => {
  const bench = createBench({ services: { lsp: languageStub() } });
  project(bench);
  const preview = await bench.call("CodeRename", { file: "src/math.ts", symbol: "total", new_name: "sumAll", scope: ["src"] });
  expect(preview.text).toStartWith(ALARM_MARK);
  expect(preview.text).toContain("plik " + bench.path("tests/math.test.ts") + ": poza zakresem");
  expect(preview.text).toContain("PODGLĄD plan-1");
  const blocked = await bench.call("CodeRename", { action: "apply", plan_id: "plan-1" });
  expect(blocked.isError).toBe(true);
  expect(blocked.text).toStartWith(ALARM_MARK);
  expect(bench.read("src/math.ts")).toBe(MATH);
  const applied = await bench.call("CodeRename", { action: "apply", plan_id: "plan-1", intended: [bench.path("tests/math.test.ts")] });
  expect(applied.isError).toBe(false);
  expect(bench.read("tests/math.test.ts")).toContain("sumAll");
});

test("kolizja z istniejącą nazwą daje alarm", async () => {
  const bench = createBench({ services: { lsp: languageStub() } });
  project(bench);
  const preview = await bench.call("CodeRename", { file: "src/math.ts", symbol: "total", new_name: "mean" });
  expect(preview.text).toStartWith(ALARM_MARK);
  expect(preview.text).toContain("kolizja z istniejącą nazwą mean (w. 5)");
  const blocked = await bench.call("CodeRename", { action: "apply", plan_id: planOf(preview) });
  expect(blocked.isError).toBe(true);
  expect(bench.read("src/math.ts")).toBe(MATH);
});

test("analiza tekstowa alarmuje o innych definicjach tej samej nazwy", async () => {
  const bench = createBench();
  project(bench);
  bench.file("src/report.ts", "export function total(): string {\n  return \"raport\";\n}\n");
  const preview = await bench.call("CodeRename", { file: "src/math.ts", symbol: "total", new_name: "sumAll" });
  expect(preview.text).toStartWith(ALARM_MARK);
  expect(preview.text).toContain(bench.path("src/report.ts"));
  expect(preview.text).toContain("inna definicja: total (w. 1–3)");
  expect((await bench.call("CodeRename", { action: "apply", plan_id: "plan-1" })).isError).toBe(true);
  expect(bench.read("src/report.ts")).toContain("function total()");
  const applied = await bench.call("CodeRename", { action: "apply", plan_id: "plan-1", intended: ["total"] });
  expect(applied.isError).toBe(false);
  expect(bench.read("src/report.ts")).toContain("function sumAll()");
});

test("zmiana serwera inna niż nazwa wymaga potwierdzenia", async () => {
  const stub = languageStub({ extra: (request) => [{ path: join(request.root, "src/app.ts"), line: 6, column: 1, endLine: 6, endColumn: 7, newText: "declare" }] });
  const bench = createBench({ services: { lsp: stub } });
  project(bench);
  const preview = await bench.call("CodeRename", { file: "src/math.ts", symbol: "total", new_name: "sumAll" });
  expect(preview.text).toStartWith(ALARM_MARK);
  expect(preview.text).toContain("zmiana inna niż nazwa L6 (w. 6)");
  const applied = await bench.call("CodeRename", { action: "apply", plan_id: "plan-1", intended: ["L6"] });
  expect(applied.isError).toBe(false);
  expect(bench.read("src/app.ts")).toContain("declare const totalCount");
});

test("nowy błąd diagnostyki po zapisie wycofuje wszystkie pliki", async () => {
  const stub = languageStub({ diagnostics: (file) => (readFileSync(file, "utf8").includes("sumAll(values)") ? [{ line: 6, column: 10, message: "symbol nieznany" }] : [{ line: 1, column: 1, message: "ostrzeżenie", severity: "warning" }]) });
  const bench = createBench({ services: { lsp: stub } });
  project(bench);
  const plan = planOf(await bench.call("CodeRename", { file: "src/math.ts", symbol: "total", new_name: "sumAll" }));
  const outcome = await bench.call("CodeRename", { action: "apply", plan_id: plan });
  expect(outcome.isError).toBe(true);
  expect(outcome.text).toStartWith("WYCOFANO op-1");
  expect(outcome.text).toContain("src/math.ts:6:10 symbol nieznany [lsp]");
  expect(bench.read("src/math.ts")).toBe(MATH);
  expect(bench.read("src/app.ts")).toBe(APP);
  expect(bench.read("tests/math.test.ts")).toBe(SPEC);
});

test("adresowanie strukturalne i błędy wskazania symbolu", async () => {
  const service = languageStub();
  const bench = createBench({ services: { lsp: service } });
  bench.file("src/calc.ts", "export class Calc {\n  total(): number {\n    return 1;\n  }\n}\n\nexport function total(): number {\n  return new Calc().total();\n}\n");
  const stub = bench.harness.executor;
  const qualified = await bench.call("CodeRename", { file: "src/calc.ts", symbol: "Calc.total", new_name: "sum", analysis: "semantic" });
  expect(qualified.text).toContain("PODGLĄD plan-1: total → sum");
  expect(stub.submit("CodeRename", { file: "src/calc.ts", new_name: "" }).accepted).toBe(false);
  expect(service.calls.at(-1)).toMatchObject({ line: 2, column: 3 });
  await bench.call("CodeRename", { file: "src/calc.ts", symbol: "total", new_name: "sum" });
  expect(service.calls.at(-1)).toMatchObject({ line: 7, column: 17 });
  expect((await bench.call("CodeRename", { file: "src/calc.ts", symbol: "missing", new_name: "sum" })).text).toStartWith("ERR element_not_found");
  expect((await bench.call("CodeRename", { file: "src/calc.ts", new_name: "sum" })).text).toStartWith("ERR invalid_argument");
  expect((await bench.call("CodeRename", { file: "src/calc.ts", line: 99, new_name: "sum" })).text).toStartWith("ERR invalid_argument");
  expect((await bench.call("CodeRename", { file: "src/calc.ts", line: 5, column: 1, new_name: "sum" })).text).toStartWith("ERR no_symbol");
  expect((await bench.call("CodeRename", { file: "src/calc.ts", symbol: "Calc", new_name: "2calc" })).text).toContain("nie jest poprawnym identyfikatorem");
  expect((await bench.call("CodeRename", { file: "src/calc.ts", symbol: "Calc", new_name: "Calc" })).text).toContain("taka sama jak obecna");
  expect((await bench.call("CodeRename", { file: "src/brak.ts", symbol: "Calc", new_name: "Other" })).isError).toBe(true);
});

test("tryb semantic bez serwera oraz wyłączenie zamiany tekstowej przez Operatora", async () => {
  const bench = createBench({ services: { lsp: languageStub({ unsupported: true }) } });
  project(bench);
  expect((await bench.call("CodeRename", { file: "src/math.ts", symbol: "total", new_name: "sumAll", analysis: "semantic" })).text).toStartWith("ERR language_server_unavailable");
  expect((await bench.call("CodeRename", { file: "src/math.ts", symbol: "total", new_name: "sumAll" })).text).toContain("analiza tekstowa");
  const operator = createBench({ env: { DANACO_TOOLS_LSP_RENAME_TEXT: "0", DANACO_TOOLS_LSP_RENAME_TIMEOUT_S: "5" } });
  project(operator);
  const refused = await operator.call("CodeRename", { file: "src/math.ts", symbol: "total", new_name: "sumAll" });
  expect(refused.text).toStartWith("ERR language_server_unavailable");
  expect(refused.text).toContain("wyłączona przez Operatora");
});

test("limit plików Operatora, ścieżki chronione i brak wystąpień", async () => {
  const limited = createBench({ env: { DANACO_TOOLS_LSP_RENAME_MAX_FILES: "2" } });
  project(limited);
  expect((await limited.call("CodeRename", { file: "src/math.ts", symbol: "total", new_name: "sumAll" })).text).toStartWith("ERR too_many_files");
  const stub = languageStub({ extra: (request) => [{ path: join(request.root, ".env"), line: 1, column: 1, endLine: 1, endColumn: 2, newText: "x" }] });
  const guarded = createBench({ services: { lsp: stub } });
  project(guarded);
  guarded.file(".env", "A=1\n");
  expect((await guarded.call("CodeRename", { file: "src/math.ts", symbol: "total", new_name: "sumAll" })).text).toStartWith("ERR protected_path");
  const empty = createBench({ services: { lsp: { rename: async () => ({ edits: [], server: "stub-ls" }) } } });
  project(empty);
  expect((await empty.call("CodeRename", { file: "src/math.ts", symbol: "total", new_name: "sumAll" })).text).toStartWith("Bez zmian");
  const broken = createBench({ services: { lsp: { rename: async (request: { file: string }) => ({ edits: [{ path: request.file, line: 400, column: 1, endLine: 400, endColumn: 2, newText: "x" }], server: "stub-ls" }) } } });
  project(broken);
  expect((await broken.call("CodeRename", { file: "src/math.ts", symbol: "total", new_name: "sumAll" })).text).toStartWith("ERR invalid_edit");
});

test("brak zgody zatrzymuje zapis, plan pozostaje ważny", async () => {
  let allow = false;
  const bench = createBench({ services: { lsp: languageStub() }, permission: async () => (allow ? { behavior: "allow" } : { behavior: "deny", reason: "odmowa testowa" }) });
  project(bench);
  const plan = planOf(await bench.call("CodeRename", { file: "src/math.ts", symbol: "total", new_name: "sumAll" }));
  expect((await bench.call("CodeRename", { action: "apply", plan_id: plan })).text).toStartWith("ERR permission_denied");
  expect(bench.read("src/math.ts")).toBe(MATH);
  allow = true;
  expect((await bench.call("CodeRename", { action: "apply", plan_id: plan })).isError).toBe(false);
  expect(existsSync(join(bench.harness.sessionDir, "native", "safety", "operations", "op-1", "operation.json"))).toBe(true);
});

test("wynik domyślny zachowuje początek i koniec podglądu w limicie 1000 znaków", async () => {
  const bench = createBench({ env: { DANACO_TOOLS_CORE_RESULT_LIMIT: "1000" }, services: { lsp: languageStub() } });
  project(bench);
  for (let index = 0; index < 30; index += 1) bench.file("src/use" + String(index) + ".ts", 'import { total } from "./math.ts";\nexport const value' + String(index) + " = total([]);\n");
  const preview = await bench.call("CodeRename", { file: "src/math.ts", symbol: "total", new_name: "sumAll" });
  expect(preview.omitted).toBeGreaterThan(0);
  expect(preview.text).toStartWith("PODGLĄD plan-1: total → sumAll, plików 33");
  expect(preview.text).toContain("Wykonanie: CodeRename action=apply plan_id=plan-1");
});
