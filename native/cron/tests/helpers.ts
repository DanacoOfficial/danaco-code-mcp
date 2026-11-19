// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import type { Clock, EnvSource, ResultEvent, ToolDefinition } from "../../core/index.ts";
import { ManualClock, createHarness } from "../../core/testing.ts";
import type { TestHarness } from "../../core/testing.ts";
import { undo } from "../../safety/index.ts";
import { stopCron, tools } from "../index.ts";
import type { CronHost } from "../index.ts";

process.env["TZ"] = "UTC";

interface CronHarness {
  harness: TestHarness;
  clock: ManualClock;
  host: CronHost;
  /** Wywołuje narzędzie i zwraca zdarzenie doręczenia jego wyniku. */
  call(tool: string, input?: Record<string, unknown>): Promise<ResultEvent>;
  /** Zwraca kolejne, jeszcze nieodebrane zdarzenie wyniku o tekście z podanym początkiem. */
  delivered(prefix: string): Promise<ResultEvent>;
  close(): Promise<void>;
}

interface CronHarnessOptions {
  env?: EnvSource;
  connected?: boolean;
  clock?: Clock;
  intercept?: (name: string, input: unknown) => ReturnType<CronHost["submit"]> | null;
  /** Odmowa zgody Code CLI na każdą prośbę narzędzia. */
  deny?: boolean;
}

const ALL_TOOLS: readonly ToolDefinition[] = [...tools, undo];

function cronHarness(options: CronHarnessOptions = {}): CronHarness {
  const clock = new ManualClock();
  const slot: { harness?: TestHarness } = {};
  const host: CronHost = {
    submit(name, input) {
      const forced = options.intercept?.(name, input) ?? null;
      if (forced !== null) return forced;
      if (slot.harness === undefined) return { accepted: false, id: null, text: "ERR internal: brak wykonawcy" };
      return slot.harness.executor.submit(name, input);
    },
  };
  const harness = createHarness(ALL_TOOLS, { program: "cron", clock: options.clock ?? clock, env: options.env ?? {}, services: options.connected === false ? {} : { executor: host }, overrides: options.deny === true ? { permission: async () => ({ behavior: "deny", reason: "polityka sesji" }) } : {} });
  slot.harness = harness;
  const seen = new Set<string>();
  return {
    harness,
    clock,
    host,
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
    async close() {
      stopCron();
      await harness.executor.shutdown();
      harness.cleanup();
    },
  };
}

export { cronHarness };
export type { CronHarness };
