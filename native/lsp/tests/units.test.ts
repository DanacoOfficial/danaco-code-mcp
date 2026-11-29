// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0
import { expect, test } from "bun:test";
import { mkdirSync, readdirSync, realpathSync, rmSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { ToolError, checkHeaders, checkLicenses, defineTool, discoverTools, systemClock, toolProblems } from "../../core/index.ts";
import type { ServiceProcesses } from "../../core/index.ts";
import { ManualClock, createHarness, temporarySession } from "../../core/testing.ts";
import { LspClient } from "../client.ts";
import { createLsp, tools } from "../index.ts";
import { defaultInitOptions, findServer, isTestPath, languageFor, languageId, projectRoot } from "../languages.ts";
import { shortenHover } from "../navigate.ts";
import { ServerPool } from "../pool.ts";
import { MessageDecoder, encodeMessage, processLauncher, serviceName } from "../protocol.ts";
import { readLspSettings } from "../settings.ts";
import { fileSymbols, nameMatcher, nameWords, normalizeKind } from "../symbols.ts";
import { MockServer, sampleProject } from "./mock-server.ts";

/** Procesy usługowe dla serwera w pamięci: launcher próbny ich nie używa, więc każde użycie jest błędem testu. */
const NO_PROCESSES: ServiceProcesses = {
  start: () => {
    throw new Error("serwer w pamięci nie uruchamia procesów");
  },
  get: () => undefined,
  list: () => [],
  stop: () => false,
};
const HOST = { processes: NO_PROCESSES, idleMs: 1000 };
const REQUEST = { argv: ["/mock/pyright-langserver", "--stdio"], root: "/projekt", env: {}, processes: NO_PROCESSES, idleMs: 1000, maxServers: 2, initializeMs: 5000 };

function settle(): Promise<void> {
  return new Promise((resolve) => setImmediate(resolve));
}

test("dekoder składa ramki z pociętego strumienia i odrzuca ramki błędne", () => {
  const decoder = new MessageDecoder();
  const frame = encodeMessage({ id: 1, result: "zażółć" });
  expect(decoder.push(frame.subarray(0, 5))).toEqual([]);
  expect(decoder.push(frame.subarray(5, 30))).toEqual([]);
  const text = new TextEncoder();
  const tail = new Uint8Array([...frame.subarray(30), ...text.encode("Content-Length: x\r\n\r\n"), ...text.encode("Content-Length: 3\r\n\r\n{{{"), ...text.encode("Content-Length: 1\r\n\r\n7"), ...encodeMessage({ method: "m" })]);
  expect(decoder.push(tail)).toEqual([{ id: 1, result: "zażółć" }, { method: "m" }]);
});

test("ustawienia Operatora mają wartości domyślne i odrzucają wartości błędne", () => {
  const defaults = readLspSettings({});
  expect(defaults).toMatchObject({ allowedServers: null, idleMs: 600_000, maxServers: 4, timeoutS: 20, indexMaxFiles: 20000 });
  const custom = readLspSettings({ DANACO_TOOLS_LSP_SERVERS: "OFF", DANACO_TOOLS_LSP_IDLE_S: "30", DANACO_TOOLS_LSP_MAX_SERVERS: "0", DANACO_TOOLS_LSP_TIMEOUT_S: " ", DANACO_TOOLS_LSP_COMMAND_RUST: "ra --x", DANACO_TOOLS_LSP_COMMAND_GO: " " });
  expect(custom.allowedServers?.size).toBe(0);
  expect(custom.idleMs).toBe(30_000);
  expect(custom.maxServers).toBe(4);
  expect(custom.timeoutS).toBe(20);
  expect(custom.commands).toEqual({ rust: ["ra", "--x"] });
  expect(readLspSettings({ DANACO_TOOLS_LSP_INIT_TYPESCRIPT: "{\"tsserver\":{\"path\":\"/x\"}}", DANACO_TOOLS_LSP_INIT_GO: "{", DANACO_TOOLS_LSP_RETRY_S: "5" })).toMatchObject({ initOptions: { typescript: { tsserver: { path: "/x" } } }, retryMs: 5000 });
  expect([...(readLspSettings({ DANACO_TOOLS_LSP_SERVERS: "gopls, python" }).allowedServers ?? [])]).toEqual(["gopls", "python"]);
});

test("języki, serwery i korzeń projektu", () => {
  const root = sampleProject();
  expect(languageFor("/a/b.TSX")).toBe("typescript");
  expect(languageFor("/a/b.txt")).toBeNull();
  expect(languageId("/a/b.tsx", "typescript")).toBe("typescriptreact");
  expect(languageId("/a/b.py", "python")).toBe("python");
  expect(isTestPath("src/app.test.ts")).toBe(true);
  expect(isTestPath("pkg/handler_test.go")).toBe(true);
  expect(isTestPath("src/app.ts")).toBe(false);
  expect(projectRoot(join(root, "pkg/shapes.py"))).toBe(root);
  expect(projectRoot(join(root, "pkg"))).toBe(root);
  expect(projectRoot("/proc/self")).toBe("/proc/self");
  const which = (command: string): string | null => (command === "pylsp" ? "/bin/pylsp" : null);
  expect(findServer("python", readLspSettings({}), which)).toEqual(["/bin/pylsp"]);
  expect(findServer("python", readLspSettings({ DANACO_TOOLS_LSP_SERVERS: "gopls" }), which)).toBeNull();
  expect(findServer("java", readLspSettings({}), which)).toBeNull();
  expect(findServer("cobol", readLspSettings({}), which)).toBeNull();
  expect(findServer("go", readLspSettings({ DANACO_TOOLS_LSP_COMMAND_GO: join(root, "pyproject.toml") + " serve" }), which)).toEqual([join(root, "pyproject.toml"), "serve"]);
  rmSync(root, { recursive: true, force: true });
});

test("symbole pliku mają rodzaj, kontener, sygnaturę i widoczność w wielu językach", () => {
  const rust = fileSymbols("/x/lib.rs", "pub struct Point { x: i32 }\npub trait Area { fn area(&self) -> i32; }\nimpl Area for Point {\n    fn area(&self) -> i32 { 1 }\n}\nfn hidden() {}\npub mod inner {}\n", "rust");
  expect(rust.find((symbol) => symbol.name === "Point")).toMatchObject({ kind: "struct", exported: true });
  expect(rust.find((symbol) => symbol.name === "Area")?.kind).toBe("interface");
  expect(rust.find((symbol) => symbol.name === "hidden")?.exported).toBe(false);
  expect(rust.some((symbol) => /^impl/.test(symbol.name))).toBe(false);
  const java = fileSymbols("/x/A.java", "public class A {\n    private int count;\n    public int run() { return 1; }\n}\nenum Color { RED }\n", "java");
  expect(java.find((symbol) => symbol.name === "run")).toMatchObject({ kind: "method", container: "A", exported: true });
  expect(java.find((symbol) => symbol.name === "count")?.exported).toBe(false);
  expect(java.find((symbol) => symbol.name === "Color")?.kind).toBe("enum");
  const c = fileSymbols("/x/a.c", "static int helper(void) {\n  return 1;\n}\nint visible(void) {\n  return helper();\n}\n", "c");
  expect(c.map((symbol) => [symbol.name, symbol.exported])).toEqual([["helper", false], ["visible", true]]);
  const python = fileSymbols("/x/a.py", "@decorator\ndef decorated():\n    pass\n", "python");
  expect(python[0]).toMatchObject({ name: "decorated", line: 2, column: 5, signature: "def decorated()" });
  expect(fileSymbols("/x/a.md", "# Tytuł\n", "")).toEqual([]);
  const long = fileSymbols("/x/a.ts", "export function wide(" + "a: number, ".repeat(30) + ") {}\n", "typescript");
  expect(long[0]?.signature.length).toBe(160);
});

test("dopasowanie nazw: słowa, tryby i ocena", () => {
  expect(nameWords("getHTTPResponse_code-v2")).toEqual(["get", "http", "response", "code", "v2"]);
  expect(normalizeKind(" Func ")).toBe("function");
  expect(normalizeKind("class")).toBe("class");
  const fuzzy = nameMatcher("usrNm", "fuzzy");
  expect(fuzzy("getUserName")).toBe(1);
  expect(fuzzy("other")).toBe(0);
  expect(nameMatcher("get name", "fuzzy")("getUserName")).toBe(2);
  expect(nameMatcher("User", "substring")("getUserName")).toBe(3);
  expect(nameMatcher("User", "prefix")("getUserName")).toBe(0);
  expect(nameMatcher("get", "prefix")("getUserName")).toBe(4);
  expect(nameMatcher("getusername", "exact")("getUserName")).toBe(5);
  expect(nameMatcher("getUserName", "exact")("getUserName")).toBe(6);
  expect(nameMatcher("^get", "regex")("getUserName")).toBe(2);
  expect(nameMatcher("--", "fuzzy")("abc")).toBe(0);
});

test("skracanie hover bez bloku kodu i z pustą treścią", () => {
  expect(shortenHover("")).toEqual({ signature: "", doc: "" });
  expect(shortenHover("```ts\nfunction a(): void\n```")).toEqual({ signature: "function a(): void", doc: "" });
});

test("skracanie hover łączy sygnaturę zapisaną w wielu wierszach", () => {
  const pyright = "```python\n(function) def area(\n    width: int,\n    height: int\n) -> int\n```\n---\nLiczy pole prostokąta. Drugie zdanie.";
  expect(shortenHover(pyright)).toEqual({ signature: "(function) def area(width: int, height: int) -> int", doc: "Liczy pole prostokąta." });
  expect(shortenHover("```ts\nfunction f(\n  a: number,\n): { x: number }\n```").signature).toBe("function f(a: number): { x: number }");
});

test("opcje inicjalizacji domyślne wskazują bibliotekę tsserver hosta tylko projektowi bez własnej zależności typescript", () => {
  const host = temporarySession("danaco-native-lsp-tsserver-");
  const project = temporarySession("danaco-native-lsp-tsproject-");
  try {
    mkdirSync(join(host, "typescript", "bin"), { recursive: true });
    mkdirSync(join(host, "typescript", "lib"), { recursive: true });
    writeFileSync(join(host, "typescript", "bin", "tsserver"), "");
    const which = (command: string): string | null => (command === "tsserver" ? join(host, "typescript", "bin", "tsserver") : null);
    expect(defaultInitOptions("typescript-language-server", project, which)).toBeUndefined();
    writeFileSync(join(host, "typescript", "lib", "tsserver.js"), "");
    expect(defaultInitOptions("typescript-language-server", project, which)).toEqual({ tsserver: { path: join(realpathSync(host), "typescript", "lib", "tsserver.js") } });
    expect(defaultInitOptions("typescript-language-server", project, () => null)).toBeUndefined();
    expect(defaultInitOptions("pyright-langserver", project, which)).toBeUndefined();
    mkdirSync(join(project, "node_modules", "typescript", "lib"), { recursive: true });
    writeFileSync(join(project, "node_modules", "typescript", "lib", "tsserver.js"), "");
    mkdirSync(join(project, "packages", "app"), { recursive: true });
    expect(defaultInitOptions("typescript-language-server", join(project, "packages", "app"), which)).toBeUndefined();
  } finally {
    rmSync(host, { recursive: true, force: true });
    rmSync(project, { recursive: true, force: true });
  }
});

test("pula dzieli uruchomienie, wygasza serwer po bezczynności i zamyka nadmiarowe", async () => {
  const server = new MockServer();
  const clock = new ManualClock();
  const pool = new ServerPool(server.launcher, clock);
  const [first, second] = await Promise.all([pool.acquire(REQUEST), pool.acquire(REQUEST)]);
  expect(first).toBe(second);
  expect(server.launches).toBe(1);
  expect(pool.list()).toEqual([{ server: "pyright-langserver", root: "/projekt", pid: 4001, ready: true, requests: 2, idleMs: 0 }]);
  clock.advance(999);
  await pool.acquire(REQUEST);
  clock.advance(999);
  expect(pool.list()).toHaveLength(1);
  clock.advance(2);
  expect(pool.list()).toHaveLength(0);
  expect(server.kills).toBe(1);
  expect(first.closed).toBe(true);
  await pool.acquire(REQUEST);
  await pool.acquire({ ...REQUEST, root: "/drugi" });
  await pool.acquire({ ...REQUEST, root: "/trzeci" });
  expect(pool.list().map((item) => item.root)).toEqual(["/drugi", "/trzeci"]);
  expect(pool.stop("/nieznany")).toBe(0);
  expect(pool.stop("/drugi")).toBe(1);
  expect(pool.stop()).toBe(1);
  expect(server.kills).toBe(4);
});

test("pula usuwa serwer, którego inicjalizacja przekroczyła limit czasu", async () => {
  const clock = new ManualClock();
  const pool = new ServerPool(() => ({ pid: 1, write: () => undefined, onData: () => undefined, onExit: () => undefined, kill: () => undefined }), clock);
  const pending = pool.acquire({ ...REQUEST, idleMs: 60_000 });
  expect(pool.list()[0]?.ready).toBe(false);
  clock.advance(5000);
  await expect(pending).rejects.toMatchObject({ code: "lsp_timeout" });
  expect(pool.list()).toHaveLength(0);
});

test("pula przekazuje opcje inicjalizacji i nie ponawia nieudanego uruchomienia przed upływem czasu ponowienia", async () => {
  const server = new MockServer();
  const clock = new ManualClock();
  await new ServerPool(server.launcher, clock).acquire({ ...REQUEST, initOptions: { a: 1 } });
  expect((server.received[0]?.params as { initializationOptions: unknown }).initializationOptions).toEqual({ a: 1 });
  let launches = 0;
  const failing = new ServerPool(() => {
    launches += 1;
    const exit: Array<() => void> = [];
    return { pid: 2, write: () => queueMicrotask(() => exit.forEach((listener) => listener())), onData: () => undefined, onExit: (listener) => exit.push(listener), kill: () => undefined };
  }, clock);
  await expect(failing.acquire({ ...REQUEST, retryMs: 1000 })).rejects.toMatchObject({ code: "lsp_closed" });
  await expect(failing.acquire({ ...REQUEST, retryMs: 1000 })).rejects.toMatchObject({ code: "lsp_unavailable" });
  expect(launches).toBe(1);
  clock.advance(1000);
  await expect(failing.acquire({ ...REQUEST, retryMs: 1000 })).rejects.toMatchObject({ code: "lsp_closed" });
  expect(launches).toBe(2);
  expect(failing.stop()).toBe(0);
});

test("klient ignoruje błędne ramki, zgłasza postęp i odrzuca żądania po zakończeniu serwera", async () => {
  const server = new MockServer();
  const clock = new ManualClock();
  const client = new LspClient(server.launcher([], "/", {}, HOST), clock, "mock");
  const notes: string[] = [];
  client.onProgress = (note) => notes.push(note);
  await client.initialize("/projekt", 1000);
  await settle();
  expect(notes).toEqual(["mock: indeksowanie pliki 50%"]);
  expect(client.supports("definitionProvider")).toBe(true);
  expect(client.supports("renameProvider")).toBe(false);
  server.raw(encodeMessage({ id: 999, result: 1 }));
  server.raw(encodeMessage({ method: "textDocument/publishDiagnostics", params: {} }));
  server.raw(encodeMessage({ method: "window/logMessage", params: { message: "x" } }));
  expect(client.sync("/projekt/a.py", "python", "x = 1\n")).toBe(true);
  expect(client.sync("/projekt/a.py", "python", "x = 1\n")).toBe(false);
  expect(await client.diagnostics("/projekt/a.py", 1000)).toEqual([]);
  server.published = null;
  expect(client.sync("/projekt/a.py", "python", "x = 2\n")).toBe(true);
  const waiting = client.diagnostics("/projekt/a.py", 1000);
  clock.advance(1000);
  expect(await waiting).toBeNull();
  const late = client.diagnostics("/projekt/a.py", 1000);
  server.raw(encodeMessage({ method: "textDocument/publishDiagnostics", params: { uri: "file:///projekt/a.py", diagnostics: [{ message: "późna" }] } }));
  expect(await late).toEqual([{ message: "późna" }]);
  server.handlers["x/fail"] = () => {
    throw new ToolError("x", "nie powinno wystąpić");
  };
  const hanging = client.request("x/none", {}, 60_000);
  hanging.catch(() => undefined);
  server.mute = true;
  const silent = client.request("x/silent", {}, 60_000);
  server.crash();
  await expect(silent).rejects.toMatchObject({ code: "lsp_closed" });
  await expect(client.request("x/after", {}, 10)).rejects.toMatchObject({ code: "lsp_closed" });
  client.close();
  client.notify("x/ignored", {});
});

test("cisza serwera przed ostatnią publikacją diagnostyki pochodzi z DANACO_TOOLS_LSP_DIAGNOSTICS_QUIET_MS", async () => {
  expect(readLspSettings({}).diagnosticsQuietMs).toBe(1500);
  expect(readLspSettings({ DANACO_TOOLS_LSP_DIAGNOSTICS_QUIET_MS: "200" }).diagnosticsQuietMs).toBe(200);
  expect(readLspSettings({ DANACO_TOOLS_LSP_DIAGNOSTICS_QUIET_MS: "10" }).diagnosticsQuietMs).toBe(1500);
  const server = new MockServer();
  const clock = new ManualClock();
  const client = new LspClient(server.launcher([], "/", {}, HOST), clock, "mock");
  await client.initialize("/projekt", 1000);
  client.sync("/projekt/a.py", "python", "x = 1\n");
  expect(await client.diagnostics("/projekt/a.py", 10_000)).toEqual([]);
  server.published = null;
  const settled: string[] = [];
  client.sync("/projekt/a.py", "python", "x = 2\n");
  const short = client.diagnostics("/projekt/a.py", 10_000, undefined, 200).then((items) => settled.push("krótka " + JSON.stringify(items)));
  const standard = client.diagnostics("/projekt/a.py", 10_000).then((items) => settled.push("domyślna " + JSON.stringify(items)));
  clock.advance(200);
  await short;
  expect(settled).toEqual(["krótka []"]);
  clock.advance(1300);
  await standard;
  expect(settled).toEqual(["krótka []", "domyślna []"]);
  client.close();
});

const SERVER_CODE =
  'let b=Buffer.alloc(0);process.stdin.on("data",c=>{b=Buffer.concat([b,c]);for(;;){const i=b.indexOf("\\r\\n\\r\\n");if(i<0)return;const n=Number(/Content-Length: (\\d+)/.exec(b.subarray(0,i).toString())[1]);if(b.length<i+4+n)return;const m=JSON.parse(b.subarray(i+4,i+4+n).toString());b=b.subarray(i+4+n);if(m.method==="exit")process.exit(0);if(m.id!==undefined){const s=JSON.stringify({jsonrpc:"2.0",id:m.id,result:m.method==="initialize"?{capabilities:{hoverProvider:true}}:{echo:m.method}});process.stdout.write("Content-Length: "+Buffer.byteLength(s)+"\\r\\n\\r\\n"+s);}}});';

/** Zwraca procesy usługowe rdzenia z kontekstu rzeczywistego wywołania narzędzia. */
async function coreProcesses(harness: ReturnType<typeof createHarness>): Promise<ServiceProcesses> {
  const receipt = harness.executor.submit("CodeProbe", {});
  const event = await harness.channel.result(receipt.id ?? "");
  return (event.data as { processes: ServiceProcesses }).processes;
}

const probe = defineTool<Record<string, never>>({
  name: "CodeProbe",
  description: "Zwraca procesy usługowe rdzenia do testu.",
  sideEffects: "read",
  inputSchema: { type: "object", properties: {}, additionalProperties: false },
  run: async (_input, context) => ({ text: "ok", data: { processes: context.processes } }),
});

test("serwer języka działa jako proces usługowy rdzenia i kończy się z wykonawcą", async () => {
  const directory = temporarySession("danaco-native-lsp-process-");
  const harness = createHarness([probe], { program: "lsp" });
  const processes = await coreProcesses(harness);
  const host = { processes, idleMs: 60_000 };
  const transport = processLauncher([process.execPath, "-e", SERVER_CODE], directory, {}, host);
  const exited = new Promise<string | undefined>((resolve) => transport.onExit(resolve));
  const client = new LspClient(transport, systemClock, "probe");
  await client.initialize(directory, 10_000);
  expect(transport.pid).toBeGreaterThan(0);
  expect(client.supports("hoverProvider")).toBe(true);
  expect(await client.request("x/echo", {}, 10_000)).toEqual({ echo: "x/echo" });
  const name = harness.executor.services()[0]?.name ?? "";
  expect(name).toMatch(/^lsp-[A-Za-z0-9._-]+-[0-9a-f]{8}$/);
  expect(harness.executor.services()[0]).toMatchObject({ pid: transport.pid, state: "running", tool: "CodeProbe", host: process.pid });
  expect(harness.executor.services()[0]?.stderrPath.startsWith(join(harness.sessionDir, "native", "services"))).toBe(true);
  expect(serviceName(processes, process.execPath, directory)).toBe(name + "-2");
  const second = processLauncher([process.execPath, "-e", SERVER_CODE], directory, {}, host);
  const secondExit = new Promise<string | undefined>((resolve) => second.onExit(resolve));
  expect(harness.executor.services().map((item) => item.name)).toEqual([name, name + "-2"]);
  client.close();
  expect(await exited).toBeUndefined();
  expect(transport.write(new Uint8Array([1]))).toBeUndefined();
  expect(harness.executor.services()[0]?.state).not.toBe("running");
  await harness.executor.shutdown();
  await secondExit;
  expect(harness.executor.services().every((item) => item.state !== "running")).toBe(true);
  harness.cleanup();
  rmSync(directory, { recursive: true, force: true });
});

const LEFTOVER = 'require("node:fs").mkdtempSync(require("node:path").join(require("node:os").tmpdir(), "pozostalosc-"));';

test("serwer języka pracuje we własnym TMPDIR usuwanym po zakończeniu procesu", async () => {
  const directory = temporarySession("danaco-native-lsp-process-");
  const temp = temporarySession("danaco-native-lsp-tmpdir-");
  const harness = createHarness([probe], { program: "lsp" });
  const host = { processes: await coreProcesses(harness), idleMs: 60_000 };
  const transport = processLauncher([process.execPath, "-e", LEFTOVER + SERVER_CODE], directory, { TMPDIR: temp }, host);
  const exited = new Promise<unknown>((resolve) => transport.onExit(resolve));
  const client = new LspClient(transport, systemClock, "probe");
  await client.initialize(directory, 10_000);
  const scratch = readdirSync(temp);
  expect(scratch).toEqual([expect.stringMatching(/^danaco-lsp-/)]);
  expect(readdirSync(join(temp, scratch[0] ?? ""))).toEqual([expect.stringMatching(/^pozostalosc-/)]);
  client.close();
  await exited;
  expect(readdirSync(temp)).toEqual([]);
  const ended = processLauncher([process.execPath, "-e", LEFTOVER + "process.exit(3)"], directory, { TMPDIR: temp }, host);
  await new Promise<unknown>((resolve) => ended.onExit(resolve));
  expect(readdirSync(temp)).toEqual([]);
  expect(() => processLauncher(["/mock/pyright-langserver"], directory, { TMPDIR: temp }, HOST)).toThrow("serwer w pamięci nie uruchamia procesów");
  expect(readdirSync(temp)).toEqual([]);
  await harness.executor.shutdown();
  harness.cleanup();
  rmSync(directory, { recursive: true, force: true });
  rmSync(temp, { recursive: true, force: true });
});

test("bez katalogu TMPDIR sesji katalog roboczy serwera powstaje w katalogu tymczasowym systemu, a bez obu serwer startuje bez niego", async () => {
  const directory = temporarySession("danaco-native-lsp-process-");
  const system = temporarySession("danaco-native-lsp-system-tmp-");
  const missing = join(system, "brak");
  const harness = createHarness([probe], { program: "lsp" });
  const host = { processes: await coreProcesses(harness), idleMs: 60_000 };
  const saved = process.env["TMPDIR"];
  process.env["TMPDIR"] = system;
  try {
    const transport = processLauncher([process.execPath, "-e", LEFTOVER + SERVER_CODE], directory, { TMPDIR: missing }, host);
    const exited = new Promise<unknown>((resolve) => transport.onExit(resolve));
    const client = new LspClient(transport, systemClock, "probe");
    await client.initialize(directory, 10_000);
    const scratch = readdirSync(system);
    expect(scratch).toEqual([expect.stringMatching(/^danaco-lsp-/)]);
    expect(readdirSync(join(system, scratch[0] ?? ""))).toEqual([expect.stringMatching(/^pozostalosc-/)]);
    client.close();
    await exited;
    expect(readdirSync(system)).toEqual([]);
    process.env["TMPDIR"] = missing;
    const bare = processLauncher([process.execPath, "-e", "process.exit(3)"], directory, { TMPDIR: missing }, host);
    await new Promise<unknown>((resolve) => bare.onExit(resolve));
    expect(readdirSync(system)).toEqual([]);
  } finally {
    if (saved === undefined) delete process.env["TMPDIR"];
    else process.env["TMPDIR"] = saved;
  }
  await harness.executor.shutdown();
  harness.cleanup();
  rmSync(directory, { recursive: true, force: true });
  rmSync(system, { recursive: true, force: true });
});

test("koniec procesu serwera przekazuje ostatni wiersz wyjścia błędów, a zatrzymanie zadania anuluje żądanie", async () => {
  const directory = temporarySession("danaco-native-lsp-process-");
  const harness = createHarness([probe], { program: "lsp" });
  const host = { processes: await coreProcesses(harness), idleMs: 60_000 };
  const failing = processLauncher([process.execPath, "-e", 'console.error("pierwszy");console.error("Could not find a valid TypeScript installation");process.exit(3)'], directory, {}, host);
  const broken = new LspClient(failing, systemClock, "tsls");
  await expect(broken.initialize(directory, 10_000)).rejects.toMatchObject({ code: "lsp_closed", message: "Serwer języka tsls zakończył pracę: Could not find a valid TypeScript installation" });
  const server = new MockServer();
  const client = new LspClient(server.launcher([], "/", {}, HOST), new ManualClock(), "mock");
  await client.initialize("/projekt", 1000);
  server.mute = true;
  const stopper = new AbortController();
  const pending = client.request("x/slow", {}, 60_000, stopper.signal);
  stopper.abort();
  await expect(pending).rejects.toMatchObject({ code: "lsp_stopped" });
  expect(server.received.at(-1)).toMatchObject({ method: "$/cancelRequest", params: { id: 2 } });
  await expect(client.request("x/late", {}, 60_000, stopper.signal)).rejects.toMatchObject({ code: "lsp_stopped" });
  server.published = null;
  client.sync("/projekt/b.py", "python", "x = 1\n");
  expect(await client.diagnostics("/projekt/b.py", 60_000, stopper.signal)).toBeNull();
  await harness.executor.shutdown();
  harness.cleanup();
  rmSync(directory, { recursive: true, force: true });
});

test("indeks działa bez programu rg, z limitem plików i limitem rozmiaru pliku", async () => {
  const root = sampleProject();
  writeFileSync(join(root, "pkg/big.py"), "def big_function():\n    pass\n" + "# wypełnienie\n".repeat(200));
  const program = createLsp();
  const harness = createHarness(program.tools, { program: "lsp", env: { PATH: "/nonexistent", DANACO_TOOLS_LSP_SERVERS: "off", DANACO_TOOLS_LSP_FILE_BYTES_MAX: "1024", DANACO_TOOLS_LSP_INDEX_MAX_FILES: "4" } });
  const run = async (input: Record<string, unknown>): Promise<string> => (await harness.channel.result(harness.executor.submit("SearchCode", input).id ?? "")).text;
  const listing = await run({ query: "a", path: root, limit: 100 });
  expect(listing.split("\n")[0]).toMatch(/^symbole: \d+ \(index; pliki 4, odświeżone 4, lista ucięta limitem\)/);
  expect(listing).not.toContain("node_modules");
  expect(await run({ query: "big_function", path: root })).toMatch(/^symbole: 0 /);
  const counted = await run({ query: "Shape", path: root, match: "exact", with_references: true });
  expect(counted).toMatch(/class Shape shapes\.py:5 odwołań \d+/);
  await harness.executor.shutdown();
  harness.cleanup();
  rmSync(root, { recursive: true, force: true });
});

test("narzędzia przechodzą kontrolę nazw, nagłówków i licencji rdzenia", async () => {
  const native = join(import.meta.dir, "..", "..");
  expect(tools.map((tool) => tool.name)).toEqual(["Lsp", "SearchCode"]);
  for (const tool of tools) expect(toolProblems(tool)).toEqual([]);
  expect(checkHeaders(join(native, "lsp"))).toEqual([]);
  const discovery = await discoverTools(native);
  const own = discovery.located.filter((item) => item.tool.name === "Lsp" || item.tool.name === "SearchCode");
  expect(own).toHaveLength(2);
  expect(checkLicenses(native, own)).toEqual([]);
});
