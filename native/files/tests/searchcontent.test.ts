// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterAll, beforeAll, describe, expect, test } from "bun:test";
import { readFileSync, utimesSync } from "node:fs";
import { join } from "node:path";
import { createBench } from "./helpers.ts";
import type { Bench } from "./helpers.ts";

let bench: Bench;

beforeAll(() => {
  bench = createBench();
  const newest = new Date(Date.now() + 5000);
  utimesSync(join(bench.root, "docs/guide.md"), newest, newest);
});

afterAll(async () => {
  await bench.close();
});

function rows(text: string): string[] {
  return text.split("\n").slice(1);
}

describe("SearchContent: tryby wyniku", () => {
  test("domyślnie zwraca pliki ze wspólnym katalogiem w pierwszym wierszu", async () => {
    const out = await bench.call("SearchContent", { pattern: "total", sort: "path" });
    expect(out.text.split("\n")[0]).toBe(bench.root + "/ · 9 trafień w 4 plikach");
    expect(rows(out.text)).toEqual(["docs/guide.md", "node_modules/dep/index.js", "src/app.ts", "tests/app.test.ts"]);
    expect(out.data["total_matches"]).toBe(9);
  });

  test("content grupuje trafienia według pliku i oznacza kontekst", async () => {
    const out = await bench.call("SearchContent", { pattern: "return total", output_mode: "content", "-C": 1 });
    expect(out.text.split("\n")).toEqual([bench.root + "/src/ · 1 trafienie w 1 pliku", "app.ts", "22-   sum(): number {", "23:     return total(this.items);", "24-   }"]);
    const asymmetric = await bench.call("SearchContent", { pattern: "return total", output_mode: "content", "-A": 2, "-B": 0, "-n": false, trim: true });
    expect(rows(asymmetric.text)).toEqual(["app.ts", "return total(this.items);", "}", "}"]);
  });

  test("count i count_by", async () => {
    const count = await bench.call("SearchContent", { pattern: "total", output_mode: "count", sort: "path" });
    expect(rows(count.text)).toEqual(["docs/guide.md:1", "node_modules/dep/index.js:1", "src/app.ts:4", "tests/app.test.ts:3"]);
    const byDir = await bench.call("SearchContent", { pattern: "total", count_by: "dir" });
    expect(rows(byDir.text)[0]).toBe("4\tsrc/");
    const byExt = await bench.call("SearchContent", { pattern: "total", count_by: "ext" });
    expect(rows(byExt.text)[0]).toBe("7\t.ts");
    const byFile = await bench.call("SearchContent", { pattern: "total", count_by: "file" });
    expect(rows(byFile.text)[0]).toBe("4\tsrc/app.ts");
  });

  test("files_without_match, glob, type, -i i fixed_strings", async () => {
    const without = await bench.call("SearchContent", { pattern: "total", files_without_match: true, glob: "*.ts *.py" });
    expect(without.text.split("\n")[0]).toBe(bench.root + "/src/ · 2 pliki bez trafień");
    expect(rows(without.text).sort()).toEqual(["big.ts", "util.py"]);
    const typed = await bench.call("SearchContent", { pattern: "helper", type: "py", output_mode: "count" });
    expect(rows(typed.text)).toEqual(["util.py:2"]);
    const insensitive = await bench.call("SearchContent", { pattern: "PRZEWODNIK", "-i": true });
    expect(rows(insensitive.text)).toEqual(["guide.md"]);
    const fixed = await bench.call("SearchContent", { pattern: "sum()", fixed_strings: true, output_mode: "content" });
    expect(rows(fixed.text)).toEqual(["app.ts", "22:   sum(): number {"]);
    expect((await bench.call("SearchContent", { pattern: "nie-ma-takiego-tekstu" })).text).toBe("brak trafień");
  });

  test("multiline, only_matching, max_columns i max_count_per_file", async () => {
    const multi = await bench.call("SearchContent", { pattern: "add\\(value: number\\): void \\{\\n\\s+this", multiline: true, output_mode: "content" });
    expect(rows(multi.text)).toEqual(["app.ts", "18:   add(value: number): void {", "19:     this.items.push(value);"]);
    const only = await bench.call("SearchContent", { pattern: "step\\d", output_mode: "content", only_matching: true, max_count_per_file: 2, path: "src/big.ts" });
    expect(rows(only.text)).toEqual(["big.ts", "3: step0", "8: step1"]);
    const clipped = await bench.call("SearchContent", { pattern: "reduce", output_mode: "content", max_columns: 20 });
    expect(rows(clipped.text)[1]).toBe("12:   return values.redu…[+50 zn.]");
  });

  test("dedupe_lines zwija identyczne wiersze z liczbą wystąpień", async () => {
    const out = await bench.call("SearchContent", { pattern: "const doubled", output_mode: "content", dedupe_lines: true });
    expect(out.text.split("\n")[0]).toContain("różnych wierszy: 1");
    expect(rows(out.text)).toEqual(["80×   const doubled = input * 2;"]);
  });

  test("stronicowanie head_limit i cursor", async () => {
    const first = await bench.call("SearchContent", { pattern: "step\\d+", output_mode: "content", path: "src", head_limit: 2 });
    expect(first.text.split("\n")[0]).toMatch(/· wiersze 1–2 · cursor=2$/);
    const second = await bench.call("SearchContent", { pattern: "step\\d+", output_mode: "content", path: "src", head_limit: 2, cursor: "2" });
    expect(rows(second.text)).toEqual(["big.ts", "13: export function step2(input: number): number {", "18: export function step3(input: number): number {"]);
    const files = await bench.call("SearchContent", { pattern: "total", sort: "path", head_limit: 1, offset: 1 });
    expect(files.text.split("\n")[0]).toMatch(/· pliki 2–2 · cursor=2$/);
  });
});

