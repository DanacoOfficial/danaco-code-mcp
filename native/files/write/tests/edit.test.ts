// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, beforeEach, describe, expect, test } from "bun:test";
import { existsSync, readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
import { sha256 } from "../../../safety/index.ts";
import { MemoryLedger, createBench } from "./helpers.ts";
import type { Bench } from "./helpers.ts";

const CODE = [
  'import { x } from "./x";',
  "",
  "function alpha(id: number) {",
  "  const width = id * 2;",
  "  return width;",
  "}",
  "",
  "function beta(id: number) {",
  "  const idx = id + 1;",
  '  return "id" + idx; // id w komentarzu',
  "}",
  "",
].join("\n");

let bench: Bench;

beforeEach(() => {
  bench = createBench();
});

afterEach(async () => {
  await bench.cleanup();
});

describe("Edit: zamiana fragmentu", () => {
  test("wynik zaczyna się wierszem rozstrzygającym, a operacja ma migawkę i wpis dziennika w katalogu sesji", async () => {
    const path = bench.file("a.ts", CODE);
    const event = await bench.call("Edit", { file_path: path, old_string: "return width;", new_string: "return width + 1;" });
    expect(event.isError).toBe(false);
    expect(event.text.split("\n")[0]).toMatch(new RegExp("^OK " + path + ":5 \\+1 -1 sha=[0-9a-f]{12} op=op-1$"));
    expect(event.text).toContain("-5   return width;\n+5   return width + 1;");
    expect(event.text).not.toContain("Danaco Agent");
    expect(bench.read("a.ts")).toBe(CODE.replace("return width;", "return width + 1;"));
    const safety = join(bench.harness.sessionDir, "native", "safety");
    expect(readdirSync(join(safety, "operations", "op-1")).some((name) => name.startsWith("before-"))).toBe(true);
    expect(readFileSync(join(safety, "journal.jsonl"), "utf8")).toContain("op-1");
    expect(readFileSync(event.resultPath, "utf8")).toContain("OK " + path);
    expect(event.resultPath.startsWith(bench.harness.sessionDir)).toBe(true);
  });

  test("fragment niejednoznaczny jest odmową z wykazem kandydatów i symboli, plik pozostaje bez zmian", async () => {
    const path = bench.file("a.ts", CODE);
    const event = await bench.call("Edit", { file_path: path, old_string: "id: number", new_string: "id: string" });
    expect(event.isError).toBe(true);
    expect(event.text).toStartWith("ERR ambiguous_match");
    expect(event.text).toContain("w. 3 [function alpha]");
    expect(event.text).toContain("w. 8 [function beta]");
    expect(bench.read("a.ts")).toBe(CODE);
  });

  test("occurrence i target rozstrzygają niejednoznaczność bez naruszenia drugiego wystąpienia", async () => {
    const path = bench.file("a.ts", CODE);
    const second = await bench.call("Edit", { file_path: path, old_string: "id: number", new_string: "id: string", occurrence: 2 });
    expect(second.isError).toBe(false);
    expect(bench.read("a.ts")).toBe(CODE.replace("beta(id: number)", "beta(id: string)"));
    const targeted = await bench.call("Edit", { file_path: path, old_string: "id: number", new_string: "id: bigint", target: { symbol: "alpha" } });
    expect(targeted.isError).toBe(false);
    expect(bench.read("a.ts")).toBe(CODE.replace("beta(id: number)", "beta(id: string)").replace("alpha(id: number)", "alpha(id: bigint)"));
  });

  test("dopasowanie pomija różnice wcięć i końców wierszy, a plik zachowuje CRLF i własne wcięcia", async () => {
    const original = "class Box {\r\n\tsize() {\r\n\t\tconst a = 1;\r\n\t\treturn a;\r\n\t}\r\n}\r\n";
    const path = bench.file("box.ts", original);
    const event = await bench.call("Edit", { file_path: path, old_string: "    const a = 1;\n    return a;", new_string: "    const a = 2;\n    return a * 2;" });
    expect(event.isError).toBe(false);
    expect(bench.read("box.ts")).toBe("class Box {\r\n\tsize() {\r\n\t\tconst a = 2;\r\n\t\treturn a * 2;\r\n\t}\r\n}\r\n");
    expect(event.text).toContain("dopasowanie: pominięto różnicę wcięć");
  });

  test("whitespace=exact odmawia dopasowania łagodnego i podaje najbliższy fragment", async () => {
    const path = bench.file("a.ts", CODE);
    const event = await bench.call("Edit", { file_path: path, old_string: "      const width = id * 2;", new_string: "x", whitespace: "exact" });
    expect(event.text).toStartWith("ERR no_match");
    expect(event.text).toContain("Najbliższy fragment w. 4: const width = id * 2;");
    expect(bench.read("a.ts")).toBe(CODE);
  });

  test("fragment spoza wskazanego celu nie jest zamieniany", async () => {
    const path = bench.file("a.ts", CODE);
    const event = await bench.call("Edit", { file_path: path, old_string: "const idx = id + 1;", new_string: "const idx = 0;", target: { symbol: "alpha" } });
    expect(event.text).toStartWith("ERR no_match");
    expect(event.text).toContain("w granicach wskazanego celu");
    expect(bench.read("a.ts")).toBe(CODE);
  });

  test("regex z grupami, expected_count i on_missing", async () => {
    const path = bench.file("a.ts", CODE);
    const mismatch = await bench.call("Edit", { file_path: path, old_string: "id", new_string: "key", replace_all: true, scope: "all", whole_identifier: false, expected_count: 3 });
    expect(mismatch.text).toStartWith("ERR count_mismatch");
    const skipped = await bench.call("Edit", { file_path: path, old_string: "nie ma takiego", new_string: "x", on_missing: "skip" });
    expect(skipped.text).toContain("bez zmian: brak dopasowania");
    const event = await bench.call("Edit", { file_path: path, old_string: "function (\\w+)\\(id", new_string: "function $1Renamed(id", regex: true, replace_all: true, intended: ["alpha", "beta"] });
    expect(event.isError).toBe(false);
    expect(bench.read("a.ts")).toContain("function alphaRenamed(id: number)");
    expect(bench.read("a.ts")).toContain("function betaRenamed(id: number)");
    const invalid = await bench.call("Edit", { file_path: path, old_string: "(", new_string: "x", regex: true });
    expect(invalid.text).toStartWith("ERR invalid_argument");
  });
});

describe("Edit: alarm przed zapisem", () => {
  test("zakres wierszy wychodzący poza jedną funkcję wstrzymuje zapis i wymienia elementy", async () => {
    const path = bench.file("a.ts", CODE);
    const event = await bench.call("Edit", { file_path: path, line_range: [5, 9], new_string: "  return 0;\n}\n" });
    expect(event.isError).toBe(true);
    expect(event.text).toStartWith("!!! ALARM");
    expect(event.text).toContain("function alpha");
    expect(event.text).toContain("Żaden plik nie został zmieniony");
    expect(bench.read("a.ts")).toBe(CODE);
  });

  test("ponowienie bez pełnego wykazu jest odrzucone, z pełnym wykazem zapisuje", async () => {
    const path = bench.file("a.ts", CODE);
    const request = { file_path: path, line_range: [5, 9], new_string: "  return 0;\n}\n\nfunction beta(id: number) {\n  const idx = id;\n" };
    const first = await bench.call("Edit", request);
    const listed = /intended=(\[.*\])/.exec(first.text)?.[1] ?? "[]";
    const all = JSON.parse(listed) as string[];
    expect(all.length).toBeGreaterThan(0);
    const partial = await bench.call("Edit", { ...request, intended: all.slice(1) });
    expect(partial.text).toStartWith("!!! ALARM");
    expect(bench.read("a.ts")).toBe(CODE);
    const confirmed = await bench.call("Edit", { ...request, intended: all });
    expect(confirmed.isError).toBe(false);
    expect(confirmed.text).toStartWith("OK ");
    expect(bench.read("a.ts")).toContain("const idx = id;\n");
  });

  test("zmiana w obrębie celu, która narusza sąsiednią funkcję, podaje ją w alarmie", async () => {
    const path = bench.file("a.ts", CODE);
    const event = await bench.call("Edit", { file_path: path, target: { symbol: "alpha" }, line_range: [5, 8], new_string: "  return width;\n" });
    expect(event.text).toStartWith("!!! ALARM");
    expect(event.text).toContain("Cel: alpha");
    expect(event.text).toContain("beta");
    expect(bench.read("a.ts")).toBe(CODE);
  });

  test("usunięcie całego elementu w pojedynczej zmianie wymaga dwóch kroków", async () => {
    const path = bench.file("a.ts", CODE);
    const event = await bench.call("Edit", { file_path: path, target: { symbol: "beta" }, new_string: "" });
    expect(event.text).toStartWith("ERR two_step_required");
    expect(bench.read("a.ts")).toBe(CODE);
  });
});

describe("Edit: weryfikacja po zapisie", () => {
  test("zmiana psująca składnię kodu jest wycofana z podaniem pliku i wiersza", async () => {
    const path = bench.file("a.ts", CODE);
    const event = await bench.call("Edit", { file_path: path, old_string: "const width = id * 2;", new_string: "const width = id * ;" });
    expect(event.isError).toBe(true);
    expect(event.text).toStartWith("WYCOFANO op-1");
    expect(event.text).toContain(path + ":4:");
    expect(bench.read("a.ts")).toBe(CODE);
  });

  test("zmiana psująca składnię JSON: najpierw alarm utraty struktury, po potwierdzeniu wycofanie", async () => {
    const original = '{\n  "name": "demo",\n  "port": 8080\n}\n';
    const path = bench.file("conf.json", original);
    const request = { file_path: path, old_string: '"port": 8080', new_string: '"port": 8080,' };
    const alarm = await bench.call("Edit", request);
    expect(alarm.text).toStartWith("!!! ALARM");
    expect(bench.read("conf.json")).toBe(original);
    const forced = await bench.call("Edit", { ...request, intended: ["(struktura pliku)"] });
    expect(forced.text).toStartWith("WYCOFANO");
    expect(forced.text).toContain(path + ":4");
    expect(bench.read("conf.json")).toBe(original);
  });

  test("validate=warn zostawia zapis z ostrzeżeniem, a minimum Operatora podnosi validate=off do reject", async () => {
    const path = bench.file("a.ts", CODE);
    const request = { file_path: path, old_string: "const width = id * 2;", new_string: "const width = id * ;" };
    const warned = await bench.call("Edit", { ...request, validate: "warn" });
    expect(warned.isError).toBe(false);
    expect(warned.text).toContain("UWAGA składnia: " + path + ":4");
    await bench.cleanup();
    bench = createBench({ env: { DANACO_TOOLS_FILES_WRITE_VALIDATE: "reject" } });
    const strict = bench.file("a.ts", CODE);
    const rejected = await bench.call("Edit", { ...request, file_path: strict, validate: "off" });
    expect(rejected.text).toStartWith("WYCOFANO");
    expect(bench.read("a.ts")).toBe(CODE);
  });

  test("nowa diagnostyka serwera języka wycofuje zapis", async () => {
    await bench.cleanup();
    let calls = 0;
    const lsp = { diagnostics: async () => (calls++ === 0 ? [] : [{ line: 5, column: 3, message: "Type 'string' is not assignable", checker: "lsp" }]) };
    bench = createBench({ services: { lsp } });
    const path = bench.file("a.ts", CODE);
    const event = await bench.call("Edit", { file_path: path, old_string: "return width;", new_string: 'return "x";' });
    expect(event.text).toStartWith("WYCOFANO");
    expect(event.text).toContain("is not assignable [lsp]");
    expect(bench.read("a.ts")).toBe(CODE);
  });
});

describe("Edit: zamiana świadoma składni i kontrola kompletności", () => {
  test("replace_all identyfikatora nie zmienia części dłuższych nazw, napisów ani komentarzy", async () => {
    const path = bench.file("a.ts", CODE);
    const event = await bench.call("Edit", { file_path: path, old_string: "id", new_string: "key", replace_all: true });
    expect(event.isError).toBe(false);
    const after = bench.read("a.ts");
    expect(after).toContain("function alpha(key: number)");
    expect(after).toContain("const width = key * 2;");
    expect(after).toContain("const idx = key + 1;");
    expect(after).toContain('return "id" + idx; // id w komentarzu');
    expect(event.text).toContain("zamian=4");
    expect(event.text).toContain("pominięto wystąpienia: 2 w komentarzach i napisach, 4 jako część dłuższego identyfikatora");
  });

  test("scope=all i whole_identifier=false obejmują wszystkie wystąpienia na żądanie", async () => {
    const path = bench.file("a.ts", CODE);
    await bench.call("Edit", { file_path: path, old_string: "id", new_string: "key", replace_all: true, scope: "all", whole_identifier: false, validate: "off" });
    expect(bench.read("a.ts")).not.toContain("id");
    expect(bench.read("a.ts")).toContain("wkeyth");
  });

  test("dopasowania wyłącznie w strefach pominiętych są odmową z podaniem przyczyny", async () => {
    const path = bench.file("a.ts", CODE);
    const event = await bench.call("Edit", { file_path: path, old_string: "komentarzu", new_string: "x", scope: "code" });
    expect(event.text).toStartWith("ERR no_match: Wszystkie dopasowania zostały pominięte: 1 w strefach poza scope");
    const partial = await bench.call("Edit", { file_path: path, old_string: "wid", new_string: "x", whole_identifier: true, replace_all: true });
    expect(partial.text).toContain("2 jako część dłuższego identyfikatora");
    expect(bench.read("a.ts")).toBe(CODE);
  });

  test("scope=comments zmienia wyłącznie komentarz", async () => {
    const path = bench.file("a.ts", CODE);
    const event = await bench.call("Edit", { file_path: path, old_string: "id", new_string: "identyfikator", scope: "comments" });
    expect(event.isError).toBe(false);
    expect(bench.read("a.ts")).toBe(CODE.replace("// id w", "// identyfikator w"));
  });

  test("po zmianie nazwy wynik wymienia pozostawione odwołania w innych plikach", async () => {
    bench.file("package.json", "{}\n");
    const path = bench.file("src/a.ts", CODE);
    bench.file("src/b.ts", 'import { alpha } from "./a";\nconsole.log(alpha(1));\n');
    bench.file("docs/guide.md", "Funkcja alpha liczy szerokość.\n");
    const event = await bench.call("Edit", { file_path: path, old_string: "alpha", new_string: "gamma", replace_all: true });
    expect(event.isError).toBe(false);
    expect(event.text.split("\n")[1]).toContain("pozostałe odwołania do „alpha”");
    expect(event.text).toContain("b.ts");
    expect(bench.read("src/b.ts")).toContain("alpha(1)");
  });
});

describe("Edit: wiersze, kotwice, seria zmian", () => {
  test("insert_after, insert_before, at_line i line_range", async () => {
    const path = bench.file("list.txt", "a\nb\nc\nb\n");
    const ambiguous = await bench.call("Edit", { file_path: path, insert_after: "b", new_string: "x" });
    expect(ambiguous.text).toStartWith("ERR ambiguous_match");
    await bench.call("Edit", { file_path: path, insert_after: "b", at_line: 4, new_string: "po" });
    expect(bench.read("list.txt")).toBe("a\nb\nc\nb\npo\n");
    await bench.call("Edit", { file_path: path, insert_before: "a", new_string: "przed" });
    expect(bench.read("list.txt")).toBe("przed\na\nb\nc\nb\npo\n");
    await bench.call("Edit", { file_path: path, at_line: 2, new_string: "druga" });
    expect(bench.read("list.txt")).toBe("przed\ndruga\na\nb\nc\nb\npo\n");
    await bench.call("Edit", { file_path: path, line_range: [3, 5], new_string: "" });
    expect(bench.read("list.txt")).toBe("przed\ndruga\nb\npo\n");
    await bench.call("Edit", { file_path: path, at_line: 5, new_string: "koniec" });
    expect(bench.read("list.txt")).toBe("przed\ndruga\nb\npo\nkoniec\n");
    const beyond = await bench.call("Edit", { file_path: path, line_range: [4, 99], new_string: "x" });
    expect(beyond.text).toStartWith("ERR out_of_range");
    const missing = await bench.call("Edit", { file_path: path, insert_after: "nie ma", new_string: "x" });
    expect(missing.text).toStartWith("ERR no_match");
  });

  test("in_lines zawęża wyszukiwanie do zakresu wierszy", async () => {
    const path = bench.file("list.txt", "x = 1\ny = 2\nx = 1\n");
    const event = await bench.call("Edit", { file_path: path, old_string: "x = 1", new_string: "x = 9", in_lines: [3, 3] });
    expect(event.isError).toBe(false);
    expect(bench.read("list.txt")).toBe("x = 1\ny = 2\nx = 9\n");
  });

  test("seria edits jest transakcją: błąd drugiej zmiany zostawia plik bez zmian i wskazuje pozycję", async () => {
    const path = bench.file("a.ts", CODE);
    const failed = await bench.call("Edit", { file_path: path, edits: [{ old_string: "return width;", new_string: "return 1;" }, { old_string: "brak tego", new_string: "x" }] });
    expect(failed.text).toStartWith("ERR no_match: edits[1]:");
    expect(bench.read("a.ts")).toBe(CODE);
    const done = await bench.call("Edit", { file_path: path, edits: [{ old_string: "return width;", new_string: "return 1;" }, { old_string: "const idx = id + 1;", new_string: "const idx = id + 2;" }] });
    expect(done.isError).toBe(false);
    expect(bench.read("a.ts")).toBe(CODE.replace("return width;", "return 1;").replace("id + 1", "id + 2"));
    const mixed = await bench.call("Edit", { file_path: path, old_string: "a", new_string: "b", edits: [{ old_string: "a", new_string: "b" }] });
    expect(mixed.text).toStartWith("ERR invalid_argument");
    const multi = await bench.call("Edit", { file_path: path, edits: [{ file_path: path, old_string: "a", new_string: "b" }] });
    expect(multi.text).toContain("wymaga dwóch kroków");
  });

  test("sprzeczne sposoby zmiany są odrzucane", async () => {
    const path = bench.file("list.txt", "a\n");
    for (const input of [
      { old_string: "a", new_string: "b", line_range: [1, 1] },
      { insert_after: "a", insert_before: "a", new_string: "b" },
      { old_string: "a", new_string: "b", replace_all: true, occurrence: 1 },
      { old_string: "a", new_string: "b", regex: true, whitespace: "exact" },
      { old_string: "a" },
      { new_string: "b" },
      { old_string: "a", new_string: "b", target: { symbol: "a", key: "b" } },
    ]) {
      const event = await bench.call("Edit", { file_path: path, ...input });
      expect(event.text).toStartWith("ERR invalid_argument");
    }
    expect(bench.read("list.txt")).toBe("a\n");
  });
});

describe("Edit: cele strukturalne", () => {
  test("klucz JSON: zmienia się wyłącznie wartość wskazanego klucza", async () => {
    const original = '{\n  "name": "demo",\n  "server": { "port": 8080, "host": "a" },\n  "port": 1\n}\n';
    const path = bench.file("conf.json", original);
    const event = await bench.call("Edit", { file_path: path, target: { key: "server.port" }, new_string: "9090" });
    expect(event.isError).toBe(false);
    expect(bench.read("conf.json")).toBe(original.replace("8080", "9090"));
  });

  test("klucz YAML i klucz TOML", async () => {
    const yaml = bench.file("conf.yaml", "name: demo\nserver:\n  port: 8080\n  host: a\nport: 1\n");
    await bench.call("Edit", { file_path: yaml, target: { key: "server.port" }, new_string: "9090" });
    expect(bench.read("conf.yaml")).toBe("name: demo\nserver:\n  port: 9090\n  host: a\nport: 1\n");
    const toml = bench.file("conf.toml", 'name = "demo"\n\n[server]\nport = 8080\nhost = "a"\n');
    await bench.call("Edit", { file_path: toml, target: { key: "server.port" }, new_string: "9090" });
    expect(bench.read("conf.toml")).toBe('name = "demo"\n\n[server]\nport = 9090\nhost = "a"\n');
  });

  test("sekcja Markdown i metoda klasy: sąsiednie elementy pozostają nietknięte", async () => {
    const md = bench.file("doc.md", "# Tytuł\n\nWstęp.\n\n## Instalacja\n\nStary opis.\n\n## Użycie\n\nBez zmian.\n");
    const section = await bench.call("Edit", { file_path: md, target: { section: "Instalacja" }, old_string: "Stary opis.", new_string: "Nowy opis." });
    expect(section.isError).toBe(false);
    expect(bench.read("doc.md")).toBe("# Tytuł\n\nWstęp.\n\n## Instalacja\n\nNowy opis.\n\n## Użycie\n\nBez zmian.\n");
    const source = "class Box:\n    def size(self):\n        return 1\n\n    def name(self):\n        return 1\n";
    const py = bench.file("box.py", source);
    const method = await bench.call("Edit", { file_path: py, target: { symbol: "Box.name" }, old_string: "return 1", new_string: 'return "box"' });
    expect(method.isError).toBe(false);
    expect(bench.read("box.py")).toBe(source.replace('    def name(self):\n        return 1', '    def name(self):\n        return "box"'));
  });

  test("zamiana całej funkcji wskazanej celem bez podawania starej treści", async () => {
    const path = bench.file("a.ts", CODE);
    const event = await bench.call("Edit", { file_path: path, target: { symbol: "alpha" }, new_string: "function alpha(id: number) {\n  return id;\n}" });
    expect(event.isError).toBe(false);
    expect(bench.read("a.ts")).toBe(CODE.replace("  const width = id * 2;\n  return width;", "  return id;"));
  });

  test("komórka notebooka: zmiana źródła wskazanej komórki, pozostałe komórki znak w znak", async () => {
    const cells = [
      { cell_type: "code", execution_count: 1, id: "aa11", metadata: {}, outputs: [], source: ["x = 1\n", "print(x)"] },
      { cell_type: "code", execution_count: 2, id: "bb22", metadata: {}, outputs: [], source: ["y = 1.0\n"] },
    ];
    const original = JSON.stringify({ cells, metadata: {}, nbformat: 4, nbformat_minor: 5 }, null, 1).replace("1.0", "1.0") + "\n";
    const path = bench.file("n.ipynb", original);
    const event = await bench.call("Edit", { file_path: path, target: { cell: 0 }, old_string: "print(x)", new_string: "print(x + 1)" });
    expect(event.isError).toBe(false);
    expect(bench.read("n.ipynb")).toBe(original.replace("print(x)", "print(x + 1)"));
    const byId = await bench.call("Edit", { file_path: path, target: { cell: "bb22" }, old_string: "y = 1", new_string: "y = 2" });
    expect(byId.isError).toBe(false);
    expect(bench.read("n.ipynb")).toContain("y = 2");
  });

  test("cel nieistniejący, niejednoznaczny i plik bez struktury", async () => {
    const path = bench.file("a.ts", CODE + "\nclass K {\n  run() {\n    return 1;\n  }\n}\n\nclass L {\n  run() {\n    return 2;\n  }\n}\n");
    const missing = await bench.call("Edit", { file_path: path, target: { symbol: "delta" }, old_string: "a", new_string: "b" });
    expect(missing.text).toStartWith("ERR element_not_found");
    const ambiguous = await bench.call("Edit", { file_path: path, target: { symbol: "run" }, old_string: "return", new_string: "yield" });
    expect(ambiguous.text).toStartWith("ERR element_ambiguous");
    const section = await bench.call("Edit", { file_path: path, target: { section: "Tytuł" }, old_string: "a", new_string: "b" });
    expect(section.text).toStartWith("ERR element_not_found");
    const plain = bench.file("notes.txt", "a\n");
    const unsupported = await bench.call("Edit", { file_path: plain, target: { symbol: "a" }, old_string: "a", new_string: "b" });
    expect(unsupported.text).toStartWith("ERR unsupported_target");
  });
});

describe("Edit: zgodność z MCP i sterowanie", () => {
  test("dry_run zwraca różnicę bez zapisu", async () => {
    const path = bench.file("a.ts", CODE);
    const event = await bench.call("Edit", { file_path: path, old_string: "return width;", new_string: "return 1;", dry_run: true });
    expect(event.text).toStartWith("PODGLĄD " + path + ":5 zamian=1 (nic nie zapisano)");
    expect(event.text).toContain("-  return width;\n+  return 1;");
    expect(bench.read("a.ts")).toBe(CODE);
    const bare = await bench.call("Edit", { file_path: path, old_string: "return width;", new_string: "return 1;", dry_run: true, diff: "none" });
    expect(bare.text.split("\n").length).toBe(1);
  });

  test("pusty old_string tworzy plik, a brak pliku przy innej zmianie jest błędem", async () => {
    const created = await bench.call("Edit", { file_path: bench.path("new.txt"), old_string: "", new_string: "treść\n" });
    expect(created.isError).toBe(false);
    expect(bench.read("new.txt")).toBe("treść\n");
    const missing = await bench.call("Edit", { file_path: bench.path("brak.txt"), old_string: "a", new_string: "b" });
    expect(missing.text).toStartWith("ERR not_found");
  });

  test("undo z identyfikatorem operacji i last przywraca treść", async () => {
    const path = bench.file("a.ts", CODE);
    await bench.call("Edit", { file_path: path, old_string: "return width;", new_string: "return 1;" });
    const undone = await bench.call("Edit", { file_path: path, undo: "op-1" });
    expect(undone.text).toStartWith("OK cofnięto op-1");
    expect(bench.read("a.ts")).toBe(CODE);
    await bench.call("Edit", { file_path: path, old_string: "return width;", new_string: "return 2;" });
    await bench.call("Edit", { file_path: path, undo: "last" });
    expect(bench.read("a.ts")).toBe(CODE);
    const invalid = await bench.call("Edit", { file_path: path, undo: "abc" });
    expect(invalid.text).toStartWith("ERR invalid_argument");
  });

  test("diff=none, diff=unified z context_lines i verbosity", async () => {
    const path = bench.file("a.ts", CODE);
    const none = await bench.call("Edit", { file_path: path, old_string: "return width;", new_string: "return 1;", diff: "none" });
    expect(none.text.split("\n").length).toBe(1);
    const unified = await bench.call("Edit", { file_path: path, old_string: "return 1;", new_string: "return 2;", diff: "unified", context_lines: 1 });
    expect(unified.text).toContain("@@");
    expect(unified.text).toContain("   const width = id * 2;");
    const quiet = await bench.call("Edit", { file_path: path, old_string: "return 2;", new_string: "return 3;", verbosity: "quiet" });
    expect(quiet.text.split("\n").length).toBe(1);
    const verbose = await bench.call("Edit", { file_path: path, old_string: "return 3;", new_string: "return 4;", verbosity: "verbose" });
    expect(verbose.text).toContain("+5   return 4;");
  });

  test("duża różnica: wynik ucięty przez rdzeń zachowuje wiersz rozstrzygający i wskazuje plik sesji", async () => {
    const lines = Array.from({ length: 300 }, (_unused, index) => "wiersz " + String(index));
    const path = bench.file("big.txt", lines.join("\n") + "\n");
    const event = await bench.call("Edit", { file_path: path, old_string: "wiersz", new_string: "linia", replace_all: true, diff: "unified" });
    expect(event.text.split("\n")[0]).toStartWith("OK " + path);
    expect(event.text).toMatch(/\[pominięto [0-9]+ zn\.; pełny wynik: \//);
    expect(event.text.length).toBeLessThan(1200);
    const sample = await bench.call("Edit", { file_path: path, old_string: "linia", new_string: "wiersz", replace_all: true });
    expect(sample.text).toContain("… jeszcze 594 wierszy różnicy: " + bench.harness.sessionDir);
    const short = await bench.call("Edit", { file_path: path, old_string: "wiersz", new_string: "linia", replace_all: true, diff: "unified", max_chars: 200 });
    expect(short.omitted).toBeGreaterThan(0);
    expect(existsSync(short.resultPath)).toBe(true);
  });

  test("plik chroniony, binarny, katalog i plik ponad limit Operatora są odrzucane", async () => {
    const secret = bench.file(".env", "KLUCZ=1\n");
    expect((await bench.call("Edit", { file_path: secret, old_string: "1", new_string: "2" })).text).toStartWith("ERR protected_path");
    const binary = bench.file("data.bin", "a\u0000b");
    expect((await bench.call("Edit", { file_path: binary, old_string: "a", new_string: "b" })).text).toStartWith("ERR binary");
    expect((await bench.call("Edit", { file_path: bench.root, old_string: "a", new_string: "b" })).text).toStartWith("ERR is_directory");
    await bench.cleanup();
    bench = createBench({ env: { DANACO_TOOLS_FILES_WRITE_MAX_BYTES: "10" } });
    const large = bench.file("large.txt", "0123456789ABCDEF\n");
    expect((await bench.call("Edit", { file_path: large, old_string: "0", new_string: "1" })).text).toStartWith("ERR too_large");
  });
});

describe("Edit: świeżość odczytu i zgoda", () => {
  test("podłączony rejestr odczytów wymaga odczytu pliku albo zgodnego expect_sha256", async () => {
    await bench.cleanup();
    const ledger = new MemoryLedger();
    bench = createBench({ services: { reads: ledger } });
    const path = bench.file("a.ts", CODE);
    const request = { file_path: path, old_string: "return width;", new_string: "return 1;" };
    expect((await bench.call("Edit", request)).text).toStartWith("ERR not_read");
    expect((await bench.call("Edit", { ...request, expect_sha256: "00000000" })).text).toStartWith("ERR stale");
    ledger.markRead(path);
    bench.file("a.ts", CODE + "// zmiana z zewnątrz\n");
    expect((await bench.call("Edit", request)).text).toStartWith("ERR stale");
    const current = sha256(readFileSync(path));
    const done = await bench.call("Edit", { ...request, expect_sha256: current.slice(0, 10) });
    expect(done.isError).toBe(false);
    const next = await bench.call("Edit", { file_path: path, old_string: "return 1;", new_string: "return 2;" });
    expect(next.isError).toBe(false);
    expect((await bench.call("Edit", { file_path: bench.path("brak.txt"), old_string: "", new_string: "x", expect_sha256: "00000000" })).text).toStartWith("ERR stale");
  });

  test("Operator wyłącza wymóg odczytu ustawieniem, agent nie ma takiego parametru", async () => {
    await bench.cleanup();
    bench = createBench({ services: { reads: new MemoryLedger() }, env: { DANACO_TOOLS_FILES_WRITE_REQUIRE_READ: "0" } });
    const path = bench.file("a.ts", CODE);
    expect((await bench.call("Edit", { file_path: path, old_string: "return width;", new_string: "return 1;" })).isError).toBe(false);
  });

  test("zapis poza korzeniami zapisu wymaga zgody; odmowa zostawia plik bez zmian", async () => {
    await bench.cleanup();
    const asked: boolean[] = [];
    bench = createBench({
      env: { DANACO_TOOLS_FILES_WRITE_SCOPE: "/nie/ten/katalog" },
      permission: async (request) => {
        asked.push(request.input["outside_scope"] === true);
        return request.input["outside_scope"] === true ? { behavior: "deny", reason: "poza zakresem zadania" } : { behavior: "allow" };
      },
    });
    const path = bench.file("a.ts", CODE);
    const event = await bench.call("Edit", { file_path: path, old_string: "return width;", new_string: "return 1;" });
    expect(event.text).toStartWith("ERR permission_denied: Brak zgody na zapis");
    expect(event.text).toContain("poza korzeniami zapisu");
    expect(asked).toEqual([true]);
    expect(bench.read("a.ts")).toBe(CODE);
  });
});
