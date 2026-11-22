// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { existsSync, mkdirSync, readFileSync, realpathSync, rmSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { SessionStore } from "../../core/index.ts";
import { temporarySession } from "../../core/testing.ts";
import type { SafetyHost } from "../index.ts";
import type { CommandRunner } from "../index.ts";

/** Katalog roboczy testu z osobnym katalogiem sesji; oba leżą w `$TMPDIR`. */
interface Workspace {
  root: string;
  sessionDir: string;
  host: SafetyHost & { env: Record<string, string | undefined>; audits: Record<string, unknown>[] };
  /** Zapisuje plik względem katalogu roboczego i zwraca ścieżkę bezwzględną. */
  file(relative: string, content: string): string;
  path(relative: string): string;
  read(relative: string): string;
  exists(relative: string): boolean;
  cleanup(): void;
}

function createWorkspace(): Workspace {
  const root = realpathSync(temporarySession("danaco-safety-work-"));
  const sessionDir = realpathSync(temporarySession("danaco-safety-session-"));
  let tick = 1_800_000_000_000;
  const audits: Record<string, unknown>[] = [];
  const env: Record<string, string | undefined> = { DANACO_SESSION: sessionDir };
  const host = { session: new SessionStore(env), clock: { now: () => (tick += 1000) }, call: { id: "work-1", tool: "Edit", command: null }, env, audits, audit: (event: Record<string, unknown>) => void audits.push(event) };
  const path = (relative: string): string => join(root, relative);
  return {
    root,
    sessionDir,
    host,
    path,
    file(relative, content) {
      mkdirSync(dirname(path(relative)), { recursive: true });
      writeFileSync(path(relative), content);
      return path(relative);
    },
    read: (relative) => readFileSync(path(relative), "utf8"),
    exists: (relative) => existsSync(path(relative)),
    cleanup() {
      rmSync(root, { recursive: true, force: true });
      rmSync(sessionDir, { recursive: true, force: true });
    },
  };
}

/** Uruchomienie programów sprawdzających w testach; brak programu daje kod 127. */
const processRunner: CommandRunner = async (argv, stdin) => {
  try {
    const child = Bun.spawnSync(argv, { stdin: new TextEncoder().encode(stdin), stdout: "pipe", stderr: "pipe" });
    return { exitCode: child.exitCode, stdout: child.stdout.toString(), stderr: child.stderr.toString() };
  } catch {
    return { exitCode: 127, stdout: "", stderr: "" };
  }
};

export { createWorkspace, processRunner };
export type { Workspace };
