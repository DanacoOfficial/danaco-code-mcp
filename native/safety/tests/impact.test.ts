// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { expect, test } from "bun:test";
import { ALARM_MARK, OUTSIDE_ELEMENTS, WHOLE_STRUCTURE, analyzeImpact, buildAlarm, describeItem, scopeViolations, unconfirmedItems } from "../index.ts";

const CODE = `import { log } from "./log.ts";

export function alpha(x: number): number {
  return x + 1;
}

export function beta(y: number): number {
  return y * 2;
}

export class Gamma {
  run(): number {
    return 1;
  }
  stop(): void {}
}
`;

test("zmiana wyłącznie w celu nie wymaga potwierdzenia", () => {
  const report = analyzeImpact({ path: "a.ts", before: CODE, after: CODE.replace("x + 1", "x + 2"), target: ["alpha"] });
  expect(report.structured).toBe(true);
  expect(report.touched.map((item) => item.path)).toEqual(["alpha"]);
  expect(report.outside).toEqual([]);
  expect(report.blocked).toBe(false);
});

test("agent psuje sąsiednią funkcję: element poza celem blokuje zapis do potwierdzenia", () => {
  const after = CODE.replace("x + 1", "x + 2").replace("y * 2", "y * 3");
  const report = analyzeImpact({ path: "a.ts", before: CODE, after, target: ["alpha"] });
  expect(report.outside.map((item) => item.path + ":" + item.effect)).toEqual(["beta:changed"]);
  expect(report.blocked).toBe(true);
  expect(report.unconfirmed[0]?.line).toBe(7);
  const confirmed = analyzeImpact({ path: "a.ts", before: CODE, after, target: ["alpha"], intended: ["beta"] });
  expect(confirmed.outside).toHaveLength(1);
  expect(confirmed.blocked).toBe(false);
  expect(analyzeImpact({ path: "a.ts", before: CODE, after, target: ["alpha"], intended: ["a.ts::beta"] }).blocked).toBe(false);
});

test("usunięcie sąsiedniej funkcji i metody jest wykazywane jako usunięcie", () => {
  const after = CODE.replace(/export function beta[\s\S]*?\n}\n\n/, "").replace("  stop(): void {}\n", "");
  const report = analyzeImpact({ path: "a.ts", before: CODE, after, target: ["alpha"] });
  expect(report.outside.map((item) => item.path + ":" + item.effect)).toEqual(["beta:removed", "Gamma.stop:removed"]);
});

test("usunięcie klamry zamykającej wchłania sąsiada: alarm także bez wskazanego celu", () => {
  const after = CODE.replace("  return x + 1;\n}\n", "  return x + 1;\n");
  const report = analyzeImpact({ path: "a.ts", before: CODE, after });
  expect(report.touched.length).toBeGreaterThan(1);
  expect(report.primary).not.toBeNull();
  expect(report.blocked).toBe(true);
});

test("cel domyślny: pojedynczy naruszony element nie wymaga potwierdzenia", () => {
  const report = analyzeImpact({ path: "a.ts", before: CODE, after: CODE.replace("y * 2", "y * 20") });
  expect(report.primary).toBe("beta");
  expect(report.blocked).toBe(false);
});

test("cel jako klasa obejmuje metody; treść poza elementami jest pseudoelementem", () => {
  const inClass = analyzeImpact({ path: "a.ts", before: CODE, after: CODE.replace("return 1;", "return 2;"), target: ["Gamma"] });
  expect(inClass.touched.map((item) => item.path)).toEqual(["Gamma.run"]);
  expect(inClass.blocked).toBe(false);
  const withImport = analyzeImpact({ path: "a.ts", before: CODE, after: 'import fs from "node:fs";\n' + CODE.replace("x + 1", "x + 2"), target: ["alpha"] });
  expect(withImport.outside.map((item) => item.path)).toEqual([OUTSIDE_ELEMENTS]);
  expect(analyzeImpact({ path: "a.ts", before: CODE, after: 'import fs from "node:fs";\n' + CODE, target: [OUTSIDE_ELEMENTS] }).blocked).toBe(false);
});

test("dodanie nowego elementu i zmiana pustych wierszy nie są ingerencją", () => {
  const after = CODE.replace("export class Gamma", "export function delta(): void {}\n\n\nexport class Gamma").replace("  stop(): void {}\n", "  stop(): void {}\n\n  extra(): void {}\n");
  const report = analyzeImpact({ path: "a.ts", before: CODE, after, target: ["alpha"] });
  expect(report.touched).toEqual([]);
  expect(report.added).toEqual(["delta", "Gamma.extra"]);
  expect(report.blocked).toBe(false);
});

