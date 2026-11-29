// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, expect, test } from "bun:test";
import { contextual, defineTool } from "../index.ts";
import { createHarness } from "../testing.ts";
import type { TestHarness } from "../testing.ts";

let harness: TestHarness | null = null;

afterEach(async () => {
  await harness?.executor.shutdown();
  harness?.cleanup();
  harness = null;
});

const whoAmI = defineTool({
  name: "Stat",
  description: "Zwraca identyfikator zadania widziany przez interfejs zależny od wywołania.",
  sideEffects: "read",
  inputSchema: { type: "object", properties: {}, additionalProperties: false },
  run: async (_input, context) => ({ text: context.service<{ id(): string }>("caller").id() + " " + context.service<{ fixed: string }>("plain").fixed }),
});

const stopOne = defineTool({
  name: "Bash",
  description: "Uruchamia dwa procesy i zatrzymuje pierwszy własnym sygnałem żądania.",
  sideEffects: "exec",
  inputSchema: { type: "object", properties: {}, additionalProperties: false },
  async run(_input, context) {
    const own = new AbortController();
    const first = context.spawn({ argv: [process.execPath, "-e", "setInterval(() => undefined, 1000)"], signal: own.signal });
    const second = context.spawn({ argv: [process.execPath, "-e", "console.log('drugi')"] });
    own.abort();
    const [stopped, finished] = await Promise.all([first, second]);
    return { text: [String(stopped.stopped), String(finished.stopped), finished.stdout.trim(), String(context.signal.aborted)].join(" ") };
  },
});

test("interfejs zależny od wywołania dostaje kontekst zadania, zwykły interfejs wraca bez zmian", async () => {
  harness = createHarness([whoAmI], { program: "files", services: { caller: contextual((context) => ({ id: () => context.call.id + ":" + context.call.tool })), plain: { fixed: "stały" } } });
  const first = await harness.channel.result(harness.executor.submit("Stat", {}).id);
  const second = await harness.channel.result(harness.executor.submit("Stat", {}).id);
  expect(first.text).toBe("work-1:Stat stały");
  expect(second.text).toBe("work-2:Stat stały");
});

test("sygnał żądania zatrzymuje sam proces, a zadanie i pozostałe procesy trwają", async () => {
  harness = createHarness([stopOne], { program: "terminal", env: { DANACO_TOOLS_CORE_WORK_STOP_GRACE_MS: "200" } });
  const event = await harness.channel.result(harness.executor.submit("Bash", {}).id);
  expect(event.text).toBe("true false drugi false");
  expect(event.state).toBe("done");
});

test("sygnał żądania zgłoszony przed uruchomieniem odrzuca proces", async () => {
  const early = defineTool({
    name: "Stat",
    description: "Uruchamia proces z sygnałem zgłoszonym przed uruchomieniem.",
    sideEffects: "exec",
    inputSchema: { type: "object", properties: {}, additionalProperties: false },
    run: async (_input, context) => ({ text: String((await context.spawn({ argv: [process.execPath, "-e", "0"], signal: AbortSignal.abort() })).exitCode) }),
  });
  harness = createHarness([early], { program: "files" });
  const event = await harness.channel.result(harness.executor.submit("Stat", {}).id);
  expect(event.text).toStartWith("ERR stopped");
});
