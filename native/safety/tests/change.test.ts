// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, beforeEach, expect, test } from "bun:test";
import { existsSync, readFileSync, statSync } from "node:fs";
import { ALARM_MARK, WHOLE_STRUCTURE, applyChanges, findElement, openSafety, outline, replaceTolerant } from "../index.ts";
import type { Safety } from "../index.ts";
import { createWorkspace, processRunner } from "./helpers.ts";
import type { Workspace } from "./helpers.ts";

const CODE = `export function alpha(x: number): number {
  return x + 1;
}

export function beta(y: number): number {
  return y * 2;
}
`;

let space: Workspace;
let safety: Safety;

beforeEach(() => {
  space = createWorkspace();
  safety = openSafety(space.host);
});

afterEach(() => space.cleanup());

test("zmiana w celu: zapis, operacja w dzienniku, zwięzły wynik", async () => {
  const path = space.file("a.ts", CODE);
  const outcome = await applyChanges(safety.changes, { summary: "alpha", edits: [{ path, content: CODE.replace("x + 1", "x + 2"), target: ["alpha"] }] });
  expect(outcome.status).toBe("applied");
  expect(outcome.text).toBe("op-1 zapisano: plików 1, +1 −1 " + path);
  expect(outcome.diff).toContain("-  return x + 1;\n+  return x + 2;");
  expect(space.read("a.ts")).toContain("x + 2");
  expect(outcome.impact[0]?.report.touched.map((item) => item.path)).toEqual(["alpha"]);
});

test("agent psuje treść obok: alarm przed zapisem, plik nietknięty, potwierdzenie odblokowuje", async () => {
  const path = space.file("a.ts", CODE);
  const content = CODE.replace("x + 1", "x + 2").replace("return y * 2;", "return 0;");
  const blocked = await applyChanges(safety.changes, { summary: "alpha", edits: [{ path, content, target: ["alpha"] }] });
  expect(blocked.status).toBe("blocked");
  expect(blocked.text.startsWith(ALARM_MARK)).toBe(true);
  expect(blocked.alarm).toContain("  - function beta (w. 5–7): zmieniony");
  expect(blocked.alarm).toContain('intended=["beta"]');
  expect(blocked.operation).toBeNull();
  expect(space.read("a.ts")).toBe(CODE);
  expect(safety.changes.list()).toEqual([]);
  const confirmed = await applyChanges(safety.changes, { summary: "alpha i beta", edits: [{ path, content, target: ["alpha"] }], intended: ["beta"] });
  expect(confirmed.status).toBe("applied");
  expect(space.read("a.ts")).toBe(content);
});

test("agent psuje treść obok: zamiana masowa trafia w inną funkcję niż wskazana", async () => {
  const path = space.file("a.ts", CODE);
  const content = replaceTolerant(CODE, "number): number {", "number): bigint {", { all: true }).text;
  const outcome = await applyChanges(safety.changes, { summary: "typ alpha", edits: [{ path, content, target: [findElement(outline(path, CODE), "alpha").path] }] });
  expect(outcome.status).toBe("blocked");
  expect(outcome.alarm).toContain("function beta");
  expect(space.read("a.ts")).toBe(CODE);
});

test("agent psuje treść obok: cel domyślny i wchłonięcie sąsiada po usunięciu klamry", async () => {
  const path = space.file("a.ts", CODE);
  const outcome = await applyChanges(safety.changes, { summary: "bez celu", edits: [{ path, content: CODE.replace("  return x + 1;\n}\n", "  return x + 1;\n") }] });
  expect(outcome.status).toBe("blocked");
  expect(outcome.alarm).toContain("Cel: nie wskazano (przyjęto: ");
  expect(space.read("a.ts")).toBe(CODE);
});

test("błąd składni po zapisie: samoczynne wycofanie z przyczyną i miejscem", async () => {
  const path = space.file("a.ts", CODE);
  const outcome = await applyChanges(safety.changes, { summary: "błąd", edits: [{ path, content: CODE.replace("x + 1", "x + "), target: ["alpha"] }] });
  expect(outcome.status).toBe("rolled_back");
  expect(outcome.text.startsWith("WYCOFANO op-1: zapis wprowadził nowy błąd, przywrócono treść sprzed zmiany (plików: 1).\n  " + path + ":2:")).toBe(true);
  expect(outcome.problems[0]?.problem.checker).toBe("bun");
  expect(space.read("a.ts")).toBe(CODE);
  expect(safety.changes.get("op-1")).toMatchObject({ state: "rolled_back" });
  expect(safety.changes.last()).toBeUndefined();
});