describe("SearchContent: składnia, ranking i wzorce", () => {
  test("scope ogranicza trafienia do kodu, komentarzy albo napisów", async () => {
    const code = await bench.call("SearchContent", { pattern: "total", output_mode: "content", scope: "code", path: "src/app.ts" });
    expect(rows(code.text)).toEqual(["app.ts", "9: export function total(values: number[]): number {", "23:     return total(this.items);"]);
    const comments = await bench.call("SearchContent", { pattern: "total", output_mode: "content", scope: "comments", path: "src/app.ts" });
    expect(rows(comments.text)).toEqual(["app.ts", "10:   // total w komentarzu"]);
    const strings = await bench.call("SearchContent", { pattern: "total", output_mode: "count", scope: "strings", path: "src/app.ts" });
    expect(rows(strings.text)).toEqual(["app.ts:1"]);
    const context = await bench.call("SearchContent", { pattern: "total", output_mode: "content", scope: "comments", path: "src/app.ts", "-A": 1 });
    expect(rows(context.text)).toEqual(["app.ts", "10:   // total w komentarzu", '11-   const label = "total w napisie";']);
  });

  test("enclosing dopisuje obejmujący element w TypeScript, Pythonie i Markdown", async () => {
    const out = await bench.call("SearchContent", { pattern: "helper\\(name\\)", output_mode: "content", enclosing: true, sort: "path" });
    expect(rows(out.text)).toEqual(["util.py", "▸ helper", "4: def helper(name):", "▸ Greeter.greet", "11:         return helper(name)"]);
    const typescript = await bench.call("SearchContent", { pattern: "this\\.items", output_mode: "content", enclosing: true });
    expect(rows(typescript.text)).toEqual(["app.ts", "▸ Basket.add", "19:     this.items.push(value);", "▸ Basket.sum", "23:     return total(this.items);"]);
  });

  test("sort=rank stawia definicję w źródłach przed testami, dokumentacją i plikami generowanymi", async () => {
    const out = await bench.call("SearchContent", { pattern: "total", sort: "rank" });
    expect(rows(out.text)).toEqual(["src/app.ts", "tests/app.test.ts", "docs/guide.md", "node_modules/dep/index.js"]);
    const newest = await bench.call("SearchContent", { pattern: "total", sort: "mtime" });
    expect(rows(newest.text)[0]).toBe("docs/guide.md");
  });

  test("patterns podaje liczniki na wzorzec", async () => {
    const out = await bench.call("SearchContent", { patterns: ["total", "helper"], output_mode: "count", sort: "path" });
    expect(out.text.split("\n")[0]).toBe(bench.root + "/ · 12 trafień w 5 plikach · total: 9, helper: 3");
    expect((await bench.call("SearchContent", {})).text).toStartWith("ERR invalid_argument: Wymagane jest pattern");
  });

  test("wiele trafień: liczniki i pierwsze trafienia przed treścią, pełna treść w pliku wyniku", async () => {
    bench.write("src/other.ts", Array.from({ length: 30 }, (_, index) => "export const step" + String(index) + "x = " + String(index) + ";").join("\n") + "\n");
    const out = await bench.call("SearchContent", { pattern: "step\\d+", output_mode: "content", path: "src" });
    const lines = out.text.split("\n");
    expect(lines[0]).toBe(bench.root + "/src/ · 110 trafień w 2 plikach");
    expect(lines[1]).toBe("# pliki (trafienia)");
    expect(lines.slice(2, 4)).toEqual(["80\tbig.ts", "30\tother.ts"]);
    expect(out.text).toContain("# pierwsze trafienia");
    expect(out.text).toContain("# treść");
    expect(out.omitted).toBeGreaterThan(0);
    expect(readFileSync(out.resultPath, "utf8")).toContain("398: export function step79");
    const summary = await bench.call("SearchContent", { pattern: "step\\d+", output_mode: "content", path: "src", adaptive: true });
    expect(summary.text).not.toContain("# treść");
    expect(summary.omitted).toBe(0);
    const plain = await bench.call("SearchContent", { pattern: "step\\d+", output_mode: "content", path: "src", adaptive: false });
    expect(plain.text).not.toContain("# pliki");
  });

  test("liczniki katalogów w skrócie przy trafieniach w wielu katalogach", async () => {
    for (let index = 0; index < 12; index += 1) bench.write("wide/d" + String(index) + "/f.txt", "znacznik\n".repeat(6));
    const out = await bench.call("SearchContent", { pattern: "znacznik", output_mode: "content", path: "wide", adaptive: true });
    expect(out.text).toContain("…+2 plików");
    expect(out.text).toContain("# katalogi\n6\td0/");
    expect(out.text).toContain("…+7 katalogów");
  });
});

