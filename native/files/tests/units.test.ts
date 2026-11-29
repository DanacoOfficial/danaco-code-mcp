// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { describe, expect, test } from "bun:test";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { checkHeaders, checkLicenses, discoverTools, toolProblems } from "../../core/index.ts";
import { commonDirectory, formatSize, formatTime, pageOf, plural } from "../common.ts";
import { tools } from "../index.ts";
import { fitOutline, mergeSpans, renderSpans } from "../lines.ts";
import { imageSize, parsePages } from "../media.ts";
import { allot } from "../read.ts";
import { JsonCollector, charColumn, rgArguments, searchThreads } from "../rg.ts";
import { isDefinition } from "../searchcontent.ts";
import { DEFAULTS, readFilesSettings } from "../settings.ts";
import { ReadState } from "../state.ts";
import { excludeTest, fuzzyScore, gitRoot, splitPattern } from "../walk.ts";

describe("pomoce wspólne", () => {
  test("commonDirectory zwraca najdłuższy wspólny katalog", () => {
    expect(commonDirectory(["/a/b/c.ts", "/a/b/d/e.ts"])).toBe("/a/b/");
    expect(commonDirectory(["/a/x.ts", "/b/y.ts"])).toBe("");
    expect(commonDirectory([])).toBe("");
  });

  test("formatSize, formatTime, plural i pageOf", () => {
    expect([formatSize(12), formatSize(1536), formatSize(250_000), formatSize(5_000_000_000)]).toEqual(["12B", "1.5K", "244K", "4.7G"]);
    expect(formatTime(0)).toBe("1970-01-01T00:00:00Z");
    expect([plural(1, "plik", "pliki", "plików"), plural(3, "plik", "pliki", "plików"), plural(12, "plik", "pliki", "plików"), plural(25, "plik", "pliki", "plików")]).toEqual(["1 plik", "3 pliki", "12 plików", "25 plików"]);
    expect(pageOf([1, 2, 3, 4], 1, 2)).toEqual({ page: [2, 3], next: 3 });
    expect(pageOf([1, 2], 0, 0)).toEqual({ page: [1, 2], next: null });
  });

  test("ustawienia Operatora z wartościami domyślnymi i granicami", () => {
    expect(readFilesSettings({})).toEqual({ ...DEFAULTS });
    const custom = readFilesSettings({ DANACO_TOOLS_FILES_READ_MAX_BYTES: "500", DANACO_TOOLS_FILES_SEARCH_MAX_FILESIZE: "2M", DANACO_TOOLS_FILES_READ_LINE_MAX: "3", DANACO_TOOLS_FILES_SEARCH_TIMEOUT_S: "abc" });
    expect(custom.readMaxBytes).toBe(500);
    expect(custom.searchMaxFilesize).toBe("2M");
    expect(custom.readLineMax).toBe(20);
    expect(custom.searchTimeoutS).toBe(DEFAULTS.searchTimeoutS);
    expect(readFilesSettings({ DANACO_TOOLS_FILES_SEARCH_MAX_FILESIZE: "duży" }).searchMaxFilesize).toBe("5M");
  });
});

describe("wiersze i zarys", () => {
  test("mergeSpans łączy przedziały stykające się i nakładające", () => {
    expect(mergeSpans([[5, 6], [1, 2], [3, 3], [9, 9]])).toEqual([[1, 3], [5, 6], [9, 9]]);
  });

  test("renderSpans zwija serie pustych wierszy tylko z numeracją", () => {
    const lines = ["a", "", "", "", "b"];
    expect(renderSpans(lines, [[1, 5]], true, 100).map((row) => row.text)).toEqual(["1│a", "2–4│", "5│b"]);
    expect(renderSpans(lines, [[1, 5]], false, 100)).toHaveLength(5);
  });

  test("fitOutline odrzuca głębsze poziomy, a potem końcowe wiersze", () => {
    const element = (name: string, depth: number, line: number) => ({ kind: "function" as const, name, path: name, start: 0, end: 1, line, endLine: line + 1, parent: -1, depth });
    const elements = [element("alpha", 0, 1), element("inner", 1, 2), element("beta", 0, 5), element("gamma", 0, 9), element("delta", 0, 12)];
    expect(fitOutline(elements, 500)).toHaveLength(5);
    expect(fitOutline(elements, 80)).toEqual(["1–2 function alpha", "5–6 function beta", "9–10 function gamma", "12–13 function delta"]);
    expect(fitOutline(elements, 50)).toEqual(["1–2 function alpha", "5–6 function beta", "…+2"]);
  });

  test("allot oddaje nadwyżkę krótkich celów pozostałym", () => {
    expect(allot([100, 900, 900], 1000)).toEqual([100, 450, 450]);
    expect(allot([10, 20], 1000)).toEqual([10, 20]);
    expect(allot([500], 0)).toEqual([0]);
  });
});

