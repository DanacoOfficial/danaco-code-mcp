// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0
import { pathToFileURL } from "node:url";
import { ToolError } from "../core/index.ts";
import type { Clock } from "../core/index.ts";
import { MessageDecoder, encodeMessage } from "./protocol.ts";
import type { RpcMessage, Transport } from "./protocol.ts";

interface PendingRequest {
  resolve(value: unknown): void;
  reject(error: Error): void;
  cancel(): void;
}

interface OpenDocument {
  version: number;
  text: string;
}

interface PublishedDiagnostics {
  version: number;
  items: unknown[];
}

const CLIENT_CAPABILITIES = {
  textDocument: {
    synchronization: { didSave: false },
    hover: { contentFormat: ["markdown", "plaintext"] },
    definition: { linkSupport: true },
    typeDefinition: { linkSupport: true },
    implementation: { linkSupport: true },
    documentSymbol: { hierarchicalDocumentSymbolSupport: true },
    publishDiagnostics: { versionSupport: true },
    rename: { prepareSupport: false },
    callHierarchy: {},
    codeAction: { codeActionLiteralSupport: { codeActionKind: { valueSet: ["quickfix", "refactor", "source"] } } },
  },
  workspace: { configuration: true, workspaceFolders: true, symbol: {}, workspaceEdit: { documentChanges: true } },
  window: { workDoneProgress: true },
};

function fileUri(path: string): string {
  return pathToFileURL(path).href;
}

/** Klient jednego serwera języka: żądania z limitem czasu, synchronizacja dokumentów i zbieranie diagnostyki. */
class LspClient {
  readonly name: string;
  readonly pid: number;
  capabilities: Record<string, unknown> = {};
  closed = false;
  /** Odbiorca notatek postępu indeksowania serwera; ustawiany na czas wywołania narzędzia. */
  onProgress: ((note: string) => void) | null = null;
  readonly #transport: Transport;
  readonly #clock: Clock;
  readonly #decoder = new MessageDecoder();
  readonly #pending = new Map<number, PendingRequest>();
  readonly #documents = new Map<string, OpenDocument>();
  readonly #published = new Map<string, PublishedDiagnostics>();
  readonly #waiters = new Map<string, Array<(items: unknown[]) => void>>();
  #nextId = 1;

  constructor(transport: Transport, clock: Clock, name: string) {
    this.#transport = transport;
    this.#clock = clock;
    this.name = name;
    this.pid = transport.pid;
    transport.onData((chunk) => {
      for (const message of this.#decoder.push(chunk)) this.#handle(message);
    });
    transport.onExit(() => this.#fail("Serwer języka " + name + " zakończył pracę."));
  }

  #send(message: RpcMessage): void {
    if (!this.closed) this.#transport.write(encodeMessage({ jsonrpc: "2.0", ...message }));
  }

  #fail(reason: string): void {
    if (this.closed) return;
    this.closed = true;
    for (const pending of this.#pending.values()) {
      pending.cancel();
      pending.reject(new ToolError("lsp_closed", reason));
    }
    this.#pending.clear();
  }

