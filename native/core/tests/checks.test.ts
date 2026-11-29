// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterAll, afterEach, describe, expect, spyOn, test } from "bun:test";
import { existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { HEADER, LICENSE_HEADING, checkAll, checkHeaders, checkLicenses, discoverTools, headerProblem, licenseText, writeLicenses } from "../index.ts";
import { generatePlugins } from "../plugins.ts";
import { main } from "../scripts/check.ts";
import { temporarySession } from "../testing.ts";

const NATIVE_ROOT = resolve(import.meta.dir, "..", "..");
const REFERENCE_LICENSE = "/danaco-nexus/danaco-projects/danaco-code/LICENSE";
const BASE_LICENSE = "Licencja wzorcowa.\nWszelkie prawa zastrzeżone.\n";
const roots: string[] = [];

function put(root: string, relative: string, text: string): void {
  mkdirSync(dirname(join(root, relative)), { recursive: true });
  writeFileSync(join(root, relative), text);
}

function toolsModule(names: string[], imported = ""): string {
  const definitions = names.map((name) => '{ name: "' + name + '", description: "Opis.", sideEffects: "read", inputSchema: { type: "object", properties: {} }, run: async () => ({ text: "" }) }');
  return HEADER + imported + "export const tools = [" + definitions.join(", ") + (imported === "" ? "" : ", ...inner") + "];\n";
}

function manifest(names: string[]): string {
  return "# Program\n\n" + names.map((name) => "| `" + name + "` | `LICENSE` |").join("\n") + "\n";
}

/** Drzewo wzorcowe: program `files` z narzędziem Read i podkatalogiem `edit` z narzędziem Edit. */
function tree(): string {
  const root = temporarySession("danaco-native-tree-");
  roots.push(root);
  put(root, "LICENSE", BASE_LICENSE);
  put(root, "core/index.ts", HEADER + "export const tools = 5;\n");
  put(root, "files/index.ts", toolsModule(["Read"], 'import { tools as inner } from "./edit/index.ts";\n'));
  put(root, "files/PROGRAM.md", manifest(["Read"]));
  put(root, "files/LICENSE", licenseText(BASE_LICENSE, ["Read"]));
  put(root, "files/edit/index.ts", toolsModule(["Edit"]));
  put(root, "files/edit/PROGRAM.md", manifest(["Edit"]));
  put(root, "files/edit/LICENSE", licenseText(BASE_LICENSE, ["Edit"]));
  put(root, "files/lib/index.ts", HEADER + "export const helper = 1;\n");
  put(root, "files/tests/index.ts", HEADER + 'export const tools = "pomijane";\n');
  return root;
}

afterAll(() => {
  for (const root of roots) rmSync(root, { recursive: true, force: true });
});

test("pliki SKILL.md poza pluginami nie zawierają dopisku hooka zapisu", () => {
  const skills = [...new Bun.Glob("**/SKILL.md").scanSync({ cwd: NATIVE_ROOT })].filter((path) => !path.startsWith("node_modules/") && !path.startsWith("plugins/"));
  expect(skills.length).toBeGreaterThan(0);
  expect(skills.filter((path) => /^<!--[^\n]*Agent[^\n]*-->\s*$/m.test(readFileSync(join(NATIVE_ROOT, path), "utf8")))).toEqual([]);
});

describe("kontrola nagłówków", () => {
  test("plik kodu zaczyna się nagłówkiem od pierwszego znaku", () => {
    expect(headerProblem("a.ts", HEADER + "export {};\n")).toBeNull();
    expect(headerProblem("run.ts", "#!/usr/bin/env bun\n" + HEADER)).toBeNull();
    expect(headerProblem("tsconfig.json", HEADER + "{}")).toBeNull();
    expect(headerProblem("README.md", "# opis")).toBeNull();
    expect(headerProblem("package.json", "{}")).toBeNull();
    const broken = ["export {};\n", "\n" + HEADER, " " + HEADER, "﻿" + HEADER, "// Inny wiersz\n" + HEADER, HEADER.replace("1.1.0", "1.0.0"), HEADER.replace("(c) 2026", "(c) 2025"), "#!/usr/bin/env bun\n\n" + HEADER, HEADER.trimEnd()];
    for (const text of broken) expect(headerProblem("a.ts", text)).toBe("a.ts: plik nie zaczyna się wymaganym nagłówkiem");
    expect(headerProblem("tool", "#!/bin/sh\necho")).toBe("tool: plik nie zaczyna się wymaganym nagłówkiem");
    expect(headerProblem("a.py", "print(1)")).toContain("nie może nosić wymaganego nagłówka");
  });

  test("przegląd drzewa wykrywa braki i pomija katalogi zależności, a danych testowych nie zwalnia", () => {
    const root = tree();
    expect(checkHeaders(root)).toEqual([]);
    put(root, "files/bad.ts", "export const x = 1;\n");
    put(root, "files/tests/late.test.ts", "// komentarz\n" + HEADER);
    put(root, "files/bin/launch", "#!/usr/bin/env bun\nconsole.log(1);\n");
    put(root, "files/script.sh", "#!/bin/sh\n");
    put(root, "files/tsconfig.json", "{}");
    put(root, "node_modules/pkg/index.js", "module.exports = 1;\n");
    put(root, "files/tests/fixtures/sample.py", "print(1)\n");
    put(root, "files/notes.txt", "notatka");
    expect(checkHeaders(root)).toEqual([
      "files/bad.ts: plik nie zaczyna się wymaganym nagłówkiem",
      "files/bin/launch: plik nie zaczyna się wymaganym nagłówkiem",
      "files/script.sh: plik kodu w języku bez komentarza // nie może nosić wymaganego nagłówka",
      "files/tests/fixtures/sample.py: plik kodu w języku bez komentarza // nie może nosić wymaganego nagłówka",
      "files/tests/late.test.ts: plik nie zaczyna się wymaganym nagłówkiem",
      "files/tsconfig.json: plik nie zaczyna się wymaganym nagłówkiem",
    ]);
  });

  test("każdy plik kodu rdzenia ma nagłówek", () => {
    expect(checkHeaders(join(NATIVE_ROOT, "core"))).toEqual([]);
    expect(headerProblem("tsconfig.json", readFileSync(join(NATIVE_ROOT, "tsconfig.json"), "utf8"))).toBeNull();
  });
});

describe("kontrola licencji", () => {
  test("narzędzie należy do najgłębszego katalogu, który je eksportuje", async () => {
    const root = tree();
    const discovery = await discoverTools(root);
    expect(discovery.problems).toEqual([]);
    expect(discovery.located.map((item) => [item.program, item.tool.name, item.directory.slice(root.length + 1)])).toEqual([
      ["files", "Read", "files"],
      ["files", "Edit", "files/edit"],
    ]);
  });

  test("komplet plików przechodzi, a każdy brak jest wykrywany", async () => {
    const root = tree();
    const { located } = await discoverTools(root);
    expect(checkLicenses(root, located)).toEqual([]);
    rmSync(join(root, "files/edit/LICENSE"));
    expect(checkLicenses(root, located)).toEqual(["files/edit: brak pliku LICENSE dla narzędzi Edit"]);
    put(root, "files/edit/LICENSE", licenseText(BASE_LICENSE, ["Write"]));
    expect(checkLicenses(root, located)).toEqual(["files/edit/LICENSE: pierwszy wiersz nie wymienia narzędzia Edit"]);
    put(root, "files/edit/LICENSE", BASE_LICENSE);
    expect(checkLicenses(root, located).join("\n")).toContain("pierwszy wiersz nie wymienia narzędzia Edit");
    put(root, "files/edit/LICENSE", LICENSE_HEADING + "Edit\nInna treść.\n");
    expect(checkLicenses(root, located)).toEqual(["files/edit/LICENSE: treść po pierwszym wierszu różni się od LICENSE katalogu głównego"]);
    put(root, "files/edit/LICENSE", LICENSE_HEADING + "Edit\n\n" + BASE_LICENSE);
    expect(checkLicenses(root, located)).toEqual([]);
    rmSync(join(root, "files/PROGRAM.md"));
    expect(checkLicenses(root, located)).toEqual(["files: brak manifestu PROGRAM.md"]);
    put(root, "files/PROGRAM.md", "# Program\n\n`Write`\n");
    expect(checkLicenses(root, located)).toEqual(["files/PROGRAM.md: brak narzędzia Read", "files/PROGRAM.md: brak wskazania pliku licencji"]);
    rmSync(join(root, "LICENSE"));
    expect(checkLicenses(root, located)).toEqual(["LICENSE: brak pliku licencji katalogu głównego"]);
  });

  test("zapis plików licencji usuwa naruszenia", async () => {
    const root = tree();
    const { located } = await discoverTools(root);
    rmSync(join(root, "files/LICENSE"));
    put(root, "files/edit/LICENSE", "stara treść");
    expect(writeLicenses(root, located).map((path) => path.slice(root.length + 1))).toEqual(["files/LICENSE", "files/edit/LICENSE"]);
    expect(readFileSync(join(root, "files/edit/LICENSE"), "utf8")).toBe(LICENSE_HEADING + "Edit\n" + BASE_LICENSE);
    expect(checkLicenses(root, located)).toEqual([]);
  });

  test("licencja katalogu native jest identyczna z licencją Danaco Code", () => {
    const license = readFileSync(join(NATIVE_ROOT, "LICENSE"), "utf8");
    expect(license.length).toBeGreaterThan(100);
    if (existsSync(REFERENCE_LICENSE)) expect(license).toBe(readFileSync(REFERENCE_LICENSE, "utf8"));
  });
});

describe("skrypt kontroli", () => {
  const errors = spyOn(console, "error").mockImplementation(() => undefined);
  const output = spyOn(console, "log").mockImplementation(() => undefined);

  afterEach(() => {
    errors.mockClear();
    output.mockClear();
  });

  test("drzewo bez treści pluginów daje kod 1 kontroli zbiorczej, a kontrole nazw i licencji kod 0", async () => {
    const root = tree();
    expect(await main(["all", "--root", root])).toBe(1);
    expect(String(errors.mock.calls[0]?.[0])).toContain("plugins: Read: narzędzie należy do 0 pluginów (brak), wymagany dokładnie jeden");
    generatePlugins(root, (await discoverTools(root)).located);
    errors.mockClear();
    expect(await main(["all", "--root", root, "--list"])).toBe(1);
    expect(String(errors.mock.calls[0]?.[0])).toContain("plugins (treść): files/tools/Edit/tool.json: pusty opis krótki (pole short)");
    expect(String(errors.mock.calls[0]?.[0])).toContain("plugins (treść): files/plugin.source.json: brak tabeli doboru narzędzia (pole selection)");
    expect(output.mock.calls.map((call) => call[0])).toEqual(["files\tRead", "files\tEdit"]);
    errors.mockClear();
    expect(await main(["licenses", "--root", root])).toBe(0);
    expect(errors.mock.calls.at(-1)?.[0]).toBe("OK (licenses): 2 narzędzi w 1 programach");
    expect(await main(["names", "--root", root, "--json"])).toBe(0);
    expect(JSON.parse(String(output.mock.calls.at(-1)?.[0]))).toHaveLength(2);
  });

  test("naruszenia nazw, nagłówków i licencji dają kod 1", async () => {
    const root = tree();
    put(root, "terminal/index.ts", "export const tools = [" + '{ name: "Jobs", description: "Opis.", sideEffects: "exec", inputSchema: { type: "object", properties: {} } }' + "];\n");
    put(root, "web/index.ts", HEADER + "export const tools = {};\n");
    put(root, "git/index.ts", HEADER + "export const tools = [;\n");
    expect(await main(["--root", root])).toBe(1);
    const report = String(errors.mock.calls[0]?.[0]);
    expect(report).toContain("names: Jobs: nazwa nie może zawierać słowa Job");
    expect(report).toContain("names: web/index.ts: eksport tools nie jest tablicą definicji");
    expect(report).toContain("names: git/index.ts: nie udało się wczytać");
    expect(report).toContain("headers: terminal/index.ts: plik nie zaczyna się wymaganym nagłówkiem");
    expect(report).toContain("licenses: terminal: brak pliku LICENSE dla narzędzi Jobs");
    expect(report).toContain("licenses: terminal: brak manifestu PROGRAM.md");
    expect(await main(["headers", "--root", root])).toBe(1);
    expect(String(errors.mock.calls[1]?.[0])).not.toContain("names:");
  });

  test("zapis licencji z wiersza poleceń i błędne użycie", async () => {
    const root = tree();
    rmSync(join(root, "files/LICENSE"));
    expect(await main(["licenses", "--root", root])).toBe(1);
    expect(await main(["licenses", "--root", root, "--write-licenses"])).toBe(0);
    expect(await main(["--nieznane"])).toBe(2);
    expect(String(errors.mock.calls.at(-1)?.[0])).toStartWith("Użycie: bun native/core/scripts/check.ts");
  });

  test("komplet kontroli zwraca wyniki trzech kontroli i wykaz narzędzi", async () => {
    const report = await checkAll(tree());
    expect([report.names, report.headers, report.licenses]).toEqual([[], [], []]);
    expect(report.discovery.located).toHaveLength(2);
  });
});
