// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { mkdirSync, mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import type { ResultEvent } from "../../core/index.ts";
import { createHarness } from "../../core/testing.ts";
import type { HarnessOptions, TestHarness } from "../../core/testing.ts";
import { tools } from "../index.ts";

interface Bench {
  harness: TestHarness;
  /** Katalog roboczy poleceń; nie należy do katalogów zwolnionych ze strażnicy. */
  workspace: string;
  /** Katalog zwolniony ze strażnicy usuwania i nadpisywania. */
  scratch: string;
  run(tool: string, input: Record<string, unknown>): Promise<ResultEvent>;
  bash(command: string, extra?: Record<string, unknown>): Promise<ResultEvent>;
  close(): Promise<void>;
}

/** Składa wykonawcę z narzędziami terminala, katalogiem roboczym i katalogiem zwolnionym w `$TMPDIR`. */
function createBench(options: HarnessOptions = {}): Bench {
  const workspace = mkdtempSync(join(process.env["TMPDIR"] ?? tmpdir(), "danaco-terminal-"));
  const scratch = join(workspace, "scratch");
  mkdirSync(scratch);
  const harness = createHarness(tools, {
    ...options,
    program: "terminal",
    env: { LANG: "C.UTF-8", LC_ALL: "C.UTF-8", TMPDIR: scratch, DANACO_TOOLS_TERMINAL_SCRATCH_PATHS: scratch, ...options.env },
    overrides: { cwd: workspace, ...options.overrides },
  });
  const run = async (tool: string, input: Record<string, unknown>): Promise<ResultEvent> => {
    const receipt = harness.executor.submit(tool, input);
    if (!receipt.accepted) throw new Error(receipt.text);
    return harness.channel.result(receipt.id);
  };
  return {
    harness,
    workspace,
    scratch,
    run,
    bash: (command, extra = {}) => run("Bash", { command, ...extra }),
    close: async () => {
      await harness.executor.shutdown();
      harness.cleanup();
      rmSync(workspace, { recursive: true, force: true });
    },
  };
}

export { createBench };
export type { Bench };
