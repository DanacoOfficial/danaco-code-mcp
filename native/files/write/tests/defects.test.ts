// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, beforeEach, describe, expect, test } from "bun:test";
import { readFileSync, writeFileSync } from "node:fs";
import { createBench } from "./helpers.ts";
import type { Bench } from "./helpers.ts";

const TS = ["// opis alpha", "function alpha(id: number) {", "  return id;", "}", "", "class Box {", "  size(): number {", "    return 1;", "  }", "", "  /** nazwa */", "  name(): string {", '    return "a";', "  }", "}", ""].join("\n");
const GO = ["package main", "", "func alpha() int {", "\tif true {", "\t\treturn 1", "\t}", "\treturn 2", "}", ""].join("\n");
const PY = ["class Box:", "    def size(self):", "        return 1", "", "    def name(self):", '        return "a"', ""].join("\n");
const MD = ["# T", "", "wstęp", "", "## A", "", "treść a", "", "## B", "", "treść b", ""].join("\n");
const ALARM = "!!! ALARM";

let bench: Bench;

function crlf(text: string): string {
  return text.replace(/\n/g, "\r\n");
}

/** Zapisuje plik, wywołuje narzędzie i zwraca pierwszy wiersz wyniku oraz treść pliku po wywołaniu. */
async function change(tool: string, name: string, content: string, input: Record<string, unknown>): Promise<{ head: string; text: string }> {
  const path = bench.file(name, content);
  const event = await bench.call(tool, { file_path: path, ...input });
  return { head: event.text.split("\n")[0] ?? "", text: readFileSync(path, "utf8") };
}

beforeEach(() => {
  bench = createBench();
});

afterEach(async () => {
  await bench.cleanup();
});

