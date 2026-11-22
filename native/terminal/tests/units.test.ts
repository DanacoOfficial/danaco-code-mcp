// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, describe, expect, test } from "bun:test";
import { ToolError, checkHeaders, systemClock } from "../../core/index.ts";
import { changedBetween, isQuietCommand } from "../execute.ts";
import { programOf, splitSegments } from "../guard.ts";
import { listSessions, sessionsService, tools } from "../index.ts";
import { Collector, cleanLine, compilePattern, isErrorLine, renderBody } from "../output.ts";
import type { CollectorOptions } from "../output.ts";
import { permitted, rejectReadOnlyWrites } from "../readonly.ts";
import { parseMeta, takeTurn } from "../session.ts";
import { readTerminalSettings } from "../settings.ts";
import { compactState, quoteAfter } from "../state.ts";
import { createBench } from "./helpers.ts";
import type { Bench } from "./helpers.ts";

function collector(options: Partial<CollectorOptions> = {}, notes: string[] = []): Collector {
  return new Collector({ budget: 200, dedupe: true, filter: null, filterContext: 0, errorContext: 1, summary: [], progress: null, now: () => 0, onProgress: (note) => notes.push(note), ...options });
}

describe("przetwarzanie wyjścia", () => {
  test("czyszczenie wiersza usuwa sekwencje terminala, BOM i przerysowania", () => {
    expect(cleanLine("\u001b[1;32mzielony\u001b[0m  ")).toBe("zielony");
    expect(cleanLine("﻿początek")).toBe("początek");
    expect(cleanLine("10%\r50%\r100%\r")).toBe("100%");
    expect(cleanLine("\u001b]0;tytuł\u0007treść")).toBe("treść");
  });

  test("wiersz podsumowania z zerem błędów nie jest błędem", () => {
    expect(isErrorLine("src/x.ts(3,1): error TS2304")).toBe(true);
    expect(isErrorLine("bash: linia 1: x: nie znaleziono polecenia")).toBe(true);
    expect(isErrorLine("12 pass, 0 failed")).toBe(false);
    expect(isErrorLine("wszystko w porządku")).toBe(false);
  });

  test("widoki zachowują początek i koniec w granicach budżetu", () => {
    const sink = collector();
    for (let index = 1; index <= 500; index += 1) sink.accept("stdout", "wiersz " + index);
    sink.finish();
    expect(sink.lines).toBe(500);
    expect(sink.complete).toBe(false);
    const head = renderBody(sink, "head", 60);
    expect(head.text.split("\n")[0]).toBe("wiersz 1");
    expect(head.omitted).toBeGreaterThan(0);
    const tail = renderBody(sink, "tail", 60);
    expect(tail.text.split("\n").at(-1)).toBe("wiersz 500");
    expect(tail.text.length).toBeLessThanOrEqual(61);
    const both = renderBody(sink, "head_tail", 120).text.split("\n");
    expect(both[0]).toBe("wiersz 1");
    expect(both).toContain("…");
    expect(both.at(-1)).toBe("wiersz 500");
    expect(renderBody(sink, "none", 100)).toEqual({ text: "", omitted: 0 });
  });

  test("tryb errors bez trafień oddaje koniec wyjścia, a stderr tylko wiersze stderr", () => {
    const sink = collector();
    sink.accept("stdout", "zwykły");
    sink.accept("stderr", "ostrzeżenie");
    sink.accept("stdout", "");
    sink.finish();
    expect(renderBody(sink, "errors", 100).text).toBe("zwykły\nostrzeżenie");
    expect(renderBody(sink, "stderr", 100).text).toBe("ostrzeżenie");
    expect(sink.stderrLines).toBe(1);
  });

  test("filtr z otoczeniem oddziela odcinki, a po wyczerpaniu budżetu zlicza trafienia", () => {
    const sink = collector({ filter: /x/, filterContext: 1, budget: 40 });
    for (let index = 0; index < 100; index += 1) sink.accept("stdout", index % 10 === 0 ? "x" + index : "wiersz" + index);
    sink.finish();
    expect(sink.matches?.hits).toBe(10);
    const body = renderBody(sink, "tail", 40).text.split("\n");
    expect(body.slice(0, 4)).toEqual(["x0", "wiersz1", "--", "wiersz9"]);
  });

  test("postęp: procent z wyrażenia albo ostatni wiersz nie częściej niż co pół sekundy", () => {
    const percents: string[] = [];
    const withPattern = collector({ progress: /(\d+)%/ }, percents);
    for (const line of ["10%", "10%", "bez", "55%"]) withPattern.accept("stdout", line);
    expect(percents).toEqual(["10%", "55%"]);
    expect(withPattern.percent).toBe(55);
    const notes: string[] = [];
    let now = 0;
    const plain = collector({ now: () => now }, notes);
    plain.accept("stdout", "pierwszy");
    plain.accept("stdout", "pominięty");
    now = 600;
    plain.accept("stdout", "");
    plain.accept("stdout", "drugi");
    expect(notes).toEqual(["pierwszy", "drugi"]);
  });

  test("niepoprawne wyrażenie regularne wraca jako komunikat", () => {
    expect(typeof compilePattern("(")).toBe("string");
    expect(compilePattern("a+")).toBeInstanceOf(RegExp);
  });
});

