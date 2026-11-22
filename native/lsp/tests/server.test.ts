// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0
import { afterEach, beforeEach, expect, test } from "bun:test";
import { rmSync } from "node:fs";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { createHarness } from "../../core/testing.ts";
import type { TestHarness } from "../../core/testing.ts";
import type { ResultEvent } from "../../core/index.ts";
import { createLsp } from "../index.ts";
import type { LspProgram } from "../index.ts";
import { MockServer, sampleProject } from "./mock-server.ts";

let harness: TestHarness;
let server: MockServer;
let program: LspProgram;
let root: string;

function uri(name: string): string {
  return pathToFileURL(join(root, name)).href;
}

function range(line: number, character: number, endCharacter = character + 4): { start: { line: number; character: number }; end: { line: number; character: number } } {
  return { start: { line, character }, end: { line, character: endCharacter } };
}

function start(env: Record<string, string> = {}): void {
  server = new MockServer();
  program = createLsp({ launcher: server.launcher, which: (command) => "/mock/" + command });
  harness = createHarness(program.tools, { program: "lsp", env });
}

beforeEach(() => {
  root = sampleProject();
  start();
});

afterEach(async () => {
  program.runtime.shutdown();
  await harness.executor.shutdown();
  harness.cleanup();
  rmSync(root, { recursive: true, force: true });
});

async function call(tool: string, input: Record<string, unknown>): Promise<ResultEvent> {
  const receipt = harness.executor.submit(tool, input);
  expect(receipt.accepted).toBe(true);
  return harness.channel.result(receipt.id ?? "");
}

test("definition korzysta z serwera języka, a pula utrzymuje go między wywołaniami", async () => {
  server.handlers["textDocument/definition"] = () => [{ targetUri: uri("pkg/shapes.py"), targetSelectionRange: range(18, 4), targetRange: range(18, 0) }, { uri: uri(".env"), range: range(0, 0) }];
  const first = await call("Lsp", { operation: "definition", file: join(root, "pkg/use.py"), line: 5, column: 13 });
  expect(first.text).toBe("definicje: 1 (pyright-langserver) w " + root + "\npkg/shapes.py:19:5 def area(shape):");
  const second = await call("Lsp", { operation: "definition", file: join(root, "pkg/use.py"), line: 6, column: 14 });
  expect(second.text).toContain("pyright-langserver");
  expect(server.launches).toBe(1);
  expect(server.methods().filter((method) => method === "textDocument/didOpen")).toHaveLength(1);
  const request = server.received.find((message) => message.method === "textDocument/definition");
  expect(request?.params).toEqual({ textDocument: { uri: uri("pkg/use.py") }, position: { line: 4, character: 12 } });
  const servers = await call("Lsp", { operation: "servers" });
  expect(servers.text).toContain("serwery języka: aktywne 1");
  expect(servers.text).toMatch(/pyright-langserver .* pid 4001 gotowy, wywołań 2/);
  expect(servers.text).toContain("python pyright-langserver; typescript typescript-language-server");
});

test("definition bez odpowiedzi serwera wraca do indeksu lokalnego z uwagą w podsumowaniu", async () => {
  const unsupported = await call("Lsp", { operation: "definition", symbol: "area", file: join(root, "pkg/shapes.py") });
  expect(unsupported.text.split("\n")[0]).toContain("(index; serwer pyright-langserver: nieobsługiwana metoda textDocument/definition)");
  expect(unsupported.text).toContain("pkg/shapes.py:19:5");
  server.mute = true;
  const slow = await call("Lsp", { operation: "definition", symbol: "area", file: join(root, "pkg/shapes.py"), timeout_s: 0.05 });
  expect(slow.text.split("\n")[0]).toContain("serwer pyright-langserver przekroczył limit czasu, wynik z analizy lokalnej");
  expect(server.methods()).toContain("$/cancelRequest");
  expect(server.launches).toBe(1);
});

