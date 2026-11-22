// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { existsSync, mkdirSync, mkdtempSync, readFileSync, realpathSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import type { PermissionDecision, PermissionRequest, ResultEvent } from "../../../core/index.ts";
import { createHarness } from "../../../core/testing.ts";
import type { TestHarness } from "../../../core/testing.ts";
import { sha256 } from "../../../safety/index.ts";
import { tools } from "../index.ts";

/** Stanowisko testu: wykonawca z kanałem w pamięci, katalog roboczy i katalog sesji w `$TMPDIR`. */
interface Bench {
  harness: TestHarness;
  root: string;
  /** Wywołuje narzędzie przez wykonawcę i zwraca zdarzenie wyniku doręczone kanałem. */
  call(tool: string, input: Record<string, unknown>): Promise<ResultEvent>;
  file(relative: string, content: string): string;
  path(relative: string): string;
  read(relative: string): string;
  exists(relative: string): boolean;
  cleanup(): Promise<void>;
}

interface BenchOptions {
  env?: Record<string, string>;
  services?: Record<string, unknown>;
  permission?: (request: PermissionRequest) => Promise<PermissionDecision>;
}

/** Rejestr odczytów w pamięci: zaślepka usługi `reads`. */
class MemoryLedger {
  readonly seenFiles = new Map<string, string>();

  seen(path: string): string | null {
    return this.seenFiles.get(path) ?? null;
  }

  note(path: string, hash: string): void {
    this.seenFiles.set(path, hash);
  }

  markRead(path: string): void {
    this.seenFiles.set(path, sha256(readFileSync(path)));
  }
}

function createBench(options: BenchOptions = {}): Bench {
  const root = realpathSync(mkdtempSync(join(tmpdir(), "danaco-files-write-")));
  const harness = createHarness(tools, {
    program: "files",
    ...(options.env === undefined ? {} : { env: options.env }),
    ...(options.services === undefined ? {} : { services: options.services }),
    overrides: { cwd: root, ...(options.permission === undefined ? {} : { permission: options.permission }) },
  });
  const path = (relative: string): string => join(root, relative);
  return {
    harness,
    root,
    path,
    async call(tool, input) {
      const receipt = harness.executor.submit(tool, input);
      if (!receipt.accepted || receipt.id === null) throw new Error("wywołanie odrzucone: " + receipt.text);
      return harness.channel.result(receipt.id);
    },
    file(relative, content) {
      mkdirSync(dirname(path(relative)), { recursive: true });
      writeFileSync(path(relative), content);
      return path(relative);
    },
    read: (relative) => readFileSync(path(relative), "utf8"),
    exists: (relative) => existsSync(path(relative)),
    async cleanup() {
      await harness.executor.shutdown();
      harness.cleanup();
      rmSync(root, { recursive: true, force: true });
    },
  };
}

export { MemoryLedger, createBench };
export type { Bench };
