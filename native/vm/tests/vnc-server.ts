// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import type { Socket, TCPSocketListener } from "bun";
import { vncAuthResponse } from "../local/cipher.ts";

/** Sposób odpowiedzi na żądanie pełnego ekranu. */
type UpdateMode = "raw" | "split" | "copy" | "resize" | "hextile";

interface VncServerOptions {
  /** Powitanie serwera; `null` oznacza serwer, który po połączeniu milczy. */
  greeting?: string | null;
  /** Typy zabezpieczeń oferowane (3.7, 3.8) albo narzucone pierwszym elementem (3.3); pusta lista to odmowa z powodem. */
  security?: number[];
  password?: string;
  width?: number;
  height?: number;
  name?: string;
  mode?: UpdateMode;
  /** Dzwonek, paleta i schowek serwera przed pierwszą aktualizacją ekranu. */
  noise?: boolean;
  /** Komunikat serwera o nieznanym typie zamiast aktualizacji. */
  unknownMessage?: boolean;
  /** Zamknięcie połączenia po pierwszym zdarzeniu wskaźnika. */
  closeOnPointer?: boolean;
}

type ClientEvent =
  | { type: "version"; text: string }
  | { type: "security"; value: number }
  | { type: "auth"; ok: boolean }
  | { type: "init"; shared: number }
  | { type: "pixel-format"; bytes: number[] }
  | { type: "encodings"; list: number[] }
  | { type: "request"; incremental: number; x: number; y: number; width: number; height: number }
  | { type: "key"; down: number; keysym: number; bytes: number[] }
  | { type: "pointer"; mask: number; x: number; y: number; bytes: number[] };

/** Piksel wzorcowy ekranu serwera: kanały zależne od położenia, żeby dekodowanie wykryło przesunięcie i zamianę kanałów. */
function samplePixel(x: number, y: number): [number, number, number] {
  return [(x * 10) % 256, (y * 20) % 256, (x + y * 3) % 256];
}

class Inbox {
  #chunks: Uint8Array[] = [];
  #size = 0;
  #waiter: { size: number; resolve: (bytes: Uint8Array) => void; reject: (error: Error) => void } | null = null;
  #closed = false;

  push(data: Uint8Array): void {
    this.#chunks.push(data.slice());
    this.#size += data.length;
    this.#pump();
  }

  close(): void {
    this.#closed = true;
    this.#waiter?.reject(new Error("closed"));
    this.#waiter = null;
  }

