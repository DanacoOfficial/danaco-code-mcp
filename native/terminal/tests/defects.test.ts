// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterAll, beforeAll, describe, expect, test } from "bun:test";
import { readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { rejectWaitingCommand } from "../../core/index.ts";
import { inspectCommand } from "../../safety/index.ts";
import { createBench } from "./helpers.ts";
import type { Bench } from "./helpers.ts";

let bench: Bench;
const TIMEOUT_MS = 60_000;

beforeAll(() => {
  bench = createBench();
  for (const name of ["a.txt", "cel.txt", "zrodlo.txt"]) writeFileSync(join(bench.workspace, name), "treść " + name + "\n");
});

afterAll(async () => {
  await bench.close();
});

const ids = (command: string, dialect: "bash" | "powershell"): string[] => inspectCommand(command, dialect).hits.map((hit) => hit.id);

/** Programy zewnętrzne o skutku masowej edycji albo usuwania: ta sama reguła w obu powłokach. */
const EXTERNAL_REJECTED: ReadonlyArray<[string, string]> = [
  ["sed -i 's/a/b/' a.txt", "sed-in-place"],
  ["gsed --in-place 's/a/b/' a.txt", "sed-in-place"],
  ["perl -pi -e 's/a/b/' a.txt", "perl-in-place"],
  ["ruby -i -pe '$_.upcase!' a.txt", "ruby-in-place"],
  ["gawk -i inplace '{ print }' a.txt", "awk-in-place"],
  ["find . -name '*.txt' -delete", "find-delete"],
  ["find . -name '*.txt' -exec rm {} +", "find-exec"],
  ["ls | xargs rm", "xargs-remove"],
  ["unlink a.txt", "rm"],
  ["shred a.txt", "rm"],
  ["git rm a.txt", "git-remove"],
  ["ex -sc '%s/a/b/g|x' a.txt", "editor-script"],
  ["rsync -a --delete zrodlo/ cel/", "rsync-delete"],
];

/** Programy zewnętrzne nadpisujące plik: alarm w obu powłokach. */
const EXTERNAL_ALARMED: ReadonlyArray<[string, string]> = [
  ["truncate -s 0 a.txt", "truncate"],
  ["dd if=/dev/zero of=a.txt bs=1 count=1", "dd-output"],
];

describe("PowerShell: lista masowej edycji i usuwania zgodna z Bash", () => {
  test.each(EXTERNAL_REJECTED)("analizator rozpoznaje w obu powłokach: %s", (command, id) => {
    expect(ids(command, "bash")).toEqual([id]);
    expect(ids(command, "powershell")).toEqual([id]);
  });

  test.each(EXTERNAL_ALARMED)("nadpisanie programem zewnętrznym w obu powłokach: %s", (command, id) => {
    expect(ids(command, "bash")).toEqual([id]);
    expect(ids(command, "powershell")).toEqual([id]);
  });

  test("zapis maskujący nazwę programu, wywołanie operatorem i blok potoku", () => {
    for (const command of ["/usr/bin/sed -i 's/a/b/' a.txt", "& sed -i 's/a/b/' a.txt", "& '/usr/bin/sed' -i 's/a/b/' a.txt", "sed.exe -i 's/a/b/' a.txt", "Get-ChildItem *.txt | ForEach-Object { sed -i 's/a/b/' $_ }"]) {
      expect(ids(command, "powershell")).toEqual(["sed-in-place"]);
    }
    expect(ids("perl.exe -pi -e 's/a/b/' a.txt", "powershell")).toEqual(["perl-in-place"]);
  });

  test("polecenia własne i aliasy usuwania pozostają pod regułą Remove-Item", () => {
    for (const command of ["Remove-Item a.txt", "rm a.txt", "del a.txt", "erase a.txt", "ri a.txt", "rd katalog", "rmdir katalog"]) expect(ids(command, "powershell")).toEqual(["remove-item"]);
    expect(ids("rm -rf katalog", "powershell")).toEqual(["remove-item-recursive"]);
    expect(ids("Get-ChildItem *.txt | Remove-Item", "powershell")).toEqual(["remove-item"]);
  });

  test("Tee-Object nadpisuje plik, a z -Append albo -Variable nie", () => {
    expect(ids("Get-Date | Tee-Object -FilePath a.txt", "powershell")).toEqual(["tee-object"]);
    expect(ids("Get-Date | tee a.txt", "powershell")).toEqual(["tee-object"]);
    expect(ids("Get-Date | Tee-Object -FilePath a.txt -Append", "powershell")).toEqual([]);
    expect(ids("Get-Date | Tee-Object -Variable wynik", "powershell")).toEqual([]);
  });

  test("odczyt tymi samymi programami nie jest zgłaszany", () => {
    for (const command of ["sed -n 1p a.txt", "perl -e 'print 1'", "find . -name '*.txt'", "git status --short", "rsync -a zrodlo/ cel/"]) expect(ids(command, "powershell")).toEqual([]);
  });

  test.each(["sed -i 's/treść/zmiana/' a.txt", "perl -pi -e 's/treść/zmiana/' a.txt", "find . -name 'a.txt' -delete", "unlink a.txt", "git rm a.txt"])(
    "narzędzie PowerShell odrzuca: %s",
    async (command) => {
      const event = await bench.run("PowerShell", { command });
      expect(event.text).toMatch(/^ERR destructive_command: Polecenie odrzucone: .*(Edit|Delete)/);
      expect(readFileSync(join(bench.workspace, "a.txt"), "utf8")).toBe("treść a.txt\n");
    },
    TIMEOUT_MS,
  );

  test(
    "narzędzie PowerShell wstrzymuje alarmem nadpisanie przez truncate i Tee-Object",
    async () => {
      for (const command of ["truncate -s 0 a.txt", "'x' | Tee-Object -FilePath a.txt"]) {
        const event = await bench.run("PowerShell", { command });
        expect(event.text).toStartWith("!!! ALARM");
        expect(event.text).toContain('intended: ["a.txt"]');
      }
      expect(readFileSync(join(bench.workspace, "a.txt"), "utf8")).toBe("treść a.txt\n");
    },
    TIMEOUT_MS,
  );
});

describe("pętla z napisem w treści", () => {
  const waiting = (command: string, dialect: "bash" | "powershell"): (() => void) => () => rejectWaitingCommand(command, dialect, { platform: "unix" });

  test.each(['foreach ($i in 1..3) { "wiersz $i" }', "foreach ($i in 1..3) { 'stały' }", '1..3 | ForEach-Object { "wiersz $_" }', '1..3 | % { "wiersz $_" }', 'for ($i = 0; $i -lt 3; $i++) { "obrót $i" }', 'foreach ($nazwa in "a", "b") { "plik $nazwa" }'])(
    "pętla skończona wypisująca napis przechodzi: %s",
    (command) => {
      expect(waiting(command, "powershell")).not.toThrow();
    },
  );

  test.each([
    ["foreach ($i in 1..3) { }", "pętla zajęta bez polecenia w treści"],
    ['foreach ($nazwa in "a", "b") { }', "pętla zajęta bez polecenia w treści"],
    ["1..3 | ForEach-Object { }", "pętla zajęta bez polecenia w treści"],
    ['"a" | ForEach-Object { "b" }; do { } while ($x -lt 3)', "pętla zajęta bez polecenia w treści"],
    ['while ($true) { "czekam" }', "pętla bez końca"],
    ['for (;;) { "czekam" }', "pętla bez końca"],
    ['while (-not (Test-Path gotowe.txt)) { "czekam" }', "pętla odpytująca"],
    ['do { "czekam" } until (Test-Path gotowe.txt)', "pętla odpytująca"],
    ['while ((Get-Process -Name budowa -ErrorAction Ignore)) { "trwa" }', "pętla odpytująca"],
  ])("pętla czekająca jest nadal odrzucana: %s", (command, name) => {
    expect(waiting(command, "powershell")).toThrow(name);
  });

  test("bash: pętla skończona z napisem przechodzi, pętle bez końca i odpytujące nie", () => {
    expect(waiting("for i in 1 2 3; do echo \"wiersz $i\"; done", "bash")).not.toThrow();
    expect(waiting("while true; do echo 'czekam'; done", "bash")).toThrow("pętla bez końca");
    expect(waiting("while ! test -e gotowe.txt; do echo 'czekam'; done", "bash")).toThrow("pętla odpytująca");
  });

  test(
    "narzędzie PowerShell wykonuje pętlę z samym napisem",
    async () => {
      const event = await bench.run("PowerShell", { command: 'foreach ($i in 1..3) { "wiersz $i" }' });
      expect(event.text.split("\n").slice(1)).toEqual(["wiersz 1", "wiersz 2", "wiersz 3"]);
      expect((await bench.run("PowerShell", { command: "foreach ($i in 1..3) { }" })).text).toStartWith("ERR waiting_command: ");
    },
    TIMEOUT_MS,
  );
});

describe("treść błędu PowerShell bez kodu prowadzącego", () => {
  const INTERNAL = /__danaco|__DANACO|scriptblock\]::Create/;

  test.each([
    [{}, "trwały proces sesji"],
    [{ cwd: "." }, "polecenie jednorazowe"],
    [{ stdin: "x" }, "osobny proces"],
  ])(
    "błąd składni i Write-Error nie ujawniają zmiennych kodu prowadzącego: %o (%s)",
    async (extra) => {
      const syntax = await bench.run("PowerShell", { command: "if (", ...extra });
      expect(syntax.text).toMatch(/^EXIT 1 /);
      expect(syntax.text).toContain("Syntax error: At line:1 char:5");
      expect(syntax.text).toContain("Missing condition in if statement after 'if ('.");
      expect(syntax.text).not.toMatch(INTERNAL);
      const written = await bench.run("PowerShell", { command: "Write-Error 'mój błąd'", ...extra });
      expect(written.text).toMatch(/^ERRORS 1 /);
      expect(written.text.split("\n").slice(1)).toEqual(["Write-Error: mój błąd"]);
    },
    TIMEOUT_MS,
  );

  test(
    "błąd polecenia zachowuje dotychczasową treść",
    async () => {
      const missing = await bench.run("PowerShell", { command: "Get-Item nieistnieje" });
      expect(missing.text).toMatch(/^ERRORS 1 .*\nGet-Item: Cannot find path '.*nieistnieje' because it does not exist\.$/);
      const thrown = await bench.run("PowerShell", { command: "throw 'awaria'" });
      expect(thrown.text.split("\n").slice(1)).toEqual(["Exception: awaria"]);
      expect(missing.text + thrown.text).not.toMatch(INTERNAL);
    },
    TIMEOUT_MS,
  );
});

