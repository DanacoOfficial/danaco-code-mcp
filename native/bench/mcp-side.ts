// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { spawn } from "node:child_process";
import type { ChildProcessWithoutNullStreams } from "node:child_process";
import type { BenchSide, Measurement, SideStatus, Step } from "./types.ts";

const PROTOCOL_VERSION = "2025-06-18";
const POLL_INTERVAL_MS = 50;
const STDERR_TAIL = 400;
const BACKGROUND_MARK = /^(?:JOB|BG)\s+(job-\d+)/m;
const RUNNING_MARK = /^RUN\s+job-\d+/m;

interface McpOptions {
  command: string[];
  cwd: string;
  env: Record<string, string | undefined>;
  timeoutMs: number;
}

interface Pending {
  resolve(value: unknown): void;
  reject(error: Error): void;
  cancel(): void;
}

interface Measured {
  text: string;
  textChars: number;
  chars: number;
  isError: boolean;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

/** Klient JSON-RPC serwera MCP na stdio: jeden komunikat JSON w wierszu, odpowiedzi parowane po `id`. */
class McpClient {
  readonly #child: ChildProcessWithoutNullStreams;
  readonly #pending = new Map<number, Pending>();
  readonly #timeoutMs: number;
  #buffer = "";
  #stderr = "";
  #next = 1;
  #ended: string | null = null;

