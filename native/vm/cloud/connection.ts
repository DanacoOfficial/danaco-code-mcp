// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import type { Socket, SocketHandler } from "bun";
import type { Clock } from "../../core/index.ts";
import type { Target } from "./endpoint.ts";

/**
 * Etap błędu: `connect` (nawiązanie połączenia, wolno ponowić), `auth` (odmowa uwierzytelnienia), `timeout` i `aborted`
 * (limit czasu operacji, zatrzymanie zadania), `refused` (odmowa chmury), `protocol`, `limit`, `archive`.
 */
type Stage = "connect" | "auth" | "timeout" | "aborted" | "refused" | "protocol" | "limit" | "archive";

class CloudError extends Error {
  readonly stage: Stage;

  constructor(stage: Stage, message: string) {
    super(message);
    this.stage = stage;
  }
}

const NEWLINE = 10;
const encoder = new TextEncoder();
const decoder = new TextDecoder();

/** Bajty odebrane z gniazda; czyta wiersze ramek i dane o znanej długości. */
class ByteQueue {
  #chunks: Uint8Array[] = [];
  #size = 0;
  #total = 0;
  #searched = 0;
  #ended = false;
  #failure: CloudError | null = null;
  #wake: (() => void) | null = null;

  push(chunk: Uint8Array): void {
    if (chunk.byteLength === 0) return;
    this.#chunks.push(chunk);
    this.#size += chunk.byteLength;
    this.#total += chunk.byteLength;
    this.#notify();
  }

  get total(): number {
    return this.#total;
  }

  end(failure: CloudError | null): void {
    this.#ended = true;
    this.#failure ??= failure;
    this.#notify();
  }

  get failure(): CloudError | null {
    return this.#failure;
  }

  get ended(): boolean {
    return this.#ended;
  }

