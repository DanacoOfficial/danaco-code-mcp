// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0
import { spawn } from "node:child_process";

/** Komunikat JSON-RPC protokołu serwera języka. */
interface RpcMessage {
  jsonrpc?: string;
  id?: number | string | null;
  method?: string;
  params?: unknown;
  result?: unknown;
  error?: { code?: number; message?: string };
}

/** Dwukierunkowy kanał bajtowy do serwera języka; w testach zastępowany serwerem w pamięci. */
interface Transport {
  pid: number;
  write(data: Uint8Array): void;
  onData(listener: (chunk: Uint8Array) => void): void;
  onExit(listener: () => void): void;
  kill(): void;
}

type Launcher = (argv: readonly string[], cwd: string, env: Record<string, string>) => Transport;

const HEADER_END = new Uint8Array([13, 10, 13, 10]);
const MESSAGE_BYTES_MAX = 64 * 1024 * 1024;

function encodeMessage(message: RpcMessage): Uint8Array {
  const body = new TextEncoder().encode(JSON.stringify(message));
  const head = new TextEncoder().encode("Content-Length: " + String(body.length) + "\r\n\r\n");
  const frame = new Uint8Array(head.length + body.length);
  frame.set(head, 0);
  frame.set(body, head.length);
  return frame;
}

function indexOfBytes(buffer: Uint8Array, needle: Uint8Array): number {
  outer: for (let index = 0; index <= buffer.length - needle.length; index += 1) {
    for (let offset = 0; offset < needle.length; offset += 1) if (buffer[index + offset] !== needle[offset]) continue outer;
    return index;
  }
  return -1;
}

/** Składa ramki `Content-Length` z dowolnie pociętego strumienia bajtów. */
class MessageDecoder {
  #buffer: Uint8Array = new Uint8Array(0);

  push(chunk: Uint8Array): RpcMessage[] {
    const joined = new Uint8Array(this.#buffer.length + chunk.length);
    joined.set(this.#buffer, 0);
    joined.set(chunk, this.#buffer.length);
    this.#buffer = joined;
    const messages: RpcMessage[] = [];
    for (;;) {
      const message = this.#next();
      if (message === undefined) return messages;
      if (message !== null) messages.push(message);
    }
  }

  /** Zwraca komunikat, `null` dla ramki odrzuconej albo `undefined`, gdy bufor nie zawiera pełnej ramki. */
  #next(): RpcMessage | null | undefined {
    const headerEnd = indexOfBytes(this.#buffer, HEADER_END);
    if (headerEnd < 0) return undefined;
    const header = new TextDecoder().decode(this.#buffer.subarray(0, headerEnd));
    const length = Number(/content-length:\s*(\d+)/i.exec(header)?.[1] ?? Number.NaN);
    const bodyStart = headerEnd + HEADER_END.length;
    if (!Number.isFinite(length) || length > MESSAGE_BYTES_MAX) {
      this.#buffer = this.#buffer.subarray(bodyStart);
      return null;
    }
    if (this.#buffer.length < bodyStart + length) return undefined;
    const body = new TextDecoder().decode(this.#buffer.subarray(bodyStart, bodyStart + length));
    this.#buffer = this.#buffer.subarray(bodyStart + length);
    try {
      const parsed: unknown = JSON.parse(body);
      return typeof parsed === "object" && parsed !== null ? (parsed as RpcMessage) : null;
    } catch {
      return null;
    }
  }
}

/** Uruchamia serwer języka jako proces potomny ze standardowym wejściem i wyjściem w roli kanału. */
const processLauncher: Launcher = (argv, cwd, env) => {
  const child = spawn(argv[0] ?? "", argv.slice(1), { cwd, env, stdio: ["pipe", "pipe", "ignore"] });
  child.stdin.on("error", () => undefined);
  return {
    pid: child.pid ?? 0,
    write: (data) => {
      if (child.stdin.writable) child.stdin.write(data);
    },
    onData: (listener) => {
      child.stdout.on("data", (chunk: Uint8Array) => listener(chunk));
    },
    onExit: (listener) => {
      child.once("exit", listener);
      child.once("error", listener);
    },
    kill: () => {
      child.kill("SIGTERM");
    },
  };
};

export { encodeMessage, MessageDecoder, processLauncher };
export type { RpcMessage, Transport, Launcher };
