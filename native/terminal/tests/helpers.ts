// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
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

/** Skrypt długiego zadania w katalogu roboczym: strażnica odrzuca długie polecenie zapisane wprost, więc testy limitu i zatrzymania uruchamiają plik. */
const LONG_SCRIPT = "dlugie.sh";

/** Składa wykonawcę z narzędziami terminala, katalogiem roboczym i katalogiem zwolnionym w `$TMPDIR`. */
function createBench(options: HarnessOptions = {}): Bench {
  const workspace = mkdtempSync(join(process.env["TMPDIR"] ?? tmpdir(), "danaco-terminal-"));
  const scratch = join(workspace, "scratch");
  mkdirSync(scratch);
  writeFileSync(join(workspace, LONG_SCRIPT), "seq 1 99999999999 >/dev/null\n");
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

export { createBench, LONG_SCRIPT };
export type { Bench };