  #notify(): void {
    const wake = this.#wake;
    this.#wake = null;
    wake?.();
  }

  #wait(): Promise<void> {
    return new Promise((resolve) => {
      this.#wake = resolve;
    });
  }

  /** Pozycja znaku końca wiersza; bajty przejrzane bez wyniku nie są przeglądane ponownie przy długiej ramce. */
  #newline(): number {
    let offset = 0;
    for (const chunk of this.#chunks) {
      if (offset + chunk.byteLength > this.#searched) {
        const found = chunk.indexOf(NEWLINE, Math.max(this.#searched - offset, 0));
        if (found >= 0) return offset + found;
      }
      offset += chunk.byteLength;
    }
    this.#searched = offset;
    return -1;
  }

  #take(count: number): Uint8Array {
    this.#searched = Math.max(this.#searched - count, 0);
    const first = this.#chunks[0];
    if (first !== undefined && first.byteLength >= count) {
      this.#chunks[0] = first.subarray(count);
      if (first.byteLength === count) this.#chunks.shift();
      this.#size -= count;
      return first.subarray(0, count);
    }
    const out = new Uint8Array(count);
    let filled = 0;
    while (filled < count) {
      const chunk = this.#chunks[0] as Uint8Array;
      const part = Math.min(chunk.byteLength, count - filled);
      out.set(chunk.subarray(0, part), filled);
      filled += part;
      if (part === chunk.byteLength) this.#chunks.shift();
      else this.#chunks[0] = chunk.subarray(part);
    }
    this.#size -= count;
    return out;
  }

  /** Następny wiersz bez znaku końca; `null` po zamknięciu bez danych. Wiersz dłuższy niż `max` jest błędem protokołu. */
  async line(max: number): Promise<string | null> {
    for (;;) {
      if (this.#failure !== null) throw this.#failure;
      const end = this.#newline();
      if (end >= 0) {
        if (end > max) throw new CloudError("limit", "wiersz odpowiedzi przekracza " + max + " bajtów");
        const line = this.#take(end + 1);
        return decoder.decode(line.subarray(0, end));
      }
      if (this.#size > max) throw new CloudError("limit", "wiersz odpowiedzi przekracza " + max + " bajtów");
      if (this.#ended) {
        if (this.#size === 0) return null;
        throw new CloudError("protocol", "urwany wiersz odpowiedzi");
      }
      await this.#wait();
    }
  }

  async bytes(count: number): Promise<Uint8Array> {
    for (;;) {
      if (this.#failure !== null) throw this.#failure;
      if (this.#size >= count) return this.#take(count);
      if (this.#ended) throw new CloudError("protocol", "urwane dane odpowiedzi");
      await this.#wait();
    }
  }
}

interface ConnectOptions {
  target: Target;
  clock: Clock;
  signal: AbortSignal;
  connectTimeoutMs: number;
}

/** Przyczyna przerwania z sygnału operacji: limit czasu albo zatrzymanie zadania. */
function abortReason(signal: AbortSignal): CloudError {
  return signal.reason instanceof CloudError ? signal.reason : new CloudError("aborted", "operacja przerwana");
}

/** Otwarte połączenie z chmurą: zapis z obsługą przeciwciśnienia, odczyt wierszy i danych, liczniki bajtów. */
class BrokerConnection {
  readonly #socket: Socket<undefined>;
  readonly #queue: ByteQueue;
  readonly #signal: AbortSignal;
  #drained: (() => void) | null = null;
  sent = 0;

  constructor(socket: Socket<undefined>, queue: ByteQueue, signal: AbortSignal) {
    this.#socket = socket;
    this.#queue = queue;
    this.#signal = signal;
    signal.addEventListener("abort", this.#onAbort, { once: true });
  }

  readonly #onAbort = (): void => this.fail(abortReason(this.#signal));

  get received(): number {
    return this.#queue.total;
  }

  drain(): void {
    const drained = this.#drained;
    this.#drained = null;
    drained?.();
  }

  /** Kończy połączenie błędem: oczekujący odczyt i zapis dostają ten błąd. */
  fail(error: CloudError): void {
    this.#queue.end(error);
    this.drain();
    this.#socket.terminate();
  }

  async write(bytes: Uint8Array): Promise<void> {
    let offset = 0;
    while (offset < bytes.byteLength) {
      if (this.#queue.failure !== null) throw this.#queue.failure;
      if (this.#queue.ended) throw new CloudError("protocol", "połączenie z chmurą zamknięte podczas wysyłania");
      offset += Math.max(this.#socket.write(bytes.subarray(offset)), 0);
      if (offset < bytes.byteLength) await new Promise<void>((resolve) => (this.#drained = resolve));
    }
    this.sent += bytes.byteLength;
  }

  line(max: number): Promise<string | null> {
    return this.#queue.line(max);
  }

  bytes(count: number): Promise<Uint8Array> {
    return this.#queue.bytes(count);
  }

  close(): void {
    this.#signal.removeEventListener("abort", this.#onAbort);
    this.#socket.end();
  }
}

/** Opis błędu nawiązania połączenia bez szczegółów obiektu błędu. */
function connectText(error: unknown): string {
  const code = typeof error === "object" && error !== null && "code" in error ? String((error as { code: unknown }).code) : "";
  const known: Record<string, string> = { ENOENT: "brak gniazda", ECONNREFUSED: "połączenie odrzucone", EACCES: "brak dostępu do gniazda", ETIMEDOUT: "brak odpowiedzi hosta" };
  return known[code] ?? (error instanceof Error ? error.message : String(error));
}

/**
 * Nawiązuje połączenie w limicie czasu; dla tls czeka na uzgodnienie z weryfikacją certyfikatu (zapis przed nim
 * Bun odrzuca), dla unix i tcp na otwarcie gniazda.
 */
function connect(options: ConnectOptions): Promise<BrokerConnection> {
  const { target, clock, signal } = options;
  const endpoint = target.endpoint;
  const queue = new ByteQueue();
  return new Promise((resolve, reject) => {
    let socket: Socket<undefined> | null = null;
    let connection: BrokerConnection | null = null;
    let ready = false;
    let settled = false;
    const finish = (error: CloudError | null): void => {
      if (settled || (error === null && (socket === null || !ready))) return;
      settled = true;
      cancelTimer();
      signal.removeEventListener("abort", onAbort);
      if (error !== null) {
        queue.end(error);
        socket?.terminate();
        reject(error);
        return;
      }
      connection = new BrokerConnection(socket as Socket<undefined>, queue, signal);
      resolve(connection);
    };
    const opened = (): void => {
      ready = true;
      finish(null);
    };
    const onAbort = (): void => finish(abortReason(signal));
    const cancelTimer = clock.setTimeout(() => finish(new CloudError("connect", "brak połączenia w " + options.connectTimeoutMs / 1000 + " s")), options.connectTimeoutMs);
    const handlers: SocketHandler<undefined> = {
      open: () => {
        if (endpoint.kind !== "tls") opened();
      },
      data: (_socket, chunk) => queue.push(chunk),
      drain: () => connection?.drain(),
      close: (_socket, error) => {
        finish(new CloudError("connect", "połączenie zamknięte przed nawiązaniem"));
        queue.end(error === undefined ? null : new CloudError("protocol", "połączenie z chmurą przerwane: " + error.message));
        connection?.drain();
      },
      error: (_socket, error) => queue.end(new CloudError("protocol", "błąd połączenia z chmurą: " + error.message)),
      ...(endpoint.kind === "tls"
        ? {
            handshake: (_socket: Socket<undefined>, success: boolean, failure: Error | null) => {
              if (success && failure === null) opened();
              else finish(new CloudError("connect", "certyfikat chmury odrzucony: " + (failure?.message ?? "brak zaufania")));
            },
          }
        : {}),
    };
    if (signal.aborted) {
      onAbort();
      return;
    }
    signal.addEventListener("abort", onAbort, { once: true });
    const connecting =
      endpoint.kind === "unix"
        ? Bun.connect({ unix: endpoint.path, socket: handlers })
        : Bun.connect({
            hostname: endpoint.host,
            port: endpoint.port,
            socket: handlers,
            ...(endpoint.kind === "tls" ? { tls: { rejectUnauthorized: true, ...(target.ca === "" ? {} : { ca: target.ca }), ...(target.serverName === "" ? {} : { serverName: target.serverName }) } } : {}),
          });
    connecting.then(
      (created) => {
        socket = created;
        if (settled) created.terminate();
        else finish(null);
      },
      (error: unknown) => finish(new CloudError("connect", connectText(error))),
    );
  });
}

function encodeLine(value: Record<string, unknown>): Uint8Array {
  return encoder.encode(JSON.stringify(value) + "\n");
}

/** Ramka odpowiedzi jako obiekt JSON z polem `typ`. */
function parseFrame(line: string): Record<string, unknown> {
  let value: unknown;
  try {
    value = JSON.parse(line);
  } catch {
    throw new CloudError("protocol", "ramka odpowiedzi nie jest JSON");
  }
  if (typeof value !== "object" || value === null || Array.isArray(value)) throw new CloudError("protocol", "ramka odpowiedzi musi być obiektem");
  return value as Record<string, unknown>;
}

interface AuthRequest {
  line: Record<string, unknown>;
  timeoutMs: number;
  frameMax: number;
  clock: Clock;
}

const CLOSED_BEFORE_AUTH = "połączenie zamknięte przed uwierzytelnieniem";

/** Wiersz uwierzytelnienia i odpowiedź `uwierzytelniono`; zamknięcie przed odpowiedzią jest błędem nawiązania połączenia. */
async function authenticate(connection: BrokerConnection, request: AuthRequest): Promise<void> {
  const cancel = request.clock.setTimeout(() => connection.fail(new CloudError("connect", "brak odpowiedzi na uwierzytelnienie w " + request.timeoutMs / 1000 + " s")), request.timeoutMs);
  let line: string | null;
  try {
    await connection.write(encodeLine(request.line));
    line = await connection.line(request.frameMax);
  } catch (error) {
    throw error instanceof CloudError && error.stage === "protocol" ? new CloudError("connect", CLOSED_BEFORE_AUTH) : error;
  } finally {
    cancel();
  }
  if (line === null) throw new CloudError("connect", CLOSED_BEFORE_AUTH);
  const frame = parseFrame(line);
  if (frame["typ"] === "uwierzytelniono") return;
  if (frame["typ"] === "koniec") throw new CloudError("auth", "chmura odrzuciła uwierzytelnienie: " + String(frame["blad"] ?? "bez powodu"));
  throw new CloudError("auth", "nieoczekiwana odpowiedź na uwierzytelnienie");
}

interface ExchangeOptions {
  data?: Uint8Array;
  headerMax: number;
  frameMax: number;
  dataMax: number;
  progress(text: string): void;
  output(text: string): void;
}

interface Reply {
  ok: boolean;
  result: unknown;
  error: string;
  data: Uint8Array[];
}

/** Żądanie (wiersz JSON i opcjonalne dane) oraz ramki odpowiedzi do ramki `koniec`. */
async function exchange(connection: BrokerConnection, header: Record<string, unknown>, options: ExchangeOptions): Promise<Reply> {
  const line = encodeLine(options.data === undefined ? header : { ...header, rozmiar: options.data.byteLength });
  if (line.byteLength > options.headerMax) throw new CloudError("limit", "nagłówek żądania ma " + line.byteLength + " bajtów, limit " + options.headerMax);
  await connection.write(line);
  let unsent: CloudError | null = null;
  try {
    if (options.data !== undefined) await connection.write(options.data);
  } catch (error) {
    if (!(error instanceof CloudError) || error.stage !== "protocol") throw error;
    unsent = error;
  }
  const data: Uint8Array[] = [];
  let total = 0;
  for (;;) {
    const row = await connection.line(options.frameMax);
    if (row === null) throw unsent ?? new CloudError("protocol", "połączenie z chmurą przerwane przed końcem operacji");
    const frame = parseFrame(row);
    if (frame["typ"] === "wyjscie") options.output(String(frame["tekst"] ?? ""));
    else if (frame["typ"] === "postep") options.progress(String(frame["tekst"] ?? ""));
    else if (frame["typ"] === "koniec") return { ok: frame["ok"] === true, result: frame["wynik"] ?? null, error: String(frame["blad"] ?? ""), data };
    else if (frame["typ"] === "dane") {
      const size = Number(frame["rozmiar"] ?? 0);
      if (!Number.isInteger(size) || size < 0) throw new CloudError("protocol", "niepoprawny rozmiar danych odpowiedzi");
      total += size;
      if (total > options.dataMax) throw new CloudError("limit", "dane odpowiedzi przekraczają limit " + Math.floor(options.dataMax / (1024 * 1024)) + " MB");
      data.push(await connection.bytes(size));
    }
  }
}

export { CloudError, ByteQueue, BrokerConnection, abortReason, connect, authenticate, exchange, encodeLine, parseFrame };
export type { Stage, ConnectOptions, AuthRequest, ExchangeOptions, Reply };