describe("sesja i ustawienia", () => {
  let bench: Bench | null = null;

  afterEach(async () => {
    await bench?.close();
    bench = null;
  });

  test("wiersz danych sesji jest oddzielany od treści polecenia", () => {
    expect(parseMeta("zwykły wiersz")).toEqual({ text: "zwykły wiersz", meta: null });
    expect(parseMeta("\u001edanaco 1 0 /srv/a b")).toEqual({ text: null, meta: { saved: 1, errors: 0, cwd: "/srv/a b" } });
    expect(parseMeta("bez końca\u001edanaco 3 2 /x")).toEqual({ text: "bez końca", meta: { saved: 3, errors: 2, cwd: "/x" } });
    expect(parseMeta("\u001edanaco uszkodzony").meta).toBeNull();
  });

  test("wyjście bez końcowego znaku nowego wiersza nie gubi treści ani danych sesji", async () => {
    bench = createBench();
    const event = await bench.bash("printf 'bez-konca' >&2; cd scratch");
    expect(event.text).toMatch(/^OK \S+ 1L stderr=1L cwd=.*scratch\nbez-konca$/);
  });

  test("wykaz sesji podaje dialekt, nazwę, katalog i ostatnie zadanie", async () => {
    bench = createBench();
    expect(listSessions(bench.harness.executor.session)).toEqual([]);
    const event = await bench.bash("cd scratch", { session_name: "budowa" });
    const sessions = listSessions(bench.harness.executor.session);
    expect(sessions).toHaveLength(1);
    expect(sessions[0]).toMatchObject({ dialect: "bash", name: "budowa", cwd: bench.scratch, turn: event.id, busy: false });
    expect(sessions[0]?.savedAt).not.toBeNull();
    const running = bench.harness.executor.submit("Bash", { command: "timeout 0.3 seq 1 99999999999 >/dev/null", session_name: "budowa" });
    await Bun.sleep(100);
    expect(sessionsService(bench.harness.executor.session).sessions()).toEqual([{ name: "budowa", pid: null, cwd: bench.scratch, busy: true, work_id: running.id }]);
    await bench.harness.channel.result(running.id);
    expect(sessionsService(bench.harness.executor.session).sessions()[0]?.busy).toBe(false);
  });

  test("zatrzymanie zadania czekającego w kolejce sesji nie uruchamia polecenia", async () => {
    bench = createBench({ env: { DANACO_TOOLS_TERMINAL_SESSION_PATIENCE_MS: "60000" } });
    const first = bench.harness.executor.submit("Bash", { command: "timeout 0.5 seq 1 99999999999 >/dev/null" });
    const second = bench.harness.executor.submit("Bash", { command: "echo nie-powinno > slad.txt" });
    await Bun.sleep(100);
    bench.harness.executor.stop(second.id ?? "", "test");
    const stopped = await bench.harness.channel.result(second.id);
    expect(stopped.state).toBe("stopped");
    await bench.harness.channel.result(first.id);
    const check = await bench.bash("ls");
    expect(check.text).not.toContain("slad.txt");
  });

  test("kolejka sesji zwalnia miejsce po zakończeniu poprzednika", async () => {
    const controller = new AbortController();
    const first = await takeTurn("klucz-testowy", "work-1", systemClock, controller.signal, 1000);
    const pending = takeTurn("klucz-testowy", "work-2", systemClock, controller.signal, 1000);
    first.release();
    const second = await pending;
    expect(second.overtook).toBeNull();
    second.release();
    const third = await takeTurn("klucz-testowy", "work-3", systemClock, controller.signal, 1000);
    expect(third.overtook).toBeNull();
    third.release();
  });

  test("ustawienia Operatora mają wartości domyślne i odrzucają wartości niepoprawne", () => {
    const defaults = readTerminalSettings({});
    expect(defaults).toMatchObject({ maxMemMb: 0, nice: 0, destructive: "reject", sessionPatienceMs: 3000, envAllowed: ["DANACO_SESSION", "TMPDIR"], changedFiles: false, bashProgram: "bash", powershellProgram: "pwsh" });
    const custom = readTerminalSettings({
      DANACO_TOOLS_TERMINAL_NICE: "99",
      DANACO_TOOLS_TERMINAL_MAX_MEM_MB: "abc",
      DANACO_TOOLS_TERMINAL_ENV_ALLOWED: "A, B,,",
      DANACO_TOOLS_TERMINAL_CHANGED_FILES: "1",
      DANACO_TOOLS_TERMINAL_DESTRUCTIVE: "inne",
      DANACO_TOOLS_TERMINAL_BASH_PROGRAM: "/bin/bash",
    });
    expect(custom).toMatchObject({ nice: 19, maxMemMb: 0, envAllowed: ["A", "B"], changedFiles: true, destructive: "reject", bashProgram: "/bin/bash" });
    expect(readTerminalSettings({ DANACO_TOOLS_TERMINAL_CHANGED_FILES: "off" }).changedFiles).toBe(false);
  });

  test("rozpoznanie poleceń budowania i porównanie stanu repozytorium", () => {
    const settings = readTerminalSettings({});
    expect(isQuietCommand("make -j8 all", settings)).toBe(true);
    expect(isQuietCommand("cd x && make", settings)).toBe(false);
    expect(isQuietCommand("sudo npm install --silent", settings)).toBe(true);
    expect(isQuietCommand("npm test", settings)).toBe(false);
    expect(isQuietCommand("", settings)).toBe(false);
    expect(changedBetween(null, new Map())).toBeNull();
    expect(changedBetween(new Map([["a", " M"], ["b", "??"], ["c", " M"]]), new Map([["a", " M"], ["c", "MM"], ["d", "??"]]))).toEqual(["b", "c", "d"]);
  });

  test("polecenie puste albo zbyt długie jest odrzucane przed uruchomieniem", async () => {
    bench = createBench();
    const empty = await bench.bash("   ");
    expect(empty.text).toMatch(/^ERR invalid_argument: command/);
    const long = await bench.bash("echo " + "ż".repeat(70_000));
    expect(long.text).toMatch(/^ERR invalid_argument: command: polecenie przekracza/);
    const invalid = bench.harness.executor.submit("Bash", { command: "true", session_name: "zła nazwa" });
    expect(invalid.accepted).toBe(false);
    const foreign = bench.harness.executor.submit("Bash", { command: "true", background: true });
    expect(foreign.accepted).toBe(false);
  });

  test("katalog jednorazowy, którego nie ma, daje kod 125 z wyjaśnieniem", async () => {
    bench = createBench();
    const event = await bench.bash("pwd", { cwd: "nie-ma-takiego" });
    expect(event.text).toMatch(/^EXIT 125 .*nie ustawiono katalogu albo limitu zasobów/);
  });
});

