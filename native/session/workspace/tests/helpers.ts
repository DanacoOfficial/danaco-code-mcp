// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { mkdirSync, mkdtempSync, realpathSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import type { EnvSource, ExecutorOptions, ResultEvent } from "../../../core/index.ts";
import { createHarness } from "../../../core/testing.ts";
import type { TestHarness } from "../../../core/testing.ts";
import { tools } from "../index.ts";

interface Bench {
  harness: TestHarness;
  /** Katalog korzeni testowych poza katalogiem sesji. */
  base: string;
  directory(name: string): string;
  repository(name: string, files?: Record<string, string>): string;
  write(path: string, content: string): void;
  git(root: string, ...args: string[]): string;
  run(input: Record<string, unknown>, operator?: boolean): Promise<ResultEvent>;
  close(): Promise<void>;
}

const IDENTITY = ["-c", "user.name=Test", "-c", "user.email=test@example.invalid", "-c", "commit.gpgsign=false", "-c", "init.defaultBranch=main"];

function git(root: string, ...args: string[]): string {
  const outcome = Bun.spawnSync(["git", "-C", root, ...IDENTITY, ...args], { env: { PATH: process.env["PATH"] ?? "", LC_ALL: "C", GIT_CONFIG_NOSYSTEM: "1", HOME: root } });
  if (outcome.exitCode !== 0) throw new Error("git " + args.join(" ") + ": " + outcome.stderr.toString());
  return outcome.stdout.toString();
}

function write(path: string, content: string): void {
  mkdirSync(dirname(path), { recursive: true });
  writeFileSync(path, content);
}

function openBench(options: { env?: EnvSource; services?: Record<string, unknown>; overrides?: Partial<ExecutorOptions> } = {}): Bench {
  const harness = createHarness(tools, { program: "session", ...options });
  const base = realpathSync(mkdtempSync(join(process.env["TMPDIR"] ?? tmpdir(), "danaco-workspace-")));
  const directory = (name: string): string => {
    const path = join(base, name);
    mkdirSync(path, { recursive: true });
    return path;
  };
  return {
    harness,
    base,
    directory,
    repository: (name, files = { "README.md": "# " + name + "\n" }) => {
      const path = directory(name);
      git(path, "init", "--quiet");
      for (const [file, content] of Object.entries(files)) write(join(path, file), content);
      git(path, "add", "--all");
      git(path, "commit", "--quiet", "-m", "start");
      return path;
    },
    write,
    git,
    run: async (input, operator = true) => {
      const receipt = harness.executor.submit("SessionWorkspace", input, operator ? { role: "operator" } : {});
      if (!receipt.accepted) throw new Error(receipt.text);
      return harness.channel.result(receipt.id);
    },
    close: async () => {
      await harness.executor.shutdown();
      harness.cleanup();
      rmSync(base, { recursive: true, force: true });
    },
  };
}

export { openBench };
export type { Bench };
