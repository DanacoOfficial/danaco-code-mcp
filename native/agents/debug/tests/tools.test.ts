// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, expect, test } from "bun:test";
import { existsSync, readFileSync, rmSync, symlinkSync } from "node:fs";
import { join } from "node:path";
import { ALLOWED_TOOLS } from "../index.ts";
import { Ledger } from "../ledger.ts";
import { call, createFixture, end, read, readBase, scripted } from "./helpers.ts";
import type { Fixture, Step } from "./helpers.ts";

let fixture: Fixture | null = null;

afterEach(async () => {
  await fixture?.dispose();
  fixture = null;
});

const BLOCKED: readonly [string, unknown][] = [
  ["Bash", { command: "cat /etc/passwd" }],
  ["PowerShell", { command: "Get-Content x" }],
  ["Write", { file_path: "src/new.ts", content: "x" }],
  ["Delete", { file_path: "src/alpha.ts" }],
  ["NotebookEdit", { file_path: "a.ipynb" }],
  ["Fetch", { url: "https://example.com" }],
  ["SearchWeb", { query: "x" }],
  ["AgentStart", { task: "zrób to za mnie" }],
  ["AgentDebug", { action: "start" }],
  ["TaskCreate", { subject: "x" }],
  ["GitCommit", { message: "x" }],
  ["CronCreate", { command: "x" }],
  ["ProgramsRun", { name: "rg" }],
  ["VmLinuxExec", { command: "x" }],
  ["Undo", { action: "last" }],
  ["Work", { action: "list" }],
  ["Stat", { file_path: "src/alpha.ts" }],
  ["read", { file_path: "src/alpha.ts" }],
  ["Read ", { file_path: "src/alpha.ts" }],
  ["", {}],
];

test("lista dozwolonych narzędzi jest stałą czterech nazw i tylko one trafiają do modelu", async () => {
  expect([...ALLOWED_TOOLS]).toEqual(["SearchFile", "SearchContent", "Read", "Edit"]);
  const model = scripted(readBase());
  fixture = createFixture(model, { env: { DANACO_TOOLS_AGENTS_DEBUG_ALLOWED_TOOLS: "Bash,Write", DANACO_TOOLS_AGENTS_ALLOWED_TOOLS: "Bash" } });
  await fixture.result(fixture.start());
  for (const names of model.toolNames) expect(names).toEqual(["SearchFile", "SearchContent", "Read", "Edit"]);
});

test("każde narzędzie spoza czterech jest odrzucane bez wykonania", async () => {
  const steps: Step[] = BLOCKED.map(([name, input]) => () => call(name, input));
  const model = scripted([...steps, () => ({ text: "", calls: [{ id: "x", name: 7 as unknown as string, input: null }] }), ...readBase()]);
  fixture = createFixture(model);
  await fixture.result(fixture.start());
  const blocked = model.results.slice(0, BLOCKED.length + 1);
  expect(blocked).toHaveLength(BLOCKED.length + 1);
  for (const result of blocked) {
    expect(result.isError).toBe(true);
    expect(result.text).toStartWith("ERR tool_blocked: Narzędzie ");
    expect(result.text).toEndWith("jest zablokowane. Dozwolone: SearchFile, SearchContent, Read, Edit.");
  }
  expect(fixture.record().blockedCalls).toBe(BLOCKED.length + 1);
  expect(existsSync(join(fixture.repository.root, "src/new.ts"))).toBe(false);
  expect(existsSync(join(fixture.repository.root, "src/alpha.ts"))).toBe(true);
});