describe("Edit: cel strukturalny bez old_string zachowuje styl pliku", () => {
  test("zamiennik metody bez wcięcia dostaje wcięcie elementu w każdym wierszu", async () => {
    const result = await change("Edit", "a.ts", TS, { target: { symbol: "Box.size" }, new_string: "size(): number {\n  return 2;\n}" });
    expect(result.head).toStartWith("OK ");
    expect(result.text).toBe(TS.replace("return 1;", "return 2;"));
  });

  test("zamiennik z wcięciem pliku w kolejnych wierszach dostaje wcięcie wyłącznie w pierwszym wierszu", async () => {
    const result = await change("Edit", "a.ts", TS, { target: { symbol: "Box.size" }, new_string: "size(): number {\n    return 2;\n  }" });
    expect(result.text).toBe(TS.replace("return 1;", "return 2;"));
    const python = await change("Edit", "a.py", PY, { target: { symbol: "Box.name" }, new_string: 'def name(self):\n        return "b"' });
    expect(python.text).toBe(PY.replace('"a"', '"b"'));
  });

  test("zamiennik z pełnym wcięciem pliku pozostaje bez zmian", async () => {
    const result = await change("Edit", "a.ts", TS, { target: { symbol: "Box.size" }, new_string: "  size(): number {\n    return 2;\n  }\n" });
    expect(result.text).toBe(TS.replace("return 1;", "return 2;"));
  });

  test("metoda Pythona bez wcięcia nie wywołuje alarmu i zachowuje sąsiednią metodę", async () => {
    const result = await change("Edit", "a.py", PY, { target: { symbol: "Box.size" }, new_string: "def size(self):\n    return 2" });
    expect(result.head).toStartWith("OK ");
    expect(result.text).toBe(PY.replace("return 1", "return 2"));
  });

  test("wcięcie spacjami przechodzi w tabulatory pliku, także w narzędziu Write", async () => {
    const result = await change("Edit", "a.go", GO, { target: { symbol: "alpha" }, new_string: "func alpha() int {\n    if true {\n        return 9\n    }\n    return 2\n}" });
    expect(result.text).toBe(GO.replace("return 1", "return 9"));
    const written = await change("Write", "a.py", PY, { target: { symbol: "Box.size" }, content: "def size(self):\n\tif self:\n\t\treturn 3\n\treturn 2\n" });
    expect(written.head).toStartWith("OK ");
    expect(written.text).toBe(PY.replace("        return 1", "        if self:\n            return 3\n        return 2"));
  });

  test("plik CRLF zachowuje końce wierszy i wcięcie", async () => {
    const result = await change("Edit", "a.ts", crlf(TS), { target: { symbol: "Box.size" }, new_string: "size(): number {\n  return 2;\n}" });
    expect(result.text).toBe(crlf(TS.replace("return 1;", "return 2;")));
  });

  test("komentarz wiodący zostaje, gdy zamiennik nie zaczyna się komentarzem, a zamiennik z komentarzem go zastępuje", async () => {
    const kept = await change("Edit", "a.ts", TS, { target: { symbol: "Box.name" }, new_string: 'name(): string {\n  return "b";\n}' });
    expect(kept.text).toBe(TS.replace('"a"', '"b"'));
    const top = await change("Edit", "b.ts", TS, { target: { symbol: "alpha" }, new_string: "function alpha(id: number) {\n  return 5;\n}" });
    expect(top.text).toBe(TS.replace("return id;", "return 5;"));
    const replaced = await change("Edit", "c.ts", TS, { target: { symbol: "alpha" }, new_string: "// nowy opis\nfunction alpha(id: number) {\n  return id;\n}" });
    expect(replaced.text).toBe(TS.replace("// opis alpha", "// nowy opis"));
    const python = await change("Edit", "a.py", "import os\n\n# opis\ndef f():\n    return 1\n", { target: { symbol: "f" }, new_string: "def f():\n    return 2" });
    expect(python.text).toBe("import os\n\n# opis\ndef f():\n    return 2\n");
  });

  test("sekcja Markdown zachowuje pusty wiersz przed następnym nagłówkiem", async () => {
    const result = await change("Edit", "a.md", crlf(MD), { target: { section: "A" }, new_string: "## A\n\nnowa" });
    expect(result.text).toBe(crlf(MD.replace("treść a", "nowa")));
  });

  test("ostatni element pliku bez końcowego znaku nowego wiersza pozostaje bez niego", async () => {
    const result = await change("Edit", "a.go", GO.trimEnd(), { target: { symbol: "alpha" }, new_string: "func alpha() int {\n\treturn 7\n}\n" });
    expect(result.text).toBe("package main\n\nfunc alpha() int {\n\treturn 7\n}");
  });

  test("wielowierszowa wartość klucza JSON dostaje wcięcie wiersza klucza", async () => {
    const json = '{\n  "a": {\n    "b": [1, 2]\n  },\n  "c": 1.0\n}\n';
    const expected = '{\n  "a": {\n    "b": [\n      3\n    ]\n  },\n  "c": 1.0\n}\n';
    const relative = await change("Edit", "a.json", crlf(json), { target: { key: "a.b" }, new_string: "[\n  3\n]" });
    expect(relative.text).toBe(crlf(expected));
    const hanging = await change("Edit", "b.json", json, { target: { key: "a.b" }, new_string: "[\n      3\n    ]" });
    expect(hanging.text).toBe(expected);
    const tabs = await change("Edit", "c.json", '{\n\t"a": {\n\t\t"b": 1\n\t}\n}\n', { target: { key: "a" }, new_string: '{\n  "b": 2\n}' });
    expect(tabs.text).toBe('{\n\t"a": {\n\t\t"b": 2\n\t}\n}\n');
  });

  test("wartość klucza YAML z komentarzem końcowym zachowuje komentarz i końce wierszy", async () => {
    const result = await change("Edit", "a.yaml", "server:\r\n  port: 80 # port\r\nname: x\r\n", { target: { key: "server.port" }, new_string: "8080" });
    expect(result.text).toBe("server:\r\n  port: 8080 # port\r\nname: x\r\n");
  });
});

