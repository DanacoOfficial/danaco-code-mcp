// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { spawnSync } from "node:child_process";
import { chmodSync, mkdirSync, mkdtempSync, realpathSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import type { EnvSource, ExecutorOptions, ResultEvent } from "../../core/index.ts";
import { createHarness } from "../../core/testing.ts";
import type { TestHarness } from "../../core/testing.ts";
import { tools } from "../index.ts";

const GIT_ENV = { GIT_AUTHOR_NAME: "Test", GIT_AUTHOR_EMAIL: "test@example.com", GIT_COMMITTER_NAME: "Test", GIT_COMMITTER_EMAIL: "test@example.com", GIT_CONFIG_GLOBAL: "/dev/null", GIT_CONFIG_SYSTEM: "/dev/null" };

interface Project {
  dir: string;
  write(file: string, content: string): void;
  git(...argv: string[]): string;
  commit(message: string): void;
  remove(): void;
}

/** Tworzy tymczasowy katalog projektu w `$TMPDIR`; `git: true` zakłada repozytorium z pierwszą rewizją. */
function makeProject(files: Record<string, string>, options: { git?: boolean } = {}): Project {
  const dir = realpathSync(mkdtempSync(join(process.env["TMPDIR"] ?? tmpdir(), "danaco-verify-project-")));
  const project: Project = {
    dir,
    write(file, content) {
      mkdirSync(dirname(join(dir, file)), { recursive: true });
      writeFileSync(join(dir, file), content);
    },
    git(...argv) {
      const outcome = spawnSync("git", argv, { cwd: dir, env: { ...process.env, ...GIT_ENV }, encoding: "utf8" });
      if (outcome.status !== 0) throw new Error("git " + argv.join(" ") + ": " + outcome.stderr);
      return outcome.stdout;
    },
    commit(message) {
      project.git("add", "-A");
      project.git("commit", "-q", "-m", message);
    },
    remove: () => rmSync(dir, { recursive: true, force: true }),
  };
  for (const [file, content] of Object.entries(files)) project.write(file, content);
  if (options.git === true) {
    project.git("init", "-q");
    project.commit("start");
  }
  return project;
}

interface Bench {
  harness: TestHarness;
  call(tool: string, input?: Record<string, unknown>): Promise<ResultEvent>;
  close(): Promise<void>;
}

function runtimeEnv(): EnvSource {
  const env: EnvSource = { TMPDIR: process.env["TMPDIR"], ...GIT_ENV };
  for (const [name, value] of Object.entries(process.env)) if (name.startsWith("BUN_")) env[name] = value;
  return env;
}

/**
 * Wykonawca z narzędziami programu `verify`, katalogiem roboczym w projekcie i kanałem w pamięci.
 * Programy projektu dostają własny `TMPDIR` usuwany w `close()`: `prettier` (Node z `module.enableCompileCache()`) zakłada w nim `node-compile-cache`.
 */
function makeBench(cwd: string, options: { env?: EnvSource; services?: Record<string, unknown>; overrides?: Partial<ExecutorOptions> } = {}): Bench {
  const scratch = realpathSync(mkdtempSync(join(process.env["TMPDIR"] ?? tmpdir(), "danaco-verify-tmp-")));
  const harness = createHarness(tools, {
    program: "verify",
    env: { ...runtimeEnv(), TMPDIR: scratch, ...options.env },
    overrides: { cwd, ...options.overrides },
    ...(options.services === undefined ? {} : { services: options.services }),
  });
  return {
    harness,
    async call(tool, input = {}) {
      const receipt = harness.executor.submit(tool, input);
      if (!receipt.accepted) throw new Error(receipt.text);
      return harness.channel.result(receipt.id);
    },
    async close() {
      await harness.executor.shutdown();
      harness.cleanup();
      rmSync(scratch, { recursive: true, force: true });
    },
  };
}

/** Zapisuje w katalogu tymczasowym program zastępczy o podanej nazwie i zwraca katalog do `PATH`. */
function fakeProgram(name: string, script: string): string {
  const directory = mkdtempSync(join(process.env["TMPDIR"] ?? tmpdir(), "danaco-verify-bin-"));
  const path = join(directory, name);
  writeFileSync(path, "#!/usr/bin/env bash\n" + script + "\n");
  chmodSync(path, 0o755);
  return directory;
}

export { makeProject, makeBench, fakeProgram, runtimeEnv };
export type { Project, Bench };
