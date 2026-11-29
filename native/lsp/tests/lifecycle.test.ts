// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0
import { afterEach, beforeEach, expect, test } from "bun:test";
import { rmSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { ToolError } from "../../core/index.ts";
import type { ResultEvent } from "../../core/index.ts";
import { createHarness } from "../../core/testing.ts";
import type { TestHarness } from "../../core/testing.ts";
import { createLsp } from "../index.ts";
import type { LspProgram } from "../index.ts";
import { encodeMessage } from "../protocol.ts";
import { MockServer, sampleProject } from "./mock-server.ts";

let harness: TestHarness;
let server: MockServer;
let program: LspProgram;
let root: string;

function uri(name: string): string {
  return pathToFileURL(join(root, name)).href;
}

function location(name: string, line: number, character: number): { uri: string; range: { start: { line: number; character: number }; end: { line: number; character: number } } } {
  return { uri: uri(name), range: { start: { line, character }, end: { line, character: character + 4 } } };
}

function progress(kind: "begin" | "end"): Uint8Array {
  return encodeMessage({ method: "$/progress", params: { token: "ładowanie", value: { kind, title: "ładowanie projektu" } } });
}

function tick(): Promise<void> {
  return new Promise((resolve) => setImmediate(resolve));
}

beforeEach(() => {
  root = sampleProject();
  server = new MockServer();
  program = createLsp({ launcher: server.launcher, which: (command) => "/mock/" + command });
  harness = createHarness(program.tools, { program: "lsp" });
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

function sent(method: string): Array<Record<string, unknown>> {
  return server.received.filter((message) => message.method === method).map((message) => message.params as Record<string, unknown>);
}

function documentUris(method: string): string[] {
  return sent(method).map((params) => (params["textDocument"] as { uri: string }).uri);
}

test("odpowiedź pusta z serwera ładującego projekt jest ponawiana po zakończeniu ładowania", async () => {
  let calls = 0;
  server.handlers["textDocument/definition"] = () => {
    calls += 1;
    if (calls > 1) return [location("pkg/shapes.py", 18, 4)];
    server.raw(progress("begin"));
    setImmediate(() => server.raw(progress("end")));
    return [];
  };
  const event = await call("Lsp", { operation: "definition", file: join(root, "pkg/use.py"), line: 5, column: 13 });
  expect(event.text).toBe("definicje: 1 (pyright-langserver) w " + root + "\npkg/shapes.py:19:5 def area(shape):");
  expect(calls).toBe(2);
});

test("odpowiedź niepełna z okresu ładowania jest ponawiana jeden raz, a odpowiedź serwera gotowego nie jest", async () => {
  let calls = 0;
  server.handlers["textDocument/definition"] = () => {
    calls += 1;
    if (calls > 1) return [location("pkg/shapes.py", 18, 4)];
    server.raw(progress("begin"));
    server.raw(progress("end"));
    return [location("pkg/use.py", 0, 19)];
  };
  const cold = await call("Lsp", { operation: "definition", file: join(root, "pkg/use.py"), line: 5, column: 13 });
  expect(cold.text).toContain("pkg/shapes.py:19:5");
  expect(calls).toBe(2);
  const warm = await call("Lsp", { operation: "definition", file: join(root, "pkg/use.py"), line: 5, column: 13 });
  expect(warm.text).toContain("pkg/shapes.py:19:5");
  expect(calls).toBe(3);
});

test("serwer, który nie kończy ładowania w limicie czasu, oddaje wynik analizie lokalnej z uwagą", async () => {
  server.handlers["textDocument/definition"] = () => {
    server.raw(progress("begin"));
    return [];
  };
  const event = await call("Lsp", { operation: "definition", symbol: "area", file: join(root, "pkg/shapes.py"), timeout_s: 0.05 });
  expect(event.text.split("\n")[0]).toBe("definicje: 1 (index; serwer pyright-langserver przekroczył limit czasu, wynik z analizy lokalnej) w " + root);
  expect(event.text).toContain("pkg/shapes.py:19:5");
});

test("dokument otwarty w serwerze dostaje nową treść po zmianie pliku i jest zamykany po jego usunięciu", async () => {
  server.handlers["textDocument/definition"] = () => [location("pkg/shapes.py", 18, 4)];
  await call("Lsp", { operation: "definition", file: join(root, "pkg/use.py"), line: 5, column: 13 });
  expect(documentUris("textDocument/didOpen")).toEqual([uri("pkg/use.py")]);
  const changed = "from shapes import area\n\n\ndef main():\n    return area(None)\n";
  writeFileSync(join(root, "pkg/use.py"), changed);
  await call("Lsp", { operation: "definition", symbol: "area", file: join(root, "pkg/shapes.py") });
  const updates = sent("textDocument/didChange");
  expect(updates).toHaveLength(1);
  expect(updates[0]).toEqual({ textDocument: { uri: uri("pkg/use.py"), version: 2 }, contentChanges: [{ text: changed }] });
  await call("Lsp", { operation: "definition", symbol: "area", file: join(root, "pkg/shapes.py") });
  expect(sent("textDocument/didChange")).toHaveLength(1);
  rmSync(join(root, "pkg/use.py"));
  await call("Lsp", { operation: "definition", symbol: "area", file: join(root, "pkg/shapes.py") });
  expect(documentUris("textDocument/didClose")).toEqual([uri("pkg/use.py")]);
});

test("references i rename otwierają w serwerze pliki projektu zawierające nazwę", async () => {
  server.handlers["textDocument/references"] = () => [location("pkg/shapes.py", 18, 4)];
  server.handlers["textDocument/rename"] = () => ({ changes: { [uri("pkg/shapes.py")]: [{ range: location("pkg/shapes.py", 18, 4).range, newText: "surface" }] } });
  await call("Lsp", { operation: "references", symbol: "area", file: join(root, "pkg/shapes.py") });
  const expected = Bun.which("rg") === null ? [uri("pkg/shapes.py")] : [uri("pkg/shapes.py"), uri("pkg/use.py"), uri("tests/test_shapes.py")];
  expect(documentUris("textDocument/didOpen").sort()).toEqual(expected);
  expect(documentUris("textDocument/didOpen")).not.toContain(uri("README.md"));
  const plan = await call("Lsp", { operation: "rename", symbol: "area", file: join(root, "pkg/shapes.py"), new_name: "surface" });
  expect(plan.text.split("\n")[0]).toContain("(pyright-langserver)");
  expect(documentUris("textDocument/didOpen")).toHaveLength(expected.length);
});

test("zatrzymanie zadania anuluje żądanie wysłane do serwera języka", async () => {
  server.mute = true;
  const receipt = harness.executor.submit("Lsp", { operation: "definition", file: join(root, "pkg/use.py"), line: 5, column: 13, timeout_s: 60 });
  for (let round = 0; round < 200 && !server.methods().includes("textDocument/definition"); round += 1) await tick();
  expect(server.methods()).toContain("textDocument/definition");
  harness.executor.stop(receipt.id ?? "");
  const event = await harness.channel.result(receipt.id ?? "");
  expect(event.state).toBe("stopped");
  const request = server.received.find((message) => message.method === "textDocument/definition");
  expect(sent("$/cancelRequest")).toEqual([{ id: request?.id }]);
});

test("odmowa uruchomienia procesu przez rdzeń daje wynik z analizy lokalnej i okres bez ponownych prób", async () => {
  let launches = 0;
  const refused = createLsp({
    launcher: () => {
      launches += 1;
      throw new ToolError("service_limit", "Osiągnięto limit procesów usługowych (16).");
    },
    which: (command) => "/mock/" + command,
  });
  const local = createHarness(refused.tools, { program: "lsp" });
  try {
    const first = await local.channel.result(local.executor.submit("Lsp", { operation: "definition", symbol: "area", file: join(root, "pkg/shapes.py") }).id ?? "");
    expect(first.text.split("\n")[0]).toBe("definicje: 1 (index; serwer pyright-langserver: Osiągnięto limit procesów usługowych (16).) w " + root);
    const second = await local.channel.result(local.executor.submit("Lsp", { operation: "definition", symbol: "area", file: join(root, "pkg/shapes.py") }).id ?? "");
    expect(second.text).toContain("pkg/shapes.py:19:5");
    expect(launches).toBe(1);
  } finally {
    refused.runtime.shutdown();
    await local.executor.shutdown();
    local.cleanup();
  }
});

test("korzeń w podsumowaniu jest pomijany dla katalogu roboczego i względny wewnątrz niego", async () => {
  const local = createHarness(createLsp().tools, { program: "lsp", env: { DANACO_TOOLS_LSP_SERVERS: "off" }, overrides: { cwd: root } });
  const run = async (tool: string, input: Record<string, unknown>): Promise<string> => (await local.channel.result(local.executor.submit(tool, input).id ?? "")).text;
  try {
    expect(await run("Lsp", { operation: "definition", symbol: "area", file: "pkg/shapes.py" })).toBe("definicje: 1 (index)\npkg/shapes.py:19:5 def area(shape)");
    expect(await run("Lsp", { operation: "definition", symbol: "area", file: "pkg/shapes.py", root: "pkg" })).toBe("definicje: 1 (index) w pkg\nshapes.py:19:5 def area(shape)");
    expect((await run("SearchCode", { query: "area", match: "exact" })).split("\n")[0]).toMatch(/^symbole: 1 \(index; pliki \d+, odświeżone \d+\) w pkg$/);
    expect((await run("Lsp", { operation: "diagnostics", file: "pkg/shapes.py" })).split("\n")[0]).toBe("diagnostyka: brak problemów w 1 plikach (syntax)");
  } finally {
    await local.executor.shutdown();
    local.cleanup();
  }
});