  constructor(options: McpOptions) {
    const [program = "", ...args] = options.command;
    this.#timeoutMs = options.timeoutMs;
    this.#child = spawn(program, args, { cwd: options.cwd, env: options.env as NodeJS.ProcessEnv, stdio: ["pipe", "pipe", "pipe"] });
    this.#child.stdout.setEncoding("utf8");
    this.#child.stderr.setEncoding("utf8");
    this.#child.stdout.on("data", (chunk: string) => this.#read(chunk));
    this.#child.stderr.on("data", (chunk: string) => {
      this.#stderr = (this.#stderr + chunk).slice(-STDERR_TAIL);
    });
    this.#child.stdin.on("error", () => undefined);
    this.#child.on("error", (error) => this.#end("nie uruchomiono serwera MCP: " + error.message));
    this.#child.on("exit", (code) => this.#end("serwer MCP zakończył pracę (kod " + String(code) + ") " + this.#stderr.trim()));
  }

  #end(reason: string): void {
    if (this.#ended !== null) return;
    this.#ended = reason.trim();
    for (const pending of this.#pending.values()) {
      pending.cancel();
      pending.reject(new Error(this.#ended));
    }
    this.#pending.clear();
  }

  #read(chunk: string): void {
    this.#buffer += chunk;
    for (let end = this.#buffer.indexOf("\n"); end >= 0; end = this.#buffer.indexOf("\n")) {
      const line = this.#buffer.slice(0, end).trim();
      this.#buffer = this.#buffer.slice(end + 1);
      if (line !== "") this.#dispatch(line);
    }
  }

  #dispatch(line: string): void {
    let message: unknown;
    try {
      message = JSON.parse(line);
    } catch {
      return;
    }
    if (!isRecord(message) || typeof message["id"] !== "number") return;
    const pending = this.#pending.get(message["id"]);
    if (pending === undefined) return;
    this.#pending.delete(message["id"]);
    pending.cancel();
    const failure = message["error"];
    if (isRecord(failure)) pending.reject(new Error("błąd JSON-RPC " + String(failure["code"]) + ": " + String(failure["message"])));
    else pending.resolve(message["result"]);
  }

  #send(message: Record<string, unknown>): void {
    this.#child.stdin.write(JSON.stringify({ jsonrpc: "2.0", ...message }) + "\n");
  }

  request(method: string, params: Record<string, unknown>): Promise<unknown> {
    if (this.#ended !== null) return Promise.reject(new Error(this.#ended));
    const id = this.#next;
    this.#next += 1;
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => {
        this.#pending.delete(id);
        reject(new Error("brak odpowiedzi na " + method + " w " + String(this.#timeoutMs) + " ms"));
      }, this.#timeoutMs);
      this.#pending.set(id, { resolve, reject, cancel: () => clearTimeout(timer) });
      this.#send({ id, method, params });
    });
  }

  notify(method: string): void {
    if (this.#ended === null) this.#send({ method });
  }

  close(): Promise<void> {
    if (this.#ended !== null) return Promise.resolve();
    return new Promise((resolve) => {
      this.#child.once("exit", () => resolve());
      this.#child.stdin.end();
      this.#child.kill("SIGTERM");
    });
  }
}

/** Liczy znaki wyniku `tools/call`: treść tekstową oraz bloki pozostałe w postaci przesyłanej klientowi. */
function measureResult(result: unknown): Measured {
  const blocks = isRecord(result) && Array.isArray(result["content"]) ? result["content"] : [];
  let text = "";
  let chars = 0;
  for (const block of blocks) {
    if (isRecord(block) && block["type"] === "text" && typeof block["text"] === "string") {
      text += (text === "" ? "" : "\n") + block["text"];
      chars += block["text"].length;
    } else {
      chars += JSON.stringify(block).length;
    }
  }
  return { text, textChars: text.length, chars, isError: isRecord(result) && result["isError"] === true };
}

function unavailable(reason: string, source: string): SideStatus {
  return { available: false, reason, startupMs: null, tools: 0, source };
}

/** Strona MCP pomiaru: serwer stdio uruchomiony raz, wywołania `tools/call` mierzone od wysłania do odpowiedzi. */
class McpSide implements BenchSide {
  status: SideStatus;
  readonly #client: McpClient | null;
  readonly #tools: Set<string>;
  readonly #timeoutMs: number;

  private constructor(status: SideStatus, client: McpClient | null, tools: Set<string>, timeoutMs: number) {
    this.status = status;
    this.#client = client;
    this.#tools = tools;
    this.#timeoutMs = timeoutMs;
  }

  static async open(options: McpOptions): Promise<McpSide> {
    const source = options.command.join(" ");
    const started = performance.now();
    const client = new McpClient(options);
    try {
      await client.request("initialize", { protocolVersion: PROTOCOL_VERSION, capabilities: {}, clientInfo: { name: "danaco-bench", version: "1.1.0" } });
      client.notify("notifications/initialized");
      const listed = await client.request("tools/list", {});
      const entries = isRecord(listed) && Array.isArray(listed["tools"]) ? listed["tools"] : [];
      const names = new Set(entries.flatMap((entry) => (isRecord(entry) && typeof entry["name"] === "string" ? [entry["name"]] : [])));
      const status: SideStatus = { available: true, reason: "", startupMs: performance.now() - started, tools: names.size, source };
      return new McpSide(status, client, names, options.timeoutMs);
    } catch (error) {
      await client.close();
      return new McpSide(unavailable(error instanceof Error ? error.message : String(error), source), null, new Set(), options.timeoutMs);
    }
  }

  has(tool: string): boolean {
    return this.#tools.has(tool);
  }

  async #call(tool: string, input: Record<string, unknown>): Promise<Measured> {
    if (this.#client === null) throw new Error(this.status.reason);
    return measureResult(await this.#client.request("tools/call", { name: tool, arguments: input }));
  }

  /** Zadanie przeniesione przez serwer w tło wymaga odpytywania; pomiar dolicza te wywołania i ich znaki. */
  async #collectBackground(id: string, started: number, sample: Measurement): Promise<void> {
    while (performance.now() - started < this.#timeoutMs) {
      await new Promise((resolve) => setTimeout(resolve, POLL_INTERVAL_MS));
      const output = await this.#call("Jobs", { action: "output", job_id: id });
      sample.extraCalls += 1;
      sample.chars += output.chars;
      sample.textChars += output.textChars;
      sample.text = output.text;
      sample.isError = output.isError;
      if (!RUNNING_MARK.test(output.text)) break;
    }
    sample.deliveryMs = performance.now() - started;
  }

  async measure(call: Step): Promise<Measurement> {
    const started = performance.now();
    const first = await this.#call(call.tool, call.arguments);
    const elapsed = performance.now() - started;
    const sample: Measurement = { returnMs: elapsed, deliveryMs: elapsed, chars: first.chars, textChars: first.textChars, fullChars: null, extraCalls: 0, isError: first.isError, text: first.text };
    const background = BACKGROUND_MARK.exec(first.text);
    if (background !== null && background[1] !== undefined) sample.id = background[1];
    if (background !== null && this.has("Jobs") && call.detach !== true) await this.#collectBackground(background[1] ?? "", started, sample);
    return sample;
  }

  async close(): Promise<void> {
    await this.#client?.close();
  }
}

export { McpClient, McpSide, measureResult };
export type { McpOptions };