  #pump(): void {
    const waiter = this.#waiter;
    if (waiter === null || this.#size < waiter.size) return;
    const joined = Buffer.concat(this.#chunks);
    this.#chunks = [joined.subarray(waiter.size)];
    this.#size -= waiter.size;
    this.#waiter = null;
    waiter.resolve(joined.subarray(0, waiter.size));
  }

  read(size: number): Promise<Uint8Array> {
    if (this.#closed) return Promise.reject(new Error("closed"));
    return new Promise((resolve, reject) => {
      this.#waiter = { size, resolve, reject };
      this.#pump();
    });
  }
}

function u16(value: number): number[] {
  return [(value >> 8) & 255, value & 255];
}

function u32(value: number): number[] {
  return [(value >>> 24) & 255, (value >>> 16) & 255, (value >>> 8) & 255, value & 255];
}

function s32(value: number): number[] {
  return u32(value >>> 0);
}

function text(value: string): number[] {
  const bytes = [...Buffer.from(value, "utf8")];
  return [...u32(bytes.length), ...bytes];
}

function rawRect(x: number, y: number, width: number, height: number, pixel: (x: number, y: number) => [number, number, number]): number[] {
  const data: number[] = [...u16(x), ...u16(y), ...u16(width), ...u16(height), ...s32(0)];
  for (let row = y; row < y + height; row += 1) {
    for (let column = x; column < x + width; column += 1) {
      const [red, green, blue] = pixel(column, row);
      data.push(blue, green, red, 0);
    }
  }
  return data;
}

function update(rects: number[][]): Uint8Array {
  return Uint8Array.from([0, 0, ...u16(rects.length), ...rects.flat()]);
}

/** Serwer RFB w procesie testu na 127.0.0.1 z losowym portem; zapisuje zdarzenia klienta. */
class VncServer {
  readonly events: ClientEvent[] = [];
  readonly options: Required<Omit<VncServerOptions, "greeting">> & { greeting: string | null };
  connections = 0;
  closed = 0;
  #listener: TCPSocketListener<Inbox>;
  #requests = 0;
  #width: number;
  #height: number;
  #connected: Array<() => void> = [];

  constructor(options: VncServerOptions = {}) {
    this.options = {
      greeting: options.greeting === undefined ? "RFB 003.008\n" : options.greeting,
      security: options.security ?? [1],
      password: options.password ?? "",
      width: options.width ?? 8,
      height: options.height ?? 6,
      name: options.name ?? "ekran-testowy",
      mode: options.mode ?? "raw",
      noise: options.noise ?? false,
      unknownMessage: options.unknownMessage ?? false,
      closeOnPointer: options.closeOnPointer ?? false,
    };
    this.#width = this.options.width;
    this.#height = this.options.height;
    this.#listener = Bun.listen<Inbox>({
      hostname: "127.0.0.1",
      port: 0,
      socket: {
        open: (socket) => {
          socket.data = new Inbox();
          this.connections += 1;
          for (const resolve of this.#connected.splice(0)) resolve();
          this.#serve(socket).catch(() => socket.end());
        },
        data: (socket, data) => socket.data.push(data),
        close: (socket) => {
          this.closed += 1;
          socket.data.close();
        },
      },
    });
  }

  get port(): number {
    return this.#listener.port;
  }

  /** Obietnica pierwszego połączenia klienta. */
  connected(): Promise<void> {
    if (this.connections > 0) return Promise.resolve();
    return new Promise((resolve) => this.#connected.push(resolve));
  }

  of<T extends ClientEvent["type"]>(type: T): Extract<ClientEvent, { type: T }>[] {
    return this.events.filter((event): event is Extract<ClientEvent, { type: T }> => event.type === type);
  }

  stop(): void {
    this.#listener.stop(true);
  }

  async #serve(socket: Socket<Inbox>): Promise<void> {
    if (this.options.greeting === null) return;
    socket.write(this.options.greeting);
    const version = Buffer.from(await socket.data.read(12)).toString("latin1");
    this.events.push({ type: "version", text: version });
    const minor = Number(version.slice(8, 11));
    if (!(await this.#security(socket, minor))) {
      socket.end();
      return;
    }
    this.events.push({ type: "init", shared: (await socket.data.read(1))[0] ?? -1 });
    socket.write(Uint8Array.from([...u16(this.#width), ...u16(this.#height), 32, 24, 0, 1, 0, 255, 0, 255, 0, 255, 16, 8, 0, 0, 0, 0, ...text(this.options.name)]));
    for (;;) await this.#message(socket);
  }

  async #security(socket: Socket<Inbox>, minor: number): Promise<boolean> {
    const offered = this.options.security;
    if (minor === 3) socket.write(Uint8Array.from(offered.length === 0 ? [...u32(0), ...text("odmowa testowa")] : u32(offered[0] ?? 0)));
    else socket.write(Uint8Array.from(offered.length === 0 ? [0, ...text("odmowa testowa")] : [offered.length, ...offered]));
    if (offered.length === 0) return false;
    const chosen = minor === 3 ? (offered[0] ?? 0) : ((await socket.data.read(1))[0] ?? 0);
    this.events.push({ type: "security", value: chosen });
    if (chosen === 1) {
      if (minor >= 8) socket.write(Uint8Array.from(u32(0)));
      return true;
    }
    const challenge = crypto.getRandomValues(new Uint8Array(16));
    socket.write(challenge);
    const response = await socket.data.read(16);
    const ok = Buffer.from(response).equals(Buffer.from(vncAuthResponse(this.options.password, challenge)));
    this.events.push({ type: "auth", ok });
    socket.write(Uint8Array.from(ok ? u32(0) : [...u32(1), ...(minor >= 8 ? text("Authentication failure") : [])]));
    return ok;
  }

  async #message(socket: Socket<Inbox>): Promise<void> {
    const inbox = socket.data;
    const type = (await inbox.read(1))[0];
    if (type === 0) this.events.push({ type: "pixel-format", bytes: [...(await inbox.read(19)).subarray(3)] });
    else if (type === 2) {
      const count = Buffer.from(await inbox.read(3)).readUInt16BE(1);
      const body = Buffer.from(await inbox.read(count * 4));
      this.events.push({ type: "encodings", list: Array.from({ length: count }, (_unused, index) => body.readInt32BE(index * 4)) });
    } else if (type === 3) await this.#request(socket, Buffer.from(await inbox.read(9)));
    else if (type === 4) {
      const body = await inbox.read(7);
      this.events.push({ type: "key", down: body[0] ?? -1, keysym: Buffer.from(body).readUInt32BE(3), bytes: [4, ...body] });
    } else if (type === 5) {
      const body = Buffer.from(await inbox.read(5));
      this.events.push({ type: "pointer", mask: body[0] ?? -1, x: body.readUInt16BE(1), y: body.readUInt16BE(3), bytes: [5, ...body] });
      if (this.options.closeOnPointer) socket.end();
    } else throw new Error("nieznany komunikat klienta " + type);
  }

  async #request(socket: Socket<Inbox>, body: Buffer): Promise<void> {
    const request = { incremental: body[0] ?? -1, x: body.readUInt16BE(1), y: body.readUInt16BE(3), width: body.readUInt16BE(5), height: body.readUInt16BE(7) };
    this.events.push({ type: "request", ...request });
    this.#requests += 1;
    if (this.options.noise && this.#requests === 1) socket.write(Uint8Array.from([2, 1, 0, ...u16(0), ...u16(2), ...new Array<number>(12).fill(7), 3, 0, 0, 0, ...text("schowek serwera")]));
    if (this.options.unknownMessage) {
      socket.write(Uint8Array.of(9));
      return;
    }
    socket.write(this.#response(request.x, request.y, request.width, request.height));
  }

  #response(x: number, y: number, width: number, height: number): Uint8Array {
    const half = Math.floor(this.#height / 2);
    if (this.options.mode === "split" && this.#requests === 1) return update([rawRect(0, 0, this.#width, half, samplePixel)]);
    if (this.options.mode === "resize" && this.#requests === 1) {
      this.#width += 2;
      this.#height += 1;
      return update([[...u16(0), ...u16(0), ...u16(this.#width), ...u16(this.#height), ...s32(-223)]]);
    }
    if (this.options.mode === "copy") {
      const copied = [...u16(0), ...u16(half), ...u16(this.#width), ...u16(this.#height - half), ...s32(1), ...u16(0), ...u16(0)];
      return update([rawRect(0, 0, this.#width, half, samplePixel), copied]);
    }
    if (this.options.mode === "hextile") return update([[...u16(0), ...u16(0), ...u16(1), ...u16(1), ...s32(5)]]);
    return update([rawRect(x, y, width, height, samplePixel)]);
  }
}

export { VncServer, samplePixel };
export type { VncServerOptions, ClientEvent };
