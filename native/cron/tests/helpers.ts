// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { Executor } from "../../core/index.ts";
import type { Clock, EnvSource, PermissionDecision, ResultEvent, ToolDefinition, WorkRecord } from "../../core/index.ts";
import { ManualClock, MemoryChannel, createHarness } from "../../core/testing.ts";
import type { TestHarness } from "../../core/testing.ts";
import { undo } from "../../safety/index.ts";
import { tools } from "../index.ts";

process.env["TZ"] = "UTC";

/** Zakończone wywołanie wraz z pełnym wynikiem z pliku sesji; obejmuje także wywołania wyciszone. */
interface Outcome {
  record: WorkRecord;
  text: string;
}

interface CronHarness {
  harness: TestHarness;
  clock: ManualClock;
  /** Wywołuje narzędzie i zwraca zdarzenie doręczenia jego wyniku. */
  call(tool: string, input?: Record<string, unknown>): Promise<ResultEvent>;
  /** Zwraca kolejne, jeszcze nieodebrane zdarzenie wyniku o tekście z podanym początkiem. */
  delivered(prefix: string): Promise<ResultEvent>;
  /** Identyfikator wywołania ostatniego terminu zadania zgłoszonego przez zegar. */
  lastTick(id: string): string;
  /** Czeka na zakończenie wskazanego wywołania i zwraca jego pełny wynik. */
  finished(work: string): Promise<Outcome>;
  /** Czeka na zakończenie wszystkich wywołań i zwraca te, których pełny wynik zaczyna się od podanego tekstu. */
  outcomes(prefix: string): Promise<Outcome[]>;
  /** Zamyka wykonawcę, przesuwa zegar i otwiera sesję ponownie; zadania odroczone są oznaczone jako pozostałe po martwym procesie. */
  reopen(pauseMs: number): Promise<void>;
  close(): Promise<void>;
}

interface CronHarnessOptions {
  env?: EnvSource;
  clock?: Clock;
  /** Rozstrzygnięcie każdej prośby narzędzia o zgodę Code CLI. */
  permission?: () => PermissionDecision;
}

const ALL_TOOLS: readonly ToolDefinition[] = [...tools, undo];
const DEAD_HOST = 2_000_000_000;

function turn(): Promise<void> {
  return new Promise((resolve) => setImmediate(resolve));
}

function pending(record: WorkRecord | undefined): boolean {
  return record === undefined || record.state === "queued" || record.state === "running";
}

function outcomeOf(record: WorkRecord): Outcome {
  return { record, text: readFileSync(record.resultPath, "utf8") };
}

function cronHarness(options: CronHarnessOptions = {}): CronHarness {
  const clock = new ManualClock();
  const used = options.clock ?? clock;
  const permission = options.permission;
  const harness = createHarness(ALL_TOOLS, { program: "cron", clock: used, env: options.env ?? {}, overrides: permission === undefined ? {} : { permission: async () => permission() } });
  const seen = new Set<string>();
  return {
    harness,
    clock,
    async call(tool, input = {}) {
      const receipt = harness.executor.submit(tool, input);
      if (!receipt.accepted) throw new Error(receipt.text);
      return harness.channel.result(receipt.id);
    },
    async delivered(prefix) {
      const event = await harness.channel.next((item) => item.type === "result" && item.text.startsWith(prefix) && !seen.has(item.id));
      seen.add(event.id);
      return event as ResultEvent;
    },
    lastTick(id) {
      return harness.executor.deferred().find((record) => record.name === id)?.lastWork ?? "";
    },
    async finished(work) {
      while (pending(harness.executor.work(work))) await turn();
      return outcomeOf(harness.executor.work(work) as WorkRecord);
    },
    async outcomes(prefix) {
      while (harness.executor.works().some(pending)) await turn();
      return harness.executor.works().map(outcomeOf).filter((outcome) => outcome.text.startsWith(prefix));
    },
    async reopen(pauseMs) {
      await harness.executor.shutdown();
      for (const record of harness.executor.deferred()) writeFileSync(join(harness.executor.session.root, "deferred", record.name + ".json"), JSON.stringify({ ...record, host: DEAD_HOST }));
      clock.advance(pauseMs);
      harness.channel = new MemoryChannel();
      harness.executor = new Executor({ registry: harness.registry, env: harness.env, cwd: harness.sessionDir, channel: harness.channel, clock: used });
    },
    async close() {
      await harness.executor.shutdown();
      harness.cleanup();
    },
  };
}

export { cronHarness };
export type { CronHarness, Outcome };