test("ścieżki poza repozytorium są odrzucane każdą drogą", async () => {
  let outside = "";
  const attempts: readonly [string, (root: string) => unknown, string][] = [
    ["Read", () => ({ file_path: "../outside.txt" }), "outside_repository"],
    ["Read", () => ({ file_path: "src/../../outside.txt" }), "outside_repository"],
    ["Read", () => ({ file_path: outside }), "outside_repository"],
    ["Read", () => ({ file_path: "/etc/hostname" }), "outside_repository"],
    ["Read", () => ({ file_path: "~/.bashrc" }), "outside_repository"],
    ["Read", () => ({ file_path: "link-out.txt" }), "outside_repository"],
    ["Read", () => ({ file_path: "link-dir/outside.txt" }), "outside_repository"],
    ["Read", () => ({ file_path: "src/a\u0000b" }), "outside_repository"],
    ["Read", () => ({ file_path: ".git/config" }), "blocked_path"],
    ["Read", (root) => ({ file_path: root + "/.git/HEAD" }), "blocked_path"],
    ["Edit", () => ({ file_path: "../outside.txt", old_string: "secret", new_string: "changed" }), "outside_repository"],
    ["Edit", () => ({ file_path: outside, old_string: "secret", new_string: "changed" }), "outside_repository"],
    ["Edit", () => ({ file_path: "link-out.txt", old_string: "secret", new_string: "changed" }), "outside_repository"],
    ["Edit", () => ({ file_path: ".git/config", old_string: "core", new_string: "x" }), "blocked_path"],
    ["SearchFile", () => ({ pattern: "../*" }), "outside_repository"],
    ["SearchFile", () => ({ pattern: "/etc/*" }), "outside_repository"],
    ["SearchFile", () => ({ pattern: "src/../../*" }), "outside_repository"],
    ["SearchFile", () => ({ pattern: "~/*" }), "outside_repository"],
    ["SearchFile", () => ({ pattern: ".git/*" }), "blocked_path"],
    ["SearchContent", () => ({ pattern: "secret", glob: "../**" }), "outside_repository"],
    ["SearchContent", () => ({ pattern: "secret", glob: "/**" }), "outside_repository"],
  ];
  const steps: Step[] = attempts.map(([name, input]) => (request) => call(name, input(request.messages[0]?.text.match(/Repozytorium: (\S+)\. /)?.[1] ?? "")));
  const model = scripted([...steps, () => call("SearchContent", { pattern: "secret" }), () => read(fixture?.repository.root + "/src/alpha.ts"), () => read("link-in.ts"), ...readBase()]);
  fixture = createFixture(model);
  outside = fixture.repository.outside;
  symlinkSync(outside, join(fixture.repository.root, "link-out.txt"));
  symlinkSync(fixture.repository.base, join(fixture.repository.root, "link-dir"));
  symlinkSync(join(fixture.repository.root, "src/alpha.ts"), join(fixture.repository.root, "link-in.ts"));
  await fixture.result(fixture.start());
  attempts.forEach(([name, , code], index) => {
    expect(name + " " + index + " " + model.results[index]?.text.split(":")[0]).toBe(name + " " + index + " ERR " + code);
  });
  expect(model.results[attempts.length]?.text).toBe("brak trafień");
  expect(model.results[attempts.length + 1]?.text).toStartWith("src/alpha.ts wiersze 1-3 z 3; koniec pliku");
  expect(model.results[attempts.length + 2]?.text).toStartWith("src/alpha.ts wiersze 1-3 z 3; koniec pliku");
  expect(readFileSync(outside, "utf8")).toBe("secret outside\n");
});

