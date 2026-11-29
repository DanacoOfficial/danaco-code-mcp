// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0
import { afterAll, beforeAll, expect, test } from "bun:test";
import { existsSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { createHarness } from "../../core/testing.ts";
import type { TestHarness } from "../../core/testing.ts";
import type { ResultEvent, ToolDefinition } from "../../core/index.ts";
import { openSafety } from "../../safety/index.ts";
import { createLsp } from "../index.ts";
import { sampleProject } from "./mock-server.ts";

let harness: TestHarness;
let root: string;

const change: ToolDefinition = {
  name: "TestChange",
  description: "Narzędzie próbne zapisujące plik przez dziennik operacji.",
  sideEffects: "write",
  inputSchema: { type: "object", properties: { file_path: { type: "string", description: "Plik do zapisania. Domyślnie brak (wymagany)." }, content: { type: "string", description: "Treść pliku. Domyślnie brak (wymagany)." } }, required: ["file_path", "content"], additionalProperties: false },
  run: async (input, context) => {
    const transaction = openSafety(context).changes.begin({ summary: "zapis próbny", tool: "TestChange" });
    transaction.write(String(input["file_path"]), String(input["content"]));
    return { text: transaction.commit()?.id ?? "bez zmian" };
  },
};

beforeAll(() => {
  root = sampleProject();
  harness = createHarness([...createLsp().tools, change], { program: "lsp", env: { DANACO_TOOLS_LSP_SERVERS: "off" } });
});

afterAll(async () => {
  await harness.executor.shutdown();
  harness.cleanup();
  rmSync(root, { recursive: true, force: true });
});

async function call(tool: string, input: Record<string, unknown>): Promise<ResultEvent> {
  const receipt = harness.executor.submit(tool, input);
  expect(receipt.text.startsWith("ERR")).toBe(false);
  expect(receipt.accepted).toBe(true);
  return harness.channel.result(receipt.id ?? "");
}

function items(event: ResultEvent): Array<Record<string, unknown>> {
  return (event.data as { items: Array<Record<string, unknown>> }).items;
}

test("SearchCode zwraca symbol z rodzajem, plikiem i wierszem oraz podsumowanie w pierwszym wierszu", async () => {
  const event = await call("SearchCode", { query: "area", path: root });
  const lines = event.text.split("\n");
  expect(lines[0]).toMatch(/^symbole: 2 \(index; pliki \d+, odświeżone \d+\) w /);
  expect(event.text).toContain("function area pkg/shapes.py:19");
  expect(event.text).toContain("function test_area tests/test_shapes.py:4");
  expect(event.text).not.toContain("Danaco Agent");
  expect(event.isError).toBe(false);
});

test("SearchCode pomija node_modules i pliki chronione", async () => {
  const event = await call("SearchCode", { query: "helper", path: root, match: "exact" });
  expect(items(event).map((item) => item["path"])).toEqual([join(root, "web/app.ts")]);
});

test("SearchCode korzysta z pamięci podręcznej sesji i odświeża wyłącznie zmienione pliki", async () => {
  const first = await call("SearchCode", { query: "Service", path: root });
  expect(first.text).toContain("class Service app.ts:2");
  const cached = await call("SearchCode", { query: "Service", path: root });
  expect(cached.text).toContain("odświeżone 0");
  writeFileSync(join(root, "pkg/extra.py"), "def extra_function():\n    return 1\n");
  const refreshed = await call("SearchCode", { query: "extra_function", path: root });
  expect(refreshed.text).toContain("odświeżone 1");
  expect(refreshed.text).toContain("function extra_function");
  rmSync(join(root, "pkg/extra.py"));
  const removed = await call("SearchCode", { query: "extra_function", path: root });
  expect(removed.text).toMatch(/^symbole: 0 /);
  const cacheDirectory = join(harness.sessionDir, "native", "lsp", "index");
  expect(existsSync(cacheDirectory)).toBe(true);
});

test("SearchCode obsługuje tryby dopasowania i filtry", async () => {
  expect((await call("SearchCode", { query: "Sha", path: root, match: "prefix" })).text).toContain("class Shape shapes.py:5");
  expect((await call("SearchCode", { query: "shape", path: root, match: "exact" })).text).toContain("class Shape");
  expect((await call("SearchCode", { query: "^Sql", path: root, match: "regex" })).text).toContain("class SqlRepo");
  expect((await call("SearchCode", { query: "getUsNa", path: root, match: "fuzzy" })).text).toContain("function getUserName");
  expect((await call("SearchCode", { query: "gun", path: root, match: "fuzzy" })).text).toContain("getUserName");
  expect((await call("SearchCode", { query: "e", path: root, kind: "interface" })).text).toContain("interface Repo app.ts:9");
  expect((await call("SearchCode", { query: "MAX", path: root, kind: "const" })).text).toContain("constant MAX_ITEMS");
  const methods = await call("SearchCode", { query: "describe", path: root, kind: "method" });
  expect(methods.text).toContain("method describe shapes.py:10 [Shape]");
  expect(methods.text).toContain("[Circle]");
  expect(items(await call("SearchCode", { query: "a", path: root, glob: "*.go" })).every((item) => String(item["path"]).endsWith(".go"))).toBe(true);
  expect(items(await call("SearchCode", { query: "a", path: root, language: "python" })).every((item) => String(item["path"]).endsWith(".py"))).toBe(true);
  expect((await call("SearchCode", { query: "area", path: root, exclude_tests: true })).text).not.toContain("test_area");
  const exported = await call("SearchCode", { query: "e", path: root, exported_only: true, limit: 200 });
  const names = items(exported).map((item) => item["name"]);
  expect(names).toContain("helper");
  expect(names).not.toContain("getUserName");
  expect(names).not.toContain("_private");
  expect(names).not.toContain("hidden");
  expect(names).toContain("Len");
});

test("SearchCode dodaje sygnaturę, liczbę odwołań i obsługuje kilka nazw naraz", async () => {
  const event = await call("SearchCode", { queries: ["helper", "area"], path: root, match: "exact", with_signature: true, with_references: true });
  expect(event.text).toContain("helper: 1");
  expect(event.text).toContain("area: 1");
  expect(event.text).toContain("export function helper(value: number): number");
  expect(event.text).toMatch(/function area pkg\/shapes\.py:19 odwołań 6/);
  expect(event.text).toMatch(/function helper web\/app\.ts:20 odwołań 2/);
});

test("SearchCode przeszukuje pojedynczy plik, zwraca json i wybrane pola", async () => {
  const single = await call("SearchCode", { query: "Point", path: join(root, "web/point.go") });
  expect(single.text).toMatch(/^symbole: 1 \(outline\)/);
  expect(single.text).toContain("struct Point point.go:3");
  const json = JSON.parse((await call("SearchCode", { query: "Circle", path: root, format: "json", fields: ["name", "line"] })).text) as { items: unknown[] };
  expect(json.items).toEqual([{ name: "Circle", line: 14 }]);
  const picked = await call("SearchCode", { query: "Circle", path: root, fields: ["path", "line", "missing"] });
  expect(picked.text.split("\n")[1]).toBe("shapes.py 14");
  const quiet = await call("SearchCode", { query: "Circle", path: root, verbosity: "quiet" });
  expect(quiet.text.split("\n")[1]).toBe("Circle shapes.py:14");
});

test("SearchCode zgłasza błędy argumentów", async () => {
  expect((await call("SearchCode", { path: root })).text).toMatch(/^ERR invalid_argument: Wymagany parametr query/);
  expect((await call("SearchCode", { query: "a", path: root, kind: "widget" })).text).toMatch(/^ERR invalid_argument: kind/);
  expect((await call("SearchCode", { query: "(", path: root, match: "regex" })).text).toMatch(/^ERR invalid_argument: query: błędne wyrażenie/);
  expect((await call("SearchCode", { query: "a", path: join(root, ".env") })).text).toMatch(/^ERR protected_path/);
});

test("SearchCode ucina długi wynik do limitu rdzenia i podaje plik pełnego wyniku", async () => {
  const event = await call("SearchCode", { query: "e", path: root, with_signature: true, limit: 200, max_chars: 300 });
  expect(event.text.split("\n")[0]).toMatch(/^symbole: \d+/);
  expect(event.text).toMatch(/\[pominięto \d+ zn\.; pełny wynik: \//);
  expect(readFileSync(event.resultPath, "utf8")).toContain("useAll");
  expect(event.resultPath.startsWith(harness.sessionDir)).toBe(true);
});

test("Lsp definition znajduje definicję po nazwie symbolu i po pozycji", async () => {
  const bySymbol = await call("Lsp", { operation: "definition", symbol: "helper", root });
  expect(bySymbol.text.split("\n")[0]).toBe("definicje: 1 (index) w " + root);
  expect(bySymbol.text).toContain("web/app.ts:20:17 export function helper(value: number): number");
  const byPosition = await call("Lsp", { operation: "definition", file: join(root, "pkg/use.py"), line: 5, column: 13 });
  expect(byPosition.text).toContain("pkg/shapes.py:19:5 def area(shape)");
  const firstWord = await call("Lsp", { operation: "definition", file: join(root, "pkg/use.py"), line: 4 });
  expect(firstWord.text).toMatch(/^definicje: 0/);
  const qualified = await call("Lsp", { operation: "definition", symbol: "Circle.describe", file: join(root, "pkg/shapes.py"), verbosity: "quiet" });
  expect(qualified.text).toContain("pkg/shapes.py:10");
});

test("Lsp zgłasza symbol niejednoznaczny, nieznany, brak celu i nieobsługiwany język", async () => {
  expect((await call("Lsp", { operation: "definition", symbol: "describe", root })).text).toMatch(/^ERR symbol_ambiguous: Symbol describe ma 2 definicje: method Shape\.describe pkg\/shapes\.py:10; method Circle\.describe/);
  expect((await call("Lsp", { operation: "definition", symbol: "nope", root })).text).toMatch(/^ERR symbol_not_found/);
  expect((await call("Lsp", { operation: "hover" })).text).toMatch(/^ERR invalid_argument: Operacja wymaga parametru file albo symbol/);
  expect((await call("Lsp", { operation: "definition", file: join(root, "README.md") })).text).toMatch(/^ERR unsupported_language/);
  expect((await call("Lsp", { operation: "definition", file: join(root, "pkg/use.py"), line: 99 })).text).toMatch(/^ERR invalid_argument: line/);
  expect((await call("Lsp", { operation: "definition", file: join(root, "pkg/use.py"), root: join(root, "pkg/use.py") })).text).toMatch(/^ERR invalid_argument: root/);
  expect((await call("Lsp", { operation: "document_symbols", file: join(root, "README.md") })).text).toMatch(/^ERR unsupported_language/);
  expect((await call("Lsp", { operation: "definition", file: join(root, "missing.py") })).text).toMatch(/^ERR unreadable/);
  const rejected = harness.executor.submit("Lsp", { operation: "definition", query: "x" });
  expect(rejected.accepted).toBe(false);
});

test("Lsp references grupuje odwołania według pliku z podziałem na role", async () => {
  const event = await call("Lsp", { operation: "references", symbol: "area", root });
  expect(event.text.split("\n")[0]).toBe("odwołania do area: 7 w 3 plikach; definicja 1, import 2, użycie 3, test 1 (text) w " + root);
  expect(event.text).toContain("pkg/shapes.py [2]\n  19 [def] def area(shape):");
  expect(event.text).toContain("pkg/use.py [3]\n  1 [imp] from shapes import area, Shape");
  expect(event.text).toContain("  5 [test] assert area(None) == 3");
  expect(event.text).not.toContain("komentarz");
  const noDeclaration = await call("Lsp", { operation: "references", symbol: "area", root, include_declaration: false, verbosity: "quiet" });
  expect(noDeclaration.text.split("\n")[0]).toContain("odwołania do area: 6 ");
  expect(noDeclaration.text).toContain("pkg/use.py [3] 1,5,6");
  const limited = await call("Lsp", { operation: "references", symbol: "area", root, limit: 2 });
  expect(limited.text).toContain("… +5");
});

test("Lsp hover podaje sygnaturę i pierwsze zdanie dokumentacji", async () => {
  const python = await call("Lsp", { operation: "hover", symbol: "Shape", file: join(root, "pkg/shapes.py") });
  expect(python.text).toBe("class class Shape — pkg/shapes.py:5 (index)\nFigura bazowa.");
  const typescript = await call("Lsp", { operation: "hover", symbol: "helper", root });
  expect(typescript.text).toContain("Pomaga liczyć.");
  const nothing = await call("Lsp", { operation: "hover", file: join(root, "pkg/use.py"), line: 3 });
  expect(nothing.text).toBe("brak informacji o pozycji (index)");
});

test("Lsp document_symbols i workspace_symbols działają na analizie lokalnej", async () => {
  const document = await call("Lsp", { operation: "document_symbols", file: join(root, "web/app.ts") });
  expect(document.text.split("\n")[0]).toBe("symbole: 11 (outline) w web/app.ts");
  expect(document.text).toContain("2-7 class Service");
  expect(document.text).toContain("4-6 method Service.run");
  const quiet = await call("Lsp", { operation: "document_symbols", file: join(root, "web/app.ts"), verbosity: "quiet", limit: 3 });
  expect(quiet.text).toContain("2 class Service");
  expect(quiet.text).toContain("… +8");
  const workspace = await call("Lsp", { operation: "workspace_symbols", query: "Repo", root });
  expect(workspace.text).toContain("interface Repo web/app.ts:9");
  expect(workspace.text).toContain("class SqlRepo web/app.ts:13");
  const fromFile = await call("Lsp", { operation: "workspace_symbols", query: "Circle", file: join(root, "pkg/shapes.py"), verbosity: "quiet", limit: 1 });
  expect(fromFile.text).toContain("Circle pkg/shapes.py:14");
});

test("Lsp diagnostics sprawdza wiele plików i sortuje według wagi", async () => {
  const event = await call("Lsp", { operation: "diagnostics", file: join(root, "bad.json"), files: [join(root, "broken.py"), join(root, "pkg/shapes.py")], root });
  expect(event.text.split("\n")[0]).toBe("diagnostyka: błędy 2 w 3 plikach (syntax) w " + root);
  expect(event.text).toMatch(/E bad\.json:\d+:\d+ /);
  expect(event.text).toMatch(/E broken\.py:1:\d+ /);
  const quiet = await call("Lsp", { operation: "diagnostics", files: [join(root, "bad.json")], verbosity: "quiet" });
  expect(quiet.text.split("\n")[1]).toBe("bad.json E1");
  const clean = await call("Lsp", { operation: "diagnostics", file: join(root, "pkg/shapes.py"), severity: "error" });
  expect(clean.text).toContain("diagnostyka: brak problemów w 1 plikach (syntax)");
  expect((await call("Lsp", { operation: "diagnostics" })).text).toMatch(/^ERR invalid_argument: Operacja diagnostics wymaga/);
  expect((await call("Lsp", { operation: "diagnostics", changed: true })).text).toBe("diagnostyka: brak plików zmienionych w sesji");
});

test("Lsp diagnostics z changed=true sprawdza pliki zmienione w sesji", async () => {
  expect((await call("TestChange", { file_path: join(root, "pkg/changed.py"), content: "def changed(:\n" })).text).toMatch(/^op-/);
  expect((await call("TestChange", { file_path: join(root, "settings.json"), content: "{\"ok\": true}\n" })).text).toMatch(/^op-/);
  const event = await call("Lsp", { operation: "diagnostics", changed: true, root });
  expect(event.text.split("\n")[0]).toBe("diagnostyka: błędy 1 w 2 plikach (syntax) w " + root);
  expect(event.text).toMatch(/E pkg\/changed\.py:1:\d+ /);
  rmSync(join(root, "pkg/changed.py"));
  rmSync(join(root, "settings.json"));
});

test("Lsp rename pokazuje plan zmian, kolizję nazw i pozostałe odwołania bez zapisu", async () => {
  const before = readFileSync(join(root, "pkg/shapes.py"), "utf8");
  const event = await call("Lsp", { operation: "rename", symbol: "area", root, new_name: "surface" });
  expect(event.text.split("\n")[0]).toBe("zmiana nazwy area → surface: 7 zmian w 3 plikach (text) w " + root + "; podgląd, niczego nie zapisano");
  expect(event.text).toContain("pkg/shapes.py [2] 19,25");
  expect(event.text).toContain("Kontrola kompletności: pozostałe odwołania do „area”: 2");
  expect(event.text).toContain("  kod: pkg/shapes.py:20 [komentarz] # komentarz o area\n  dokumentacja: README.md:3 Funkcja area liczy pole.");
  expect(readFileSync(join(root, "pkg/shapes.py"), "utf8")).toBe(before);
  const plan = event.data as { files: Array<{ path: string; edits: Array<{ line: number; column: number; end_column: number; new_text: string }> }> };
  expect(plan.files[0]?.edits[0]).toEqual({ line: 19, column: 5, end_line: 19, end_column: 9, new_text: "surface" } as never);
  const conflict = await call("Lsp", { operation: "rename", symbol: "helper", root, new_name: "useAll", verbosity: "quiet" });
  expect(conflict.text).toContain("UWAGA: nazwa useAll już istnieje: function useAll web/app.ts:30");
  expect(conflict.text).toContain("Kontrola kompletności: brak pozostałych odwołań");
  expect((await call("Lsp", { operation: "rename", symbol: "helper", root, new_name: "1x" })).text).toMatch(/^ERR invalid_argument: new_name/);
  expect((await call("Lsp", { operation: "rename", symbol: "helper", root, new_name: "helper" })).text).toMatch(/taka sama/);
  expect((await call("Lsp", { operation: "rename", file: join(root, "pkg/use.py"), line: 3, new_name: "x" })).text).toMatch(/^ERR symbol_not_found/);
});

test("Lsp implementations, call_hierarchy, type_definition, code_actions i servers bez serwera języka", async () => {
  const implementationsEvent = await call("Lsp", { operation: "implementations", symbol: "Repo", root });
  expect(implementationsEvent.text).toContain("implementacje: 1 (index)");
  expect(implementationsEvent.text).toContain("web/app.ts:13:14 export class SqlRepo implements Repo");
  const derived = await call("Lsp", { operation: "implementations", symbol: "Shape", root });
  expect(derived.text).toContain("pkg/shapes.py:14:7 class Circle(Shape)");
  const calls = await call("Lsp", { operation: "call_hierarchy", symbol: "helper", root });
  expect(calls.text.split("\n")[0]).toBe("wywołania helper: 2; wołający 2, wołani 0 (text) w " + root);
  expect(calls.text).toContain("← method Service run web/app.ts:4");
  expect(calls.text).toContain("← function useAll web/app.ts:30");
  const outgoing = await call("Lsp", { operation: "call_hierarchy", symbol: "useAll", root, direction: "outgoing", verbosity: "quiet" });
  expect(outgoing.text).toContain("→ getUserName");
  expect(outgoing.text).toContain("→ helper");
  const incoming = await call("Lsp", { operation: "call_hierarchy", symbol: "area", root, direction: "incoming" });
  expect(incoming.text).toContain("← function main pkg/use.py:4 ×2");
  expect((await call("Lsp", { operation: "type_definition", symbol: "helper", root })).text).toMatch(/^ERR unavailable: Operacja type_definition wymaga serwera języka typescript/);
  expect((await call("Lsp", { operation: "code_actions", symbol: "helper", root })).text).toMatch(/^ERR unavailable: Operacja code_actions/);
  const servers = await call("Lsp", { operation: "servers" });
  expect(servers.text.split("\n")[0]).toBe("serwery języka: aktywne 0 (limit 4, wygaszenie po 600 s bezczynności)");
  expect(servers.text).toContain("dostępne: python —; typescript —");
});

test("Lsp zwraca json z wybranymi polami", async () => {
  const event = await call("Lsp", { operation: "definition", symbol: "helper", root, format: "json", fields: ["line"] });
  expect(JSON.parse(event.text)).toEqual({ analysis: "index", root, count: 1, items: [{ line: 20 }] });
});