describe("media", () => {
  test("imageSize czyta nagłówki GIF, BMP i JPEG", () => {
    const gif = new Uint8Array([0x47, 0x49, 0x46, 0x38, 0x39, 0x61, 0x20, 0x00, 0x10, 0x00]);
    expect(imageSize(gif)).toEqual([32, 16]);
    const bmp = new Uint8Array(26);
    bmp.set([0x42, 0x4d]);
    new DataView(bmp.buffer).setInt32(18, 7, true);
    new DataView(bmp.buffer).setInt32(22, -9, true);
    expect(imageSize(bmp)).toEqual([7, 9]);
    const jpeg = new Uint8Array([0xff, 0xd8, 0xff, 0xe0, 0x00, 0x04, 0x00, 0x00, 0xff, 0xc0, 0x00, 0x11, 0x08, 0x00, 0x30, 0x00, 0x40, 0x03, 0x01, 0x22]);
    expect(imageSize(jpeg)).toEqual([64, 48]);
    expect(imageSize(new Uint8Array([1, 2, 3]))).toEqual([0, 0]);
    expect(imageSize(new Uint8Array([0xff, 0xd8, 0x00, 0x00]))).toEqual([0, 0]);
  });

  test("parsePages rozwija zakresy i pilnuje granic", () => {
    expect(parsePages("2,5-7", 10, 20)).toEqual([2, 5, 6, 7]);
    expect(parsePages("8-99", 10, 20)).toEqual([8, 9, 10]);
    expect(() => parsePages("x", 10, 20)).toThrow("Pole pages");
    expect(() => parsePages("11", 10, 20)).toThrow("Strony spoza dokumentu");
    expect(() => parsePages("1-10", 10, 3)).toThrow("limit jednego odczytu");
  });
});

describe("stan odczytów", () => {
  test("pamięć podręczna unieważnia wpis po zmianie czasu albo rozmiaru", () => {
    const state = new ReadState(null);
    state.store("/a", { mtimeMs: 1, size: 3, sha256: "aa", text: "abc", lines: ["abc"] });
    expect(state.cached("/a", 1, 3)?.sha256).toBe("aa");
    expect(state.cached("/a", 2, 3)).toBeUndefined();
    expect(state.cached("/a", 1, 3)).toBeUndefined();
  });

  test("migawki: last, początek skrótu i limit na plik", () => {
    const state = new ReadState(null);
    for (const [sha, text] of [["a1", "1"], ["b2", "2"], ["b2", "2"], ["c3", "3"], ["d4", "4"]] as const) state.remember("/f", sha, text);
    expect(state.snapshot("/f", "last")?.sha256).toBe("d4");
    expect(state.snapshot("/f", "B")?.text).toBe("2");
    expect(state.snapshot("/f", "a1")).toBeUndefined();
    expect(state.snapshot("/inny", "last")).toBeUndefined();
  });

  test("wykaz odczytów wczytuje stan trwały i znosi uszkodzony plik", () => {
    const state = new ReadState(null);
    const stored = state.record("/f", { sha256: "ab", mtimeMs: 1, size: 2, lines: 3, partial: false, at: 4 });
    expect(new ReadState(stored).get("/f")?.lines).toBe(3);
    expect(new ReadState("{uszkodzony").get("/f")).toBeUndefined();
  });
});