describe("Edit: wstawienie wierszy", () => {
  test("wiersz wstawiony przed komentarzem wiodącym funkcji nie wywołuje alarmu", async () => {
    const result = await change("Edit", "a.ts", TS, { insert_before: "// opis alpha", new_string: "// pierwszy" });
    expect(result.head).toStartWith("OK ");
    expect(result.text).toBe("// pierwszy\n" + TS);
    const python = await change("Edit", "a.py", "import os\n\n# opis\ndef f():\n    return 1\n", { insert_before: "# opis", new_string: "# wyżej" });
    expect(python.head).toStartWith("OK ");
    const doc = await change("Edit", "b.ts", TS, { insert_before: "  /** nazwa */", new_string: "  // x" });
    expect(doc.head).toStartWith("OK ");
    expect(doc.text).toBe(TS.replace("  /** nazwa */", "  // x\n  /** nazwa */"));
  });

  test("wstawienie w innym elemencie niż wskazany cel nadal wstrzymuje zapis alarmem", async () => {
    const result = await change("Edit", "a.ts", TS, { target: { symbol: "alpha" }, insert_before: "    return 1;", new_string: "    log();" });
    expect(result.head).toStartWith(ALARM);
    expect(result.text).toBe(TS);
  });

  test("wstawienie na końcu pliku bez końcowego znaku nowego wiersza nie dopisuje go", async () => {
    expect((await change("Edit", "a.txt", "a\nb", { insert_after: "b", new_string: "c" })).text).toBe("a\nb\nc");
    expect((await change("Edit", "b.txt", "a\r\nb", { at_line: 3, new_string: "c\n" })).text).toBe("a\r\nb\r\nc");
    expect((await change("Edit", "c.txt", "a\nb\n", { insert_after: "b", new_string: "c" })).text).toBe("a\nb\nc\n");
    expect((await change("Edit", "d.txt", "a\nb", { insert_before: "b", new_string: "c" })).text).toBe("a\nc\nb");
  });
});

describe("Edit i Write: kodowanie, BOM i końce wierszy", () => {
  test("znacznik BOM i końce CRLF pozostają po zamianie, zakresie wierszy, wyrażeniu regularnym i dopisaniu", async () => {
    const marked = "\uFEFF" + crlf(TS);
    const replaced = await change("Edit", "a.ts", marked, { old_string: "return id;", new_string: "const x = id;\nreturn x;" });
    expect(readFileSync(bench.path("a.ts")).subarray(0, 3).toString("hex")).toBe("efbbbf");
    expect(replaced.text).toBe("\uFEFF" + crlf(TS.replace("  return id;", "  const x = id;\n  return x;")));
    const ranged = await change("Edit", "b.ts", marked, { line_range: [3, 3], new_string: "  return 0;\n" });
    expect(ranged.text).toBe(marked.replace("return id;", "return 0;"));
    const regex = await change("Edit", "c.ts", marked, { regex: true, old_string: "return (\\w+);$", new_string: "log($1);\n  return $1;", occurrence: 1 });
    expect(regex.text).toBe(marked.replace("  return id;", "  log(id);\r\n  return id;"));
    const appended = await change("Write", "d.txt", "\uFEFFa\r\nb", { mode: "append", content: "c\nd\n" });
    expect(appended.text).toBe("\uFEFFa\r\nb\r\nc\r\nd\r\n");
    const overwritten = await change("Write", "e.ts", marked, { content: TS.replace("return id;", "return 0;") });
    expect(overwritten.text).toBe(marked.replace("return id;", "return 0;"));
  });

  test("cofnięcie zmiany przywraca plik ze znacznikiem BOM i końcami CRLF bajt w bajt", async () => {
    const path = bench.file("a.ts", "\uFEFF" + crlf(TS));
    const before = readFileSync(path);
    expect((await bench.call("Edit", { file_path: path, target: { symbol: "Box.size" }, new_string: "size(): number {\n  return 2;\n}" })).text).toStartWith("OK ");
    expect(readFileSync(path).equals(before)).toBe(false);
    expect((await bench.call("Edit", { file_path: path, undo: "last" })).text).not.toStartWith("ERR");
    expect(readFileSync(path).equals(before)).toBe(true);
  });

  test("plik o mieszanych końcach wierszy zachowuje końce wierszy nietkniętych", async () => {
    expect((await change("Edit", "a.txt", "a\r\nb\nc\r\nd\r\n", { old_string: "b", new_string: "B" })).text).toBe("a\r\nB\nc\r\nd\r\n");
  });

  test("zamiana na początku pliku z BOM, wstawienie wierszy, zamiana wszystkich i dopisanie na początku zachowują BOM i CRLF", async () => {
    expect((await change("Edit", "a.py", "\uFEFFimport a\r\nx = 1\r\n", { old_string: "import a", new_string: "import b" })).text).toBe("\uFEFFimport b\r\nx = 1\r\n");
    expect((await change("Edit", "b.py", "a\r\nb\r\n", { insert_after: "a", new_string: "x\ny" })).text).toBe("a\r\nx\r\ny\r\nb\r\n");
    expect((await change("Edit", "c.txt", "a\r\nb\r\na\r\n", { old_string: "a", new_string: "z\nq", replace_all: true })).text).toBe("z\r\nq\r\nb\r\nz\r\nq\r\n");
    expect((await change("Write", "d.txt", "\uFEFFa\r\n", { mode: "prepend", content: "z\n" })).text).toBe("\uFEFFz\r\na\r\n");
    expect((await change("Edit", "e.py", "def f():\n\tif x:\n\t\treturn 1\n", { insert_after: "\tif x:", new_string: "\t\tlog()" })).text).toBe("def f():\n\tif x:\n\t\tlog()\n\t\treturn 1\n");
  });

  test("plik w kodowaniu innym niż UTF-8 jest odrzucany bez zmiany bajtów", async () => {
    const path = bench.path("l.txt");
    const bytes = Buffer.from([0x7a, 0xf3, 0x0a]);
    writeFileSync(path, bytes);
    const event = await bench.call("Edit", { file_path: path, old_string: "z", new_string: "y" });
    expect(event.text).toStartWith("ERR binary");
    expect(readFileSync(path).equals(bytes)).toBe(true);
  });
});

