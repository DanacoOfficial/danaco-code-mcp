// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, expect, test } from "bun:test";
import { mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { Guard, PolicyDenied, defineTool, findWaitingCommand, plainCommand, readSettings } from "../index.ts";
import type { ToolDefinition } from "../index.ts";
import { createHarness } from "../testing.ts";
import type { TestHarness } from "../testing.ts";

let opened: TestHarness | null = null;

afterEach(() => {
  opened?.cleanup();
  opened = null;
});

test("zapis maskujący nazwę programu nie omija wykrywania poleceń czekających", () => {
  const disguised: Array<[string, string]> = [
    ["/bin/sleep 5", "sleep"],
    ["\\sleep 5", "sleep"],
    ['"sleep" 5', "sleep"],
    ["'sleep' 5", "sleep"],
    ['sl""eep 5', "sleep"],
    ["busybox sleep 5", "sleep"],
    ["while sleep 1; do date; done", "sleep"],
    ["tail --follow=name log.txt", "tail -f"],
    ["gh run watch 12", "gh watch"],
    ["docker wait kontener", "docker wait"],
    ["kubectl rollout status deploy/x", "kubectl rollout status"],
    ["kubectl get pods -w", "kubectl --watch"],
    ["& 'Start-Sleep' 5", "start-sleep"],
    ["Start-Process notepad -Wait", "start-process -wait"],
  ];
  for (const [command, name] of disguised) expect(findWaitingCommand(command)).toBe(name);
  for (const command of ["echo 'sleep 5'", 'git commit -m "wait for it"', "grep -rn sleep src", "cat /var/log/sleep.log", "printf '%s\\n' \"tail -f\"", "gh pr view 12"]) expect(findWaitingCommand(command)).toBeNull();
  expect(plainCommand("r''m \"-rf\" 'a b'")).toBe("rm \"-rf\" 'a b'");
});

test("strażnica odrzuca zapis i usuwanie we wnętrzu repozytorium git, a odczyt pozostawia", () => {
  opened = createHarness([dataTool]);
  const repository = join(opened.sessionDir, "repo");
  mkdirSync(join(repository, ".git"), { recursive: true });
  writeFileSync(join(repository, ".git", "config"), "[core]\n");
  const guard = new Guard({ env: opened.env, cwd: repository, settings: readSettings(opened.env) });
  expect(() => guard.check("write", ".git/config")).toThrow(PolicyDenied);
  expect(() => guard.check("delete", join(repository, ".git"))).toThrow(PolicyDenied);
  expect(() => guard.check("write", join(repository, ".git", "hooks", "pre-commit"))).toThrow(PolicyDenied);
  expect(guard.check("read", ".git/config")).toBe(join(repository, ".git", "config"));
  expect(guard.check("write", ".gitignore")).toBe(join(repository, ".gitignore"));
});

const dataTool: ToolDefinition = defineTool<{ value: string }>({
  name: "TestSampleData",
  description: "Narzędzie wzorcowe rdzenia: zwraca wartość w tekście, danych strukturalnych i notatce postępu.",
  sideEffects: "read",
  inputSchema: { type: "object", properties: { value: { type: "string", description: "Wartość do zwrócenia. Domyślnie brak (wymagany)." } }, required: ["value"], additionalProperties: false },
  async run(input, context) {
    context.emit("postęp " + input.value);
    return { text: "wartość " + input.value, data: { nested: [{ token: input.value }] } };
  },
});

test("dane strukturalne wyniku i notatka postępu są maskowane tak jak tekst", async () => {
  opened = createHarness([dataTool]);
  const secret = "ghp_abcdefghijklmnopqrstuvwxyz0123456789";
  const receipt = opened.executor.submit("TestSampleData", { value: secret });
  const event = await opened.channel.result(receipt.id ?? "");
  expect(event.text).toBe("wartość [ZAMASKOWANO: token dostawcy]");
  expect(event.data).toEqual({ nested: [{ token: "[ZAMASKOWANO: token dostawcy]" }] });
  expect(opened.executor.work(receipt.id ?? "")?.note).toBe("postęp [ZAMASKOWANO: token dostawcy]");
});
