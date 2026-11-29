// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterAll, beforeAll, describe, expect, test } from "bun:test";
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { createBench, pdfBytes } from "./helpers.ts";
import type { Bench } from "./helpers.ts";

let bench: Bench;

beforeAll(() => {
  bench = createBench();
});

afterAll(async () => {
  await bench.close();
});

function shaOf(text: string): string {
  return /sha256=([0-9a-f]{12})/.exec(text)?.[1] ?? "";
}

describe("Read: okno wierszy", () => {
  test("zwraca nagłówek ze skrótem i zakresem oraz numerowane wiersze", async () => {
    const out = await bench.call("Read", { file_path: "src/app.ts" });
    const lines = out.text.split("\n");
    expect(lines[0]).toMatch(/^@ sha256=[0-9a-f]{12} w\. 1–25\/25$/);
    expect(lines[1]).toBe("1│// Moduł przykładowy.");
    expect(out.text).toContain("3–5│\n6│const LIMIT = 10;");
    expect(out.isError).toBe(false);
    expect(out.data["partial"]).toBe(false);
  });

  test("offset i limit podają next_offset", async () => {
    const out = await bench.call("Read", { file_path: "src/app.ts", offset: 9, limit: 2 });
    expect(out.text.split("\n")).toEqual([expect.stringMatching(/w\. 9–10\/25 next_offset=11$/), "9│export function total(values: number[]): number {", "10│  // total w komentarzu"]);
  });

  test("offset poza plikiem jest błędem", async () => {
    const out = await bench.call("Read", { file_path: "src/app.ts", offset: 99 });
    expect(out.text).toStartWith("ERR out_of_range");
  });

  test("ranges łączy przedziały, tail zwraca koniec, around okolice trafień", async () => {
    const ranges = await bench.call("Read", { file_path: "src/app.ts", ranges: [[1, 2], [2, 3], [15, 15], [90, 95]] });
    expect(ranges.text.split("\n")[0]).toContain("w. 1–3,15/25");
    const tail = await bench.call("Read", { file_path: "src/app.ts", tail: 2 });
    expect(tail.text.split("\n").slice(1)).toEqual(["24│  }", "25│}"]);
    const around = await bench.call("Read", { file_path: "src/app.ts", around: { pattern: "sum\\(\\)", context: 1 } });
    expect(around.text.split("\n")[0]).toContain("w. 21–23/25 trafień: 1");
    const none = await bench.call("Read", { file_path: "src/app.ts", around: { pattern: "nieobecne" } });
    expect(none.text).toMatch(/w\. 0\/25 trafień: 0$/);
  });

  test("numbers=false zwraca treść dosłowną z separatorem przedziałów", async () => {
    const out = await bench.call("Read", { file_path: "src/app.ts", ranges: [[1, 1], [6, 6]], numbers: false });
    expect(out.text.split("\n").slice(1)).toEqual(["// Moduł przykładowy.", "…", "const LIMIT = 10;"]);
  });

  test("verbosity quiet pomija nagłówek, verbose dodaje metadane", async () => {
    const quiet = await bench.call("Read", { file_path: "config.toml", tail: 1, verbosity: "quiet" });
    expect(quiet.text).toBe("8│retries = 3");
    const verbose = await bench.call("Read", { file_path: "notes.txt", verbosity: "verbose" });
    expect(verbose.text.split("\n")[0]).toMatch(/size=25B mtime=\S+ eol=CRLF encoding=utf-8$/);
    expect(verbose.text).toContain("1│pierwszy\n2│drugi");
  });

  test("długi wiersz jest obcinany z liczbą pominiętych znaków", async () => {
    bench.write("long.txt", "x".repeat(2500) + "\n");
    const out = await bench.call("Read", { file_path: "long.txt", max_chars: 5000 });
    expect(out.text).toContain("…[+500 zn.]");
  });

  test("pusty plik ma zakres zerowy", async () => {
    bench.write("empty.txt", "");
    const out = await bench.call("Read", { file_path: "empty.txt" });
    expect(out.text).toMatch(/^@ sha256=[0-9a-f]{12} w\. 0\/0$/);
  });
});

