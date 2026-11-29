// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, describe, expect, test } from "bun:test";
import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import type { ResultEvent } from "../../core/index.ts";
import { sessionsService } from "../index.ts";
import { createBench } from "./helpers.ts";
import type { Bench } from "./helpers.ts";

let bench: Bench;
const TIMEOUT_MS = 60_000;

afterEach(async () => {
  await bench.close();
});

function pwsh(command: string, extra: Record<string, unknown> = {}): Promise<ResultEvent> {
  return bench.run("PowerShell", { command, ...extra });
}

function body(event: ResultEvent): string[] {
  return event.text.split("\n").slice(1);
}

function running(): { name: string; pid: number }[] {
  return bench.harness.executor
    .services()
    .filter((record) => record.state === "running")
    .map((record) => ({ name: record.name, pid: record.pid }));
}

describe("trwały proces sesji PowerShell", () => {
  test(
    "polecenia sesji wykonuje jeden proces usługowy rdzenia, a zamknięcie wykonawcy go kończy",
    async () => {
      bench = createBench();
      const first = await pwsh("$licznik = 1; $PID");
      const second = await pwsh("$licznik += 1; \"$licznik $PID\"");
      expect(first.text).toMatch(/^OK \S+ 1L\n\d+$/);
      expect(body(second)).toEqual(["2 " + body(first)[0]]);
      expect(running()).toEqual([{ name: "terminal-pwsh-main-" + first.id, pid: Number(body(first)[0]) }]);
      const third = await pwsh("'trzecie'");
      const sessions = sessionsService(bench.harness.executor.session).sessions();
      expect(sessions).toEqual([{ name: "powershell:main", pid: Number(body(first)[0]), cwd: bench.workspace, busy: false, work_id: third.id }]);
      const other = await pwsh("\"[$licznik] $PID\"", { session_name: "druga" });
      expect(body(other)[0]).toStartWith("[] ");
      expect(running()).toHaveLength(2);
      await bench.harness.executor.shutdown();
      expect(bench.harness.executor.services().filter((record) => record.state === "running")).toEqual([]);
    },
    TIMEOUT_MS,
  );

  test(
    "wyjście polecenia trafia do plików zadania w katalogu sesji bez wierszy znacznika, a kod wyjścia do rekordu zadania",
    async () => {
      bench = createBench();
      const event = await pwsh("Write-Output 'pierwszy'; bash -c 'echo uwaga >&2; exit 3'");
      expect(event.text).toMatch(/^EXIT 3 \S+ 2L stderr=1L\npierwszy\nuwaga$/);
      const data = event.data as { stdout_path: string; stderr_path: string };
      expect(data.stdout_path).toBe(join(bench.harness.sessionDir, "native", "work", event.id + ".0.stdout"));
      expect(readFileSync(data.stdout_path, "utf8")).toBe("pierwszy\n");
      expect(readFileSync(data.stderr_path, "utf8")).toBe("uwaga\n");
      expect(bench.harness.executor.work(event.id)).toMatchObject({ exitCode: 3, signal: null, state: "error" });
      expect(event.exitCode).toBe(3);
      const merged = await pwsh("Write-Output 'a'; bash -c 'echo b >&2'; Write-Error 'c'", { merge_stderr: true });
      expect(merged.text).toMatch(/^ERRORS 1 \S+ \d+L wiersze_błędów=1\na\nb\n/);
      expect(merged.text).not.toContain("stderr=");
    },
    TIMEOUT_MS,
  );

  test(
    "polecenie jednorazowe widzi stan sesji i niczego w nim nie zmienia",
    async () => {
      bench = createBench();
      const session = await pwsh("$a = 1; function Podwoj($x) { $x * 2 }; $env:DANACO_PROBA = 'sesja'; $PID");
      const once = await pwsh("\"$a $(Podwoj 4) $env:DANACO_PROBA $PID\"; $a = 2; $global:b = 3; $env:DANACO_PROBA = 'zmiana'; $env:DANACO_NOWA = 'x'; function Podwoj($x) { 0 }; (Get-Location).Path", { cwd: "scratch" });
      expect(body(once)).toEqual(["1 8 sesja " + body(session)[0], bench.scratch]);
      expect(once.text).not.toContain("cwd=");
      const after = await pwsh("\"$a [$b] $(Podwoj 4) $env:DANACO_PROBA [$env:DANACO_NOWA] $PID\"; (Get-Location).Path");
      expect(body(after)).toEqual(["1 [] 8 sesja [] " + body(session)[0], bench.workspace]);
      const environment = await pwsh("$env:TMPDIR; $b = 9", { env: { TMPDIR: "/tmp/jednorazowy" } });
      expect(body(environment)).toEqual(["/tmp/jednorazowy"]);
      expect(body(await pwsh("\"$env:TMPDIR [$b]\""))).toEqual([bench.scratch + " []"]);
      expect(running()).toHaveLength(1);
    },
    TIMEOUT_MS,
  );

  test(
    "polecenie kończące proces sesji i limit czasu zostawiają stan z ostatniej migawki",
    async () => {
      bench = createBench();
      const first = await pwsh("$trwala = 'zostaje'; $PID");
      const exited = await pwsh("$trwala = 'utracona'; exit 5");
      expect(exited.text).toMatch(/^EXIT 5 \S+ stan sesji bez zmian \(polecenie zakończyło powłokę\)$/);
      expect(bench.harness.executor.work(exited.id)?.exitCode).toBe(5);
      const second = await pwsh("\"$trwala\"; $PID");
      expect(body(second)[0]).toBe("zostaje");
      expect(body(second)[1]).not.toBe(body(first)[0]);
      const late = await pwsh("$trwala = 'po limicie'; $h = [Security.Cryptography.SHA256]::Create(); $b = [byte[]]::new(4194304); foreach ($i in 1..20000) { $b[0] = $i % 250; $null = $h.ComputeHash($b) }", { timeout: 400 });
      expect(late.text).toMatch(/^TIMEOUT /);
      const third = await pwsh("\"$trwala\"; $PID");
      expect(body(third)[0]).toBe("zostaje");
      expect(body(third)[1]).not.toBe(body(second)[1]);
    },
    TIMEOUT_MS,
  );

  test(
    "restart uruchamia nowy proces z czystym stanem, a polecenie ze standardowym wejściem osobny proces z tym samym stanem",
    async () => {
      bench = createBench();
      const first = await pwsh("$x = 'a'; $PID");
      const fed = await pwsh("\"$x $PID\"; $x = 'b'; cat", { stdin: "wejście\n" });
      expect(body(fed)[0]).not.toBe("a " + body(first)[0]);
      expect(body(fed)[0]).toStartWith("a ");
      expect(body(fed)[1]).toBe("wejście");
      const next = await pwsh("\"$x\"; $PID");
      expect(body(next)[0]).toBe("b");
      expect(body(next)[1]).not.toBe(body(first)[0]);
      const cleared = await pwsh("\"[$x]\"; $PID", { restart: true });
      expect(body(cleared)[0]).toBe("[]");
      expect(body(cleared)[1]).not.toBe(body(next)[1]);
      expect(running()).toHaveLength(1);
      const once = await pwsh("Write-Output 'koniec'; exit 4", { cwd: "scratch" });
      expect(once.text).toMatch(/^EXIT 4 \S+ 1L\nkoniec$/);
    },
    TIMEOUT_MS,
  );

  test(
    "polecenie wyprzedzające długie polecenie sesji rusza w osobnym procesie, a wyprzedzone nie zapisuje stanu",
    async () => {
      bench = createBench({ env: { DANACO_TOOLS_TERMINAL_SESSION_PATIENCE_MS: "150" } });
      await pwsh("$stan = 'początek'");
      const slow = bench.harness.executor.submit("PowerShell", { command: "$stan = 'wolne'; $h = [Security.Cryptography.SHA256]::Create(); $b = [byte[]]::new(4194304); foreach ($i in 1..150) { $b[0] = $i % 250; $null = $h.ComputeHash($b) }; 'wolne gotowe'" });
      const quick = await pwsh("\"$stan\"; $stan = 'szybkie'");
      expect(quick.text).toMatch(new RegExp("^OK \\S+ 1L wyprzedzono " + slow.id + "\\npoczątek$"));
      const finished = await bench.harness.channel.result(slow.id ?? "");
      expect(finished.text).toMatch(/stan sesji bez zmian \(sesję przejęło nowsze polecenie\)\nwolne gotowe$/);
      expect(body(await pwsh("\"$stan\""))).toEqual(["szybkie"]);
    },
    TIMEOUT_MS,
  );

  test(
    "zmienna środowiska usunięta w sesji pozostaje usunięta po odtworzeniu stanu z migawki",
    async () => {
      bench = createBench();
      expect(body(await pwsh("$env:LC_ALL; $env:LC_ALL = $null; $obiekt = [System.Text.StringBuilder]::new('żywy')"))).toEqual(["C.UTF-8"]);
      expect(body(await pwsh("\"[$env:LC_ALL]\"; $obiekt.GetType().Name; [void]$obiekt.Append('!'); $obiekt.ToString()"))).toEqual(["[]", "StringBuilder", "żywy!"]);
      await pwsh("exit 0");
      expect(body(await pwsh("\"[$env:LC_ALL] $env:LANG\""))).toEqual(["[] C.UTF-8"]);
      await bench.close();
      bench = createBench({ env: { DANACO_TOOLS_TERMINAL_POWERSHELL_PERSISTENT: "0" } });
      await pwsh("$env:LC_ALL = $null");
      expect(body(await pwsh("\"[$env:LC_ALL] $env:LANG\""))).toEqual(["[] C.UTF-8"]);
      expect(body(await pwsh("$env:LC_ALL = 'pl'; 'ustawiona'"))).toEqual(["ustawiona"]);
      expect(body(await pwsh("$env:LC_ALL"))).toEqual(["pl"]);
    },
    TIMEOUT_MS,
  );

  test(
    "ustawienie Operatora wyłącza trwały proces: każde polecenie w osobnym procesie ze stanem z migawki",
    async () => {
      bench = createBench({ env: { DANACO_TOOLS_TERMINAL_POWERSHELL_PERSISTENT: "0" } });
      const first = await pwsh("$x = 4; $PID");
      const second = await pwsh("\"$x\"; $PID");
      expect(body(second)[0]).toBe("4");
      expect(body(second)[1]).not.toBe(body(first)[0]);
      expect(bench.harness.executor.services()).toEqual([]);
      expect(existsSync(join(bench.harness.sessionDir, "native", "work", first.id + ".1.stdout"))).toBe(true);
    },
    TIMEOUT_MS,
  );

  test("brak programu pwsh na hoście daje błąd unavailable ze wskazaniem narzędzia maszyny", async () => {
    bench = createBench({ env: { DANACO_TOOLS_TERMINAL_POWERSHELL_PROGRAM: "/nie/ma/pwsh" } });
    const event = await pwsh("'x'");
    expect(event.text).toBe("ERR unavailable: Brak programu /nie/ma/pwsh na hoście sesji. Polecenia PowerShell w maszynie Windows wykonuje VmWindowsExec.");
    expect(bench.harness.executor.services()).toEqual([]);
  });

  test(
    "zatrzymanie zadania kończy proces sesji, a następne polecenie dostaje nowy",
    async () => {
      bench = createBench();
      const first = await pwsh("$PID");
      const receipt = bench.harness.executor.submit("PowerShell", { command: "'start'; $h = [Security.Cryptography.SHA256]::Create(); $b = [byte[]]::new(4194304); foreach ($i in 1..30000) { $b[0] = $i % 250; $null = $h.ComputeHash($b) }" });
      const output = join(bench.harness.sessionDir, "native", "work", receipt.id + ".0.stdout");
      while (!existsSync(output) || readFileSync(output, "utf8") !== "start\n") await new Promise((resolve) => setTimeout(resolve, 20));
      bench.harness.executor.stop(receipt.id ?? "", "test");
      const stopped = await bench.harness.channel.result(receipt.id ?? "");
      expect(stopped.state).toBe("stopped");
      const next = await pwsh("$PID");
      expect(body(next)[0]).not.toBe(body(first)[0]);
    },
    TIMEOUT_MS,
  );
});
