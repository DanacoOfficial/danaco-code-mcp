// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0
import { mkdirSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { temporarySession } from "../../core/testing.ts";
import { MessageDecoder, encodeMessage } from "../protocol.ts";
import type { Launcher, RpcMessage, Transport } from "../protocol.ts";

type Handler = (params: Record<string, unknown>) => unknown;

/** Serwer języka w pamięci do testów: odpowiada na żądania według tabeli `handlers` i publikuje diagnostykę po otwarciu dokumentu. */
class MockServer {
  launches = 0;
  kills = 0;
  readonly received: RpcMessage[] = [];
  readonly handlers: Record<string, Handler> = {};
  capabilities: Record<string, unknown> = { definitionProvider: true };
  /** Diagnostyka publikowana po `didOpen` i `didChange`; `null` wyłącza publikację. */
  published: unknown[] | null = [];
  /** Serwer niemy nie odpowiada na żądania inne niż `initialize`. */
  mute = false;
  #exit: Array<() => void> = [];
  #data: Array<(chunk: Uint8Array) => void> = [];

  readonly launcher: Launcher = () => {
    this.launches += 1;
    const decoder = new MessageDecoder();
    const exit: Array<() => void> = [];
    const data: Array<(chunk: Uint8Array) => void> = [];
    this.#exit = exit;
    this.#data = data;
    const send = (message: RpcMessage): void => {
      const frame = encodeMessage({ jsonrpc: "2.0", ...message });
      queueMicrotask(() => {
        for (const listener of data) listener(frame.subarray(0, 7));
        for (const listener of data) listener(frame.subarray(7));
      });
    };
    const transport: Transport = {
      pid: 4000 + this.launches,
      write: (chunk) => {
        for (const message of decoder.push(chunk)) this.#handle(message, send);
      },
      onData: (listener) => data.push(listener),
      onExit: (listener) => exit.push(listener),
      kill: () => {
        this.kills += 1;
      },
    };
    return transport;
  };

  /** Symuluje nagłe zakończenie procesu serwera. */
  crash(): void {
    for (const listener of this.#exit) listener();
  }

  /** Wysyła do klienta surowe bajty, także niepoprawne ramki. */
  raw(bytes: Uint8Array): void {
    for (const listener of this.#data) listener(bytes);
  }

  methods(): string[] {
    return this.received.map((message) => message.method ?? "");
  }

  #handle(message: RpcMessage, send: (message: RpcMessage) => void): void {
    this.received.push(message);
    const params = (message.params ?? {}) as Record<string, unknown>;
    if (message.method === "initialize") return send({ id: message.id ?? null, result: { capabilities: this.capabilities } });
    if (message.method === "initialized") {
      send({ id: "cfg-1", method: "workspace/configuration", params: { items: [{}, {}] } });
      send({ id: "reg-1", method: "client/registerCapability", params: {} });
      send({ method: "$/progress", params: { token: "t", value: { kind: "report", title: "indeksowanie", message: "pliki", percentage: 50 } } });
      return;
    }
    if (message.method === "textDocument/didOpen" || message.method === "textDocument/didChange") {
      const document = params["textDocument"] as { uri: string; version: number };
      if (this.published !== null) send({ method: "textDocument/publishDiagnostics", params: { uri: document.uri, version: document.version, diagnostics: this.published } });
      return;
    }
    if (message.id === undefined || message.id === null || message.method === undefined || this.mute) return;
    const handler = this.handlers[message.method];
    if (handler === undefined) return send({ id: message.id, error: { code: -32601, message: "nieobsługiwana metoda " + message.method } });
    send({ id: message.id, result: handler(params) });
  }
}

const SHAPES = `"""Figury."""
LIMIT = 3


class Shape:
    """Figura bazowa. Drugie zdanie."""

    sides = 0

    def describe(self):
        return "shape"


class Circle(Shape):
    def describe(self):
        return "circle"


def area(shape):
    # komentarz o area
    return LIMIT


def _private():
    return area(Shape())
`;

const USE = `from shapes import area, Shape


def main():
    first = area(Shape())
    second = area(Shape())
    return first + second
`;

const TEST_SHAPES = `from pkg.shapes import area


def test_area():
    assert area(None) == 3
`;

const APP = `// Usługa aplikacji. Druga uwaga.
export class Service {
  private count = 0;
  run(value: number): number {
    return helper(value) + this.count;
  }
}

export interface Repo {
  load(): string;
}

export class SqlRepo implements Repo {
  load(): string {
    return "sql";
  }
}

/** Pomaga liczyć. */
export function helper(value: number): number {
  return value * MAX_ITEMS;
}

export const MAX_ITEMS = 3;

function getUserName(): string {
  return "u";
}

export function useAll(): string {
  return getUserName() + String(helper(1));
}
`;

const GO = `package main

type Point struct {
	X int
}

func (p Point) Len() int {
	return p.X
}

func hidden() int {
	return 1
}
`;

/** Tworzy tymczasowy projekt próbny w `$TMPDIR` i zwraca jego katalog. */
function sampleProject(): string {
  const root = temporarySession("danaco-native-lsp-project-");
  const files: Record<string, string> = {
    "pyproject.toml": "[project]\nname = \"sample\"\n",
    "pkg/shapes.py": SHAPES,
    "pkg/use.py": USE,
    "tests/test_shapes.py": TEST_SHAPES,
    "web/app.ts": APP,
    "web/point.go": GO,
    "README.md": "# Sample\n\nFunkcja area liczy pole.\n",
    "bad.json": "{\n  \"a\": 1,\n  \"b\": \n}\n",
    "broken.py": "def broken(:\n    pass\n",
    "node_modules/dep/index.ts": "export function helper(): number { return 0; }\n",
    ".env": "SECRET_VALUE=1\n",
  };
  for (const [name, text] of Object.entries(files)) {
    mkdirSync(dirname(join(root, name)), { recursive: true });
    writeFileSync(join(root, name), text);
  }
  return root;
}

export { MockServer, sampleProject };