test("JSON: zmiana innego klucza poza celem; dodanie klucza obok nie narusza rodzica", () => {
  const before = '{\n  "name": "x",\n  "version": "1.0.0",\n  "scripts": {\n    "test": "bun test"\n  }\n}\n';
  const broken = before.replace("bun test", "bun test --coverage").replace("1.0.0", "2.0.0");
  const report = analyzeImpact({ path: "package.json", before, after: broken, target: ["scripts.test"] });
  expect(report.outside.map((item) => item.path)).toEqual(["version"]);
  const added = before.replace('"bun test"\n', '"bun test",\n    "check": "tsc"\n');
  expect(analyzeImpact({ path: "package.json", before, after: added, target: ["scripts.test"] }).touched).toEqual([]);
  const lost = analyzeImpact({ path: "package.json", before, after: before.replace('"x",', '"x"'), target: ["name"] });
  expect(lost.outside.map((item) => item.path)).toEqual([WHOLE_STRUCTURE]);
  expect(lost.added).toEqual([]);
});

test("YAML, TOML i Markdown: sąsiednie klucze i sekcje", () => {
  const yaml = "a:\n  b: 1\n  c: 2\nd: 3\n";
  expect(analyzeImpact({ path: "c.yaml", before: yaml, after: yaml.replace("b: 1", "b: 9").replace("d: 3", "d: 4"), target: ["a.b"] }).outside.map((item) => item.path)).toEqual(["d"]);
  const toml = "[x]\na = 1\n[y]\nb = 2\n";
  expect(analyzeImpact({ path: "c.toml", before: toml, after: toml.replace("a = 1", "a = 5").replace("b = 2", "b = 6"), target: ["x"] }).outside.map((item) => item.path)).toEqual(["y.b"]);
  const markdown = "# A\ntekst a\n## B\ntekst b\n# C\ntekst c\n";
  const report = analyzeImpact({ path: "r.md", before: markdown, after: markdown.replace("tekst b", "nowy b").replace("tekst c", "nowy c"), target: ["A > B"] });
  expect(report.outside.map((item) => item.path)).toEqual(["C"]);
});

test("plik bez struktury, bez zmian i bez elementów", () => {
  expect(analyzeImpact({ path: "a.txt", before: "a", after: "b" })).toMatchObject({ structured: false, blocked: false });
  expect(analyzeImpact({ path: "a.ts", before: CODE, after: CODE })).toMatchObject({ structured: true, touched: [] });
  expect(analyzeImpact({ path: "a.ts", before: "// tylko komentarz\n", after: "// inny\n" }).structured).toBe(false);
});

test("alarm: wyróżniony blok z wykazem i wzorem potwierdzenia", () => {
  const after = CODE.replace("x + 1", "x + 2").replace("y * 2", "y * 3").replace("return 1;", "return 5;");
  const report = analyzeImpact({ path: "/p/a.ts", before: CODE, after, target: ["alpha"] });
  const alarm = buildAlarm({ target: "alpha", groups: [{ file: "/p/a.ts", items: report.unconfirmed }] });
  expect(alarm.startsWith(ALARM_MARK + ": ZMIANA WYKRACZA POZA WSKAZANY CEL — ZAPIS WSTRZYMANY !!!")).toBe(true);
  expect(alarm).toContain("Cel: alpha\nElementy poza celem: 2\n/p/a.ts\n  - function beta (w. 7–9): zmieniony\n  - method Gamma.run (w. 12–14): zmieniony");
  expect(alarm).toContain('intended=["beta","Gamma.run"]');
  expect(alarm.endsWith("!!!")).toBe(true);
  const many = Array.from({ length: 25 }, (_value, index) => ({ path: "k" + String(index), kind: "key", line: index + 1, endLine: index + 1, effect: "changed" as const, weight: 1 }));
  const multi = buildAlarm({ target: "x", groups: [{ file: "/a", items: many }, { file: "/b", items: many.slice(0, 1) }, { file: "/c", items: [] }], parameter: "confirm" });
  expect(multi).toContain("… oraz 6 kolejnych");
  expect(multi).toContain('confirm=["/a::k0"');
  expect(describeItem({ path: "/x", kind: "plik", line: 0, endLine: 0, effect: "out_of_scope", weight: 0 })).toBe("plik /x: poza zakresem");
});

test("zakres plików: plik spoza katalogów zakresu", () => {
  const items = scopeViolations(["/p/src/a.ts", "/p/other/b.ts", "/p/srcx/c.ts", "/p/one.ts"], ["/p/src", "/p/one.ts"]);
  expect(items.map((item) => item.path)).toEqual(["/p/other/b.ts", "/p/srcx/c.ts"]);
  expect(unconfirmedItems("/p/other/b.ts", items, ["/p/other/b.ts"]).map((item) => item.path)).toEqual(["/p/srcx/c.ts"]);
});
