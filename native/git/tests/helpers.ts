// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import type { EnvSource, ResultEvent } from "../../core/index.ts";
import { createHarness } from "../../core/testing.ts";
import type { TestHarness } from "../../core/testing.ts";
import { tools } from "../index.ts";

interface Fixture {
  harness: TestHarness;
  repo: string;
  /** Wywołuje narzędzie i zwraca zdarzenie doręczenia wyniku. */
  call(tool: string, input?: Record<string, unknown>): Promise<ResultEvent>;
  close(): Promise<void>;
}

const created: string[] = [];
const GIT_ENV: Record<string, string> = { PATH: process.env["PATH"] ?? "", HOME: process.env["HOME"] ?? "", LC_ALL: "C.UTF-8", GIT_TERMINAL_PROMPT: "0" };

/** Token dostawcy składany w czasie działania, aby źródło testów nie zawierało wzorca sekretu. */
const FAKE_TOKEN = ["gh", "p_", "A1b2C3d4E5f6G7h8I9j0", "K1l2M3n4O5p6"].join("");

function sh(cwd: string, ...args: string[]): string {
  const done = Bun.spawnSync(["git", ...args], { cwd, env: GIT_ENV, stdout: "pipe", stderr: "pipe" });
  if (done.exitCode !== 0) throw new Error("git " + args.join(" ") + ": " + done.stderr.toString());
  return done.stdout.toString();
}

function write(root: string, path: string, content: string): void {
  mkdirSync(dirname(join(root, path)), { recursive: true });
  writeFileSync(join(root, path), content);
}

function temporaryDirectory(prefix: string): string {
  const directory = mkdtempSync(join(process.env["TMPDIR"] ?? tmpdir(), prefix));
  created.push(directory);
  return directory;
}

/** Tworzy repozytorium z gałęzią roboczą `work` i jedną rewizją początkową. */
function makeRepo(files: Record<string, string> = { "README.md": "# Projekt\n" }, branch = "work"): string {
  const root = temporaryDirectory("danaco-git-repo-");
  sh(root, "init", "-q", "-b", branch);
  sh(root, "config", "user.name", "Tester");
  sh(root, "config", "user.email", "tester@example.com");
  sh(root, "config", "commit.gpgsign", "false");
  for (const [path, content] of Object.entries(files)) write(root, path, content);
  if (Object.keys(files).length > 0) {
    sh(root, "add", "-A");
    sh(root, "commit", "-q", "-m", "chore(init): dodaj pliki początkowe");
  }
  return root;
}

function commitAll(root: string, message: string): string {
  sh(root, "add", "-A");
  sh(root, "commit", "-q", "-m", message);
  return sh(root, "rev-parse", "HEAD").trim();
}

function setup(files?: Record<string, string>, env: EnvSource = {}): Fixture {
  const harness = createHarness(tools, { program: "git", env });
  const repo = makeRepo(files);
  return {
    harness,
    repo,
    async call(tool, input = {}) {
      const receipt = harness.executor.submit(tool, { repo, max_chars: 50_000, ...input });
      if (!receipt.accepted) throw new Error(receipt.text);
      return harness.channel.result(receipt.id);
    },
    async close() {
      await harness.executor.shutdown();
      harness.cleanup();
    },
  };
}

function dataOf(event: ResultEvent): Record<string, unknown> {
  return (event.data ?? {}) as Record<string, unknown>;
}

function removeCreated(): void {
  for (const directory of created.splice(0)) rmSync(directory, { recursive: true, force: true });
}

export { FAKE_TOKEN, sh, write, makeRepo, commitAll, setup, dataOf, temporaryDirectory, removeCreated };
export type { Fixture };
