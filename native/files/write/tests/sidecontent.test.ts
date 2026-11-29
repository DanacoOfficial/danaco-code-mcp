// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, beforeEach, describe, expect, test } from "bun:test";
import { existsSync, readdirSync } from "node:fs";
import { join } from "node:path";
import { createBench } from "./helpers.ts";
import type { Bench } from "./helpers.ts";

const SOURCE = "const base = 1;\n\nexport function alpha(): number {\n  return 1;\n}\n\nexport function beta(): number {\n  return 2;\n}\n\nexport function gamma(): number {\n  return 3;\n}\n";
const ALARM = /^!!! ALARM: ZMIANA WYKRACZA POZA WSKAZANY CEL — ZAPIS WSTRZYMANY !!!/;
const CELLS = [
  { cell_type: "markdown", id: "intro", metadata: {}, source: ["# Analiza\n", "Opis."] },
  { cell_type: "code", id: "load", metadata: {}, execution_count: 1, outputs: [{ output_type: "stream", name: "stdout", text: ["wczytano\n"] }], source: ["def load():\n", "    return [1, 2]"] },
  { cell_type: "code", id: "use", metadata: {}, execution_count: 2, outputs: [{ output_type: "stream", name: "stdout", text: ["2\n"] }], source: ["rows = load()\n", "print(len(rows))"] },
  { cell_type: "code", id: "tail", metadata: {}, execution_count: null, outputs: [], source: ["total = 0"] },
];
const NOTEBOOK = JSON.stringify({ cells: CELLS, metadata: {}, nbformat: 4, nbformat_minor: 5 }, null, 1) + "\n";

let bench: Bench;
let path: string;

/** Liczba operacji zapisanych w dzienniku sesji: alarm przed zapisem nie może utworzyć żadnej. */
function operations(): number {
  const directory = join(bench.harness.sessionDir, "native", "safety", "operations");
  return existsSync(directory) ? readdirSync(directory).length : 0;
}

/** Fragment pliku od początku elementu do początku następnego: dowód, że sąsiad pozostał znak w znak. */
function piece(text: string, from: string, to?: string): string {
  const start = text.indexOf(from);
  return to === undefined ? text.slice(start) : text.slice(start, text.indexOf(to));
}

function cellJson(text: string, index: number): string {
  return JSON.stringify((JSON.parse(text) as { cells: unknown[] }).cells[index]);
}

beforeEach(() => {
  bench = createBench();
  path = bench.file("kod.ts", SOURCE);
});

afterEach(async () => {
  await bench.cleanup();
});