test("serwer zakończony w trakcie pracy jest uruchamiany ponownie przy następnym wywołaniu", async () => {
  server.handlers["textDocument/definition"] = () => null;
  await call("Lsp", { operation: "definition", symbol: "area", file: join(root, "pkg/shapes.py") });
  server.crash();
  const again = await call("Lsp", { operation: "definition", symbol: "area", file: join(root, "pkg/shapes.py") });
  expect(again.text).toContain("pkg/shapes.py:19:5");
  expect(server.launches).toBe(2);
});

test("references z serwera są klasyfikowane i grupowane", async () => {
  server.handlers["textDocument/references"] = (params) => {
    expect(params["context"]).toEqual({ includeDeclaration: true });
    return [{ uri: uri("pkg/use.py"), range: range(4, 12) }, { uri: uri("pkg/shapes.py"), range: range(18, 4) }, { uri: uri("pkg/use.py"), range: range(0, 19) }, { uri: uri("pkg/use.py"), range: range(4, 12) }, { uri: uri("tests/test_shapes.py"), range: range(4, 11) }];
  };
  const event = await call("Lsp", { operation: "references", symbol: "area", file: join(root, "pkg/shapes.py") });
  expect(event.text.split("\n")[0]).toBe("odwołania do area: 4 w 3 plikach; definicja 1, import 1, użycie 1, test 1 (pyright-langserver) w " + root);
  expect(event.text).toContain("pkg/use.py [2]\n  1 [imp] from shapes import area, Shape\n  5 first = area(Shape())");
});

test("hover skraca odpowiedź serwera do sygnatury i pierwszego zdania", async () => {
  server.handlers["textDocument/hover"] = () => ({ contents: { kind: "markdown", value: "```python\ndef area(shape) -> int\n```\n---\nLiczy pole figury. Drugie zdanie opisu.\n\nDalszy opis." } });
  const short = await call("Lsp", { operation: "hover", symbol: "area", file: join(root, "pkg/shapes.py") });
  expect(short.text).toBe("def area(shape) -> int (pyright-langserver)\nLiczy pole figury.");
  const verbose = await call("Lsp", { operation: "hover", symbol: "area", file: join(root, "pkg/shapes.py"), verbosity: "verbose" });
  expect(verbose.text).toContain("Dalszy opis.");
  server.handlers["textDocument/hover"] = () => ({ contents: [{ language: "python", value: "LIMIT: int" }, "Stała limitu"] });
  expect((await call("Lsp", { operation: "hover", symbol: "LIMIT", file: join(root, "pkg/shapes.py") })).text).toBe("LIMIT: int (pyright-langserver)\nStała limitu");
  server.handlers["textDocument/hover"] = () => ({ contents: "zwykły tekst\nopis w drugim wierszu" });
  expect((await call("Lsp", { operation: "hover", symbol: "LIMIT", file: join(root, "pkg/shapes.py") })).text).toBe("zwykły tekst (pyright-langserver)\nopis w drugim wierszu");
  server.handlers["textDocument/hover"] = () => null;
  expect((await call("Lsp", { operation: "hover", symbol: "LIMIT", file: join(root, "pkg/shapes.py") })).text).toContain("(index)");
});

test("document_symbols spłaszcza hierarchię, a workspace_symbols i SearchCode pytają serwer", async () => {
  server.handlers["textDocument/documentSymbol"] = () => [{ name: "Shape", kind: 5, range: { start: { line: 4, character: 0 }, end: { line: 10, character: 0 } }, selectionRange: range(4, 6), children: [{ name: "describe", kind: 6, range: range(9, 4), selectionRange: range(9, 8) }] }];
  const document = await call("Lsp", { operation: "document_symbols", file: join(root, "pkg/shapes.py") });
  expect(document.text).toBe("symbole: 2 (pyright-langserver) w pkg/shapes.py\n5-11 class Shape\n10 method Shape.describe");
  server.handlers["workspace/symbol"] = (params) => [{ name: String(params["query"]) + "Remote", kind: 12, containerName: "mod", location: { uri: uri("pkg/use.py"), range: range(3, 4) } }, { name: "secret", kind: 13, location: { uri: uri(".env"), range: range(0, 0) } }];
  const workspace = await call("Lsp", { operation: "workspace_symbols", query: "main", language: "python", root });
  expect(workspace.text).toBe("symbole main: 1 (pyright-langserver) w " + root + "\nfunction mainRemote pkg/use.py:4 [mod]");
  const search = await call("SearchCode", { query: "main", path: root, language: "python" });
  expect(search.text).toBe("symbole: 1 (pyright-langserver) w " + join(root, "pkg") + "\nfunction mainRemote use.py:4 [mod]");
  server.handlers["workspace/symbol"] = () => [];
  const local = await call("SearchCode", { query: "main", path: root, language: "python" });
  expect(local.text).toContain("(index; pliki");
});

