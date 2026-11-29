// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { expect, test } from "bun:test";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { LICENSE_HEADING, checkHeaders, checkNames, licenseText, toolProblems } from "../../../core/index.ts";
import { tools } from "../index.ts";

const DIRECTORY = join(import.meta.dir, "..");

test("nazwy narzędzi, parametrów i opisy przechodzą kontrolę nazw rdzenia", () => {
  expect(tools.map((tool) => tool.name)).toEqual(["Write", "Edit", "NotebookEdit"]);
  expect(tools.flatMap((tool) => toolProblems(tool))).toEqual([]);
  expect(checkNames({ files: [...tools] })).toEqual([]);
});

test("każdy plik kodu katalogu zaczyna się nagłówkiem", () => {
  expect(checkHeaders(DIRECTORY)).toEqual([]);
});

test("plik LICENSE wymienia narzędzia katalogu i powtarza licencję główną", () => {
  const base = readFileSync(join(DIRECTORY, "..", "..", "LICENSE"), "utf8");
  const own = readFileSync(join(DIRECTORY, "LICENSE"), "utf8");
  expect(own).toBe(licenseText(base, tools.map((tool) => tool.name)));
  expect(own.startsWith(LICENSE_HEADING + "Edit, NotebookEdit, Write\n")).toBe(true);
});

test("manifest PROGRAM.md wymienia każde narzędzie i plik licencji", () => {
  const manifest = readFileSync(join(DIRECTORY, "PROGRAM.md"), "utf8");
  for (const tool of tools) expect(manifest).toContain("| `" + tool.name + "` |");
  expect(manifest).toContain("native/files/write/LICENSE");
});

test("żadne narzędzie nie ma parametru oczekiwania ani zapisu wyniku poza sesją", () => {
  for (const tool of tools) {
    const names = Object.keys(tool.inputSchema.properties);
    expect(names.filter((name) => /wait|timeout|save_to|background/.test(name))).toEqual([]);
  }
});
