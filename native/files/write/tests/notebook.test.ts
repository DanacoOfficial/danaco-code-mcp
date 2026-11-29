// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, beforeEach, describe, expect, test } from "bun:test";
import { mkdirSync, readFileSync, readdirSync, symlinkSync } from "node:fs";
import { join } from "node:path";
import { MemoryLedger, createBench } from "./helpers.ts";
import type { Bench } from "./helpers.ts";

const CELLS = [
  { cell_type: "markdown", id: "intro", metadata: {}, source: ["# Analiza\n", "Opis width."] },
  { cell_type: "code", execution_count: 1, id: "load", metadata: {}, outputs: [{ name: "stdout", output_type: "stream", text: ["wczytano 3\n"] }], source: ["def load(id):\n", "    width = id * 2\n", "    return width\n"] },
  { cell_type: "code", execution_count: 2, id: "use", metadata: {}, outputs: [{ data: { "image/png": "QUJD", "text/plain": ["<Figure>"] }, metadata: {}, output_type: "display_data" }], source: ["rows = load(3)  # id\n", "print(\"id\", rows)"] },
  { cell_type: "code", execution_count: null, id: "tail", metadata: {}, outputs: [], source: ["%matplotlib inline\n", "total = 1.0\n"] },
];

/** Tekst notebooka w zapisie Jupyter (wcięcie jednej spacji) z liczbą `1.0`, której ponowna serializacja nie zachowuje. */
function notebookText(cells: unknown[] = CELLS, minor = 5): string {
  return JSON.stringify({ cells, metadata: { kernelspec: { name: "python3" }, version: 1.5 }, nbformat: 4, nbformat_minor: minor }, null, 1).replace('"version": 1.5', '"version": 1.0') + "\n";
}

let bench: Bench;
let path: string;

function parsed(): { cells: { id?: string; source: string[]; outputs?: unknown[]; execution_count?: number | null; cell_type: string }[] } {
  return JSON.parse(bench.read("n.ipynb"));
}

function planId(text: string): string {
  return /^(plan-\d+):/.exec(text)?.[1] ?? "";
}

beforeEach(() => {
  bench = createBench();
  path = bench.file("n.ipynb", notebookText());
});

afterEach(async () => {
  await bench.cleanup();
});