describe("Read: odczyt strukturalny", () => {
  test("symbol w TypeScript i Pythonie", async () => {
    const method = await bench.call("Read", { file_path: "src/app.ts", symbol: "Basket.sum" });
    expect(method.text.split("\n")).toEqual([expect.stringMatching(/w\. 22–24\/25 method Basket\.sum$/), "22│  sum(): number {", "23│    return total(this.items);", "24│  }"]);
    const python = await bench.call("Read", { file_path: "src/util.py", symbol: "helper" });
    expect(python.text).toContain("4│def helper(name):");
    expect(python.text).not.toContain("class Greeter");
  });

  test("section, key w YAML, TOML i JSON", async () => {
    const section = await bench.call("Read", { file_path: "docs/guide.md", section: "## Instalacja" });
    expect(section.text).toContain("section Przewodnik > Instalacja");
    expect(section.text).toContain("7│Krok pierwszy.");
    expect(section.text).not.toContain("Użycie");
    const yaml = await bench.call("Read", { file_path: "config.yaml", key: "server.port" });
    expect(yaml.text.split("\n")[1]).toBe("4│  port: 8080");
    const toml = await bench.call("Read", { file_path: "config.toml", key: "server" });
    expect(toml.text).toContain("3│[server]");
    const json = await bench.call("Read", { file_path: "package.json", key: "scripts.build" });
    expect(json.text).toContain('"build": "tsc"');
  });

  test("brak elementu, format bez struktury i kilka selektorów są błędami", async () => {
    expect((await bench.call("Read", { file_path: "src/app.ts", symbol: "brak" })).text).toStartWith("ERR element_not_found");
    expect((await bench.call("Read", { file_path: "notes.txt", symbol: "x" })).text).toStartWith("ERR unsupported_structure");
    expect((await bench.call("Read", { file_path: "src/app.ts", symbol: "total", tail: 3 })).text).toStartWith("ERR invalid_argument: Podano kilka selektorów");
    expect((await bench.call("Read", { file_path: "src/app.ts", cell: 1 })).text).toStartWith("ERR invalid_argument: Pole cell");
    expect((await bench.call("Read", { file_path: "src/app.ts", around: { pattern: "(" } })).text).toStartWith("ERR invalid_argument: Niepoprawne wyrażenie");
  });

  test("syntax outline, symbols i outline_first", async () => {
    const outline = await bench.call("Read", { file_path: "src/app.ts", syntax: "outline" });
    expect(outline.text.split("\n")).toEqual([expect.stringMatching(/zarys: 6, w\. 25$/), "6 variable LIMIT", "8–13 function total", "15–25 class Basket", "16  property items", "18–20  method add", "22–24  method sum"]);
    const symbols = await bench.call("Read", { file_path: "src/app.ts", syntax: "symbols" });
    expect(symbols.text).not.toContain("variable");
    expect(symbols.text).toContain("8–13 function total");
    const first = await bench.call("Read", { file_path: "docs/guide.md", outline_first: true });
    expect(first.text.split("\n").slice(1)).toEqual(["1–12 # Przewodnik", "5–9 ## Instalacja", "10–12 ## Użycie"]);
    const keys = await bench.call("Read", { file_path: "config.yaml", syntax: "outline" });
    expect(keys.text).toContain("2–4 server\n3  host");
    const plain = await bench.call("Read", { file_path: "notes.txt", syntax: "outline" });
    expect(plain.text).toContain("brak rozpoznanej struktury");
  });

  test("json_path i json_depth zwracają wartość z podglądem", async () => {
    const value = await bench.call("Read", { file_path: "package.json", json_path: "scripts.test" });
    expect(value.text.split("\n")).toEqual([expect.stringMatching(/scripts\.test string$/), '"bun test"']);
    const shallow = await bench.call("Read", { file_path: "package.json", json_depth: 1 });
    expect(shallow.text).toContain('"scripts": "{…2}"');
    expect(shallow.text).toContain('"list": "[…2]"');
    const item = await bench.call("Read", { file_path: "package.json", json_path: "list[1].deep" });
    expect(item.text).toEndWith("true");
    expect((await bench.call("Read", { file_path: "package.json", json_path: "list[7]" })).text).toStartWith("ERR element_not_found: Indeks 7");
    expect((await bench.call("Read", { file_path: "package.json", json_path: "nope" })).text).toContain("Dostępne: name, scripts, list");
    expect((await bench.call("Read", { file_path: "config.toml", json_path: "a" })).text).toStartWith("ERR invalid_json");
  });
});

