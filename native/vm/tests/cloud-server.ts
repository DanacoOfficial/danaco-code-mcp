// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { mkdirSync, mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import type { Socket, SocketHandler } from "bun";
import { systemClock } from "../../core/index.ts";
import type { Clock, ToolContext } from "../../core/index.ts";
import type { BackendCall } from "../backend.ts";
import type { VmRequest } from "../requests.ts";
import { readVmSettings } from "../settings.ts";

type Fields = Record<string, unknown>;

const made: string[] = [];

/** Katalog tymczasowy testów chmury w `$TMPDIR`; usuwa go `removeCloudDirectories`. */
function cloudDirectory(prefix = "danaco-vm-cloud-"): string {
  const directory = mkdtempSync(join(process.env["TMPDIR"] ?? tmpdir(), prefix));
  made.push(directory);
  return directory;
}

function removeCloudDirectories(): void {
  for (const directory of made.splice(0)) rmSync(directory, { recursive: true, force: true });
}

/** Żądanie odebrane przez serwer zastępczy: wiersz uwierzytelnienia (tls, tcp), nagłówek i dane. */
interface Received {
  auth: Fields | null;
  header: Fields;
  data: Uint8Array | null;
}

/** Odpowiedź serwera zastępczego: ramki pośrednie, dane i ramka `koniec`; `hang` nie odpowiada wcale. */
interface Answer {
  frames?: Fields[];
  data?: Uint8Array[];
  ok?: boolean;
  wynik?: unknown;
  blad?: string;
  hang?: boolean;
}

type Responder = (header: Fields, data: Uint8Array | null) => Answer | Promise<Answer>;

interface ServerOptions {
  token?: string;
  tls?: { cert: string; key: string };
  /** Liczba pierwszych połączeń zamykanych od razu po przyjęciu (próba ponowienia nawiązania połączenia). */
  drop?: number;
  /** Limit danych żądania: większe dane dostają odmowę zaraz po nagłówku i zamknięcie bez czytania danych, jak w brokerze. */
  uploadLimit?: number;
}

interface Peer {
  buffer: Buffer;
  stage: "auth" | "header" | "data" | "answered";
  auth: Fields | null;
  header: Fields;
  need: number;
  pending: Uint8Array[];
  /** Zamknięcie po wysłaniu całej odpowiedzi: dane czekające na `drain` nie mogą przepaść. */
  closing: boolean;
}

const encoder = new TextEncoder();

function line(fields: Fields): Uint8Array {
  return encoder.encode(JSON.stringify(fields) + "\n");
}

function flush(socket: Socket<Peer>): void {
  const peer = socket.data;
  while (peer.pending.length > 0) {
    const chunk = peer.pending[0] as Uint8Array;
    const written = Math.max(socket.write(chunk), 0);
    if (written < chunk.byteLength) {
      peer.pending[0] = chunk.subarray(written);
      return;
    }
    peer.pending.shift();
  }
  if (peer.closing) socket.end();
}

function finish(socket: Socket<Peer>): void {
  socket.data.closing = true;
  if (socket.data.pending.length === 0) socket.end();
}

/** Serwer zastępczy chmury maszyn Danaco na gnieździe uniksowym, 127.0.0.1 albo TLS na 127.0.0.1. */
class CloudServer {
  readonly received: Received[] = [];
  readonly endpoint: string;
  connections = 0;
  readonly #responders = new Map<string, Responder>();
  readonly #options: ServerOptions;
  readonly #stop: () => void;

  constructor(target: { unix: string } | { tcp: true }, options: ServerOptions = {}) {
    this.#options = options;
    const socket: SocketHandler<Peer> = {
      open: (client) => {
        this.connections += 1;
        client.data = { buffer: Buffer.alloc(0), stage: options.token === undefined ? "header" : "auth", auth: null, header: {}, need: 0, pending: [], closing: false };
        if (this.connections <= (options.drop ?? 0)) client.end();
      },
      data: (client, chunk) => {
        client.data.buffer = Buffer.concat([client.data.buffer, chunk]);
        void this.#advance(client);
      },
      drain: (client) => flush(client),
    };
    if ("unix" in target) {
      const listener = Bun.listen<Peer>({ unix: target.unix, socket });
      this.endpoint = "unix://" + target.unix;
      this.#stop = () => listener.stop(true);
    } else {
      const listener = Bun.listen<Peer>({ hostname: "127.0.0.1", port: 0, socket, ...(options.tls === undefined ? {} : { tls: options.tls }) });
      this.endpoint = (options.tls === undefined ? "tcp" : "tls") + "://127.0.0.1:" + listener.port;
      this.#stop = () => listener.stop(true);
    }
  }

  on(op: string, responder: Responder | Answer): this {
    this.#responders.set(op, typeof responder === "function" ? responder : () => responder);
    return this;
  }

  of(op: string): Received[] {
    return this.received.filter((item) => item.header["op"] === op);
  }

  stop(): void {
    this.#stop();
  }

