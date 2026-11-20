// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, beforeEach, expect, test } from "bun:test";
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
  expect(harness.client.calls).toHaveLength(0);
});

test("wynik polecenia: wiersz stanu i wyjście, limit czasu z marginesem", async () => {
  harness.client.on("shell", { stdout: "alfa\nbeta\n", stderr: "uwaga\n" });
  const done = await harness.call("VmLinuxExec", { command: "make build", timeout_s: 90 });
  expect(done.text).toBe("OK 0 1.2 s\nalfa\nbeta\nuwaga");
  expect(done.isError).toBe(false);
  expect(harness.client.of("shell")[0]).toMatchObject({ pool: "linux", vmSession: "abcd1234", operation: ["shell", "make build", "--czas", "90"], timeoutS: 150 });
  harness.client.on("shell", { code: 2, stderr: "make: *** błąd\n" });
  const failed = await harness.call("VmLinuxExec", { command: "make" });
  expect(failed.text).toBe("EXIT 2 1.2 s\nmake: *** błąd");
  expect(failed.isError).toBe(true);
  expect(harness.client.of("shell")[1]?.operation).toEqual(["shell", "make", "--czas", "1800"]);
  harness.client.on("shell", { code: 124, timedOut: true, durationMs: 60_000 });
  expect((await harness.call("VmLinuxExec", { command: "make" })).text).toBe("TIMEOUT 124 1 min 0 s");
});

test("tryby wyjścia, filtr, cisza po powodzeniu i postęp", async () => {
  harness.client.on("shell", (request) => {
    request.onOutput?.("kompilacja 40%");
    request.onOutput?.("bez liczby");
    return { stdout: "krok 1\nerror: brak pliku\nkrok 2\n", stderr: "ostrzeżenie\n" };
  });
  expect((await harness.call("VmLinuxExec", { command: "x", output: "none" })).text).toBe("OK 0 1.2 s");
  expect((await harness.call("VmLinuxExec", { command: "x", quiet_on_success: true })).text).toBe("OK 0 1.2 s");
  expect((await harness.call("VmLinuxExec", { command: "x", output: "errors" })).text).toBe("OK 0 1.2 s\nerror: brak pliku");
  expect((await harness.call("VmLinuxExec", { command: "x", output: "stderr" })).text).toBe("OK 0 1.2 s\nostrzeżenie");
  expect((await harness.call("VmLinuxExec", { command: "x", output: "head", output_filter: "^krok" })).text).toBe("OK 0 1.2 s\nkrok 1\nkrok 2");
  expect((await harness.call("VmLinuxExec", { command: "x", progress_regex: "(\\d+)%" })).isError).toBe(false);
  expect((await harness.call("VmLinuxExec", { command: "x", output_filter: "(" })).text).toStartWith("ERR invalid_argument: Pole output_filter");
  expect((await harness.call("VmLinuxExec", {})).text).toStartWith("ERR invalid_argument: Podaj dokładnie jedno");
  expect((await harness.call("VmLinuxExec", { command: "a", commands: ["b"] })).text).toStartWith("ERR invalid_argument: Podaj dokładnie jedno");
});

test("seria poleceń kończy się na pierwszym błędzie", async () => {
  harness.client.on("shell", (request) => (request.operation[1] === "test" ? { code: 1, stdout: "FAIL x\n" } : { stdout: "ok\n" }));
  const result = await harness.call("VmLinuxExec", { commands: ["build", "test", "deploy"] });
  expect(result.text).toBe("[1/3] OK 0 1.2 s\nok\n[2/3] EXIT 1 1.2 s\nFAIL x\npominięto 1 kolejnych poleceń");
  expect(result.isError).toBe(true);
  expect(harness.client.of("shell")).toHaveLength(2);
  expect((result.data as { exit_codes: number[] }).exit_codes).toEqual([0, 1]);
});

test("cwd, env i stdin są składane w polecenie maszyny", async () => {
  await harness.call("VmLinuxExec", { command: "cat", cwd: "src/app", env: { TRYB: "it's" }, stdin: "dane\n" });
  expect(harness.client.of("shell")[0]?.operation[1]).toBe("cd -- 'src/app' && export TRYB='it'\\''s'; { cat\n} <<'DANACO_STDIN_END'\ndane\n\nDANACO_STDIN_END");
  await harness.call("VmWindowsExec", { command: "sort", cwd: "src", env: { A: "b'c" }, stdin: "x", desktop: true });
  const windows = harness.client.of("ssh")[0]?.operation ?? [];
  expect(windows.slice(2)).toEqual(["--czas", "1800", "--pulpit"]);
  expect(windows[1]).toStartWith("Set-Location -LiteralPath 'src'; $env:A = 'b''c'; $stdinPath = Join-Path $env:TEMP");
  expect(windows[1]).toContain("cmd /c ('powershell -NoProfile -NonInteractive -ExecutionPolicy Bypass -File \"' + $scriptPath + '\" < \"' + $stdinPath + '\"')");
  expect(windows[1]).toEndWith("; exit $stdinCode");
  const encoded = [...(windows[1] ?? "").matchAll(/FromBase64String\('([A-Za-z0-9+/=]+)'\)/g)].map((match) => Buffer.from(match[1] ?? "", "base64").toString("utf8"));
  expect(encoded).toEqual(["x\n", "\uFEFFsort"]);
  await harness.call("VmDesignStudioExec", { command: "ls", profile: "video" });
  expect(harness.client.of("shell").at(-1)?.operation).toEqual(["shell", "ls", "--czas", "1800", "--profil", "wideo"]);
  expect((await harness.call("VmLinuxExec", { command: "ls", cwd: "../x" })).text).toStartWith("ERR invalid_argument: Pole cwd");
  expect((await harness.call("VmLinuxExec", { command: "ls", cwd: "/etc" })).text).toStartWith("ERR invalid_argument: Pole cwd");
  expect((await harness.call("VmLinuxExec", { command: "ls", env: { "A B": "1" } })).text).toStartWith("ERR invalid_argument: Pole env");
  expect((await harness.call("VmLinuxExec", { command: "cat", stdin: "a\nDANACO_STDIN_END\nb" })).text).toStartWith("ERR invalid_argument: Pole stdin");
  expect((await harness.call("VmWindowsExec", { command: "cat", stdin: "a\n'@ x" })).isError).toBe(false);
  expect((await harness.call("VmLinuxExec", { command: "ls", wait_s: 3 })).state).toBe("rejected");
});