test("JSON: utrata struktury wymaga potwierdzenia, a potwierdzony błąd i tak jest wycofywany", async () => {
  const before = '{\n  "name": "x",\n  "version": "1"\n}\n';
  const path = space.file("package.json", before);
  const content = before.replace('"x",', '"x"');
  const blocked = await applyChanges(safety.changes, { summary: "json", edits: [{ path, content, target: ["name"] }] });
  expect(blocked.alarm).toContain(WHOLE_STRUCTURE);
  const forced = await applyChanges(safety.changes, { summary: "json", edits: [{ path, content, target: ["name"] }], intended: [WHOLE_STRUCTURE] });
  expect(forced.status).toBe("rolled_back");
  expect(forced.text).toContain("package.json:3:3 oczekiwano , albo } [json]");
  expect(space.read("package.json")).toBe(before);
});

test("wiele plików: błąd w jednym wycofuje wszystkie", async () => {
  const good = space.file("a.ts", CODE);
  const bad = space.file("conf.toml", "a = 1\n");
  const created = space.path("nowy.json");
  const outcome = await applyChanges(safety.changes, {
    summary: "trzy",
    edits: [
      { path: good, content: CODE.replace("x + 1", "x + 5"), target: ["alpha"] },
      { path: bad, content: "a = [1,\n" },
      { path: created, content: "{}\n" },
    ],
    intended: ["a"],
  });
  expect(outcome.status).toBe("rolled_back");
  expect(outcome.operation?.files).toHaveLength(3);
  expect(space.read("a.ts")).toBe(CODE);
  expect(space.read("conf.toml")).toBe("a = 1\n");
  expect(existsSync(created)).toBe(false);
});

test("błąd obecny przed zmianą nie powoduje wycofania; kontrolę można wyłączyć", async () => {
  const broken = "function f( {\n";
  const path = space.file("zly.js", broken);
  const kept = await applyChanges(safety.changes, { summary: "komentarz", edits: [{ path, content: broken + "// dopisek\n" }] });
  expect(kept.status).toBe("applied");
  const other = space.file("b.json", "{}\n");
  const unchecked = await applyChanges(safety.changes, { summary: "bez kontroli", edits: [{ path: other, content: "{" }], verify: false });
  expect(unchecked.status).toBe("applied");
  expect(space.read("b.json")).toBe("{");
});

test("diagnostyka zewnętrzna i program sprawdzający: nowy problem wycofuje zapis", async () => {
  const path = space.file("m.py", "def f():\n    return 1\n");
  const viaRunner = await applyChanges(safety.changes, { summary: "py", edits: [{ path, content: "def f(:\n    return 1\n" }], runner: processRunner });
  expect(viaRunner.status).toBe("rolled_back");
  expect(viaRunner.problems[0]?.problem.checker).toBe("python3");
  let calls = 0;
  const diagnose = async () => ((calls += 1) === 1 ? [] : [{ line: 2, column: 5, message: "nieznana nazwa g", checker: "lsp" }]);
  const viaDiagnose = await applyChanges(safety.changes, { summary: "lsp", edits: [{ path, content: "def f():\n    return g\n" }], diagnose });
  expect(viaDiagnose.status).toBe("rolled_back");
  expect(viaDiagnose.text).toContain("m.py:2:5 nieznana nazwa g [lsp]");
  expect(space.read("m.py")).toBe("def f():\n    return 1\n");
});