describe("SearchContent: odmowy i ochrona", () => {
  test("niepoprawne wyrażenie zwraca błąd z przyczyną", async () => {
    const out = await bench.call("SearchContent", { pattern: "(" });
    expect(out.text).toStartWith("ERR invalid_pattern");
    expect(out.text).toContain("fixed_strings=true");
  });

  test("nieistniejąca ścieżka wyszukiwania jest błędem not_found ze ścieżką, nie błędem wzorca", async () => {
    const out = await bench.call("SearchContent", { pattern: "loadConfig", path: "brak" });
    expect(out.text).toStartWith("ERR not_found: Ścieżka wyszukiwania nie istnieje: ");
    expect(out.text).toContain("brak");
    expect(out.text).not.toContain("fixed_strings");
  });

  test("ścieżki chronione nie trafiają do wyniku, pliki ukryte wymagają include_hidden", async () => {
    const hidden = await bench.call("SearchContent", { pattern: "total|TOKEN", include_hidden: true, sort: "path" });
    expect(hidden.text).toContain(".hidden/inner.txt");
    expect(hidden.text).not.toContain(".env");
    const plain = await bench.call("SearchContent", { pattern: "ukryty" });
    expect(plain.text).toBe("brak trafień");
    expect((await bench.call("SearchContent", { pattern: "TOKEN", path: ".env" })).text).toStartWith("ERR protected_path");
  });

  test("paths dodaje kolejne pliki do path, etag potwierdza brak zmian", async () => {
    const out = await bench.call("SearchContent", { pattern: "helper", path: "src/app.ts", paths: ["src/util.py"], output_mode: "count", verbosity: "verbose" });
    const etag = /^@ etag=([0-9a-f]{12})/.exec(out.text)?.[1] ?? "";
    expect(out.text).toContain("app.ts:1");
    expect(out.text).toContain("util.py:2");
    const same = await bench.call("SearchContent", { pattern: "helper", path: "src/app.ts", paths: ["src/util.py"], output_mode: "count", unchanged_since: etag });
    expect(same.text).toBe("= bez zmian etag=" + etag);
    const json = await bench.call("SearchContent", { pattern: "helper", path: "src/util.py", format: "json", fields: ["total_matches"] });
    expect(JSON.parse(json.text)).toEqual({ total_matches: 2 });
  });
});