describe("NotebookEdit: odczyt", () => {
  test("domyślny zarys: jeden wiersz na komórkę z numerem, typem, identyfikatorem, liczbą wierszy i znacznikiem wyjść", async () => {
    const event = await bench.call("NotebookEdit", { action: "read", file_path: path });
    const lines = event.text.split("\n");
    expect(lines[0]).toMatch(new RegExp("^komórek 4 etag=[0-9a-f]{12}$"));
    expect(lines[1]).toBe("0 markdown id=intro 2L | # Analiza");
    expect(lines[2]).toBe("1 code id=load 3L out:1 | def load(id):");
    expect(lines.length).toBe(5);
  });

  test("wskazana komórka daje pełne źródło i wyjścia w wybranym trybie", async () => {
    const summary = await bench.call("NotebookEdit", { action: "read", file_path: path, cell_id: "load" });
    expect(summary.text).toContain("    width = id * 2");
    expect(summary.text).toContain("  out: stream stdout 1L");
    const text = await bench.call("NotebookEdit", { action: "read", file_path: path, index: 1, outputs: "text" });
    expect(text.text).toContain("  out: wczytano 3");
    const full = await bench.call("NotebookEdit", { action: "read", file_path: path, index: 2, outputs: "full" });
    expect(full.text).toContain("[obraz 4 zn.]");
    expect(full.text).not.toContain("QUJD");
    const image = await bench.call("NotebookEdit", { action: "read", file_path: path, index: 2 });
    expect(image.text).toContain("out: display_data image/png(0 KB),text/plain");
    const none = await bench.call("NotebookEdit", { action: "read", file_path: path, index: 2, outputs: "none", source_max_chars: 5 });
    expect(none.text).not.toContain("  out:");
    expect(none.text).toContain("… [+");
  });

  test("find w źródłach i w wyjściach, zakres, lista identyfikatorów, json i unchanged_since", async () => {
    const source = await bench.call("NotebookEdit", { action: "read", file_path: path, find: "load(3)", view: "outline" });
    expect(source.text.split("\n").length).toBe(2);
    expect(source.text).toContain("pokazano 1");
    const outputs = await bench.call("NotebookEdit", { action: "read", file_path: path, find: "wczytano", scope: "outputs", view: "outline" });
    expect(outputs.text).toContain("1 code id=load");
    const range = await bench.call("NotebookEdit", { action: "read", file_path: path, index_range: [0, 1], cell_ids: ["load", "tail"], view: "outline" });
    expect(range.text.split("\n").length).toBe(2);
    const json = await bench.call("NotebookEdit", { action: "read", file_path: path, format: "json", index: 0 });
    const data = JSON.parse(json.text) as { etag: string; cells: { id: string }[] };
    expect(data.cells[0]?.id).toBe("intro");
    const same = await bench.call("NotebookEdit", { action: "read", file_path: path, unchanged_since: data.etag });
    expect(same.text).toBe("bez zmian etag=" + data.etag);
  });

  test("plik inny niż notebook, brak pliku i niepoprawny notebook", async () => {
    expect((await bench.call("NotebookEdit", { action: "read", file_path: bench.file("a.txt", "x") })).text).toStartWith("ERR invalid_argument");
    expect((await bench.call("NotebookEdit", { action: "read", file_path: bench.path("brak.ipynb") })).text).toStartWith("ERR not_found");
    expect((await bench.call("NotebookEdit", { action: "read", file_path: bench.file("zly.ipynb", "{") })).text).toStartWith("ERR invalid_notebook");
    expect((await bench.call("NotebookEdit", { action: "read", file_path: bench.file("v3.ipynb", '{"cells": [], "nbformat": 3}') })).text).toStartWith("ERR invalid_notebook");
    expect((await bench.call("NotebookEdit", { action: "read", file_path: bench.file("c.ipynb", '{"cells": [{}], "nbformat": 4}') })).text).toStartWith("ERR invalid_notebook");
    expect((await bench.call("NotebookEdit", { action: "read", file_path: bench.file("l.ipynb", '{"nbformat": 4}') })).text).toStartWith("ERR invalid_notebook");
  });
});