describe("strażnica nadpisań: kopiowanie na istniejący plik", () => {
  test(
    "cp na istniejący plik daje alarm, a po potwierdzeniu migawkę; kopia pod nową nazwę wykonuje się od razu",
    async () => {
      const blocked = await bench.bash("cp zrodlo.txt cel.txt");
      expect(blocked.text).toStartWith("!!! ALARM: POLECENIE ZMIENIA ALBO USUWA PLIKI POZA NARZĘDZIAMI EDYCJI !!!\n  - nadpisanie albo usunięcie istniejącego pliku poleceniem: cp zrodlo.txt cel.txt\nCele: cel.txt");
      expect(blocked.text).toEndWith('Kontynuacja wymaga powtórzenia wywołania z intended: ["cel.txt"].');
      expect(readFileSync(join(bench.workspace, "cel.txt"), "utf8")).toBe("treść cel.txt\n");
      const fresh = await bench.bash("cp zrodlo.txt nowy-cel.txt");
      expect(fresh.text).toMatch(/^OK \S+$/);
      const confirmed = await bench.bash("cp zrodlo.txt cel.txt", { intended: ["cel.txt"] });
      expect(confirmed.text).toMatch(/^OK \S+ migawka op-\d+ \(cofnięcie: Undo\)$/);
      expect(readFileSync(join(bench.workspace, "cel.txt"), "utf8")).toBe("treść zrodlo.txt\n");
    },
    TIMEOUT_MS,
  );

  test(
    "Copy-Item na istniejący plik daje ten sam alarm",
    async () => {
      const blocked = await bench.run("PowerShell", { command: "Copy-Item zrodlo.txt a.txt" });
      expect(blocked.text).toStartWith("!!! ALARM");
      expect(blocked.text).toContain('intended: ["a.txt"]');
      expect(readFileSync(join(bench.workspace, "a.txt"), "utf8")).toBe("treść a.txt\n");
    },
    TIMEOUT_MS,
  );
});
