// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterAll, beforeAll, describe, expect, test } from "bun:test";
import { join } from "node:path";
import type { ResultEvent } from "../../core/index.ts";
import { createBench } from "./helpers.ts";
import type { Bench } from "./helpers.ts";

let bench: Bench;
const TIMEOUT_MS = 60_000;

beforeAll(() => {
  bench = createBench();
});

afterAll(async () => {
  await bench.close();
});

function pwsh(command: string, extra: Record<string, unknown> = {}): Promise<ResultEvent> {
  return bench.run("PowerShell", { command, ...extra });
}

describe("PowerShell", () => {
  test(
    "wynik zaczyna się wierszem stanu, a potwierdzenie wraca od razu",
    async () => {
      const receipt = bench.harness.executor.submit("PowerShell", { command: "Write-Output 'witaj'; 1 + 2" });
      expect(receipt.accepted).toBe(true);
      expect(bench.harness.channel.of("result")).toHaveLength(0);
      const event = await bench.harness.channel.result(receipt.id);
      expect(event.text).toMatch(/^OK \S+ 2L\nwitaj\n3$/);
      expect(event.isError).toBe(false);
    },
    TIMEOUT_MS,
  );

  test(
    "zmienne, funkcje, środowisko i katalog przechodzą między wywołaniami",
    async () => {
      const first = await pwsh("$liczba = 41; $lista = @('a', 'b'); function Dodaj($x) { $x + 1 }; $env:DANACO_PROBA = 'tak'; New-Item -ItemType Directory -Name pod | Out-Null; Set-Location pod", { session_name: "trwala" });
      expect(first.text).toMatch(/^OK \S+ cwd=.*\/pod$/);
      const second = await pwsh("Dodaj $liczba; $lista[1]; $env:DANACO_PROBA; (Get-Location).Path", { session_name: "trwala" });
      expect(second.text.split("\n").slice(1)).toEqual(["42", "b", "tak", join(bench.workspace, "pod")]);
      const other = await pwsh("\"[$liczba]\"; [pscustomobject]@{ Nazwa = 'tabela'; Liczba = 7 }");
      expect(other.text).toContain("[]");
      expect(other.text).toMatch(/Nazwa\s+Liczba\n-+\s+-+\ntabela\s+7/);
      const cleared = await pwsh("\"[$liczba]\"; (Get-Location).Path", { session_name: "trwala", restart: true });
      expect(cleared.text.split("\n").slice(1)).toEqual(["[]", bench.workspace]);
    },
    TIMEOUT_MS,
  );

  test(
    "katalogiem początkowym jest katalog sesji bash o tej samej nazwie",
    async () => {
      await bench.bash("cd scratch", { session_name: "wspolna" });
      const event = await pwsh("(Get-Location).Path", { session_name: "wspolna" });
      expect(event.text).toContain(bench.scratch);
    },
    TIMEOUT_MS,
  );

  test(
    "błąd niekończący podnosi isError i trafia do wiersza stanu",
    async () => {
      const event = await pwsh("Write-Output 'przed'; Write-Error 'pierwszy'; Write-Error 'drugi'; Write-Output 'po'");
      expect(event.text).toMatch(/^ERRORS 2 \S+ \d+L stderr=\d+L/);
      expect(event.text).toContain("pierwszy");
      expect(event.text).toContain("po");
      expect(event.isError).toBe(true);
      expect(event.text).not.toContain("\u001b");
    },
    TIMEOUT_MS,
  );

  test(
    "on_error=stop przerywa na pierwszym błędzie",
    async () => {
      const event = await pwsh("Write-Output 'przed'; Write-Error 'stop tutaj'; Write-Output 'niewidoczne'", { on_error: "stop" });
      expect(event.text).toMatch(/^EXIT 1 /);
      expect(event.text).toContain("stop tutaj");
      expect(event.text).not.toContain("niewidoczne");
    },
    TIMEOUT_MS,
  );

  test(
    "kod wyjścia programu zewnętrznego i jego stderr bez zliczania błędów",
    async () => {
      const event = await pwsh("bash -c 'echo uwaga >&2; exit 3'");
      expect(event.text).toMatch(/^EXIT 3 \S+ 1L stderr=1L\nuwaga$/);
      const merged = await pwsh("Write-Output 'a'; bash -c 'echo b >&2'", { merge_stderr: true, cwd: "scratch", stdin: "" });
      expect(merged.text).toMatch(/^OK \S+ 2L\na\nb$/);
    },
    TIMEOUT_MS,
  );

  test(
    "limit czasu zatrzymuje polecenie",
    async () => {
      const event = await pwsh("Write-Output 'start'; bash " + join(bench.workspace, "dlugie.sh"), { timeout_s: 3 });
      expect(event.text).toMatch(/^TIMEOUT /);
    },
    TIMEOUT_MS,
  );
});
