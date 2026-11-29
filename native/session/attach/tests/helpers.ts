// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import type { EnvSource, ExecutorOptions, ResultEvent } from "../../../core/index.ts";
import { createHarness } from "../../../core/testing.ts";
import type { TestHarness } from "../../../core/testing.ts";
import { tools } from "../index.ts";

interface Bench {
  harness: TestHarness;
  /** Katalog plików źródłowych poza katalogiem sesji. */
  source: string;
  file(name: string, content: string | Uint8Array, mode?: number): string;
  run(input: Record<string, unknown>, operator?: boolean): Promise<ResultEvent>;
  close(): Promise<void>;
}

function openBench(options: { env?: EnvSource; services?: Record<string, unknown>; overrides?: Partial<ExecutorOptions> } = {}): Bench {
  const harness = createHarness(tools, { program: "session", ...options });
  const source = mkdtempSync(join(process.env["TMPDIR"] ?? tmpdir(), "danaco-attach-src-"));
  return {
    harness,
    source,
    file: (name, content, mode = 0o644) => {
      const path = join(source, name);
      writeFileSync(path, content, { mode });
      return path;
    },
    run: async (input, operator = true) => {
      const receipt = harness.executor.submit("SessionAttach", input, operator ? { role: "operator" } : {});
      if (!receipt.accepted) throw new Error(receipt.text);
      return harness.channel.result(receipt.id);
    },
    close: async () => {
      await harness.executor.shutdown();
      harness.cleanup();
      rmSync(source, { recursive: true, force: true });
    },
  };
}

function bytes(hex: string, pad = 0): Uint8Array {
  const data = new Uint8Array(hex.length / 2 + pad);
  for (let index = 0; index < hex.length / 2; index += 1) data[index] = Number.parseInt(hex.slice(index * 2, index * 2 + 2), 16);
  return data;
}

/** Składa archiwum ZIP bez kompresji: nagłówki lokalne, katalog centralny i rekord końcowy. */
function makeZip(entries: readonly (readonly [string, string])[]): Uint8Array {
  const encoder = new TextEncoder();
  const locals: Buffer[] = [];
  const centrals: Buffer[] = [];
  let offset = 0;
  for (const [name, content] of entries) {
    const nameBytes = encoder.encode(name);
    const data = encoder.encode(content);
    const local = Buffer.alloc(30);
    local.writeUInt32LE(0x04034b50, 0);
    local.writeUInt32LE(data.length, 18);
    local.writeUInt32LE(data.length, 22);
    local.writeUInt16LE(nameBytes.length, 26);
    const central = Buffer.alloc(46);
    central.writeUInt32LE(0x02014b50, 0);
    central.writeUInt32LE(data.length, 20);
    central.writeUInt32LE(data.length, 24);
    central.writeUInt16LE(nameBytes.length, 28);
    central.writeUInt32LE(offset, 42);
    locals.push(local, Buffer.from(nameBytes), Buffer.from(data));
    centrals.push(central, Buffer.from(nameBytes));
    offset += 30 + nameBytes.length + data.length;
  }
  const directory = Buffer.concat(centrals);
  const end = Buffer.alloc(22);
  end.writeUInt32LE(0x06054b50, 0);
  end.writeUInt16LE(entries.length, 8);
  end.writeUInt16LE(entries.length, 10);
  end.writeUInt32LE(directory.length, 12);
  end.writeUInt32LE(offset, 16);
  return new Uint8Array(Buffer.concat([...locals, directory, end]));
}

/** Składa archiwum TAR w formacie ustar z plikami zwykłymi. */
function makeTar(entries: readonly (readonly [string, string])[]): Uint8Array {
  const blocks: Buffer[] = [];
  for (const [name, content] of entries) {
    const header = Buffer.alloc(512);
    header.write(name, 0, "utf8");
    header.write(content.length.toString(8).padStart(11, "0"), 124, "ascii");
    header.write("ustar", 257, "ascii");
    const body = Buffer.alloc(Math.ceil(content.length / 512) * 512);
    body.write(content, 0, "utf8");
    blocks.push(header, body);
  }
  blocks.push(Buffer.alloc(1024));
  return new Uint8Array(Buffer.concat(blocks));
}

export { openBench, bytes, makeZip, makeTar };
export type { Bench };
