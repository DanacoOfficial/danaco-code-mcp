// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { expect, test } from "bun:test";
import { decodeText, detectEol, diffStat, findOccurrences, indentOf, indentUnit, isBinary, keepLines, languageOf, lineAt, lineChanges, lineStarts, maskNonCode, replaceAware, scanRegions, outline, sha256, splitLines, toEol, unifiedDiff, regionAt } from "../index.ts";

test("końce wierszy: wykrycie dominującego i zamiana", () => {
  expect(detectEol("a\r\nb\r\nc\n")).toBe("\r\n");
  expect(detectEol("a\nb")).toBe("\n");
  expect(detectEol("bez końca")).toBe("\n");
  expect(toEol("a\nb\r\n", "\r\n")).toBe("a\r\nb\r\n");
  expect(toEol("a\r\nb", "\n")).toBe("a\nb");
});

test("wiersze: początki, numer wiersza, podział", () => {
  const starts = lineStarts("ab\ncd\n\nef");
  expect(starts).toEqual([0, 3, 6, 7]);
  expect(lineAt(starts, 0)).toBe(1);
  expect(lineAt(starts, 4)).toBe(2);
  expect(lineAt(starts, 6)).toBe(3);
  expect(lineAt(starts, 99)).toBe(4);
  expect(splitLines("a\r\nb\n")).toEqual(["a", "b"]);
  expect(splitLines("")).toEqual([]);
  expect(keepLines("a\nb").join("")).toBe("a\nb");
  expect(keepLines("")).toEqual([]);
});

test("treść binarna i tekstowa", () => {
  expect(isBinary(new Uint8Array([1, 0, 2]))).toBe(true);
  expect(decodeText(new Uint8Array([1, 0, 2]))).toBeNull();
  expect(decodeText(new Uint8Array([0xff, 0xfe, 0x41]))).toBeNull();
  expect(decodeText(new TextEncoder().encode("zażółć"))).toBe("zażółć");
  expect(sha256("a")).toHaveLength(64);
});

test("wcięcia: jednostka pliku", () => {
  expect(indentOf("\t  x")).toBe("\t  ");
  expect(indentUnit("a:\n    b:\n        c\n")).toBe("    ");
  expect(indentUnit("a {\n\tb {\n\t\tc\n\t}\n}\n")).toBe("\t");
  expect(indentUnit("a\nb\n")).toBe("  ");
});

test("różnica: bloki zmian, statystyka i format unified", () => {
  const before = "1\n2\n3\n4\n5\n6\n7\n8\n9\n10\n11\n12\n";
  const after = "1\n2\nTRZY\n4\n5\n6\n7\n8\n9\n10\n11\nnowy\n12\n";
  expect(lineChanges(splitLines(before), splitLines(after))).toEqual([
    { aStart: 2, aEnd: 3, bStart: 2, bEnd: 3 },
    { aStart: 11, aEnd: 11, bStart: 11, bEnd: 12 },
  ]);
  expect(diffStat(before, after)).toEqual({ added: 2, removed: 1 });
  const diff = unifiedDiff(before, after, "plik.txt");
  expect(diff).toContain("--- plik.txt\n+++ plik.txt\n@@ -1,6 +1,6 @@");
  expect(diff).toContain("-3\n+TRZY\n");
  expect(diff).toContain("+nowy\n");
  expect(unifiedDiff("a\n", "a\n", "x")).toBe("");
  expect(unifiedDiff("", "a\nb\n", "x")).toContain("@@ -0,0 +1,2 @@");
  expect(unifiedDiff("a\n", "", "x")).toContain("@@ -1 +0,0 @@");
});

test("różnica: bardzo duże pliki dają jeden blok", () => {
  const a = Array.from({ length: 2100 }, (_value, index) => "a" + String(index));
  const b = Array.from({ length: 2100 }, (_value, index) => "b" + String(index));
  expect(lineChanges(a, b)).toEqual([{ aStart: 0, aEnd: 2100, bStart: 0, bEnd: 2100 }]);
});

test("rodzina składni z nazwy pliku", () => {
  expect(languageOf("/a/b.ts")).toBe("javascript");
  expect(languageOf("Dockerfile")).toBe("shell");
  expect(languageOf("x.unknown")).toBe("text");
});

test("strefy: komentarze, napisy i wyrażenia szablonu w TypeScript", () => {
  const text = "const a = 'x'; // kom a\n/* blok a */ const b = `t ${a + `w ${a}`} k`;\n";
  const regions = scanRegions(text, "javascript");
  expect(regions.reduce((sum, region) => sum + region.end - region.start, 0)).toBe(text.length);
  expect(regionAt(regions, text.indexOf("'x'") + 1)).toBe("string");
  expect(regionAt(regions, text.indexOf("kom"))).toBe("comment");
  expect(regionAt(regions, text.indexOf("blok"))).toBe("comment");
  expect(regionAt(regions, text.indexOf("a + "))).toBe("code");
  expect(regionAt(regions, text.indexOf("w $"))).toBe("string");
  expect(regionAt(regions, text.lastIndexOf("a}"))).toBe("code");
  expect(regionAt(regions, text.indexOf(" k`"))).toBe("string");
  expect(regionAt(regions, 9999)).toBe("code");
  expect(maskNonCode(text, regions)).toHaveLength(text.length);
  expect(maskNonCode(text, regions)).not.toContain("kom");
});