describe("Edit: psucie treści pobocznej w każdym trybie zmiany", () => {
  const BROKEN: Array<[string, Record<string, unknown>, string[]]> = [
    ["old_string obejmujący dwie funkcje", { old_string: "  return 1;\n}\n\nexport function beta(): number {\n  return 2;", new_string: "  return 9;" }, ["alpha"]],
    ["regex dopasowany przez granicę funkcji", { regex: true, old_string: "return 1;[\\s\\S]*?return 2;", new_string: "return 9;" }, ["alpha"]],
    ["line_range wychodzący poza funkcję", { line_range: [4, 8], new_string: "  return 5;" }, ["alpha"]],
    ["insert_after zamykający cudzą funkcję", { insert_after: "  return 1;", new_string: "}" }, ["(poza elementami)"]],
    ["insert_before z at_line otwierający blok, który połyka sąsiada", { insert_before: "}", at_line: 9, new_string: "  if (base > 0) {" }, ["gamma"]],
    ["cel strukturalny z treścią połykającą sąsiada", { target: { symbol: "beta" }, new_string: "export function beta(): number {\n  return 2;\n" }, ["gamma"]],
    ["seria edits, w której druga zmiana wychodzi poza cel", { edits: [{ target: { symbol: "alpha" }, old_string: "return 1;", new_string: "return 10;" }, { line_range: [8, 12], new_string: "  return 0;" }] }, ["beta"]],
    ["occurrence z fragmentem sięgającym sąsiada", { old_string: "number {\n  return 2;\n}\n\nexport function gamma(): number {", new_string: "number {", occurrence: 1 }, ["gamma"]],
  ];

  for (const [label, change, named] of BROKEN) {
    test(label + ": alarm przed zapisem, plik znak w znak, brak operacji", async () => {
      const event = await bench.call("Edit", { file_path: path, ...change });
      expect(event.isError).toBe(true);
      expect(event.text).toMatch(ALARM);
      for (const name of named) expect(event.text).toContain(name);
      expect(event.text).toContain("Żaden plik nie został zmieniony");
      expect(bench.read("kod.ts")).toBe(SOURCE);
      expect(operations()).toBe(0);
    });

    test(label + ": dry_run także zaczyna się alarmem i niczego nie zapisuje", async () => {
      const event = await bench.call("Edit", { file_path: path, dry_run: true, ...change });
      expect(event.text).toMatch(ALARM);
      expect(bench.read("kod.ts")).toBe(SOURCE);
      expect(operations()).toBe(0);
    });
  }

  test("replace_all z celem zmienia wyłącznie cel; sąsiednie funkcje znak w znak", async () => {
    const event = await bench.call("Edit", { file_path: path, target: { symbol: "beta" }, old_string: "number", new_string: "bigint", replace_all: true });
    expect(event.text).toStartWith("OK " + path + ":7 +1 -1");
    const after = bench.read("kod.ts");
    expect(piece(after, "const base", "export function beta")).toBe(piece(SOURCE, "const base", "export function beta"));
    expect(piece(after, "export function gamma")).toBe(piece(SOURCE, "export function gamma"));
  });

  test("in_lines ogranicza zamianę do zakresu; identyczny fragment poza zakresem pozostaje", async () => {
    const event = await bench.call("Edit", { file_path: path, old_string: "(): number", new_string: "(): bigint", in_lines: [11, 13] });
    expect(event.text).toStartWith("OK " + path + ":11");
    expect(piece(bench.read("kod.ts"), "const base", "export function gamma")).toBe(piece(SOURCE, "const base", "export function gamma"));
  });

  test("wstawienie psujące składnię po potwierdzeniu alarmu jest wycofane, plik znak w znak", async () => {
    const event = await bench.call("Edit", { file_path: path, insert_after: "  return 1;", new_string: "}", intended: ["(poza elementami)"] });
    expect(event.text).toMatch(/^WYCOFANO op-\d+/);
    expect(event.text).toContain(path + ":");
    expect(bench.read("kod.ts")).toBe(SOURCE);
  });

  test("pusty old_string nie nadpisuje istniejącego pliku", async () => {
    const event = await bench.call("Edit", { file_path: path, old_string: "", new_string: "x" });
    expect(event.text).toStartWith("ERR invalid_argument");
    expect(bench.read("kod.ts")).toBe(SOURCE);
  });

  test("undo operacji po późniejszej zmianie pliku jest odmową i nie gubi późniejszej treści", async () => {
    const first = await bench.call("Edit", { file_path: path, target: { symbol: "alpha" }, old_string: "return 1;", new_string: "return 10;" });
    const operation = /op=(op-\d+)/.exec(first.text)?.[1] ?? "";
    await bench.call("Edit", { file_path: path, target: { symbol: "gamma" }, old_string: "return 3;", new_string: "return 30;" });
    const later = bench.read("kod.ts");
    const undone = await bench.call("Edit", { undo: operation });
    expect(undone.isError).toBe(true);
    expect(undone.text).toStartWith("ERR conflict");
    expect(bench.read("kod.ts")).toBe(later);
  });

  test("plan wielu plików: zmiana psująca sąsiada w jednym pliku wstrzymuje cały plan, żaden plik nie jest zapisany", async () => {
    const second = bench.file("drugi.ts", "export const limit = 1;\n");
    const event = await bench.call("Edit", {
      action: "plan",
      edits: [
        { file_path: second, old_string: "limit = 1", new_string: "limit = 2" },
        { file_path: path, line_range: [4, 8], new_string: "  return 5;" },
      ],
    });
    expect(event.text).toMatch(ALARM);
    expect(event.text).toContain("alpha");
    expect((await bench.call("Edit", { action: "apply", plan_id: "plan-1" })).text).toStartWith("ERR plan_not_found");
    expect(bench.read("kod.ts")).toBe(SOURCE);
    expect(bench.read("drugi.ts")).toBe("export const limit = 1;\n");
    expect(operations()).toBe(0);
  });

  test("kontrola kompletności w podglądzie planu i w wyniku wykonania po zmianie nazwy", async () => {
    bench.file("package.json", "{}\n");
    bench.file("uzycie.ts", 'import { alpha } from "./kod.ts";\nexport const wynik = alpha();\n');
    const plan = await bench.call("Edit", { action: "plan", file_path: path, old_string: "alpha", new_string: "pierwsza", replace_all: true });
    expect(plan.text).toStartWith("plan-1: plików 1, zmian 1");
    expect(plan.text.split("\n")[1]).toContain("pozostałe odwołania do „alpha”");
    expect(plan.text).toContain("uzycie.ts");
    const done = await bench.call("Edit", { action: "apply", plan_id: "plan-1" });
    expect(done.text).toStartWith("OK plan-1");
    expect(done.text.split("\n")[1]).toContain("pozostałe odwołania do „alpha”");
    expect(done.text).toContain("uzycie.ts");
    expect(piece(bench.read("kod.ts"), "export function beta")).toBe(piece(SOURCE, "export function beta"));
  });
});