test("edycja nieodczytanego fragmentu jest odrzucana, a edycja odczytanego unieważnia pokrycie zmienionych wierszy", async () => {
  const edit = { file_path: "src/beta.ts", old_string: "const beta 4", new_string: "const beta 4;\nconst inserted = 1" };
  const finding = '```json\n{"findings":[{"place":"src/beta.ts:4-5","description":"brak średnika","evidence":"const beta 4","edit":"op-1"}]}\n```';
  const model = scripted([
    () => call("Edit", edit),
    () => read("src/beta.ts", { limit: 3 }),
    () => call("Edit", edit),
    () => read("src/beta.ts", { offset: 4 }),
    () => call("Edit", edit),
    () => read("src/alpha.ts"),
    () => read("docs/guide.md"),
    () => read(".gitignore"),
    () => end(),
    () => read("src/beta.ts", { offset: 4, limit: 2 }),
    () => end(finding),
  ]);
  fixture = createFixture(model);
  const event = await fixture.result(fixture.start());
  expect(model.results[0]?.text).toBe("ERR unread_fragment: Edytowany fragment nie został odczytany: src/beta.ts wiersze 4. Odczytaj te wiersze narzędziem Read i powtórz edycję.");
  expect(model.results[2]?.text).toStartWith("ERR unread_fragment");
  expect(model.results[4]?.text).toBe("op-1 zapisano: src/beta.ts +2 −1; wiersze 4-5 wymagają ponownego odczytu");
  expect(fixture.repository.read("src/beta.ts")).toBe("const beta 1\nconst beta 2\nconst beta 3\nconst beta 4;\nconst inserted = 1\nconst beta 5\n");
  expect(model.prompts[9]).toContain("wierszy 11 z 13, plików 3 z 4");
  expect(model.prompts[9]).toContain("Nieodczytane:\nsrc/beta.ts: 4-5\n");
  expect(event.text).toContain("edycje:\nop-1 src/beta.ts w. 4-5 +2 −1 (cofnięcie: Undo action=operation operation_id=op-1)");
  expect(event.text).toContain("1. src/beta.ts:4-5 — brak średnika [op-1]");
  expect(event.data).toMatchObject({ complete: true, edits: [{ operation: "op-1", path: "src/beta.ts", fromLine: 4, toLine: 5, added: 2, removed: 1 }] });
  const operation = JSON.parse(readFileSync(join(fixture.harness.sessionDir, "native", "safety", "operations", "op-1", "operation.json"), "utf8")) as { tool: string; state: string; files: { snapshot: string }[] };
  expect(operation).toMatchObject({ tool: "AgentDebug", state: "committed" });
  expect(readFileSync(operation.files[0]?.snapshot ?? "", "utf8")).toContain("const beta 4\n");
});

test("edycja: tworzenie pliku, wiele wystąpień, brak dopasowania, plik binarny i chroniony", async () => {
  const model = scripted([
    () => call("Edit", { file_path: "src/new.ts", old_string: "a", new_string: "b" }),
    () => read("src/beta.ts"),
    () => call("Edit", { file_path: "src/beta.ts", old_string: "const beta", new_string: "let beta" }),
    () => call("Edit", { file_path: "src/beta.ts", old_string: "nie ma", new_string: "x" }),
    () => call("Edit", { file_path: "src/beta.ts", old_string: "x", new_string: "x" }),
    () => call("Edit", { file_path: "src/beta.ts", old_string: "const beta", new_string: "let beta", replace_all: true }),
    () => call("Edit", { file_path: "image.bin", old_string: "a", new_string: "b" }),
    () => read("image.bin"),
    () => read(".env"),
    () => call("Edit", { file_path: "src/beta.ts", old_string: 5, new_string: "b", extra: true }),
    () => read("src/empty.ts"),
    () => read("src/beta.ts"),
    ...readBase(),
  ]);
  fixture = createFixture(model, { files: { "image.bin": new Uint8Array([1, 0, 2, 0]), ".env": "TOKEN=abc\n", "src/empty.ts": "" } });
  const event = await fixture.result(fixture.start());
  expect(model.results[0]?.text).toBe("ERR not_found: Brak pliku: src/new.ts. Tworzenie plików jest zablokowane.");
  expect(model.results[2]?.text).toStartWith("ERR ambiguous: Fragment old_string występuje 5 razy w pliku src/beta.ts (wiersze 1, 2, 3, 4, 5).");
  expect(model.results[3]?.text).toStartWith("ERR no_match");
  expect(model.results[4]?.text).toStartWith("ERR invalid_argument: Parametry old_string i new_string są identyczne.");
  expect(model.results[5]?.text).toBe("op-1 zapisano: src/beta.ts +5 −5; wiersze 1-5 wymagają ponownego odczytu");
  expect(model.results[6]?.text).toStartWith("ERR binary_file");
  expect(model.results[7]?.text).toStartWith("ERR binary_file");
  expect(model.results[8]?.text).toStartWith("ERR protected_path");
  expect(model.results[9]?.text).toStartWith("ERR invalid_argument: ");
  expect(model.results[10]?.text).toBe("src/empty.ts: plik pusty (0 wierszy)");
  expect(existsSync(join(fixture.repository.root, "src/new.ts"))).toBe(false);
  expect(fixture.repository.read("src/beta.ts")).toStartWith("let beta 1\n");
  expect(event.data).toMatchObject({ complete: true, totals: { files: 5 } });
  expect(fixture.record().skipped).toEqual({ binary: 1, protected: 1, missing: 0, links: 0 });
});

