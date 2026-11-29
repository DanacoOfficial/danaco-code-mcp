// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, beforeEach, describe, expect, test } from "bun:test";
import { createBench } from "./helpers.ts";
import type { Bench } from "./helpers.ts";

const A = 'export function total(user: number) {\n  return user + 1;\n}\n\nexport function label() {\n  return "user"; // user\n}\n';
const B = 'import { total } from "./a";\n\nexport function report(user: number) {\n  const username = "x";\n  return total(user) + username.length;\n}\n';
const C = "export const user = 3;\nexport const limit = 10;\n";

let bench: Bench;

function seed(target: Bench): void {
  target.file("package.json", "{}\n");
  target.file("src/a.ts", A);
  target.file("src/b.ts", B);
  target.file("src/c.ts", C);
  target.file("docs/api.md", "Parametr user to liczba.\n");
}

function planId(text: string): string {
  return /^(plan-\d+):/.exec(text)?.[1] ?? "";
}

beforeEach(() => {
  bench = createBench();
  seed(bench);
});

afterEach(async () => {
  await bench.cleanup();
});

describe("Edit plan i apply: zamiana masowa", () => {
  test("podgląd podaje plan, pliki, liczbę zmian, próbkę różnic i pozostawione odwołania; niczego nie zapisuje", async () => {
    const event = await bench.call("Edit", { action: "plan", glob: "src/**/*.ts", old_string: "user", new_string: "account" });
    expect(event.isError).toBe(false);
    const lines = event.text.split("\n");
    expect(lines[0]).toMatch(/^plan-1: plików 3, zmian 5 \(\+5 -5\); nic nie zapisano — wykonanie: action=apply plan_id=plan-1$/);
    expect(lines[1]).toContain("pozostałe odwołania do „user”");
    expect(event.text).toContain("api.md");
    expect(event.text).toContain(bench.path("src") + "/\n  a.ts 2\n  b.ts 2\n  c.ts 1");
    expect(event.text).toContain("pominięto wystąpienia: 2 w komentarzach i napisach, 2 jako część dłuższego identyfikatora");
    expect(event.text).toContain("@ a.ts\n-1 export function total(user: number) {");
    expect(event.text).toContain("+1 export function total(account: number) {");
    expect(bench.read("src/a.ts")).toBe(A);
    expect(bench.read("src/b.ts")).toBe(B);
    expect(bench.read("src/c.ts")).toBe(C);
  });

  test("wykonanie z planem stosuje dokładnie zmiany z podglądu jedną operacją, którą cofa undo", async () => {
    const plan = await bench.call("Edit", { action: "plan", glob: "src/**/*.ts", old_string: "user", new_string: "account" });
    const done = await bench.call("Edit", { action: "apply", plan_id: planId(plan.text) });
    expect(done.isError).toBe(false);
    expect(done.text.split("\n")[0]).toBe("OK plan-1 plików 3 zmian 5 +5 -5 op=op-1");
    expect(done.text).toContain("pozostałe odwołania do „user”");
    expect(bench.read("src/a.ts")).toBe(A.replace("total(user: number)", "total(account: number)").replace("return user + 1", "return account + 1"));
    expect(bench.read("src/b.ts")).toBe(B.replace("report(user: number)", "report(account: number)").replace("total(user)", "total(account)"));
    expect(bench.read("src/c.ts")).toBe(C.replace("const user", "const account"));
    expect(bench.read("docs/api.md")).toBe("Parametr user to liczba.\n");
    const again = await bench.call("Edit", { action: "apply", plan_id: "plan-1" });
    expect(again.text).toStartWith("ERR plan_used");
    const undone = await bench.call("Edit", { file_path: bench.path("src/a.ts"), undo: "op-1" });
    expect(undone.text).toStartWith("OK cofnięto op-1 plików 3");
    expect(bench.read("src/a.ts")).toBe(A);
    expect(bench.read("src/b.ts")).toBe(B);
    expect(bench.read("src/c.ts")).toBe(C);
  });

  test("wykonanie bez planu jest odrzucone, a plan traci ważność po zmianie pliku", async () => {
    const missing = await bench.call("Edit", { action: "apply", plan_id: "plan-9" });
    expect(missing.text).toStartWith("ERR plan_not_found");
    const plan = await bench.call("Edit", { action: "plan", files: [bench.path("src/a.ts"), bench.path("src/c.ts")], old_string: "user", new_string: "account" });
    bench.file("src/c.ts", C + "// dopisek\n");
    const stale = await bench.call("Edit", { action: "apply", plan_id: planId(plan.text) });
    expect(stale.text).toStartWith("ERR plan_stale");
    expect(stale.text).toContain(bench.path("src/c.ts"));
    expect(bench.read("src/a.ts")).toBe(A);
  });

  test("wszystko albo nic: błąd wykryty w trzecim pliku przywraca dwa pierwsze", async () => {
    await bench.cleanup();
    const after = new Set<string>();
    const lsp = {
      diagnostics: async (path: string) => {
        const broken = path.endsWith("c.ts") && after.has(path);
        after.add(path);
        return broken ? [{ line: 1, column: 14, message: "Cannot redeclare block-scoped variable", checker: "lsp" }] : [];
      },
    };
    bench = createBench({ services: { lsp } });
    seed(bench);
    const plan = await bench.call("Edit", { action: "plan", glob: "src/*.ts", old_string: "user", new_string: "account" });
    after.clear();
    const done = await bench.call("Edit", { action: "apply", plan_id: planId(plan.text) });
    expect(done.isError).toBe(true);
    expect(done.text).toStartWith("WYCOFANO");
    expect(done.text).toContain("c.ts:1:14");
    expect(bench.read("src/a.ts")).toBe(A);
    expect(bench.read("src/b.ts")).toBe(B);
    expect(bench.read("src/c.ts")).toBe(C);
  });

  test("plan wprowadzający błąd składni nie powstaje", async () => {
    const event = await bench.call("Edit", { action: "plan", glob: "src/*.ts", old_string: "return (\\w+) \\+ 1;", new_string: "return $1 + ;", regex: true });
    expect(event.isError).toBe(true);
    expect(event.text).toStartWith("PLAN ODRZUCONY");
    expect(event.text).toContain(bench.path("src/a.ts") + ":2");
    expect((await bench.call("Edit", { action: "apply", plan_id: "plan-1" })).text).toStartWith("ERR plan_not_found");
  });

  test("brak dopasowań, niezgodna liczba zmian, brak zakresu i limit plików Operatora", async () => {
    expect((await bench.call("Edit", { action: "plan", glob: "src/*.ts", old_string: "nieobecny", new_string: "x" })).text).toStartWith("ERR no_match");
    expect((await bench.call("Edit", { action: "plan", glob: "src/*.ts", old_string: "user", new_string: "account", expected_count: 9 })).text).toStartWith("ERR count_mismatch");
    expect((await bench.call("Edit", { action: "plan", old_string: "user", new_string: "account" })).text).toStartWith("ERR invalid_argument");
    expect((await bench.call("Edit", { action: "plan", glob: "src/*.ts" })).text).toStartWith("ERR invalid_argument");
    await bench.cleanup();
    bench = createBench({ env: { DANACO_TOOLS_FILES_WRITE_MASS_MAX_FILES: "2" } });
    seed(bench);
    expect((await bench.call("Edit", { action: "plan", glob: "src/*.ts", old_string: "user", new_string: "account" })).text).toStartWith("ERR too_many_files");
    expect((await bench.call("Edit", { action: "plan", files: [bench.path("src/a.ts"), bench.path("src/b.ts"), bench.path("src/c.ts")], old_string: "user", new_string: "account" })).text).toStartWith("ERR too_many_files");
  });

  test("duży zakres zgłasza postęp, a wynik podglądu mieści wiersz rozstrzygający w limicie", async () => {
    for (let index = 0; index < 60; index += 1) bench.file("many/f" + String(index) + ".ts", "export const user = " + String(index) + ";\n");
    const event = await bench.call("Edit", { action: "plan", glob: "many/*.ts", old_string: "user", new_string: "account", max_chars: 4000 });
    expect(event.text.split("\n")[0]).toStartWith("plan-1: plików 60, zmian 60 (+60 -60)");
    expect(event.text).toContain("… i 48 kolejnych plików");
    expect(event.text).toContain("  kod: src/a.ts:1 export function total(user: number) {");
    expect(event.text).toContain("(ścieżki względem " + bench.root + ")");
    const cut = await bench.call("Edit", { action: "plan", glob: "many/*.ts", old_string: "user", new_string: "account" });
    expect(cut.text.split("\n")[0]).toStartWith("plan-2: plików 60, zmian 60 (+60 -60)");
    expect(cut.text).toMatch(/\[pominięto [0-9]+ zn\.; pełny wynik: \//);
    const done = await bench.call("Edit", { action: "apply", plan_id: "plan-1" });
    expect(done.text.split("\n")[0]).toBe("OK plan-1 plików 60 zmian 60 +60 -60 op=op-1");
    expect(bench.read("many/f59.ts")).toBe("export const account = 59;\n");
  });

  test("pliki binarne w zakresie wzorca są pomijane z notą", async () => {
    bench.file("src/blob.ts", "user\u0000");
    const event = await bench.call("Edit", { action: "plan", glob: "src/*.ts", old_string: "user", new_string: "account" });
    expect(event.text).toContain("pominięto pliki binarne albo zbyt duże: 1");
  });
});

describe("Edit plan i apply: zmiana wielu plików i usunięcia", () => {
  test("zmiany z własnym file_path są jedną transakcją", async () => {
    const plan = await bench.call("Edit", {
      action: "plan",
      edits: [
        { file_path: bench.path("src/a.ts"), old_string: "return user + 1;", new_string: "return user + 2;" },
        { file_path: bench.path("src/c.ts"), old_string: "limit = 10", new_string: "limit = 20" },
      ],
    });
    expect(plan.text).toStartWith("plan-1: plików 2, zmian 2");
    const done = await bench.call("Edit", { action: "apply", plan_id: "plan-1", verbosity: "quiet" });
    expect(done.text).toBe("OK plan-1 plików 2 zmian 2 +2 -2 op=op-1");
    expect(bench.read("src/a.ts")).toBe(A.replace("user + 1", "user + 2"));
    expect(bench.read("src/c.ts")).toBe(C.replace("limit = 10", "limit = 20"));
    expect(bench.read("src/b.ts")).toBe(B);
  });

  test("zmiana wychodząca poza cel wstrzymuje plan alarmem; plan powstaje po potwierdzeniu", async () => {
    const edits = [{ file_path: bench.path("src/a.ts"), line_range: [2, 6], new_string: "  return 0;\n}\n\nexport function label() {\n  return \"u\";\n" }];
    const alarm = await bench.call("Edit", { action: "plan", edits });
    expect(alarm.text).toStartWith("!!! ALARM");
    expect((await bench.call("Edit", { action: "apply", plan_id: "plan-1" })).text).toStartWith("ERR plan_not_found");
    const listed = JSON.parse(/intended=(\[.*\])/.exec(alarm.text)?.[1] ?? "[]") as string[];
    const plan = await bench.call("Edit", { action: "plan", edits, intended: listed });
    expect(plan.text).toStartWith("plan-1:");
    expect(bench.read("src/a.ts")).toBe(A);
    const done = await bench.call("Edit", { action: "apply", plan_id: "plan-1" });
    expect(done.isError).toBe(false);
    expect(bench.read("src/a.ts")).toContain('return "u";');
  });

  test("usunięcie funkcji: podgląd i wynik wymieniają pozostawiony import, sąsiednia funkcja pozostaje nietknięta", async () => {
    const plan = await bench.call("Edit", { action: "plan", file_path: bench.path("src/a.ts"), target: { symbol: "total" }, new_string: "" });
    expect(plan.isError).toBe(false);
    expect(plan.text).toContain("pozostałe odwołania do „total”");
    expect(plan.text).toContain("b.ts");
    expect(bench.read("src/a.ts")).toBe(A);
    const done = await bench.call("Edit", { action: "apply", plan_id: planId(plan.text) });
    expect(done.isError).toBe(false);
    expect(done.text).toContain("pozostałe odwołania do „total”");
    expect(bench.read("src/a.ts")).toBe('export function label() {\n  return "user"; // user\n}\n');
  });

  test("usunięcie klucza JSON zachowuje poprawną składnię dla klucza środkowego i ostatniego", async () => {
    const path = bench.file("conf.json", '{\n  "a": 1,\n  "b": 2,\n  "c": 3\n}\n');
    const middle = await bench.call("Edit", { action: "plan", file_path: path, target: { key: "b" }, new_string: "" });
    await bench.call("Edit", { action: "apply", plan_id: planId(middle.text) });
    expect(bench.read("conf.json")).toBe('{\n  "a": 1,\n  "c": 3\n}\n');
    const last = await bench.call("Edit", { action: "plan", file_path: path, target: { key: "c" }, new_string: "" });
    await bench.call("Edit", { action: "apply", plan_id: planId(last.text) });
    expect(bench.read("conf.json")).toBe('{\n  "a": 1\n}\n');
  });

  test("zgoda jest pobierana przy wykonaniu, a odmowa zostawia pliki bez zmian", async () => {
    await bench.cleanup();
    bench = createBench({ permission: async () => ({ behavior: "deny" }) });
    seed(bench);
    const plan = await bench.call("Edit", { action: "plan", glob: "src/*.ts", old_string: "user", new_string: "account" });
    expect(plan.isError).toBe(false);
    const done = await bench.call("Edit", { action: "apply", plan_id: planId(plan.text) });
    expect(done.text).toStartWith("ERR permission_denied: Brak zgody na zapis");
    expect(bench.read("src/a.ts")).toBe(A);
  });

  test("brak pliku wskazanego w zmianie i nadmiar pozycji edits", async () => {
    expect((await bench.call("Edit", { action: "plan", edits: [{ file_path: bench.path("src/brak.ts"), old_string: "a", new_string: "b" }] })).text).toStartWith("ERR not_found");
    await bench.cleanup();
    bench = createBench({ env: { DANACO_TOOLS_FILES_WRITE_MAX_EDITS: "1" } });
    seed(bench);
    const edits = [{ old_string: "a", new_string: "b" }, { old_string: "c", new_string: "d" }];
    expect((await bench.call("Edit", { action: "plan", file_path: bench.path("src/a.ts"), edits })).text).toStartWith("ERR invalid_argument");
    expect((await bench.call("Edit", { file_path: bench.path("src/a.ts"), edits })).text).toStartWith("ERR invalid_argument");
  });
});