describe("Read: limit znaków", () => {
  test("plik dłuższy niż limit zaczyna się nagłówkiem z next_offset i zarysem", async () => {
    const out = await bench.call("Read", { file_path: "src/big.ts" });
    const lines = out.text.split("\n");
    const head = /w\. 1–401\/401 w limicie do w\. (\d+) next_offset=(\d+)$/.exec(lines[0] ?? "");
    expect(head).not.toBeNull();
    const last = Number(head?.[1]);
    expect(Number(head?.[2])).toBe(last + 1);
    expect(lines[1]).toBe("# zarys (wiersze, element)");
    expect(out.text).toContain("3–6 function step0");
    expect(out.text).toContain("\n# treść\n1│// Duży plik.");
    expect(out.text).toContain("\n" + String(last) + "│");
    expect(out.omitted).toBeGreaterThan(0);
    const full = readFileSync(out.resultPath, "utf8");
    expect(full).toContain("401│}");
    expect(out.text.split("\n[pominięto")[0]?.length).toBeLessThanOrEqual(1000);
  });

  test("kolejne wywołanie z next_offset kontynuuje bez zarysu", async () => {
    const out = await bench.call("Read", { file_path: "src/big.ts", offset: 23, limit: 10 });
    expect(out.text).not.toContain("# zarys");
    expect(out.text.split("\n")[0]).toMatch(/w\. 23–32\/401 next_offset=33$/);
  });

  test("max_chars podnosi limit jednego wywołania", async () => {
    const out = await bench.call("Read", { file_path: "src/big.ts", max_chars: 20000 });
    expect(out.omitted).toBe(0);
    expect(out.text).not.toContain("# zarys");
    expect(out.text).toEndWith("401│}");
  });
});

describe("Read: wiele celów", () => {
  test("targets czyta zakresy wielu plików ze wspólnym katalogiem", async () => {
    const out = await bench.call("Read", { targets: [{ file_path: "src/app.ts", symbol: "total" }, { file_path: "src/util.py", symbol: "Greeter" }, { file_path: "config.toml", key: "server" }] });
    const lines = out.text.split("\n");
    expect(lines[0]).toBe("# " + bench.root + "/");
    expect(lines[1]).toMatch(/^@ src\/app\.ts sha256=[0-9a-f]{12} w\. 8–13\/25 function total$/);
    expect(out.text).toContain("@ src/util.py");
    expect(out.text).toContain("@ config.toml");
    expect((out.data["files"] as unknown[]).length).toBe(3);
  });

  test("targets z plikiem domyślnym i podział limitu z plikiem pełnej treści", async () => {
    const out = await bench.call("Read", { file_path: "src/big.ts", targets: [{ ranges: [[1, 60]] }, { symbol: "step70" }, { file_path: "src/app.ts" }] });
    const lines = out.text.split("\n");
    const stored = /ucięte cele: (\d+); pełna treść: (\S+)$/.exec(lines[0] ?? "");
    expect(stored).not.toBeNull();
    expect(Number(stored?.[1])).toBeGreaterThanOrEqual(1);
    expect(stored?.[2]).toStartWith(bench.harness.sessionDir);
    expect(readFileSync(stored?.[2] ?? "", "utf8")).toContain("60│");
    expect(out.text).toMatch(/…\[\+\d+ w\.; next_offset=\d+\]/);
    expect(out.text).toContain("function step70");
    expect(out.omitted).toBe(0);
  });

  test("paths z known zwraca wiersz = dla pliku bez zmian, błąd celu nie przerywa pozostałych", async () => {
    const first = await bench.call("Read", { file_path: "config.yaml", paths: ["config.toml", "brak.txt"] });
    expect(first.isError).toBe(false);
    expect(first.text).toContain("@ brak.txt ERR not_found");
    const sha = shaOf(first.text);
    const again = await bench.call("Read", { file_path: "config.yaml", paths: ["config.toml"], known: { "config.yaml": sha } });
    expect(again.text).toContain("= config.yaml sha256=" + sha);
    expect(again.text).toContain("@ config.toml sha256=");
  });

  test("brak celu i nadmiar celów są błędami", async () => {
    expect((await bench.call("Read", {})).text).toStartWith("ERR invalid_argument: Wymagane jest file_path");
    expect((await bench.call("Read", { targets: [{ symbol: "x" }] })).text).toStartWith("ERR invalid_argument: Cel w targets");
    const many = Array.from({ length: 20 }, (_, index) => "f" + String(index));
    expect((await bench.call("Read", { file_path: "a", paths: many })).text).toContain("najwyżej 20 celów");
  });
});

