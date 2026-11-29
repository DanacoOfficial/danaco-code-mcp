// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { existsSync, realpathSync, rmSync } from "node:fs";
import { forgetSeal } from "../../core/index.ts";
import type { Clock, EnvSource, ResultEvent } from "../../core/index.ts";
import { MemoryChannel, createHarness, temporarySession } from "../../core/testing.ts";
import type { TestHarness } from "../../core/testing.ts";
import { main } from "../cli.ts";
import { OperatorGate, PromptQueue, createPromptRelease, tools } from "../index.ts";
import type { PromptRelease } from "../index.ts";

interface Fixture {
  harness: TestHarness;
  gate: OperatorGate;
  /** Wywołanie w roli Operatora; zwraca zdarzenie wyniku. */
  operator(input?: Record<string, unknown>): Promise<ResultEvent>;
  /** Wywołanie zwykłą drogą wykonawcy, bez roli Operatora. */
  agent(input?: Record<string, unknown>): Promise<ResultEvent>;
  queue(): PromptQueue;
  release(): PromptRelease;
  close(): Promise<void>;
}

/** Wykonawca z narzędziem PromptQuery, bramką roli Operatora i katalogiem sesji w `$TMPDIR`. */
function fixture(options: { env?: EnvSource; connected?: boolean; clock?: Clock } = {}): Fixture {
  const gate = new OperatorGate();
  const harness = createHarness(tools, {
    program: "prompt-query",
    env: options.env ?? {},
    ...(options.clock === undefined ? {} : { clock: options.clock }),
  });
  const result = async (receipt: ReturnType<TestHarness["executor"]["submit"]>): Promise<ResultEvent> => {
    if (!receipt.accepted) throw new Error(receipt.text);
    return harness.channel.result(receipt.id);
  };
  return {
    harness,
    gate,
    operator: (input = {}) => result(gate.submit((tool, value, role) => (options.connected === false ? harness.executor.submit(tool, value) : harness.executor.submit(tool, value, role)), input)),
    agent: (input = {}) => result(harness.executor.submit("PromptQuery", input)),
    queue: () => new PromptQueue({ env: harness.env }),
    release: () => createPromptRelease({ env: harness.env, channel: harness.channel }),
    async close() {
      await harness.executor.shutdown();
      harness.cleanup();
    },
  };
}

interface Session {
  dir: string;
  env: EnvSource;
  channel: MemoryChannel;
  queue(): PromptQueue;
  release(): PromptRelease;
  close(): void;
}

/** Sam katalog sesji bez wykonawcy: do testów biblioteki i polecenia konsolowego. */
function session(extra: EnvSource = {}): Session {
  const dir = temporarySession("danaco-prompt-query-");
  const env: EnvSource = { ...extra, DANACO_SESSION: dir };
  const channel = new MemoryChannel();
  return {
    dir,
    env,
    channel,
    queue: () => new PromptQueue({ env }),
    release: () => createPromptRelease({ env, channel }),
    close: () => {
      if (existsSync(dir)) forgetSeal(realpathSync(dir));
      rmSync(dir, { recursive: true, force: true });
    },
  };
}

interface CliRun {
  code: number;
  out: string;
  err: string;
}

/** Uruchamia polecenie konsolowe w procesie testu z wejściem i wyjściem w pamięci. */
async function cli(env: EnvSource, argv: string[], options: { interactive?: boolean; input?: string } = {}): Promise<CliRun> {
  const out: string[] = [];
  const err: string[] = [];
  const code = await main(argv, {
    env,
    interactive: options.interactive ?? true,
    out: (text) => void out.push(text),
    err: (text) => void err.push(text),
    input: async () => options.input ?? "",
  });
  return { code, out: out.join("\n"), err: err.join("\n") };
}

/** Identyfikatory pozycji oczekujących w bieżącej kolejności. */
function order(queue: PromptQueue): string[] {
  return queue.snapshot().pending.map((item) => item.id);
}

export { fixture, session, cli, order };
export type { Fixture, Session, CliRun };