describe("Write: psucie treści pobocznej w każdym trybie zapisu", () => {
  test("content_from gubiący funkcje wstrzymuje zapis alarmem", async () => {
    const donor = bench.file("dawca.ts", "export function alpha(): number {\n  return 7;\n}\n");
    const event = await bench.call("Write", { file_path: path, content_from: donor });
    expect(event.text).toMatch(ALARM);
    expect(event.text).toContain("beta");
    expect(event.text).toContain("gamma");
    expect(bench.read("kod.ts")).toBe(SOURCE);
    expect(operations()).toBe(0);
  });

  test("dry_run nadpisania gubiącego funkcje także zaczyna się alarmem", async () => {
    const event = await bench.call("Write", { file_path: path, content: "export function alpha(): number {\n  return 1;\n}\n", dry_run: true });
    expect(event.text).toMatch(ALARM);
    expect(bench.read("kod.ts")).toBe(SOURCE);
  });

  test("wsad files: plik gubiący funkcje wstrzymuje cały wsad, poprawny plik wsadu też nie jest zapisany", async () => {
    const other = bench.file("inny.ts", "export const o = 1;\n");
    const event = await bench.call("Write", { files: [{ file_path: other, content: "export const o = 2;\n" }, { file_path: path, content: "export function alpha(): number {\n  return 1;\n}\n" }] });
    expect(event.text).toMatch(ALARM);
    expect(event.text).toContain("gamma");
    expect(bench.read("inny.ts")).toBe("export const o = 1;\n");
    expect(bench.read("kod.ts")).toBe(SOURCE);
    expect(operations()).toBe(0);
  });

  test("append psujący składnię jest wycofany; prepend i append nie zmieniają istniejącej treści", async () => {
    const bad = await bench.call("Write", { file_path: path, mode: "append", content: "}\n" });
    expect(bad.text).toMatch(/^WYCOFANO op-\d+/);
    expect(bench.read("kod.ts")).toBe(SOURCE);
    await bench.call("Write", { file_path: path, mode: "prepend", content: "// nagłówek\n" });
    await bench.call("Write", { file_path: path, mode: "append", content: "export const koniec = 1;\n" });
    expect(bench.read("kod.ts")).toBe("// nagłówek\n" + SOURCE + "export const koniec = 1;\n");
  });

  test("mode=create nie nadpisuje istniejącego pliku", async () => {
    const event = await bench.call("Write", { file_path: path, mode: "create", content: "x\n" });
    expect(event.text).toStartWith("ERR exists");
    expect(bench.read("kod.ts")).toBe(SOURCE);
  });

  test("zapis strukturalny target: sąsiednie klucze i komentarze znak w znak", async () => {
    const yaml = "# usługa\nserver:\n  port: 8080   # nasłuch\n  host: localhost\nclient:\n  port: 8080\n";
    const conf = bench.file("conf.yaml", yaml);
    const event = await bench.call("Write", { file_path: conf, target: { key: "server.port" }, content: "9090" });
    expect(event.text).toStartWith("OK " + conf);
    expect(bench.read("conf.yaml")).toBe(yaml.replace("port: 8080   #", "port: 9090   #"));
  });

  test("wartość klucza TOML i YAML: komentarz kończący wiersz zostaje, znak # w napisie nie jest komentarzem", async () => {
    const toml = '[app]\nname = "a # b"  # opis nazwy\nlevel = 3 # poziom\n';
    const conf = bench.file("conf.toml", toml);
    const first = await bench.call("Edit", { file_path: conf, target: { key: "app.name" }, new_string: '"c"' });
    expect(first.text).toStartWith("OK " + conf);
    const second = await bench.call("Write", { file_path: conf, target: { key: "app.level" }, content: "4" });
    expect(second.text).toStartWith("OK " + conf);
    expect(bench.read("conf.toml")).toBe('[app]\nname = "c"  # opis nazwy\nlevel = 4 # poziom\n');
    const yaml = 'tytul: "kolor #fff"   # barwa\nadres: http://host/#kotwica\n';
    const page = bench.file("page.yaml", yaml);
    await bench.call("Edit", { file_path: page, target: { key: "tytul" }, new_string: '"inny"' });
    await bench.call("Edit", { file_path: page, target: { key: "adres" }, new_string: "http://inny/" });
    expect(bench.read("page.yaml")).toBe('tytul: "inny"   # barwa\nadres: http://inny/\n');
  });
});