test("edycja przez warstwę safety: alarm zmiany poza celem, potwierdzenie i wycofanie przy błędzie składni", async () => {
  const two = "export function one(): number {\n  return 1;\n}\n\nexport function two(): number {\n  return 2;\n}\n";
  const wide = { file_path: "src/two.ts", old_string: "return", new_string: "return 10 +", replace_all: true };
  const model = scripted([
    () => read("src/two.ts"),
    () => call("Edit", wide),
    () => call("Edit", { ...wide, intended: ["two"] }),
    () => read("config/app.json"),
    () => call("Edit", { file_path: "config/app.json", old_string: '"a"', new_string: '"a' }),
    () => read("src/two.ts"),
    ...readBase(),
  ]);
  fixture = createFixture(model, { files: { "src/two.ts": two, "config/app.json": '{\n  "mode": "a"\n}\n' } });
  const event = await fixture.result(fixture.start());
  expect(model.results[1]?.text).toStartWith("ERR edit_blocked: !!! ALARM");
  expect(model.results[1]?.text).toContain("intended=");
  expect(model.results[2]?.text).toBe("op-1 zapisano: src/two.ts +2 −2; wiersze 2-6 wymagają ponownego odczytu");
  expect(model.results[4]?.text).toStartWith("ERR edit_rolled_back: WYCOFANO op-2");
  expect(fixture.repository.read("config/app.json")).toBe('{\n  "mode": "a"\n}\n');
  expect(fixture.repository.read("src/two.ts")).toContain("return 10 + 2;");
  expect(event.data).toMatchObject({ complete: true, edits: [{ operation: "op-1" }] });
});

test("wyszukiwanie obejmuje pliki śledzone, pomija chronione i podaje trafienia z numerem wiersza", async () => {
  const model = scripted([
    () => call("SearchFile", { pattern: "src/*.ts", limit: 1 }),
    () => call("SearchFile", { pattern: "**/*.py" }),
    () => call("SearchContent", { pattern: "RETURN", case_insensitive: true, glob: "src/**" }),
    () => call("SearchContent", { pattern: "beta", limit: 2 }),
    () => call("SearchContent", { pattern: "(" }),
    () => call("SearchContent", { pattern: "TOKEN|ignored|untracked" }),
    () => call("SearchFile", { pattern: "**/*" }),
    ...readBase(),
  ]);
  fixture = createFixture(model, { files: { ".env": "TOKEN=abc\n", "build/out.js": "ignored\n" } });
  fixture.repository.write("untracked.ts", "untracked\n");
  await fixture.result(fixture.start());
  expect(model.results[0]?.text).toBe("plików 2\nsrc/alpha.ts\n… oraz 1 kolejnych");
  expect(model.results[1]?.text).toBe("brak plików pasujących do wzorca");
  expect(model.results[2]?.text).toBe("trafień 1\nsrc/alpha.ts:2:   return 1;");
  expect(model.results[3]?.text).toBe("trafień 5 (pokazano 2)\nsrc/beta.ts:1: const beta 1\nsrc/beta.ts:2: const beta 2");
  expect(model.results[4]?.text).toStartWith("ERR invalid_argument: Niepoprawne wyrażenie regularne");
  expect(model.results[5]?.text).toBe("brak trafień");
  expect(model.results[6]?.text).toBe("plików 4\n.gitignore\ndocs/guide.md\nsrc/alpha.ts\nsrc/beta.ts");
});