describe("wyszukiwanie", () => {
  test("splitPattern wydziela katalog stały i korzeń wzorca bezwzględnego", () => {
    expect(splitPattern("src/core/**/*.ts", "/repo")).toEqual({ root: "/repo/src/core", pattern: "**/*.ts" });
    expect(splitPattern("*.ts", "/repo")).toEqual({ root: "/repo", pattern: "*.ts" });
    expect(splitPattern("/etc/*.conf", "/repo")).toEqual({ root: "/etc", pattern: "*.conf" });
    expect(splitPattern("/*.conf", "/repo")).toEqual({ root: "/", pattern: "*.conf" });
  });

  test("excludeTest: nazwa dotyczy dowolnego członu, ścieżka także zawartości katalogu", () => {
    const excluded = excludeTest(["*.log", "/build/", "src/gen"]);
    expect([excluded("a/b.log"), excluded("build/x"), excluded("src/gen/a.ts"), excluded("src/a.ts")]).toEqual([true, true, true, false]);
    expect(excludeTest(["", "/"])("x")).toBe(false);
  });

  test("fuzzyScore porządkuje zgodność nazwy przed ścieżką i ciągłą przed rozproszoną", () => {
    const scores = ["src/read.ts", "src/readme.md", "src/thread.ts", "read/x.ts", "src/r-e-a-d.ts", "src/zzz.ts"].map((path) => fuzzyScore("read", path));
    expect(scores[0]).toBeGreaterThan(scores[1] ?? 0);
    expect(scores[1]).toBeGreaterThan(scores[2] ?? 0);
    expect(scores[2]).toBeGreaterThan(scores[3] ?? 0);
    expect(scores[3]).toBeGreaterThan(scores[4] ?? 0);
    expect(scores[5]).toBe(0);
    expect(fuzzyScore("", "a")).toBe(0);
  });

  test("gitRoot zwraca null poza repozytorium", () => {
    expect(gitRoot("/proc")).toBeNull();
  });

  test("rgArguments składa wywołanie dla trybów json, count i without", () => {
    const base = { patterns: ["a", "b"], paths: ["/p"], ignoreCase: true, fixed: true, multiline: true, before: 1, after: 2, maxPerFile: 3, globs: ["*.ts"], type: "ts", hidden: true, sortPath: true, maxFilesize: "1M", timeoutMs: 1 };
    const json = rgArguments({ ...base, mode: "json" });
    expect(json.join(" ")).toBe("rg --no-messages --no-config --color never --json -i -F -U --multiline-dotall -B 1 -A 2 -m 3 --hidden --sort path --type ts --max-filesize 1M --glob *.ts -e a -e b -- /p");
    expect(rgArguments({ ...base, mode: "count" })).toContain("--count-matches");
    expect(rgArguments({ ...base, mode: "without" })).not.toContain("-B");
    expect(rgArguments({ ...base, mode: "json", threads: 1 })).not.toContain("-j");
    expect(rgArguments({ ...base, mode: "json", sortPath: false, threads: 1 }).join(" ")).toContain("--hidden -j 1 --type");
    expect(rgArguments({ ...base, mode: "json", sortPath: false, threads: 0 })).not.toContain("-j");
  });

  test("searchThreads wybiera jeden wątek dla małego drzewa i pliku, a wybór programu dla dużego", () => {
    const root = mkdtempSync(join(process.env["TMPDIR"] ?? tmpdir(), "danaco-rg-threads-"));
    try {
      mkdirSync(join(root, "small", "inner"), { recursive: true });
      writeFileSync(join(root, "small", "inner", "a.txt"), "a");
      mkdirSync(join(root, "large"));
      for (let index = 0; index <= 400; index += 1) writeFileSync(join(root, "large", "f" + String(index)), "");
      expect(searchThreads([join(root, "small")])).toBe(1);
      expect(searchThreads([join(root, "small", "inner", "a.txt"), join(root, "brak")])).toBe(1);
      expect(searchThreads([join(root, "large")])).toBe(0);
      expect(searchThreads([join(root, "small"), join(root, "large")])).toBe(0);
    } finally {
      rmSync(root, { recursive: true, force: true });
    }
  });

  test("JsonCollector czyta zdarzenia z tekstem i bajtami, pomija wiersze uszkodzone", () => {
    const collector = new JsonCollector();
    collector.feed('{"type":"match","data":{}}');
    collector.feed('{"type":"begin","data":{"path":{"bytes":"' + Buffer.from("/x/ż.txt").toString("base64") + '"}}}');
    collector.feed('{"type":"match","data":{"lines":{"text":"żółw ala\\n"},"line_number":4,"submatches":[{"match":{"text":"ala"},"start":8}]}}');
    collector.feed('{"type":"context","data":{"lines":{"text":"dalej\\n"},"line_number":5}}');
    collector.feed("{uszkodzony");
    collector.feed("");
    expect(collector.files[0]?.path).toBe("/x/ż.txt");
    expect(collector.files[0]?.rows.map((row) => [row.line, row.match, row.column])).toEqual([[4, true, 5], [5, false, 0]]);
    expect(charColumn("abc", 2)).toBe(2);
  });

  test("isDefinition rozpoznaje deklaracje i przypisania funkcji", () => {
    const row = (text: string, part: string) => ({ line: 1, text, match: true, parts: [part], column: 0 });
    expect(isDefinition(row("export function total(a) {", "total"))).toBe(true);
    expect(isDefinition(row("const total = (a: number) => a;", "total"))).toBe(true);
    expect(isDefinition(row("return total(1);", "total"))).toBe(false);
    expect(isDefinition({ line: 1, text: "x", match: true, parts: [], column: 0 })).toBe(false);
  });
});

describe("kontrole rdzenia", () => {
  const native = join(import.meta.dir, "..", "..");

  test("nazwy narzędzi i parametrów przechodzą kontrolę nazw", () => {
    expect(tools.map((tool) => tool.name)).toEqual(["Read", "SearchFile", "SearchContent", "Stat"]);
    expect(tools.flatMap((tool) => toolProblems(tool))).toEqual([]);
  });

  test("pliki kodu programu mają nagłówek, a narzędzia plik licencji", async () => {
    expect(checkHeaders(join(native, "files"))).toEqual([]);
    const own = (await discoverTools(native)).located.filter((item) => tools.some((tool) => tool.name === item.tool.name));
    expect(own).toHaveLength(4);
    expect(checkLicenses(native, own)).toEqual([]);
  });
});