describe("NotebookEdit: psucie treści pobocznej w każdym poleceniu", () => {
  let notebook: string;

  beforeEach(() => {
    notebook = bench.file("n.ipynb", NOTEBOOK);
  });

  async function unchangedExcept(changed: readonly number[]): Promise<void> {
    const after = bench.read("n.ipynb");
    for (let index = 0; index < CELLS.length; index += 1) if (!changed.includes(index)) expect(cellJson(after, index)).toBe(cellJson(NOTEBOOK, index));
  }

  test("replace: pozostałe komórki znak w znak; usunięta definicja używana w innej komórce jest wymieniona w wyniku", async () => {
    const event = await bench.call("NotebookEdit", { action: "replace", file_path: notebook, cell_id: "load", source: "data = [1, 2]" });
    expect(event.text).toStartWith("OK " + notebook);
    expect(event.text).toContain("POZOSTAŁE UŻYCIA nazw usuniętych definicji: load — komórki 2");
    await unchangedExcept([1]);
  });

  test("replace z find w jednej komórce nie dotyka identycznej nazwy w innych komórkach", async () => {
    const event = await bench.call("NotebookEdit", { action: "replace", file_path: notebook, cell_id: "use", find: "rows", source: "items" });
    expect(event.text).toStartWith("OK " + notebook);
    expect(bench.read("n.ipynb")).toContain("items = load()");
    await unchangedExcept([2]);
  });

  test("clear_outputs jednej komórki zostawia wyjścia pozostałych", async () => {
    const event = await bench.call("NotebookEdit", { action: "clear_outputs", file_path: notebook, cell_id: "load" });
    expect(event.text).toStartWith("OK " + notebook);
    await unchangedExcept([1]);
    expect(cellJson(bench.read("n.ipynb"), 2)).toContain("stdout");
  });

  test("insert, copy i move nie zmieniają treści żadnej istniejącej komórki", async () => {
    await bench.call("NotebookEdit", { action: "insert", file_path: notebook, index: 1, source: "x = 1" });
    await bench.call("NotebookEdit", { action: "copy", file_path: notebook, cell_id: "tail" });
    await bench.call("NotebookEdit", { action: "move", file_path: notebook, cell_id: "intro", new_index: 3 });
    const cells = (JSON.parse(bench.read("n.ipynb")) as { cells: Array<{ id: string }> }).cells;
    for (const original of CELLS) expect(JSON.stringify(cells.find((cell) => cell.id === original.id))).toBe(JSON.stringify(original));
    expect(cells.length).toBe(CELLS.length + 2);
  });

  test("rozbieżne cell_id i index: alarm przed zapisem, plik znak w znak, brak operacji", async () => {
    const event = await bench.call("NotebookEdit", { action: "replace", file_path: notebook, cell_id: "load", index: 2, source: "x = 1" });
    expect(event.text).toMatch(/^!!! ALARM/);
    expect(bench.read("n.ipynb")).toBe(NOTEBOOK);
    expect(operations()).toBe(0);
  });

  test("delete: podgląd i wynik wymieniają pozostałe użycia; usunięta zostaje wyłącznie wskazana komórka", async () => {
    const plan = await bench.call("NotebookEdit", { action: "delete", file_path: notebook, cell_id: "load" });
    expect(plan.text).toStartWith("plan-1: komórek 1");
    expect(plan.text).toContain("POZOSTAŁE UŻYCIA nazw usuniętych definicji: load — komórki");
    expect(bench.read("n.ipynb")).toBe(NOTEBOOK);
    expect(operations()).toBe(0);
    const done = await bench.call("NotebookEdit", { action: "apply", plan_id: "plan-1" });
    expect(done.text).toStartWith("OK " + notebook);
    expect(done.text).toContain("POZOSTAŁE UŻYCIA nazw usuniętych definicji: load — komórki");
    const cells = (JSON.parse(bench.read("n.ipynb")) as { cells: Array<{ id: string }> }).cells;
    expect(cells.map((cell) => cell.id)).toEqual(["intro", "use", "tail"]);
    for (const cell of cells) expect(JSON.stringify(cell)).toBe(JSON.stringify(CELLS.find((original) => original.id === cell.id)));
  });

  test("ops: błędna pozycja listy nie zapisuje żadnej operacji z listy", async () => {
    const event = await bench.call("NotebookEdit", { action: "ops", file_path: notebook, ops: [{ action: "replace", cell_id: "tail", source: "total = 1" }, { action: "delete", cell_id: "brak" }] });
    expect(event.isError).toBe(true);
    expect(event.text).toContain("ops[1]");
    expect(bench.read("n.ipynb")).toBe(NOTEBOOK);
    expect(operations()).toBe(0);
  });

  test("ops i zamiana find w wielu komórkach: podgląd niczego nie zapisuje, wykonanie zmienia wyłącznie komórki z podglądu", async () => {
    const plan = await bench.call("NotebookEdit", { action: "ops", file_path: notebook, ops: [{ action: "replace", cell_id: "tail", source: "total = 1" }, { action: "clear_outputs", cell_id: "use" }] });
    expect(plan.text).toStartWith("plan-1:");
    expect(bench.read("n.ipynb")).toBe(NOTEBOOK);
    await bench.call("NotebookEdit", { action: "apply", plan_id: "plan-1" });
    await unchangedExcept([2, 3]);
    const mass = await bench.call("NotebookEdit", { action: "replace", file_path: notebook, find: "load", source: "fetch" });
    expect(mass.text).toStartWith("plan-2:");
    const before = bench.read("n.ipynb");
    expect(cellJson(before, 1)).toContain("def load()");
    await bench.call("NotebookEdit", { action: "apply", plan_id: "plan-2" });
    const after = bench.read("n.ipynb");
    expect(cellJson(after, 1)).toContain("def fetch()");
    expect(cellJson(after, 2)).toContain("rows = fetch()");
    expect(cellJson(after, 0)).toBe(cellJson(NOTEBOOK, 0));
  });

  test("normalize nie zmienia źródeł ani wyjść komórek", async () => {
    const damaged = JSON.stringify({ cells: CELLS.map((cell, index) => (index === 3 ? { ...cell, id: "load" } : cell)), metadata: {}, nbformat: 4, nbformat_minor: 5 }, null, 1) + "\n";
    bench.file("n.ipynb", damaged);
    const event = await bench.call("NotebookEdit", { action: "normalize", file_path: notebook });
    expect(event.text).toStartWith("OK " + notebook);
    const cells = (JSON.parse(bench.read("n.ipynb")) as { cells: Array<{ id: string; source: unknown; outputs?: unknown }> }).cells;
    cells.forEach((cell, index) => {
      expect(JSON.stringify(cell.source)).toBe(JSON.stringify(CELLS[index]?.source));
      expect(JSON.stringify(cell.outputs)).toBe(JSON.stringify(CELLS[index]?.outputs));
    });
    expect(new Set(cells.map((cell) => cell.id)).size).toBe(CELLS.length);
  });
});