test("strefy: Python, powłoka, Rust, Go, znaczniki, konfiguracja", () => {
  const python = 'x = 1  # kom\ns = """wiele\n# nie kom\n"""\n';
  const pythonRegions = scanRegions(python, "python");
  expect(regionAt(pythonRegions, python.indexOf("kom"))).toBe("comment");
  expect(regionAt(pythonRegions, python.indexOf("# nie"))).toBe("string");
  const shell = 'echo $# "a # b" # kom\n';
  const shellRegions = scanRegions(shell, "shell");
  expect(regionAt(shellRegions, shell.indexOf("$#") + 1)).toBe("code");
  expect(regionAt(shellRegions, shell.indexOf("# b"))).toBe("string");
  expect(regionAt(shellRegions, shell.indexOf("# kom"))).toBe("comment");
  const rust = "fn f<'a>(x: &'a str) -> char { 'x' } // '\\n'\n";
  const rustRegions = scanRegions(rust, "rust");
  expect(regionAt(rustRegions, rust.indexOf("'a>"))).toBe("code");
  expect(regionAt(rustRegions, rust.indexOf("'x'"))).toBe("string");
  const go = "s := `surowy // nie kom`\n";
  expect(regionAt(scanRegions(go, "go"), go.indexOf("// nie"))).toBe("string");
  const markup = "a <!-- kom --> b";
  expect(regionAt(scanRegions(markup, "markup"), markup.indexOf("kom"))).toBe("comment");
  const config = "a: 'don\nb: 2 # kom\n";
  expect(regionAt(scanRegions(config, "config"), config.indexOf("b:"))).toBe("code");
  expect(scanRegions("/* niezamknięty", "c")).toEqual([{ start: 0, end: 15, kind: "comment" }]);
  expect(scanRegions("x = `otwarty ${a", "javascript").at(-1)?.kind).toBe("code");
  expect(scanRegions("s = `otwarty", "go").at(-1)?.kind).toBe("string");
  expect(scanRegions('s = "otwarty\\', "c").at(-1)?.kind).toBe("string");
  expect(scanRegions('s = """otwarty', "python").at(-1)?.kind).toBe("string");
  expect(scanRegions("s = `szablon", "javascript").at(-1)?.kind).toBe("string");
  expect(scanRegions("-- kom\nselect 1", "sql")[0]?.kind).toBe("comment");
});

test("zamiana świadoma składni: tylko kod i cały identyfikator", () => {
  const text = 'const user = getUser(); // user w komentarzu\nconst userName = "user";\nlog(`${user}`);\n';
  const result = replaceAware(text, { find: "user", replace: "account", language: "javascript" });
  expect(result.text).toBe('const account = getUser(); // user w komentarzu\nconst userName = "user";\nlog(`${account}`);\n');
  expect(result.count).toBe(2);
  expect(result.skipped.map((hit) => hit.region)).toEqual(["comment", "string"]);
  expect(result.hits.map((hit) => hit.line)).toEqual([1, 3]);
});

test("zamiana świadoma składni: wszystkie strefy i część identyfikatora", () => {
  const text = "let ab = 1; // ab\nlet abc = 'ab';\n";
  expect(replaceAware(text, { find: "ab", replace: "z", language: "javascript", regions: ["code", "comment", "string"] }).text).toBe("let z = 1; // z\nlet abc = 'z';\n");
  expect(replaceAware(text, { find: "ab", replace: "z", language: "javascript", wholeIdentifier: false }).text).toBe("let z = 1; // ab\nlet zc = 'ab';\n");
  expect(findOccurrences(text, "", "javascript")).toEqual([]);
  expect(findOccurrences(".main-box { } .main { }", "main", "css").map((hit) => hit.offset)).toEqual([15]);
});

test("literał wyrażenia regularnego z klamrą, cudzysłowem i ukośnikiem w klasie nie zaburza stref ani granic funkcji", () => {
  const source = [
    "function first(text: string): boolean {",
    "  return /export \\{/.test(text) || /[\"'/]}/u.test(text);",
    "}",
    "",
    "function second(a: number, b: number): number {",
    "  const half = a / b / 2; // dzielenie, nie literał",
    "  return half;",
    "}",
    "",
  ].join("\n");
  const regions = scanRegions(source, "javascript");
  expect(regionAt(regions, source.indexOf("export \\{") + 8)).toBe("string");
  expect(regionAt(regions, source.indexOf("[\"'/]") + 1)).toBe("string");
  expect(regionAt(regions, source.indexOf("a / b") + 2)).toBe("code");
  expect(regionAt(regions, source.indexOf("// dzielenie") + 3)).toBe("comment");
  const elements = outline("sample.ts", source).filter((element) => element.kind === "function");
  expect(elements.map((element) => [element.path, element.line, element.endLine])).toEqual([
    ["first", 1, 3],
    ["second", 5, 8],
  ]);
});

test("literał wyrażenia regularnego po warunku instrukcji jest napisem, dzielenie po nawiasie pozostaje kodem", () => {
  const source = [
    "function pick(text: string, a: number, b: number): number {",
    "  if (text) /\\{open/.test(text);",
    "  while (a > 0) /[}\"]/.exec(text);",
    "  for (const c of text) /'/.test(c);",
    "  const ratio = (a + b) / 2 / b;",
    "  const call = pick(text, a, b) / 3;",
    "  return ratio + call;",
    "}",
    "",
    "function next(): void {}",
    "",
  ].join("\n");
  const regions = scanRegions(source, "javascript");
  expect(regionAt(regions, source.indexOf("\\{open") + 2)).toBe("string");
  expect(regionAt(regions, source.indexOf("[}\"]") + 1)).toBe("string");
  expect(regionAt(regions, source.indexOf("/'/") + 1)).toBe("string");
  expect(regionAt(regions, source.indexOf(") / 2") + 2)).toBe("code");
  expect(regionAt(regions, source.indexOf(") / 3") + 2)).toBe("code");
  expect(outline("/x/pick.ts", source).map((element) => element.path + " " + String(element.line) + "-" + String(element.endLine))).toEqual(["pick 1-8", "next 10-10"]);
});