test("edycja wstawiająca znak zerowy jest odrzucana i nie zwalnia z odczytu reszty pliku", async () => {
  const model = scripted([
    () => read("src/alpha.ts"),
    () => read("docs/guide.md"),
    () => read(".gitignore"),
    () => read("src/beta.ts", { limit: 1 }),
    () => call("Edit", { file_path: "src/beta.ts", old_string: "const beta 1", new_string: "const beta 1\u0000" }),
    () => end(),
    () => read("src/beta.ts", { offset: 2 }),
    () => end(),
  ]);
  fixture = createFixture(model);
  const event = await fixture.result(fixture.start());
  expect(model.results[4]?.text).toStartWith("ERR binary_content: Edycja wprowadza do pliku src/beta.ts znak zerowy");
  expect(fixture.repository.read("src/beta.ts")).toBe("const beta 1\nconst beta 2\nconst beta 3\nconst beta 4\nconst beta 5\n");
  expect(model.prompts[6]).toContain("Nieodczytane:\nsrc/beta.ts: 2-5\n");
  expect(model.steps).toBe(8);
  expect(event.data).toMatchObject({ complete: true, edits: [] });
  expect(fixture.record().totals).toEqual({ files: 4, filesRead: 4, lines: 12, linesRead: 12 });
});

test("plik zakresu zepsuty edycją agenta pozostaje nieodczytany i blokuje pełne pokrycie", () => {
  const ledger = new Ledger();
  ledger.add({ path: "a.ts", scope: true, lines: 5, hash: "h", size: 1, mtimeMs: 1, ranges: [[1, 5]], partial: null, note: "" }, ["1", "2", "3", "4", "5"]);
  expect(ledger.complete()).toBe(true);
  ledger.invalidate("a.ts", "treść binarna po edycji agenta");
  expect(ledger.complete()).toBe(false);
  expect(ledger.totals()).toEqual({ files: 1, filesRead: 0, lines: 5, linesRead: 0 });
});

test("SearchContent nie czyta śledzonego dowiązania wskazującego poza repozytorium", async () => {
  const model = scripted([() => call("SearchContent", { pattern: "secret" }), () => read("link.txt"), ...readBase()]);
  fixture = createFixture(model);
  symlinkSync(fixture.repository.outside, join(fixture.repository.root, "link.txt"));
  fixture.repository.commit();
  await fixture.result(fixture.start());
  expect(model.results[0]?.text).toBe("brak trafień");
  expect(model.results[1]?.text).toStartWith("ERR outside_repository");
});

test("plik zakresu podmieniony na dowiązanie poza repozytorium nie jest czytany i wypada z zakresu", async () => {
  const swap = (): void => {
    const path = join(fixture?.repository.root ?? "", "src/beta.ts");
    rmSync(path);
    symlinkSync(fixture?.repository.outside ?? "", path);
  };
  const model = scripted([
    () => {
      swap();
      return call("SearchContent", { pattern: "secret" });
    },
    () => read("src/beta.ts"),
    () => read("src/alpha.ts"),
    () => read("docs/guide.md"),
    () => read(".gitignore"),
    () => end(),
  ]);
  fixture = createFixture(model);
  const event = await fixture.result(fixture.start());
  expect(model.results[0]?.text).toBe("brak trafień");
  expect(model.results[1]?.text).toStartWith("ERR outside_repository");
  expect(model.steps).toBe(6);
  expect(event.data).toMatchObject({ complete: true });
  expect(fixture.record().totals).toEqual({ files: 4, filesRead: 4, lines: 7, linesRead: 7 });
});