describe("Read: stan sesji", () => {
  test("unchanged_since potwierdza brak zmian bez treści, a po zmianie zwraca treść", async () => {
    const path = bench.write("state.txt", "a\nb\n");
    const first = await bench.call("Read", { file_path: path });
    const sha = shaOf(first.text);
    const same = await bench.call("Read", { file_path: path, unchanged_since: sha });
    expect(same.text).toBe("@ bez zmian sha256=" + sha);
    writeFileSync(path, "a\nb\nc\nd\n");
    const changed = await bench.call("Read", { file_path: path, unchanged_since: sha });
    expect(changed.text).toContain("3│c");
  });

  test("unchanged_since działa także bez wcześniejszego odczytu w sesji", async () => {
    const path = bench.write("fresh.txt", "x\n");
    const digest = new Bun.CryptoHasher("sha256").update("x\n").digest("hex").slice(0, 12);
    expect((await bench.call("Read", { file_path: path, unchanged_since: digest })).text).toBe("@ bez zmian sha256=" + digest);
  });

  test("diff_since zwraca różnicę względem wcześniejszego odczytu", async () => {
    const path = bench.write("diff.txt", "jeden\ndwa\ntrzy\n");
    expect((await bench.call("Read", { file_path: path, diff_since: "last" })).text).toStartWith("ERR no_previous_read");
    const first = await bench.call("Read", { file_path: path });
    const same = await bench.call("Read", { file_path: path, diff_since: "last" });
    expect(same.text).toContain("bez zmian od " + shaOf(first.text));
    writeFileSync(path, "jeden\nDWA\ntrzy\ncztery\n");
    const diff = await bench.call("Read", { file_path: path, diff_since: shaOf(first.text) });
    expect(diff.text.split("\n")[0]).toMatch(/diff od [0-9a-f]{12} \+2 −1$/);
    expect(diff.text).toContain("-dwa\n+DWA");
  });

  test("odczyt trafia do trwałego stanu sesji", async () => {
    await bench.call("Read", { file_path: "config.yaml" });
    const stored = JSON.parse(readFileSync(join(bench.harness.sessionDir, "native", "files", "read-state.json"), "utf8")) as Record<string, { sha256: string; partial: boolean; lines: number }>;
    const record = stored[join(bench.root, "config.yaml")];
    expect(record?.sha256).toHaveLength(64);
    expect(record?.partial).toBe(false);
    expect(record?.lines).toBe(7);
  });

  test("header_only zwraca metadane bez treści", async () => {
    const out = await bench.call("Read", { file_path: "notes.txt", header_only: true });
    expect(out.text).toMatch(/^@ sha256=[0-9a-f]{12} lines=3 size=25B mtime=\S+ eol=CRLF encoding=utf-8$/);
  });

  test("format json i fields zwracają dane strukturalne", async () => {
    const out = await bench.call("Read", { file_path: "config.toml", tail: 1, format: "json", fields: ["content", "lines"] });
    expect(JSON.parse(out.text)).toEqual({ content: "8│retries = 3", lines: 8 });
  });
});