describe("NotebookEdit: zmiana komórki", () => {
  test("replace zmienia wyłącznie wskazaną komórkę, wyjścia zostają, reszta pliku znak w znak", async () => {
    const before = notebookText();
    const event = await bench.call("NotebookEdit", { action: "replace", file_path: path, cell_id: "use", source: "rows = load(4)\nprint(rows)" });
    expect(event.isError).toBe(false);
    expect(event.text.split("\n")[0]).toMatch(/^OK .*n\.ipynb \+2 -2 sha=[0-9a-f]{12} op=op-1 komórek=1$/);
    const after = bench.read("n.ipynb");
    expect(after).toContain('"version": 1.0');
    expect(after.replace('"rows = load(4)\\n",\n    "print(rows)"', "X")).toBe(before.replace('"rows = load(3)  # id\\n",\n    "print(\\"id\\", rows)"', "X"));
    expect(parsed().cells[2]?.outputs?.length).toBe(1);
  });

  test("reset_outputs czyści wyjścia zmienianej komórki, cell_type zmienia typ", async () => {
    await bench.call("NotebookEdit", { action: "replace", file_path: path, index: 1, source: "def load(id):\n    return id\n", reset_outputs: true });
    expect(parsed().cells[1]?.outputs).toEqual([]);
    expect(parsed().cells[1]?.execution_count).toBeNull();
    await bench.call("NotebookEdit", { action: "replace", file_path: path, index: 3, source: "Notatka", cell_type: "markdown" });
    expect(parsed().cells[3]?.cell_type).toBe("markdown");
    expect(parsed().cells[3]?.outputs).toBeUndefined();
    await bench.call("NotebookEdit", { action: "replace", file_path: path, index: 3, source: "x = 1", cell_type: "code" });
    expect(parsed().cells[3]?.outputs).toEqual([]);
  });

  test("rozbieżność cell_id i index wstrzymuje zapis alarmem; potwierdzenie zmienia komórkę o podanym identyfikatorze", async () => {
    const before = bench.read("n.ipynb");
    const request = { action: "replace", file_path: path, cell_id: "load", index: 2, source: "def load(id):\n    return 0\n" };
    const alarm = await bench.call("NotebookEdit", request);
    expect(alarm.isError).toBe(true);
    expect(alarm.text).toStartWith("!!! ALARM");
    expect(alarm.text).toContain("cell_id=load ma numer 1, a index=2");
    expect(bench.read("n.ipynb")).toBe(before);
    const confirmed = await bench.call("NotebookEdit", { ...request, intended: ["cells[1]"] });
    expect(confirmed.isError).toBe(false);
    expect(parsed().cells[1]?.source.join("")).toContain("return 0");
    expect(parsed().cells[2]?.source.join("")).toContain("load(3)");
  });

  test("błąd składni Pythona w zmienionej komórce odrzuca zmianę; magie IPython nie są błędem", async () => {
    const before = bench.read("n.ipynb");
    const broken = await bench.call("NotebookEdit", { action: "replace", file_path: path, index: 1, source: "def load(id:\n    return 1\n" });
    expect(broken.isError).toBe(true);
    expect(broken.text).toStartWith("ODRZUCONO przed zapisem");
    expect(broken.text).toContain("komórka 1 wiersz 1");
    expect(bench.read("n.ipynb")).toBe(before);
    const magic = await bench.call("NotebookEdit", { action: "replace", file_path: path, index: 3, source: "%matplotlib inline\n!pip list\ntotal = 2\nlen?\n" });
    expect(magic.isError).toBe(false);
    const cellMagic = await bench.call("NotebookEdit", { action: "insert", file_path: path, source: "%%bash\nls -la | head" });
    expect(cellMagic.isError).toBe(false);
    const warned = await bench.call("NotebookEdit", { action: "replace", file_path: path, index: 1, source: "def load(id:\n", validate: "warn" });
    expect(warned.isError).toBe(false);
    expect(warned.text).toContain("UWAGA składnia: komórka 1");
  });

  test("insert, move i copy nadają unikalne identyfikatory i nie zmieniają treści pozostałych komórek", async () => {
    const after = await bench.call("NotebookEdit", { action: "insert", file_path: path, cell_id: "intro", cell_type: "markdown", source: "Nowa" });
    expect(after.isError).toBe(false);
    expect(parsed().cells.map((cell) => cell.source.join("").slice(0, 6))).toEqual(["# Anal", "Nowa", "def lo", "rows =", "%matpl"]);
    await bench.call("NotebookEdit", { action: "insert", file_path: path, index: 0, source: "import os\n" });
    await bench.call("NotebookEdit", { action: "insert", file_path: path, source: "koniec = 1" });
    expect(parsed().cells.length).toBe(7);
    await bench.call("NotebookEdit", { action: "move", file_path: path, cell_id: "tail", new_index: 0 });
    expect(parsed().cells[0]?.id).toBe("tail");
    await bench.call("NotebookEdit", { action: "copy", file_path: path, cell_id: "load" });
    await bench.call("NotebookEdit", { action: "copy", file_path: path, cell_id: "load", new_index: 0 });
    const ids = parsed().cells.map((cell) => cell.id);
    expect(new Set(ids).size).toBe(ids.length);
    expect(bench.read("n.ipynb")).toContain('"version": 1.0');
    expect((await bench.call("NotebookEdit", { action: "move", file_path: path, cell_id: "tail", new_index: 99 })).text).toStartWith("ERR cell_not_found");
    expect((await bench.call("NotebookEdit", { action: "insert", file_path: path, index: 99, source: "x" })).text).toStartWith("ERR cell_not_found");
    expect((await bench.call("NotebookEdit", { action: "replace", file_path: path, cell_id: "brak", source: "x" })).text).toStartWith("ERR cell_not_found");
    expect((await bench.call("NotebookEdit", { action: "replace", file_path: path, index: 99, source: "x" })).text).toStartWith("ERR cell_not_found");
    expect((await bench.call("NotebookEdit", { action: "replace", file_path: path, source: "x" })).text).toStartWith("ERR invalid_argument");
  });

  test("dry_run pokazuje różnicę bez zapisu, a treść bez zmian nie tworzy operacji", async () => {
    const before = bench.read("n.ipynb");
    const preview = await bench.call("NotebookEdit", { action: "replace", file_path: path, index: 0, source: "# Inny tytuł", dry_run: true });
    expect(preview.text).toStartWith("PODGLĄD");
    expect(bench.read("n.ipynb")).toBe(before);
    const same = await bench.call("NotebookEdit", { action: "replace", file_path: path, index: 0, source: "# Analiza\nOpis width." });
    expect(same.text).toContain("bez zmian");
  });

  test("normalize nadaje brakujące i powtórzone identyfikatory oraz pola nbformat", async () => {
    const cells = [{ cell_type: "code", source: "a = 1" }, { cell_type: "code", id: "dup", metadata: {}, outputs: [], execution_count: null, source: [] }, { cell_type: "markdown", id: "dup", metadata: {}, outputs: [], source: [] }];
    const other = bench.file("m.ipynb", notebookText(cells));
    const edited = await bench.call("NotebookEdit", { action: "replace", file_path: other, index: 0, source: "a = 2" });
    expect(edited.text).toContain("błędne identyfikatory komórek: 2 (action=normalize)");
    const event = await bench.call("NotebookEdit", { action: "normalize", file_path: other });
    expect(event.isError).toBe(false);
    const result = JSON.parse(readFileSync(other, "utf8")) as { cells: { id: string; outputs?: unknown[]; metadata?: unknown; source: unknown }[] };
    expect(new Set(result.cells.map((cell) => cell.id)).size).toBe(3);
    expect(result.cells[0]?.outputs).toEqual([]);
    expect(result.cells[0]?.source).toBe("a = 2");
    expect(result.cells[2]?.outputs).toBeUndefined();
  });

  test("notebook bez komórek i w zapisie zwartym przyjmuje nową komórkę", async () => {
    const empty = bench.file("e.ipynb", notebookText([], 4));
    expect((await bench.call("NotebookEdit", { action: "insert", file_path: empty, source: "x = 1" })).isError).toBe(false);
    const compact = bench.file("c.ipynb", JSON.stringify({ cells: [{ cell_type: "code", metadata: {}, outputs: [], execution_count: null, source: "a = 1" }], metadata: {}, nbformat: 4, nbformat_minor: 4 }));
    expect((await bench.call("NotebookEdit", { action: "insert", file_path: compact, source: "b = 2" })).isError).toBe(false);
    expect((JSON.parse(readFileSync(compact, "utf8")) as { cells: unknown[] }).cells.length).toBe(2);
    expect(readFileSync(compact, "utf8")).not.toContain("\n");
  });
});