  #handle(message: RpcMessage): void {
    if (message.method !== undefined && message.id !== undefined && message.id !== null) return this.#answer(message);
    if (message.method !== undefined) return this.#notification(message.method, message.params);
    const pending = typeof message.id === "number" ? this.#pending.get(message.id) : undefined;
    if (pending === undefined || typeof message.id !== "number") return;
    this.#pending.delete(message.id);
    pending.cancel();
    if (message.error !== undefined) pending.reject(new ToolError("lsp_error", message.error.message ?? "błąd serwera języka"));
    else pending.resolve(message.result ?? null);
  }

  /** Odpowiada na żądania serwera, bez których część serwerów wstrzymuje pracę. */
  #answer(message: RpcMessage): void {
    const id = message.id ?? null;
    if (message.method === "workspace/configuration") {
      const items = (message.params as { items?: unknown[] } | undefined)?.items ?? [];
      this.#send({ id, result: items.map(() => null) });
      return;
    }
    this.#send({ id, result: null });
  }

  #notification(method: string, params: unknown): void {
    if (method === "textDocument/publishDiagnostics") {
      const data = params as { uri?: string; version?: number; diagnostics?: unknown[] };
      if (typeof data.uri !== "string") return;
      const items = Array.isArray(data.diagnostics) ? data.diagnostics : [];
      this.#published.set(data.uri, { version: data.version ?? this.#documents.get(data.uri)?.version ?? 0, items });
      for (const waiter of this.#waiters.get(data.uri) ?? []) waiter(items);
      this.#waiters.delete(data.uri);
      return;
    }
    if (method === "$/progress" && this.onProgress !== null) {
      const value = (params as { value?: { kind?: string; title?: string; message?: string; percentage?: number } } | undefined)?.value;
      const note = [value?.title, value?.message, value?.percentage === undefined ? undefined : String(value.percentage) + "%"].filter((part) => part !== undefined && part !== "").join(" ");
      if (note !== "") this.onProgress(this.name + ": " + note);
    }
  }

  /** Wysyła żądanie; po limicie czasu anuluje je po stronie serwera i zgłasza `lsp_timeout`. */
  request(method: string, params: unknown, timeoutMs: number): Promise<unknown> {
    if (this.closed) return Promise.reject(new ToolError("lsp_closed", "Serwer języka " + this.name + " nie działa."));
    const id = this.#nextId;
    this.#nextId += 1;
    return new Promise<unknown>((resolve, reject) => {
      const cancel = this.#clock.setTimeout(() => {
        this.#pending.delete(id);
        this.#send({ method: "$/cancelRequest", params: { id } });
        reject(new ToolError("lsp_timeout", "Serwer języka " + this.name + " nie odpowiedział w limicie czasu."));
      }, timeoutMs);
      this.#pending.set(id, { resolve, reject, cancel });
      this.#send({ id, method, params });
    });
  }

  notify(method: string, params: unknown): void {
    this.#send({ method, params });
  }

  async initialize(root: string, timeoutMs: number, initializationOptions?: unknown): Promise<void> {
    const rootUri = fileUri(root);
    const result = (await this.request("initialize", { processId: process.pid, rootUri, rootPath: root, workspaceFolders: [{ uri: rootUri, name: root }], capabilities: CLIENT_CAPABILITIES, ...(initializationOptions === undefined ? {} : { initializationOptions }) }, timeoutMs)) as { capabilities?: Record<string, unknown> } | null;
    this.capabilities = result?.capabilities ?? {};
    this.notify("initialized", {});
  }

  supports(capability: string): boolean {
    const value = this.capabilities[capability];
    return value !== undefined && value !== null && value !== false;
  }

  /** Otwiera dokument albo przesyła nową treść; zwraca `true`, gdy treść została wysłana. */
  sync(path: string, languageId: string, text: string): boolean {
    const uri = fileUri(path);
    const known = this.#documents.get(uri);
    if (known === undefined) {
      this.#documents.set(uri, { version: 1, text });
      this.notify("textDocument/didOpen", { textDocument: { uri, languageId, version: 1, text } });
      return true;
    }
    if (known.text === text) return false;
    known.version += 1;
    known.text = text;
    this.notify("textDocument/didChange", { textDocument: { uri, version: known.version }, contentChanges: [{ text }] });
    return true;
  }

  /** Diagnostyka dokumentu zsynchronizowanego wcześniej; `null`, gdy serwer nie przysłał jej w limicie czasu. */
  async diagnostics(path: string, timeoutMs: number): Promise<unknown[] | null> {
    const uri = fileUri(path);
    if (this.supports("diagnosticProvider")) {
      const report = (await this.request("textDocument/diagnostic", { textDocument: { uri } }, timeoutMs)) as { items?: unknown[] } | null;
      return Array.isArray(report?.items) ? report.items : [];
    }
    const version = this.#documents.get(uri)?.version ?? 0;
    const published = this.#published.get(uri);
    if (published !== undefined && published.version >= version) return published.items;
    return new Promise<unknown[] | null>((resolve) => {
      const cancel = this.#clock.setTimeout(() => resolve(null), timeoutMs);
      const waiters = this.#waiters.get(uri) ?? [];
      waiters.push((items) => {
        cancel();
        resolve(items);
      });
      this.#waiters.set(uri, waiters);
    });
  }

  close(): void {
    if (this.closed) return;
    this.#send({ id: this.#nextId, method: "shutdown", params: null });
    this.#send({ method: "exit", params: null });
    this.#fail("Serwer języka " + this.name + " został zamknięty.");
    this.#transport.kill();
  }
}

export { LspClient, fileUri };