describe("Read: notebook, obraz, PDF", () => {
  test("notebook w całości i pojedyncza komórka", async () => {
    const all = await bench.call("Read", { file_path: "analysis.ipynb" });
    expect(all.text.split("\n")[0]).toMatch(/komórki: 3 \(code 2\)$/);
    expect(all.text).toContain("[1] code\nx = 1\nprint(x)\n→ 1\n→ 2\n→ 3\n→ …+2 w.");
    expect(all.text).toContain("→ ValueError: zła wartość\n→ [image/png]\n→ 42");
    const cell = await bench.call("Read", { file_path: "analysis.ipynb", cell: 1 });
    expect(cell.text.split("\n")[0]).toMatch(/komórka 1\/3 \(JSON: cells\[1\]\)$/);
    expect(cell.text).toContain("→ 5");
    const byId = await bench.call("Read", { file_path: "analysis.ipynb", cell: "intro" });
    expect(byId.text).toContain("# Analiza");
    expect((await bench.call("Read", { file_path: "analysis.ipynb", cell: 9 })).text).toStartWith("ERR element_not_found: Brak komórki 9");
    const asJson = await bench.call("Read", { file_path: "analysis.ipynb", json_path: "cells[0].cell_type" });
    expect(asJson.text).toEndWith('"markdown"');
    bench.write("bad.ipynb", "{");
    expect((await bench.call("Read", { file_path: "bad.ipynb" })).text).toStartWith("ERR invalid_notebook");
  });

  test("obraz zwraca wymiary i typ", async () => {
    const out = await bench.call("Read", { file_path: "logo.png" });
    expect(out.text).toMatch(/^@ image 640x480 image\/png 33B sha256=[0-9a-f]{12}$/);
    expect(out.data["width"]).toBe(640);
  });

  test("obraz ponad limit Operatora zwraca sam opis", async () => {
    const small = createBench({ DANACO_TOOLS_FILES_READ_IMAGE_MAX_BYTES: "10" });
    const out = await small.call("Read", { file_path: "logo.png" });
    expect(out.text).toContain("image 640x480 image/png 33B (ponad limit podglądu 10B)");
    await small.close();
  });

  test("PDF jako tekst stron i jako obrazy w katalogu sesji", async () => {
    bench.write("doc.pdf", pdfBytes("Tekst strony pierwszej"));
    const text = await bench.call("Read", { file_path: "doc.pdf" });
    expect(text.text.split("\n")[0]).toBe("@ pdf strony 1–1/1");
    expect(text.text).toContain("[strona 1]\n");
    expect(text.text).toContain("Tekst strony pierwszej");
    const image = await bench.call("Read", { file_path: "doc.pdf", pdf_mode: "image", pages: "1" });
    const file = /strona 1: (\S+\.png)/.exec(image.text)?.[1] ?? "";
    expect(file).toStartWith(bench.harness.sessionDir);
    expect(existsSync(file)).toBe(true);
    expect((await bench.call("Read", { file_path: "doc.pdf", pages: "4" })).text).toStartWith("ERR invalid_argument: Strony spoza dokumentu");
    bench.write("broken.pdf", "to nie jest pdf");
    expect((await bench.call("Read", { file_path: "broken.pdf" })).text).toStartWith("ERR pdf_unreadable");
  });
});

describe("Read: odmowy", () => {
  test("brak pliku, katalog, plik binarny i ścieżka chroniona", async () => {
    expect((await bench.call("Read", { file_path: "nie-ma.txt" })).text).toStartWith("ERR not_found");
    expect((await bench.call("Read", { file_path: "src" })).text).toStartWith("ERR is_directory");
    bench.write("blob.bin", new Uint8Array([1, 0, 2, 0, 3]));
    expect((await bench.call("Read", { file_path: "blob.bin" })).text).toStartWith("ERR binary_file");
    const guarded = await bench.call("Read", { file_path: ".env" });
    expect(guarded.text).toStartWith("ERR protected_path");
    expect(guarded.text).not.toContain("wartosc-tajna");
  });

  test("plik ponad limit rozmiaru wymaga selektora", async () => {
    const small = createBench({ DANACO_TOOLS_FILES_READ_MAX_BYTES: "1000" });
    expect((await small.call("Read", { file_path: "src/big.ts" })).text).toStartWith("ERR too_large");
    const selected = await small.call("Read", { file_path: "src/big.ts", symbol: "step3" });
    expect(selected.text).toContain("function step3");
    await small.close();
  });

  test("schemat odrzuca nieznane pole i parametr oczekiwania", async () => {
    expect((await bench.call("Read", { file_path: "src/app.ts", wait_s: 3 })).text).toStartWith("ERR invalid_argument");
    expect((await bench.call("Read", { file_path: "src/app.ts", save_to: "/tmp/x" })).text).toStartWith("ERR invalid_argument");
  });
});