describe("NotebookEdit: operacje dwukrokowe", () => {
  test("delete zwraca plan z wykazem komórek i pozostałymi użyciami nazw; apply usuwa dokładnie te komórki", async () => {
    const before = bench.read("n.ipynb");
    const plan = await bench.call("NotebookEdit", { action: "delete", file_path: path, cell_id: "load" });
    expect(plan.isError).toBe(false);
    expect(plan.text).toStartWith("plan-1: komórek 1, usuwane wiersze źródła 3; nic nie zapisano — wykonanie: action=apply plan_id=plan-1");
    expect(plan.text).toContain("POZOSTAŁE UŻYCIA nazw usuniętych definicji: load — komórki 1");
    expect(plan.text).toContain("  delete 1 code id=load 3L out:1 | def load(id):");
    expect(bench.read("n.ipynb")).toBe(before);
    const done = await bench.call("NotebookEdit", { action: "apply", plan_id: planId(plan.text) });
    expect(done.isError).toBe(false);
    expect(done.text).toContain("POZOSTAŁE UŻYCIA");
    expect(parsed().cells.map((cell) => cell.id)).toEqual(["intro", "use", "tail"]);
    expect(bench.read("n.ipynb")).toContain('"version": 1.0');
    expect((await bench.call("NotebookEdit", { action: "apply", plan_id: "plan-1" })).text).toStartWith("ERR plan_used");
    await bench.call("Edit", { file_path: path, undo: "last" });
    expect(bench.read("n.ipynb")).toBe(before);
  });

  test("delete wielu komórek zakresem i listą; plan traci ważność po zmianie pliku", async () => {
    const plan = await bench.call("NotebookEdit", { action: "delete", file_path: path, index_range: [2, 9], cell_ids: ["intro"] });
    expect(plan.text).toStartWith("plan-1: komórek 3");
    bench.file("n.ipynb", notebookText(CELLS.slice(0, 3)));
    expect((await bench.call("NotebookEdit", { action: "apply", plan_id: "plan-1" })).text).toStartWith("ERR plan_stale");
    expect((await bench.call("NotebookEdit", { action: "delete", file_path: path })).text).toStartWith("ERR invalid_argument");
    expect((await bench.call("NotebookEdit", { action: "apply", plan_id: "plan-7" })).text).toStartWith("ERR plan_not_found");
  });

  test("usunięcie wszystkich komórek zostawia poprawny notebook", async () => {
    const plan = await bench.call("NotebookEdit", { action: "delete", file_path: path, index_range: [0, 3] });
    await bench.call("NotebookEdit", { action: "apply", plan_id: planId(plan.text) });
    expect(parsed().cells).toEqual([]);
  });

  test("clear_outputs jednej komórki działa od razu, wszystkich komórek wymaga planu", async () => {
    const single = await bench.call("NotebookEdit", { action: "clear_outputs", file_path: path, cell_id: "use" });
    expect(single.text).toStartWith("OK ");
    expect(parsed().cells[2]?.outputs).toEqual([]);
    expect(parsed().cells[1]?.outputs?.length).toBe(1);
    const plan = await bench.call("NotebookEdit", { action: "clear_outputs", file_path: path });
    expect(plan.text).toStartWith("plan-1: komórek 1");
    expect(parsed().cells[1]?.outputs?.length).toBe(1);
    await bench.call("NotebookEdit", { action: "apply", plan_id: "plan-1" });
    expect(parsed().cells[1]?.outputs).toEqual([]);
  });

  test("ops wykonuje listę operacji jednym zapisem po podglądzie i wskazuje błędną pozycję", async () => {
    const ops = [
      { action: "replace", index: 0, source: "# Raport" },
      { action: "insert", index: 1, cell_type: "raw", source: "surowa" },
      { action: "delete", cell_id: "tail" },
      { action: "clear_outputs", cell_id: "load" },
      { action: "replace", find: "rows", source: "data" },
    ];
    const plan = await bench.call("NotebookEdit", { action: "ops", file_path: path, ops });
    expect(plan.text).toStartWith("plan-1: komórek 5");
    const done = await bench.call("NotebookEdit", { action: "apply", plan_id: "plan-1" });
    expect(done.text).toContain("op=op-1 komórek=5");
    const cells = parsed().cells;
    expect(cells.map((cell) => cell.cell_type)).toEqual(["markdown", "raw", "code", "code"]);
    expect(cells[3]?.source.join("")).toBe('data = load(3)  # id\nprint("id", data)');
    const failed = await bench.call("NotebookEdit", { action: "ops", file_path: path, ops: [{ action: "replace", index: 0, source: "x" }, { action: "move", index: 0 }] });
    expect(failed.text).toStartWith("ERR invalid_argument: ops[1]:");
  });

  test("zamiana find w źródłach wielu komórek jest świadoma składni i wymaga planu", async () => {
    const plan = await bench.call("NotebookEdit", { action: "replace", file_path: path, find: "id", source: "key" });
    expect(plan.text).toStartWith("plan-1: komórek 1");
    await bench.call("NotebookEdit", { action: "apply", plan_id: "plan-1" });
    const cells = parsed().cells;
    expect(cells[1]?.source.join("")).toBe("def load(key):\n    width = key * 2\n    return width\n");
    expect(cells[2]?.source.join("")).toBe('rows = load(3)  # id\nprint("id", rows)');
    expect(cells[0]?.source.join("")).toBe("# Analiza\nOpis width.");
    const single = await bench.call("NotebookEdit", { action: "replace", file_path: path, find: "width", source: "szerokość", cell_type: "markdown", index: 0 });
    expect(single.text).toStartWith("OK ");
    expect(parsed().cells[0]?.source.join("")).toBe("# Analiza\nOpis szerokość.");
    expect((await bench.call("NotebookEdit", { action: "replace", file_path: path, find: "nieobecne", source: "x" })).text).toContain("bez zmian");
  });
});

