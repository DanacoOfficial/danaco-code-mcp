// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, beforeEach, expect, test } from "bun:test";
import { readFileSync } from "node:fs";
import { createVmHarness } from "./helpers.ts";
import type { VmHarness } from "./helpers.ts";

let harness: VmHarness;
beforeEach(() => {
  harness = createVmHarness({ env: { DANACO_TOOLS_VM_SKILL_GUARD: "0" } });
});
afterEach(async () => {
  await harness.executor.shutdown();
  harness.cleanup();
});

const WAITING = ["sleep 30", "wait 123", "watch -n1 ls", "tail -f log.txt", "read -t 10 x", "inotifywait -m .", "while true; do sleep 1; done", "make && sleep 5"];

test("polecenia czekające są odrzucane przed uruchomieniem", async () => {
  for (const command of WAITING) expect((await harness.call("VmLinuxExec", { command })).text).toStartWith("ERR waiting_command");
  expect((await harness.call("VmWindowsExec", { command: "Start-Sleep -Seconds 30" })).text).toStartWith("ERR waiting_command");
  expect((await harness.call("VmWindowsExec", { commands: ["dir", "Wait-Process -Id 4"] })).text).toStartWith("ERR waiting_command");
  expect(harness.backend.requests).toHaveLength(0);
});

test("wynik polecenia: wiersz stanu i wyjście, limit czasu z marginesem", async () => {
  harness.backend.on("exec", { stdout: "alfa\nbeta\n", stderr: "uwaga\n" });
  const done = await harness.call("VmLinuxExec", { command: "make build", timeout_s: 90 });
  expect(done.text).toBe("OK 0 1.2 s\nalfa\nbeta\nuwaga");
  expect(done.isError).toBe(false);
  expect(harness.backend.of("exec")[0]).toEqual({ environment: "linux", vmSession: "abcd1234", profile: "", timeoutS: 150, operation: { op: "exec", command: "make build", commandTimeoutS: 90, desktop: false } });
  harness.backend.on("exec", { code: 2, stderr: "make: *** błąd\n" });
  const failed = await harness.call("VmLinuxExec", { command: "make" });
  expect(failed.text).toBe("EXIT 2 1.2 s\nmake: *** błąd");
  expect(failed.isError).toBe(true);
  expect(harness.backend.of("exec")[1]?.operation).toEqual({ op: "exec", command: "make", commandTimeoutS: 1800, desktop: false });
  harness.backend.on("exec", { code: 124, timedOut: true, durationMs: 60_000 });
  expect((await harness.call("VmLinuxExec", { command: "make" })).text).toBe("TIMEOUT 124 1 min 0 s");
});

test("tryby wyjścia, filtr, cisza po powodzeniu i postęp", async () => {
  harness.backend.on("exec", (_request, call) => {
    call.output?.("kompilacja 40%");
    call.output?.("bez liczby");
    call.progress("rozruch powłoki");
    return { stdout: "krok 1\nerror: brak pliku\nkrok 2\n", stderr: "ostrzeżenie\n" };
  });
  const full = "krok 1\nerror: brak pliku\nkrok 2\nostrzeżenie\n";
  const pointer = (id: number): string => "pełne wyjście bez filtra (wierszy: 4): " + harness.sessionDir + "/native/vm/output/work-" + id + "-1.txt";
  const shaped: ReadonlyArray<[Record<string, unknown>, string]> = [
    [{ output: "none" }, "OK 0 1.2 s\n" + pointer(1)],
    [{ quiet_on_success: true }, "OK 0 1.2 s\n" + pointer(2)],
    [{ output: "errors" }, "OK 0 1.2 s\nerror: brak pliku\n" + pointer(3)],
    [{ output: "stderr" }, "OK 0 1.2 s\nostrzeżenie\n" + pointer(4)],
    [{ output: "head", output_filter: "^krok" }, "OK 0 1.2 s\n" + pointer(5) + "\nkrok 1\nkrok 2"],
  ];
  for (const [input, expected] of shaped) {
    const result = await harness.call("VmLinuxExec", { command: "x", ...input });
    expect(result.text).toBe(expected);
    const [path = ""] = (result.data as { output_files: string[] }).output_files;
    expect(readFileSync(path, "utf8")).toBe(full);
  }
  const whole = await harness.call("VmLinuxExec", { command: "x", output_filter: "krok|error|ostrzeżenie" });
  expect(whole.text).toBe("OK 0 1.2 s\n" + full.trim());
  expect(whole.data).toEqual({ exit_codes: [0] });
  expect((await harness.call("VmLinuxExec", { command: "x", progress_regex: "(\\d+)%" })).isError).toBe(false);
  expect((await harness.call("VmLinuxExec", { command: "x", output_filter: "(" })).text).toStartWith("ERR invalid_argument: Pole output_filter");
  expect((await harness.call("VmLinuxExec", {})).text).toStartWith("ERR invalid_argument: Podaj dokładnie jedno");
  expect((await harness.call("VmLinuxExec", { command: "a", commands: ["b"] })).text).toStartWith("ERR invalid_argument: Podaj dokładnie jedno");
});