describe("NotebookEdit: układ komórki zapisanej w pliku", () => {
  const FLAT = '{"cells": [\n{"cell_type": "code", "execution_count": 1, "id": "one", "metadata": {"v": 1.0}, "outputs": [{"name": "stdout", "output_type": "stream", "text": ["x\\n"]}], "source": ["a = 1.0\\n", "b"]},\n{"cell_type": "markdown", "id": "two", "metadata": {}, "source": "x"}\n], "metadata": {}, "nbformat": 4, "nbformat_minor": 5}\n';

  test("clear_outputs komórki zapisanej w jednym wierszu nie wywołuje alarmu i zmienia wyłącznie pola wyjść", async () => {
    const result = await change("NotebookEdit", "n.ipynb", FLAT, { action: "clear_outputs", cell_id: "one" });
    expect(result.head).toStartWith("OK ");
    expect(result.text).toBe(FLAT.replace('"execution_count": 1', '"execution_count": null').replace('"outputs": [{"name": "stdout", "output_type": "stream", "text": ["x\\n"]}]', '"outputs": []'));
  });

  test("replace komórki zapisanej w jednym wierszu zmieniają wyłącznie źródło", async () => {
    const replaced = await change("NotebookEdit", "n.ipynb", FLAT, { action: "replace", cell_id: "one", source: "c = 2\n" });
    expect(replaced.head).toStartWith("OK ");
    expect(replaced.text).toBe(FLAT.replace('["a = 1.0\\n", "b"]', '["c = 2\\n"]'));
    const text = await change("NotebookEdit", "m.ipynb", FLAT, { action: "replace", cell_id: "two", source: "y" });
    expect(text.text).toBe(FLAT.replace('"source": "x"', '"source": "y"'));
  });

  test("zmiana typu komórki jednowierszowej zapisuje ją w jednym wierszu, a pozostałe komórki znak w znak", async () => {
    const result = await change("NotebookEdit", "n.ipynb", FLAT, { action: "replace", cell_id: "two", source: "y", cell_type: "code" });
    expect(result.head).toStartWith("OK ");
    const lines = result.text.split("\n");
    expect(lines).toHaveLength(FLAT.split("\n").length);
    expect(lines[1]).toBe(FLAT.split("\n")[1] as string);
    expect(JSON.parse(result.text).cells[1]).toEqual({ cell_type: "code", id: "two", metadata: {}, source: "y", outputs: [], execution_count: null });
  });

  test("komórka w układzie standardowym zachowuje pola nietknięte znak w znak, końce CRLF i znacznik BOM", async () => {
    const cells = [{ cell_type: "code", execution_count: 1, id: "one", metadata: { v: 1.5 }, outputs: [{ name: "stdout", output_type: "stream", text: ["x\n"] }], source: ["print(1)\n"] }];
    const standard = "\uFEFF" + crlf(JSON.stringify({ cells, metadata: {}, nbformat: 4, nbformat_minor: 5 }, null, 1).replace("1.5", "1.0") + "\n");
    const replaced = await change("NotebookEdit", "n.ipynb", standard, { action: "replace", cell_id: "one", source: "print(2)\nprint(3)" });
    expect(replaced.head).toStartWith("OK ");
    expect(replaced.text).toBe(standard.replace('    "print(1)\\n"', '    "print(2)\\n",\r\n    "print(3)"'));
    const cleared = await change("NotebookEdit", "m.ipynb", standard, { action: "clear_outputs", cell_id: "one" });
    expect(cleared.text).toContain('"v": 1.0');
    expect(cleared.text).toContain('   "outputs": [],\r\n');
    expect(cleared.text).not.toMatch(/[^\r]\n/);
  });
  test("nowa komórka i kopia w notebooku o komórkach jednowierszowych zachowują układ i separatory pliku", async () => {
    const inserted = await change("NotebookEdit", "n.ipynb", FLAT, { action: "insert", cell_id: "one", source: "q", cell_type: "markdown" });
    expect(inserted.head).toStartWith("OK ");
    const added = inserted.text.split("\n")[2] as string;
    expect(added).toMatch(/^\{"cell_type": "markdown", "id": "[0-9a-f]{8}", "metadata": \{\}, "source": \["q"\]\},$/);
    expect(inserted.text).toBe(FLAT.replace("},\n{", "},\n" + added + "\n{"));
    const copied = await change("NotebookEdit", "m.ipynb", FLAT, { action: "copy", cell_id: "two" });
    const id = /"id": "([0-9a-f]{8})"/.exec(copied.text)?.[1] ?? "";
    const two = '{"cell_type": "markdown", "id": "two", "metadata": {}, "source": "x"}';
    expect(copied.text).toBe(FLAT.replace(two, two + ",\n" + two.replace('"two"', '"' + id + '"')));
  });

  test("zamiana źródła wieloelementowego w komórce jednowierszowej stosuje separatory pliku", async () => {
    const result = await change("NotebookEdit", "n.ipynb", FLAT, { action: "replace", cell_id: "one", source: "c = 2\nd = 3" });
    expect(result.text).toBe(FLAT.replace('["a = 1.0\\n", "b"]', '["c = 2\\n", "d = 3"]'));
  });
});

describe("narzędzia zapisu: wspólny kod odmowy zgody", () => {
  test("Edit, Write i NotebookEdit zwracają permission_denied i nie zmieniają pliku", async () => {
    await bench.cleanup();
    bench = createBench({ permission: async () => ({ behavior: "deny", reason: "tryb tylko do odczytu" }) });
    const notebook = JSON.stringify({ cells: [{ cell_type: "markdown", id: "a", metadata: {}, source: ["x"] }], metadata: {}, nbformat: 4, nbformat_minor: 5 }, null, 1) + "\n";
    const calls: [string, string, string, Record<string, unknown>][] = [
      ["Edit", "a.ts", TS, { old_string: "return id;", new_string: "return 0;" }],
      ["Write", "b.ts", TS, { content: "const a = 1;\n" }],
      ["NotebookEdit", "n.ipynb", notebook, { action: "replace", cell_id: "a", source: "y" }],
    ];
    for (const [tool, name, content, input] of calls) {
      const path = bench.file(name, content);
      const event = await bench.call(tool, { file_path: path, ...input });
      expect(event.text).toStartWith("ERR permission_denied: Brak zgody na zapis: tryb tylko do odczytu.");
      expect(bench.read(name)).toBe(content);
    }
  });
});