describe("NotebookEdit: eksport i świeżość", () => {
  test("export zapisuje skrypt w katalogu sesji i zwraca jego ścieżkę w pierwszym wierszu", async () => {
    const py = await bench.call("NotebookEdit", { action: "export", file_path: path });
    const first = py.text.split("\n")[0] ?? "";
    expect(first).toStartWith("OK eksport py komórek 4 wierszy ");
    const saved = first.slice(first.indexOf(": ") + 2);
    expect(saved.startsWith(bench.harness.sessionDir)).toBe(true);
    expect(readFileSync(saved, "utf8")).toContain("# %% [markdown]\n# # Analiza\n# Opis width.\n\n# %%\ndef load(id):");
    const md = await bench.call("NotebookEdit", { action: "export", file_path: path, export_format: "md" });
    expect(md.text).toContain("```python\ndef load(id):");
  });

  test("eksport nie wychodzi poza katalog sesji, także przez dowiązanie", async () => {
    const outside = bench.path("poza-sesja");
    mkdirSync(outside);
    mkdirSync(join(bench.harness.sessionDir, "native"), { recursive: true });
    symlinkSync(outside, join(bench.harness.sessionDir, "native", "files"));
    const event = await bench.call("NotebookEdit", { action: "export", file_path: path });
    expect(event.text).toStartWith("ERR outside_session");
    expect(readdirSync(outside)).toEqual([]);
  });

  test("odczyt rejestruje plik w rejestrze odczytów, bez odczytu zmiana jest odrzucona", async () => {
    await bench.cleanup();
    const ledger = new MemoryLedger();
    bench = createBench({ services: { reads: ledger } });
    path = bench.file("n.ipynb", notebookText());
    const request = { action: "replace", file_path: path, index: 0, source: "# Tytuł" };
    expect((await bench.call("NotebookEdit", request)).text).toStartWith("ERR not_read");
    await bench.call("NotebookEdit", { action: "read", file_path: path });
    expect((await bench.call("NotebookEdit", request)).isError).toBe(false);
    expect((await bench.call("NotebookEdit", { ...request, source: "# Drugi" })).isError).toBe(false);
  });
});