describe("migawka stanu bash", () => {
  const env = { HOME: "/home/u", LANG: "C.UTF-8", ZLOZONA: 'a"b', API_TOKEN: "tajne", USUNIETA: "x" };
  const dump = [
    'declare -- BASH="/usr/bin/bash"',
    'declare -ar BASH_VERSINFO=([0]="5" [1]="3")',
    'declare -x HOME="/home/u"',
    'declare -x LANG="pl_PL.UTF-8"',
    'declare -x ZLOZONA="a\\"b"',
    'declare -x API_TOKEN="tajne"',
    'declare -- wiele="pierwszy',
    'declare -x HOME="/home/u"',
    'ostatni \\" dalej',
    'koniec"',
    "declare -a tablica=([0]=$'a\\n\"b' [1]=\"c\")",
    "declare -- IFS=$' \\t\\n'",
    'declare -- __danaco_c="polecenie"',
    "declare -i licznik",
    "__danaco_unset=STARA\\ WRACA\\ ",
    "shopt -u nullglob",
    'declare -x HOME="/home/u"',
  ].join("\n");

  test("usuwa zmienne wewnętrzne i odziedziczone bez zmian, zachowuje wartości wielowierszowe", () => {
    const state = compactState(dump + '\ndeclare -x WRACA="1"', env, { PAGER: "cat" }).split("\n");
    expect(state).toEqual([
      'declare -x LANG="pl_PL.UTF-8"',
      'declare -x ZLOZONA="a\\"b"',
      'declare -x API_TOKEN="tajne"',
      'declare -- wiele="pierwszy',
      'declare -x HOME="/home/u"',
      'ostatni \\" dalej',
      'koniec"',
      "declare -a tablica=([0]=$'a\\n\"b' [1]=\"c\")",
      "declare -i licznik",
      "__danaco_unset='STARA WRACA USUNIETA PAGER'",
      "shopt -u nullglob",
      'declare -x HOME="/home/u"',
      'declare -x WRACA="1"',
    ]);
  });

  test("stan cudzysłowów obejmuje napisy zwykłe i zapis ANSI", () => {
    expect(quoteAfter('declare -- a="x', "none")).toBe("double");
    expect(quoteAfter('y\\" z"', "double")).toBe("none");
    expect(quoteAfter("declare -a t=([0]=$'a\\'b", "none")).toBe("ansi");
    expect(quoteAfter("declare -a t=([0]=$'a\"b' [1]=\"c\")", "none")).toBe("none");
  });
});

