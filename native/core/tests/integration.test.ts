// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, expect, test } from "bun:test";
import { join } from "node:path";
import { Guard, ToolError, defineTool, denyWaiting, findWaitingCommand, inspectWaiting, readSettings, rejectWaitingCommand } from "../index.ts";
import type { ToolDefinition } from "../index.ts";
import { createHarness } from "../testing.ts";
import type { TestHarness } from "../testing.ts";

let opened: TestHarness | null = null;

afterEach(() => {
  opened?.cleanup();
  opened = null;
});

const viewTool: ToolDefinition = defineTool<Record<string, never>>({
  name: "TestSampleView",
  description: "Narzędzie wzorcowe rdzenia: zwraca tekst i model podglądu dla Operatora.",
  sideEffects: "read",
  inputSchema: { type: "object", properties: {}, additionalProperties: false },
  run: async () => ({ text: "gotowe", view: { kind: "panel", rows: 2 } }),
});

test("model podglądu narzędzia trafia do zdarzenia result bez zmian", async () => {
  opened = createHarness([viewTool]);
  const event = await opened.channel.result(opened.executor.submit("TestSampleView", {}).id);
  expect(event.text).toBe("gotowe");
  expect(event.view).toEqual({ kind: "panel", rows: 2 });
});

test("strażnica ścieżek rozwija przedrostek katalogu sesji z zapisu zwięzłego", () => {
  opened = createHarness([viewTool]);
  const guard = new Guard({ env: opened.env, cwd: "/", settings: readSettings(opened.env) });
  expect(guard.check("read", "$DANACO_SESSION/native/results/work-1.txt")).toEndWith("/native/results/work-1.txt");
  expect(guard.check("read", "$DANACO_SESSION/native/results/work-1.txt")).toStartWith(guard.check("read", opened.sessionDir));
  expect(guard.check("read", "$DANACO_SESSIONS/a")).toBe(join("/", "$DANACO_SESSIONS", "a"));
});

test("wykrywanie poleceń czekających rdzenia jest rozbiorem składni wspólnym z warstwą safety", () => {
  const bypasses = ["cat /dev/zero", "yes", "nc -l 9000", "ping -c 60 host", "flock /tmp/blokada true", "x=sleep; $x 5", "s\\leep 5", "node -e 'setTimeout(() => {}, 5000)'"];
  for (const command of bypasses) expect([command, findWaitingCommand(command) !== null]).toEqual([command, true]);
  for (const command of bypasses) expect(() => rejectWaitingCommand(command)).toThrow(ToolError);
  expect(findWaitingCommand("Start-Sleep -Seconds 5", "powershell")).toBe("start-sleep");
  expect(findWaitingCommand("Start-Sleep -Seconds 5")).toBe("start-sleep");
  expect(findWaitingCommand("cat", "bash", { stdin: "dane" })).toBeNull();
  expect(findWaitingCommand("cat")).toBe("cat bez pliku");
  expect(inspectWaiting("$NIEZNANY argument")[0]?.kind).toBe("unresolved");
  expect(() => rejectWaitingCommand("$NIEZNANY argument")).toThrow("Polecenie odrzucone");
  expect(() => rejectWaitingCommand("$NARZEDZIE --wersja", "bash", { env: { NARZEDZIE: "git" } })).not.toThrow();
  expect(() => denyWaiting("ls -la")).not.toThrow();
  expect(() => rejectWaitingCommand("git log --oneline | head -5")).not.toThrow();
});