test("diagnostics zbiera diagnostykę publikowaną i pobieraną, sortuje i usuwa powtórzenia", async () => {
  const warning = { range: range(2, 0), severity: 2, message: "nieużywana  zmienna", code: "W1", source: "mock" };
  const failure = { range: range(5, 4), severity: 1, message: "błąd typu", code: 12 };
  server.published = [warning, failure, warning, { severity: 1 }];
  const event = await call("Lsp", { operation: "diagnostics", file: join(root, "pkg/shapes.py") });
  expect(event.text).toBe("diagnostyka: błędy 1, ostrzeżenia 1 w 1 plikach (pyright-langserver) w " + root + "\nE pkg/shapes.py:6:5 błąd typu [12]\nW pkg/shapes.py:3:1 nieużywana zmienna [W1]");
  const errorsOnly = await call("Lsp", { operation: "diagnostics", file: join(root, "pkg/shapes.py"), severity: "error", verbosity: "quiet" });
  expect(errorsOnly.text).toBe("diagnostyka: błędy 1 w 1 plikach (pyright-langserver) w " + root + "\npkg/shapes.py E1");
  server.capabilities = { diagnosticProvider: { interFileDependencies: false } };
  server.handlers["textDocument/diagnostic"] = () => ({ kind: "full", items: [{ range: range(0, 0), severity: 4, message: "wskazówka" }] });
  server.crash();
  const pulled = await call("Lsp", { operation: "diagnostics", file: join(root, "pkg/shapes.py") });
  expect(pulled.text).toContain("wskazówki 1");
  expect(pulled.text).toContain("H pkg/shapes.py:1:1 wskazówka");
});

test("diagnostics bez publikacji serwera w limicie czasu wraca do kontroli składni", async () => {
  server.published = null;
  const event = await call("Lsp", { operation: "diagnostics", file: join(root, "broken.py"), timeout_s: 0.05 });
  expect(event.text.split("\n")[0]).toContain("błędy 1 w 1 plikach (syntax; serwer pyright-langserver przekroczył limit czasu, wynik z analizy lokalnej)");
});

test("rename zamienia WorkspaceEdit serwera na plan z kontrolą kompletności", async () => {
  server.handlers["textDocument/rename"] = (params) => {
    expect(params["newName"]).toBe("surface");
    return { changes: { [uri("pkg/shapes.py")]: [{ range: range(24, 11), newText: "surface" }, { range: range(18, 4), newText: "surface" }], [uri(".env")]: [{ range: range(0, 0), newText: "x" }] }, documentChanges: [{ textDocument: { uri: uri("pkg/use.py") }, edits: [{ range: range(4, 12), newText: "surface" }, { newText: "bez zakresu" }] }, { kind: "rename" }] };
  };
  const event = await call("Lsp", { operation: "rename", symbol: "area", file: join(root, "pkg/shapes.py"), new_name: "surface" });
  const lines = event.text.split("\n");
  expect(lines[0]).toBe("zmiana nazwy area → surface: 3 zmian w 2 plikach (pyright-langserver) w " + root + "; podgląd, niczego nie zapisano");
  expect(lines[1]).toBe("pkg/shapes.py [2] 19,25");
  expect(lines[2]).toBe("pkg/use.py [1] 5");
  expect(event.text).toContain("Kontrola kompletności: pozostałe odwołania do „area”: 6");
  server.handlers["textDocument/rename"] = () => null;
  const fallback = await call("Lsp", { operation: "rename", symbol: "area", file: join(root, "pkg/shapes.py"), new_name: "surface" });
  expect(fallback.text.split("\n")[0]).toContain("7 zmian w 3 plikach (text)");
});