test("zakres plików i pozycje dodane przez narzędzie wymagają potwierdzenia", async () => {
  const inside = space.file("src/a.ts", CODE);
  const outsidePath = space.file("lib/b.ts", CODE);
  const edits = [
    { path: inside, content: CODE.replace("x + 1", "x + 3"), target: ["alpha"] },
    { path: outsidePath, content: CODE.replace("x + 1", "x + 3"), target: ["alpha"] },
  ];
  const usage = { file: space.path("src/c.ts"), items: [{ path: "wywołanie alpha (w. 4)", kind: "odwołanie", line: 4, endLine: 4, effect: "reference" as const, weight: 0 }] };
  const blocked = await applyChanges(safety.changes, { summary: "zakres", edits, scope: [space.path("src")], extra: [usage], targetLabel: "funkcja alpha w src", parameter: "confirm" });
  expect(blocked.status).toBe("blocked");
  expect(blocked.alarm).toContain("Cel: funkcja alpha w src");
  expect(blocked.alarm).toContain("  - plik " + outsidePath + ": poza zakresem");
  expect(blocked.alarm).toContain("  - odwołanie wywołanie alpha (w. 4) (w. 4): miejsce użycia");
  expect(blocked.alarm).toContain("confirm=[");
  const confirmed = await applyChanges(safety.changes, { summary: "zakres", edits, scope: [space.path("src")], extra: [usage], intended: [outsidePath, "wywołanie alpha (w. 4)"] });
  expect(confirmed.status).toBe("applied");
  expect(confirmed.text).toContain("op-1 zapisano: plików 2, +2 −2\n  modify " + inside + " +1 −1");
});

test("podgląd, brak zmian i usunięcie do kosza sesji", async () => {
  const path = space.file("a.ts", CODE);
  const preview = await applyChanges(safety.changes, { summary: "podgląd", edits: [{ path, content: CODE.replace("x + 1", "x + 9"), target: ["alpha"] }], preview: true, tool: "Edit" });
  expect(preview.status).toBe("preview");
  expect(preview.text).toContain("+  return x + 9;");
  expect(space.read("a.ts")).toBe(CODE);
  expect((await applyChanges(safety.changes, { summary: "puste", edits: [], preview: true })).text).toBe("Bez zmian.");
  expect((await applyChanges(safety.changes, { summary: "to samo", edits: [{ path, content: CODE }] })).status).toBe("unchanged");
  const removed = await applyChanges(safety.changes, { summary: "usuń", edits: [{ path, content: null }], tool: "Delete" });
  expect(removed.status).toBe("applied");
  expect(removed.diff).toBe("Usunięcie do kosza sesji: " + path + "\n");
  expect(removed.operation).toMatchObject({ tool: "Delete" });
  expect(existsSync(path)).toBe(false);
  safety.changes.undo({ kind: "last" });
  expect(space.read("a.ts")).toBe(CODE);
});

test("znacznik BOM istniejącego pliku zostaje zachowany po zmianie treści odczytanej bez znacznika", async () => {
  const path = space.file("b.ts", "\ufeff" + CODE);
  const outcome = await applyChanges(safety.changes, { summary: "alpha", edits: [{ path, content: CODE.replace("x + 1", "x + 2"), target: ["alpha"] }] });
  expect(outcome.status).toBe("applied");
  const bytes = readFileSync(path);
  expect([bytes[0], bytes[1], bytes[2]]).toEqual([0xef, 0xbb, 0xbf]);
  expect(bytes.subarray(3).toString("utf8")).toBe(CODE.replace("x + 1", "x + 2"));
  const plain = space.file("c.ts", CODE);
  await applyChanges(safety.changes, { summary: "alpha", edits: [{ path: plain, content: CODE.replace("x + 1", "x + 3"), target: ["alpha"] }] });
  expect(readFileSync(plain)[0]).toBe("e".charCodeAt(0));
});

test("prawa nowego pliku pochodzą z żądania i trafiają do dziennika operacji; plik istniejący zachowuje własne", async () => {
  const script = space.path("bin/run.sh");
  const created = await applyChanges(safety.changes, { summary: "nowy skrypt", edits: [{ path: script, content: "#!/bin/sh\necho ok\n", mode: 0o750 }] });
  expect(created.status).toBe("applied");
  expect(statSync(script).mode & 0o777).toBe(0o750);
  expect(created.operation?.files[0]?.mode).toBe(0o750);
  const changed = await applyChanges(safety.changes, { summary: "zmiana skryptu", edits: [{ path: script, content: "#!/bin/sh\necho dwa\n", mode: 0o600 }] });
  expect(changed.status).toBe("applied");
  expect(statSync(script).mode & 0o777).toBe(0o750);
});