describe("zgodność programu", () => {
  test("rejestr programu zawiera Bash i PowerShell bez parametrów trybu pierwszoplanowego i oczekiwania", () => {
    expect(tools.map((tool) => tool.name)).toEqual(["Bash", "PowerShell"]);
    for (const tool of tools) {
      const names = Object.keys(tool.inputSchema.properties);
      expect(names.filter((name) => /background|foreground|wait|save_to|^s[h]ell$/.test(name))).toEqual([]);
      expect(tool.inputSchema.properties["notify"]?.enum).toEqual(["exit", "error", "none"]);
      expect(names).toContain("session_name");
      expect(tool.limitParameter).toBe("max_output_chars");
      expect(tool.description).toContain("doręczony samoczynnie");
      for (const property of Object.values(tool.inputSchema.properties)) expect(property.description).toMatch(/Domyślnie /);
    }
  });

  test("pliki kodu programu zaczynają się nagłówkiem", () => {
    expect(checkHeaders(new URL("..", import.meta.url).pathname).filter((problem) => !problem.startsWith("work/"))).toEqual([]);
  });
});

test("korzeń tylko do odczytu: polecenia odczytu są dopuszczone, pozostałe odrzucane", () => {
  const program = (text: string): { name: string; args: string[] } => {
    const [name = "", ...args] = text.split(" ");
    return { name, args };
  };
  for (const text of ["ls -la", "cat a.txt", "git status --short", "git -C /r log --oneline", "git --no-pager diff", "git branch --show-current", "git config --get user.name", "find . -name *.ts", "sort a.txt", "xargs grep -l x", "xargs -n 1 cat", "awk {print}", "cp a b"]) {
    expect([text, permitted(program(text))]).toEqual([text, true]);
  }
  for (const text of ["touch a", "mkdir d", "ln -s a b", "chmod 777 a", "mv a b", "git commit -m x", "git -C /r checkout -b n", "git branch nowa", "git config user.name x", "git diff --output=a", "find . -delete", "find . -exec rm {} ;", "sort -o a a", "xargs touch", "xargs -I {} rm {}", "awk {print>\"a\"}", "python3 s.py", "bash -c x", "make"]) {
    expect([text, permitted(program(text))]).toEqual([text, false]);
  }
});

test("korzeń tylko do odczytu: polecenie go dotyczy przez katalog bieżący, ścieżkę, zmienną i ścieżkę względną", () => {
  const roots = [{ alias: "lib", path: "/srv/lib" }];
  const run = (command: string, directories: string[] = ["/srv/main"], env: Record<string, string> = {}): string => {
    const programs = splitSegments(command).map(programOf);
    try {
      rejectReadOnlyWrites({ programs, text: command, directories, env, roots });
      return "ok";
    } catch (failure) {
      return failure instanceof ToolError ? failure.code : String(failure);
    }
  };
  expect(run("touch /srv/lib/a")).toBe("workspace_read_only");
  expect(run("touch a", ["/srv/main", "/srv/lib/sub"])).toBe("workspace_read_only");
  expect(run("touch $LIB/a", ["/srv/main"], { LIB: "/srv/lib" })).toBe("workspace_read_only");
  expect(run("touch ../lib/a")).toBe("workspace_read_only");
  expect(run("python3 -c \"open('/srv/lib/a','w')\"")).toBe("workspace_read_only");
  expect(run("touch --reference=/srv/lib/a b")).toBe("workspace_read_only");
  expect(run("touch /srv/library/a")).toBe("ok");
  expect(run("touch a")).toBe("ok");
  expect(run("cat /srv/lib/a | grep x")).toBe("ok");
  expect(run("touch /srv/lib/a", ["/srv/main"], {})).toBe("workspace_read_only");
  rejectReadOnlyWrites({ programs: [{ name: "touch", args: ["/srv/lib/a"] }], text: "touch /srv/lib/a", directories: ["/srv/main"], env: {}, roots: [] });
});