  #send(client: Socket<Peer>, bytes: Uint8Array): void {
    client.data.pending.push(bytes);
    if (client.data.pending.length === 1) flush(client);
  }

  #takeLine(peer: Peer): Fields | null {
    const end = peer.buffer.indexOf(10);
    if (end < 0) return null;
    const text = peer.buffer.subarray(0, end).toString("utf8");
    peer.buffer = peer.buffer.subarray(end + 1);
    return JSON.parse(text) as Fields;
  }

  async #advance(client: Socket<Peer>): Promise<void> {
    const peer = client.data;
    if (peer.stage === "auth") {
      const auth = this.#takeLine(peer);
      if (auth === null) return;
      peer.auth = auth;
      if (auth["token"] !== this.#options.token) {
        peer.stage = "answered";
        this.#send(client, line({ typ: "koniec", ok: false, blad: "nieznany token" }));
        client.end();
        return;
      }
      peer.stage = "header";
      this.#send(client, line({ typ: "uwierzytelniono" }));
    }
    if (peer.stage === "header") {
      const header = this.#takeLine(peer);
      if (header === null) return;
      peer.header = header;
      peer.need = Number(header["rozmiar"] ?? 0);
      peer.stage = "data";
      const limit = this.#options.uploadLimit;
      if (limit !== undefined && peer.need > limit) {
        peer.stage = "answered";
        this.received.push({ auth: peer.auth, header, data: null });
        this.#send(client, line({ typ: "koniec", ok: false, blad: "archiwum: od 1 bajta do " + limit + " bajtów" }));
        finish(client);
        return;
      }
    }
    if (peer.stage !== "data" || peer.buffer.byteLength < peer.need) return;
    peer.stage = "answered";
    const data = peer.need > 0 ? new Uint8Array(peer.buffer.subarray(0, peer.need)) : null;
    this.received.push({ auth: peer.auth, header: peer.header, data });
    await this.#answer(client, peer.header, data);
  }

  async #answer(client: Socket<Peer>, header: Fields, data: Uint8Array | null): Promise<void> {
    const fallback: Responder = () => ({ wynik: { op: header["op"] } });
    const answer = await (this.#responders.get(String(header["op"])) ?? fallback)(header, data);
    for (const frame of answer.frames ?? []) this.#send(client, line(frame));
    if (answer.hang === true) return;
    for (const bytes of answer.data ?? []) {
      this.#send(client, line({ typ: "dane", rozmiar: bytes.byteLength }));
      this.#send(client, bytes);
    }
    const ok = answer.ok ?? answer.blad === undefined;
    this.#send(client, line(ok ? { typ: "koniec", ok: true, wynik: answer.wynik ?? null } : { typ: "koniec", ok: false, blad: answer.blad ?? "" }));
    finish(client);
  }
}

interface ContextOptions {
  clock?: Clock;
  signal?: AbortSignal;
  allow?: boolean;
  tool?: string;
}

/** Kontekst narzędzia wystarczający backendowi chmury: środowisko, zegar, sygnał, obszar sesji i kontrola uprawnień. */
function cloudContext(given: Record<string, string>, options: ContextOptions = {}): ToolContext & { asked: string[] } {
  const dir = cloudDirectory("danaco-vm-cloud-session-");
  const closed = "unix://" + join(dir, "brak.sock");
  const env = { ...Object.fromEntries(["LINUX", "WINDOWS", "ANDROID", "DESIGN_STUDIO"].map((name) => ["DANACO_VM_CLOUD_" + name + "_ENDPOINT", closed])), ...given };
  const asked: string[] = [];
  const area = (program: string): string => {
    const path = join(dir, "native", program);
    mkdirSync(path, { recursive: true });
    return path;
  };
  const context = {
    env,
    clock: options.clock ?? systemClock,
    signal: options.signal ?? new AbortController().signal,
    session: { dir, id: "sesja-testowa", area, path: (...segments: string[]) => join(dir, ...segments) },
    call: { id: "work-1", tool: options.tool ?? "VmLinuxExec", command: null, role: null },
    permission: async (request: { target?: string }) => {
      asked.push(request.target ?? "");
      return options.allow === false ? { behavior: "deny", reason: "odmowa testowa" } : { behavior: "allow" };
    },
    emit: () => undefined,
    asked,
  };
  return context as unknown as ToolContext & { asked: string[] };
}

interface Recorded {
  call: BackendCall;
  progress: string[];
  lines: string[];
}

function backendCall(context: ToolContext, request: VmRequest): Recorded {
  const progress: string[] = [];
  const lines: string[] = [];
  const call: BackendCall = { request, context, settings: readVmSettings(context.env), progress: (text) => progress.push(text), output: (text) => lines.push(text) };
  return { call, progress, lines };
}

function vmRequest(environment: VmRequest["environment"], operation: VmRequest["operation"], extra: Partial<VmRequest> = {}): VmRequest {
  return { environment, vmSession: "abcd1234", profile: "", timeoutS: 30, operation, ...extra };
}

export { CloudServer, cloudDirectory, removeCloudDirectories, cloudContext, backendCall, vmRequest };
export type { Received, Answer, Responder, ServerOptions, Recorded };