test("call_hierarchy, code_actions, type_definition i implementations korzystają z serwera", async () => {
  const item = { name: "area", kind: 12, uri: uri("pkg/shapes.py"), range: range(18, 0), selectionRange: range(18, 4) };
  server.handlers["textDocument/prepareCallHierarchy"] = () => [item];
  server.handlers["callHierarchy/incomingCalls"] = () => [{ from: { name: "main", kind: 12, uri: uri("pkg/use.py"), range: range(3, 0), selectionRange: range(3, 4), detail: "pkg.use" }, fromRanges: [range(4, 12), range(5, 13)] }, { from: { name: "x", uri: uri(".env"), range: range(0, 0) } }, { from: { kind: 12 } }];
  server.handlers["callHierarchy/outgoingCalls"] = () => [{ to: { name: "LIMIT", kind: 14, uri: uri("pkg/shapes.py"), range: range(1, 0) }, fromRanges: [] }];
  const both = await call("Lsp", { operation: "call_hierarchy", symbol: "area", file: join(root, "pkg/shapes.py") });
  expect(both.text).toBe("wywołania area: 2; wołający 1, wołani 1 (pyright-langserver) w " + root + "\n← function pkg.use main pkg/use.py:4 ×2\n→ constant LIMIT pkg/shapes.py:2");
  const incoming = await call("Lsp", { operation: "call_hierarchy", symbol: "area", file: join(root, "pkg/shapes.py"), direction: "incoming", limit: 1 });
  expect(incoming.text.split("\n")[0]).toContain("wołający 1, wołani 0");
  server.handlers["textDocument/prepareCallHierarchy"] = () => [];
  expect((await call("Lsp", { operation: "call_hierarchy", symbol: "area", file: join(root, "pkg/shapes.py") })).text).toContain("wywołania area: 0");

  server.published = [{ range: range(18, 0), severity: 1, message: "problem" }, { range: range(1, 0), severity: 1, message: "inny" }];
  server.handlers["textDocument/codeAction"] = (params) => {
    expect((params["context"] as { diagnostics: unknown[] }).diagnostics).toHaveLength(1);
    return [{ title: "Dodaj adnotację", kind: "quickfix", isPreferred: true, edit: { changes: { [uri("pkg/shapes.py")]: [] } } }, { title: "Uporządkuj importy", command: "organize" }, { kind: "bez tytułu" }];
  };
  server.crash();
  const actions = await call("Lsp", { operation: "code_actions", symbol: "area", file: join(root, "pkg/shapes.py"), end_line: 21 });
  expect(actions.text).toBe("akcje kodu: 2 (pyright-langserver) w pkg/shapes.py:19-21\n* quickfix: Dodaj adnotację\ncommand: Uporządkuj importy");
  expect((await call("Lsp", { operation: "code_actions", symbol: "area", file: join(root, "pkg/shapes.py"), verbosity: "quiet" })).text).toContain("\nDodaj adnotację");

  server.handlers["textDocument/typeDefinition"] = () => ({ uri: uri("pkg/shapes.py"), range: range(4, 6) });
  expect((await call("Lsp", { operation: "type_definition", symbol: "area", file: join(root, "pkg/shapes.py") })).text).toContain("definicje typu: 1 (pyright-langserver)");
  server.handlers["textDocument/implementation"] = () => [{ uri: uri("pkg/shapes.py"), range: range(13, 6) }, { uri: "untitled:1", range: range(0, 0) }];
  expect((await call("Lsp", { operation: "implementations", symbol: "Shape", file: join(root, "pkg/shapes.py") })).text).toContain("pkg/shapes.py:14:7 class Circle(Shape):");
});