test("seria poleceń kończy się na pierwszym błędzie", async () => {
  harness.backend.on("exec", (request) => (request.operation.op === "exec" && request.operation.command === "test" ? { code: 1, stdout: "FAIL x\n" } : { stdout: "ok\n" }));
  const result = await harness.call("VmLinuxExec", { commands: ["build", "test", "deploy"] });
  expect(result.text).toBe("[1/3] OK 0 1.2 s\nok\n[2/3] EXIT 1 1.2 s\nFAIL x\npominięto 1 kolejnych poleceń");
  expect(result.isError).toBe(true);
  expect(harness.backend.of("exec")).toHaveLength(2);
  expect((result.data as { exit_codes: number[] }).exit_codes).toEqual([0, 1]);
});

test("cwd, env i stdin są składane w polecenie maszyny", async () => {
  await harness.call("VmLinuxExec", { command: "cat", cwd: "src/app", env: { TRYB: "it's" }, stdin: "dane\n" });
  expect(harness.backend.of("exec")[0]?.operation.command).toBe("cd -- 'src/app' && export TRYB='it'\\''s'; { cat\n} <<'DANACO_STDIN_END'\ndane\n\nDANACO_STDIN_END");
  await harness.call("VmWindowsExec", { command: "sort", cwd: "src", env: { A: "b'c" }, stdin: "x", desktop: true });
  const windows = harness.backend.of("exec")[1];
  expect(windows).toMatchObject({ environment: "windows", operation: { commandTimeoutS: 1800, desktop: true } });
  const script = windows?.operation.command ?? "";
  expect(script).toStartWith("Set-Location -LiteralPath 'src'; $env:A = 'b''c'; $stdinPath = Join-Path $env:TEMP");
  expect(script).toContain("cmd /c ('powershell -NoProfile -NonInteractive -ExecutionPolicy Bypass -File \"' + $scriptPath + '\" < \"' + $stdinPath + '\"')");
  expect(script).toEndWith("; exit $stdinCode");
  const encoded = [...script.matchAll(/FromBase64String\('([A-Za-z0-9+/=]+)'\)/g)].map((match) => Buffer.from(match[1] ?? "", "base64").toString("utf8"));
  expect(encoded).toEqual(["x\n", "\uFEFFsort"]);
  await harness.call("VmDesignStudioExec", { command: "ls", profile: "video" });
  expect(harness.backend.of("exec").at(-1)).toMatchObject({ environment: "design-studio", profile: "video", operation: { op: "exec", command: "ls", commandTimeoutS: 1800, desktop: false } });
  expect((await harness.call("VmLinuxExec", { command: "ls", cwd: "../x" })).text).toStartWith("ERR invalid_argument: Pole cwd");
  expect((await harness.call("VmLinuxExec", { command: "ls", cwd: "/etc" })).text).toStartWith("ERR invalid_argument: Pole cwd");
  expect((await harness.call("VmLinuxExec", { command: "ls", env: { "A B": "1" } })).text).toStartWith("ERR invalid_argument: Pole env");
  expect((await harness.call("VmLinuxExec", { command: "cat", stdin: "a\nDANACO_STDIN_END\nb" })).text).toStartWith("ERR invalid_argument: Pole stdin");
  expect((await harness.call("VmWindowsExec", { command: "cat", stdin: "a\n'@ x" })).isError).toBe(false);
  expect((await harness.call("VmLinuxExec", { command: "ls", wait_s: 3 })).state).toBe("rejected");
});