test("Operator ogranicza serwery, narzuca polecenie i limit puli", async () => {
  await harness.executor.shutdown();
  harness.cleanup();
  start({ DANACO_TOOLS_LSP_SERVERS: "typescript-language-server, go", DANACO_TOOLS_LSP_MAX_SERVERS: "1", DANACO_TOOLS_LSP_COMMAND_GO: "/nie/ma/gopls serve", DANACO_TOOLS_LSP_IDLE_S: "bad", DANACO_TOOLS_LSP_TIMEOUT_S: "5" });
  server.handlers["textDocument/definition"] = () => [];
  const python = await call("Lsp", { operation: "definition", symbol: "area", file: join(root, "pkg/shapes.py") });
  expect(python.text.split("\n")[0]).toBe("definicje: 1 (index) w " + root);
  expect(server.launches).toBe(0);
  await call("Lsp", { operation: "definition", symbol: "helper", file: join(root, "web/app.ts") });
  expect(server.launches).toBe(1);
  await call("Lsp", { operation: "definition", symbol: "Point", file: join(root, "web/point.go") });
  expect(server.launches).toBe(1);
  const other = sampleProject();
  await call("Lsp", { operation: "definition", symbol: "helper", file: join(other, "web/app.ts") });
  expect(server.launches).toBe(2);
  expect(server.kills).toBe(1);
  const servers = await call("Lsp", { operation: "servers" });
  expect(servers.text).toContain("aktywne 1 (limit 1");
  expect(servers.text).toContain("python —; typescript typescript-language-server; javascript typescript-language-server; go —");
  rmSync(other, { recursive: true, force: true });
});

test("interfejs dla innych programów zwraca odwołania, plan zmiany nazwy, diagnostykę i definicje", async () => {
  const captured: Array<Promise<unknown>> = [];
  const probe = { name: "TestProbe", description: "Narzędzie próbne wywołujące interfejs.", sideEffects: "read" as const, inputSchema: { type: "object" as const, properties: {}, additionalProperties: false }, run: async (_input: Record<string, unknown>, context: Parameters<typeof program.api.references>[1]) => {
    const api = program.api;
    const references = await api.references({ symbol: "area", root, include_declaration: false }, context);
    const plan = await api.rename({ file: join(root, "pkg/use.py"), line: 5, column: 13, new_name: "surface" }, context);
    server.published = [{ range: range(0, 0), severity: 1, message: "z treści" }];
    const fromText = await api.diagnostics({ file: join(root, "pkg/shapes.py"), text: "x = 1\n", root }, context);
    const local = await api.diagnostics({ file: join(root, "bad.json") }, context);
    const definitions = await api.definitions({ symbol: "Shape.describe", root }, context);
    const inFile = await api.definitions({ symbol: "area", file: join(root, "pkg/shapes.py") }, context);
    captured.push(Promise.resolve({ references, plan, fromText, local, definitions, inFile }));
    return { text: "ok" };
  } };
  await harness.executor.shutdown();
  harness.cleanup();
  harness = createHarness([probe], { program: "verify" });
  expect((await call("TestProbe", {})).text).toBe("ok");
  const result = (await captured[0]) as { references: { symbol: string; analysis: string; positions: Array<{ role: string }> }; plan: { total: number; analysis: string }; fromText: { analysis: string; items: Array<{ message: string }> }; local: { analysis: string; items: unknown[] }; definitions: Array<{ line: number; end_line: number }>; inFile: unknown[] };
  expect(result.references.symbol).toBe("area");
  expect(result.references.positions.map((position) => position.role)).not.toContain("definition");
  expect(result.plan.total).toBe(7);
  expect(result.fromText.analysis).toBe("pyright-langserver");
  expect(result.fromText.items[0]?.message).toBe("z treści");
  expect(server.received.some((message) => message.method === "textDocument/didChange" && (message.params as { contentChanges: Array<{ text: string }> }).contentChanges[0]?.text === "x = 1\n")).toBe(true);
  expect(result.local.analysis).toBe("syntax");
  expect(result.local.items).toHaveLength(1);
  expect(result.definitions).toHaveLength(1);
  expect(result.definitions[0]?.line).toBe(10);
  expect(result.inFile).toHaveLength(1);
  expect(program.api.shutdown()).toBe(1);
  expect(server.kills).toBe(1);
});
