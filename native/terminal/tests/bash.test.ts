// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, beforeEach, describe, expect, test } from "bun:test";
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { ManualClock } from "../../core/testing.ts";
import { createBench } from "./helpers.ts";
import type { Bench } from "./helpers.ts";

let bench: Bench;

beforeEach(() => {
  bench = createBench();
});

afterEach(async () => {
  await bench.close();
});

describe("wykonanie w tle i doręczenie", () => {
  test("potwierdzenie wraca przed wynikiem, a wynik zaczyna się wierszem stanu", async () => {
    const started = performance.now();
    const receipt = bench.harness.executor.submit("Bash", { command: "timeout 0.3 seq 1 99999999999 >/dev/null; echo koniec" });
    expect(performance.now() - started).toBeLessThan(100);
    expect(receipt.accepted).toBe(true);
    expect(receipt.text).toMatch(/^work-\d+$/);
    expect(bench.harness.channel.of("result")).toHaveLength(0);
    const event = await bench.harness.channel.result(receipt.id);
    expect(event.text).toMatch(/^OK \d+\.\ds 1L\nkoniec$/);
    expect(event.isError).toBe(false);
    expect(readFileSync(event.resultPath, "utf8")).toBe(event.text);
    expect(event.resultPath.startsWith(bench.harness.sessionDir)).toBe(true);
  });

  test("kod wyjścia różny od zera daje EXIT i błąd", async () => {
    const event = await bench.bash("echo przed; (exit 3)");
    expect(event.text).toMatch(/^EXIT 3 \d+\.\ds 1L\nprzed$/);
    expect(event.isError).toBe(true);
  });

  test("numer wiersza w komunikacie bash odpowiada poleceniu", async () => {
    const event = await bench.bash("echo a\nnie_ma_takiego_polecenia_x\necho b");
    expect(event.text).toContain("bash: line 2: nie_ma_takiego_polecenia_x");
  });

  test("wynik długi mieści się w limicie, zachowuje koniec wyjścia i wskazuje plik w katalogu sesji", async () => {
    const event = await bench.bash("seq 1 2000");
    expect(event.text.length).toBeLessThanOrEqual(1000);
    expect(event.text).toMatch(/^OK \d+\.\ds 2000L\n/);
    expect(event.text).toContain("\n2000\n");
    const pointer = /\[pominięto ([0-9]+) zn\.; pełny wynik: (\/[^\]]+)\]$/.exec(event.text);
    expect(pointer).not.toBeNull();
    const path = pointer?.[2] ?? "";
    expect(path.startsWith(bench.harness.sessionDir)).toBe(true);
    expect(readFileSync(path, "utf8").split("\n").filter((line) => line !== "")).toHaveLength(2000);
    expect(event.omitted).toBe(0);
  });

  test("limit znaków ustawia max_output_chars oraz max_chars", async () => {
    const own = await bench.bash("seq 1 2000", { max_output_chars: 300 });
    expect(own.text.length).toBeLessThanOrEqual(300);
    expect(own.text).toMatch(/\[pominięto [0-9]+ zn\.; pełny wynik: \//);
    const shared = await bench.bash("seq 1 2000", { max_chars: 5000 });
    expect(shared.text.length).toBeGreaterThan(1000);
    expect(shared.text.length).toBeLessThanOrEqual(5000);
  });

  test("wynik mieszczący się w limicie nie wskazuje pliku", async () => {
    const event = await bench.bash("seq 1 5");
    expect(event.text).not.toContain("pełny wynik");
  });
});

describe("sesja terminala", () => {
  test("katalog, zmienne, funkcje, aliasy i opcje przechodzą do kolejnych wywołań", async () => {
    const first = await bench.bash("mkdir -p sub && cd sub && export EKSPORT=1 && lokalna='a b' && tablica=(x y z) && powitaj() { echo \"witaj $1\"; } && alias skrot='echo alias-dziala' && shopt -s nullglob && set -o noclobber");
    expect(first.text).toMatch(/^OK \S+ cwd=.*\/sub$/);
    const second = await bench.bash('pwd; printenv EKSPORT; echo "$lokalna ${tablica[2]}"; powitaj swiat; skrot; shopt -q nullglob && echo nullglob; [[ -o noclobber ]] && echo noclobber');
    expect(second.text.split("\n").slice(1)).toEqual([join(bench.workspace, "sub"), "1", "a b z", "witaj swiat", "alias-dziala", "nullglob", "noclobber"]);
    expect(second.text).not.toContain("cwd=");
  });

  test("wartości wielowierszowe, znaki specjalne, tablice asocjacyjne i zmiana PATH przechodzą przez migawkę", async () => {
    await bench.bash("wiele=$'pierwszy\\ndeclare -x HOME=\"/x\"\\nostatni \"cytat\" $dolar `grawis`'; declare -A mapa=([klucz a]='wartość \"1\"' [b]=$'tab\\there'); export PATH=\"/dodany:$PATH\"; declare -i liczba=41; readonly stala=7");
    const event = await bench.bash('echo "$wiele"; echo "${mapa[klucz a]}|${mapa[b]}"; echo "${PATH%%:*}"; liczba+=1; echo "$liczba $stala"; echo "$HOME"', { max_chars: 4000 });
    expect(event.text.split("\n").slice(1)).toEqual(["pierwszy", 'declare -x HOME="/x"', 'ostatni "cytat" $dolar `grawis`', 'wartość "1"|tab\there', "/dodany", "42 7", process.env["HOME"] ?? ""]);
  });

  test("usunięta zmienna środowiska pozostaje usunięta", async () => {
    const env = { DO_USUNIECIA: "jest" };
    await bench.close();
    bench = createBench({ env });
    await bench.bash("unset DO_USUNIECIA");
    const event = await bench.bash('echo "[${DO_USUNIECIA:-brak}]"');
    expect(event.text).toContain("[brak]");
  });

  test("session_name daje niezależny stan, a restart go czyści", async () => {
    await bench.bash("ZMIENNA=glowna");
    const other = await bench.bash('echo "[${ZMIENNA:-pusta}]"', { session_name: "druga" });
    expect(other.text).toContain("[pusta]");
    const kept = await bench.bash('echo "[${ZMIENNA:-pusta}]"');
    expect(kept.text).toContain("[glowna]");
    const cleared = await bench.bash('echo "[${ZMIENNA:-pusta}]"', { restart: true });
    expect(cleared.text).toContain("[pusta]");
  });

  test("cwd i env działają jednorazowo bez zmiany stanu sesji", async () => {
    const once = await bench.bash("pwd; JEDNORAZOWA=1", { cwd: "scratch" });
    expect(once.text).toContain(bench.scratch);
    const after = await bench.bash('pwd; echo "[${JEDNORAZOWA:-brak}]"');
    expect(after.text).toContain(bench.workspace + "\n[brak]");
    const withEnv = await bench.bash('echo "$TMPDIR"', { env: { TMPDIR: "/tmp/inny" } });
    expect(withEnv.text).toContain("/tmp/inny");
    const refused = await bench.bash("true", { env: { PATH: "/x" } });
    expect(refused.text).toMatch(/^ERR invalid_argument: env: zmienna PATH/);
  });

  test("polecenie kończące powłokę nie zmienia stanu sesji", async () => {
    await bench.bash("STAN=przed");
    const exited = await bench.bash("STAN=po; exit 4");
    expect(exited.text).toMatch(/^EXIT 4 .*stan sesji bez zmian \(polecenie zakończyło powłokę\)/);
    const after = await bench.bash('echo "$STAN"');
    expect(after.text).toContain("przed");
  });

  test("polecenia jednej sesji wykonują się po kolei", async () => {
    const first = bench.harness.executor.submit("Bash", { command: "timeout 0.3 seq 1 99999999999 >/dev/null; KOLEJNOSC=pierwsze" });
    const second = bench.harness.executor.submit("Bash", { command: 'echo "$KOLEJNOSC"' });
    await bench.harness.channel.result(first.id);
    const event = await bench.harness.channel.result(second.id);
    expect(event.text).toContain("pierwsze");
  });

  test("długie polecenie nie wstrzymuje następnych i traci prawo zapisu stanu", async () => {
    await bench.close();
    bench = createBench({ env: { DANACO_TOOLS_TERMINAL_SESSION_PATIENCE_MS: "50" } });
    const slow = bench.harness.executor.submit("Bash", { command: "timeout 0.6 seq 1 99999999999 >/dev/null; SPOZNIONA=1" });
    const fast = bench.harness.executor.submit("Bash", { command: "SZYBKA=1; echo szybkie" });
    const fastEvent = await bench.harness.channel.result(fast.id);
    expect(bench.harness.channel.of("result")).toHaveLength(1);
    expect(fastEvent.text).toMatch(new RegExp("^OK \\S+ 1L wyprzedzono " + slow.id + "\\nszybkie$"));
    const slowEvent = await bench.harness.channel.result(slow.id);
    expect(slowEvent.text).toContain("stan sesji bez zmian (sesję przejęło nowsze polecenie)");
    const state = await bench.bash('echo "[${SPOZNIONA:-brak}] [${SZYBKA:-brak}]"');
    expect(state.text).toContain("[brak] [1]");
  });
});

describe("treść wyniku", () => {
  test("przy błędzie treścią są wiersze błędów z otoczeniem", async () => {
    const event = await bench.bash('for i in $(seq 1 60); do echo "krok $i"; done; echo "src/a.c:3: error: brak średnika"; for i in $(seq 61 120); do echo "krok $i"; done; (exit 2)');
    const lines = event.text.split("\n");
    expect(lines[0]).toMatch(/^EXIT 2 \S+ 121L wiersze_błędów=1$/);
    expect(lines.slice(1, 6)).toEqual(["krok 59", "krok 60", "src/a.c:3: error: brak średnika", "krok 61", "krok 62"]);
    expect(lines[6]).toMatch(/^\[pominięto \d+ zn\.; pełny wynik: \//);
  });

  test("tryby head, head_tail, tail, stderr, summary i none", async () => {
    const command = "seq 1 400; echo ostrzezenie >&2";
    const head = await bench.bash(command, { output: "head", max_output_chars: 400 });
    expect(head.text.split("\n")[1]).toBe("1");
    expect(head.text).not.toContain("\n400\n");
    const both = await bench.bash(command, { output: "head_tail", max_output_chars: 400 });
    expect(both.text).toContain("\n1\n");
    expect(both.text).toContain("\n…\n");
    expect(both.text).toContain("\n400\n");
    const tail = await bench.bash(command, { tail: true, max_output_chars: 400 });
    expect(tail.text).not.toContain("\n1\n");
    const stderr = await bench.bash(command, { output: "stderr" });
    expect(stderr.text).toMatch(/^OK \S+ 401L stderr=1L\nostrzezenie\n\[pominięto/);
    const summary = await bench.bash(command, { output: "summary" });
    expect(summary.text).toMatch(/^OK \S+ 401L stderr=1L$/);
    const none = await bench.bash(command, { output: "none" });
    expect(none.text).toMatch(/^OK \S+ 401L stderr=1L$/);
  });

  test("quiet_on_success i lista poleceń budowania Operatora dają sam wiersz stanu", async () => {
    const quiet = await bench.bash("seq 1 50", { quiet_on_success: true });
    expect(quiet.text).toMatch(/^OK \S+ 50L$/);
    const failed = await bench.bash("echo widoczne; false", { quiet_on_success: true });
    expect(failed.text).toContain("widoczne");
    await bench.close();
    bench = createBench({ env: { DANACO_TOOLS_TERMINAL_QUIET_COMMANDS: "seq 1" } });
    const listed = await bench.bash("seq 1 50");
    expect(listed.text).toMatch(/^OK \S+ 50L$/);
    const shown = await bench.bash("seq 1 3", { quiet_on_success: false });
    expect(shown.text).toContain("\n3");
    const silent = await bench.bash("seq 2 4", { verbosity: "quiet" });
    expect(silent.text).toMatch(/^OK \S+ 3L$/);
  });

  test("output_filter z otoczeniem, zwijanie powtórzeń i czyszczenie sekwencji terminala", async () => {
    const filtered = await bench.bash("seq 1 30", { output_filter: "^1[05]$", filter_context: 1 });
    expect(filtered.text.split("\n").slice(0, 8)).toEqual([expect.stringMatching(/^OK \S+ 30L trafienia=2$/), "9", "10", "11", "--", "14", "15", "16"]);
    const repeated = await bench.bash("printf 'x\\nx\\nx\\ny\\n'; printf '\\033[31mkolor\\033[0m\\n'; printf 'stary\\rnowy\\n'");
    expect(repeated.text.split("\n").slice(1)).toEqual(["x (×3)", "y", "kolor", "nowy"]);
    const raw = await bench.bash("printf 'x\\nx\\n'", { dedupe_lines: false });
    expect(raw.text.split("\n").slice(1)).toEqual(["x", "x"]);
    const invalid = await bench.bash("true", { output_filter: "(" });
    expect(invalid.text).toMatch(/^ERR invalid_argument: output_filter/);
  });

  test("summary_regex trafia do wiersza stanu, a progress_regex do notatki zadania", async () => {
    const event = await bench.bash("echo '10%'; echo '12 pass'; echo '80%'; echo '1 fail'", { summary_regex: ["\\d+ pass", "\\d+ fail", "\\d+ skip"], progress_regex: "(\\d+)%", output: "summary", label: "testy" });
    expect(event.text).toMatch(/^OK \S+ 4L 80% \| 12 pass, 1 fail$/);
    expect(bench.harness.executor.work(event.id ?? "")?.note).toBe("testy: 80%");
    const single = await bench.bash("echo 'razem 7'", { summary_regex: "razem \\d+", output: "none" });
    expect(single.text).toMatch(/\| razem 7$/);
  });

  test("stdin, merge_stderr, format json, fields i verbosity", async () => {
    const piped = await bench.bash("tr a-z A-Z", { stdin: "tekst" });
    expect(piped.text).toContain("TEKST");
    const merged = await bench.bash("echo a; echo b >&2; echo c", { merge_stderr: true });
    expect(merged.text).toMatch(/^OK \S+ 3L\na\nb\nc$/);
    const json = JSON.parse((await bench.bash("echo dane", { format: "json", max_chars: 5000 })).text) as Record<string, unknown>;
    expect(json["exit_code"]).toBe(0);
    expect(json["output"]).toBe("dane");
    const fields = await bench.bash("echo dane; exit 5", { fields: ["exit_code", "lines"] });
    expect(fields.text).toBe("exit_code=5\nlines=1");
    const unknown = await bench.bash("true", { fields: ["nie_ma"] });
    expect(unknown.text).toMatch(/^ERR invalid_argument: fields/);
    const verbose = await bench.bash("echo x", { verbosity: "verbose" });
    expect(verbose.text).toMatch(/\nstdout: \/.*\nstderr: \/.*\nsesja: \/.*bash-main$/);
  });

  test("changed_files wymienia pliki repozytorium zmienione przez polecenie", async () => {
    await bench.bash("git init -q . && git config user.email a@b.c && git config user.name t && echo 1 > stary.txt && git add stary.txt && git commit -qm init");
    const event = await bench.bash("echo 2 >> stary.txt; echo 3 > nowy.txt", { changed_files: true });
    expect(event.text.split("\n")[1]).toBe("zmienione pliki (2): nowy.txt, stary.txt");
    expect((event.data as { changed_files: string[] }).changed_files).toEqual(["nowy.txt", "stary.txt"]);
  });
});

describe("limity i zatrzymanie", () => {
  test("timeout zatrzymuje polecenie ze stanem TIMEOUT", async () => {
    const event = await bench.bash("echo start; bash dlugie.sh", { timeout: 200 });
    expect(event.text).toMatch(/^TIMEOUT \S+ 1L\nstart$/);
    expect(event.isError).toBe(true);
  });

  test("zatrzymanie zadania kończy proces i zwraca wynik częściowy", async () => {
    const receipt = bench.harness.executor.submit("Bash", { command: "echo czesc; bash dlugie.sh" });
    await Bun.sleep(150);
    bench.harness.executor.stop(receipt.id ?? "", "test");
    const event = await bench.harness.channel.result(receipt.id);
    expect(event.state).toBe("stopped");
    expect(event.text).toMatch(/^STOP \S+ 1L\nczesc$/);
  });

  test("limity Operatora ograniczają parametry agenta", async () => {
    await bench.close();
    bench = createBench({ env: { DANACO_TOOLS_TERMINAL_NICE: "5", DANACO_TOOLS_TERMINAL_TIMEOUT_S: "1", DANACO_TOOLS_TERMINAL_MAX_CPU_S: "2", DANACO_TOOLS_TERMINAL_MAX_MEM_MB: "4096" } });
    const event = await bench.bash("nice; ulimit -S -t; ulimit -S -v", { nice: 2, timeout_s: 30, max_cpu_s: 9, max_mem_mb: 100 });
    expect(event.text.split("\n")).toEqual([expect.stringMatching(/^OK \S+ 3L limit Operatora: timeout_ms=1000, max_cpu_s=2$/), "5", "2", "102400"]);
    const higher = await bench.bash("nice", { nice: 9 });
    expect(higher.text).toContain("\n9");
  });

  test("brak zgody Code CLI odrzuca polecenie", async () => {
    await bench.close();
    bench = createBench({ overrides: { permission: async () => ({ behavior: "deny", reason: "polityka" }) } });
    const event = await bench.bash("echo x > wynik.txt");
    expect(event.text).toBe("ERR permission_denied: Brak zgody na uruchomienie polecenia: polityka.");
    expect(existsSync(join(bench.workspace, "wynik.txt"))).toBe(false);
  });

  test("długie zadanie dostaje timer i zdarzenia stanu z postępem", async () => {
    await bench.close();
    const clock = new ManualClock();
    bench = createBench({ clock });
    const receipt = bench.harness.executor.submit("Bash", { command: "echo '45%'; timeout 0.6 seq 1 99999999999 >/dev/null", progress_regex: "(\\d+)%" });
    await Bun.sleep(250);
    clock.advance(60_000);
    expect(bench.harness.channel.of("timer")).toHaveLength(1);
    clock.advance(60_000);
    const status = bench.harness.channel.of("status")[0];
    expect(status?.text).toContain("45%");
    await bench.harness.channel.result(receipt.id);
  });
});

describe("strażnica nadpisania z potwierdzeniem", () => {
  test("nadpisanie istniejącego pliku wstrzymuje alarm, a intended wykonuje je z migawką", async () => {
    const target = join(bench.workspace, "dane.txt");
    writeFileSync(target, "oryginał\n");
    const blocked = await bench.bash("echo nowe > dane.txt");
    expect(blocked.text).toMatch(/^!!! ALARM/);
    expect(blocked.text).toContain("Cele: dane.txt");
    expect(blocked.text).toContain('intended: ["dane.txt"]');
    expect(blocked.isError).toBe(true);
    expect(readFileSync(target, "utf8")).toBe("oryginał\n");
    const partial = await bench.bash("echo nowe > dane.txt", { intended: ["inny.txt"] });
    expect(partial.text).toMatch(/^!!! ALARM/);
    const done = await bench.bash("echo nowe > dane.txt", { intended: ["dane.txt"] });
    expect(done.text).toMatch(/^OK \S+ migawka op-\d+ \(cofnięcie: Undo\)$/);
    expect(readFileSync(target, "utf8")).toBe("nowe\n");
    const operation = (done.data as { operation: string }).operation;
    const record = JSON.parse(readFileSync(join(bench.harness.sessionDir, "native", "safety", "operations", operation, "operation.json"), "utf8")) as { files: Array<{ path: string; snapshot: string }> };
    expect(record.files[0]?.path).toBe(target);
    expect(readFileSync(record.files[0]?.snapshot ?? "", "utf8")).toBe("oryginał\n");
  });

  test("nowy plik, dopisanie i katalog zwolniony nie wymagają potwierdzenia", async () => {
    const created = await bench.bash("echo a > nowy.txt && echo b >> nowy.txt && cat nowy.txt 2>/dev/null");
    expect(created.text).toMatch(/^OK \S+ 2L\na\nb$/);
    const scratch = await bench.bash('echo 1 > "$TMPDIR/t.txt" && echo 2 > "$TMPDIR/t.txt" && rm -rf "$TMPDIR/t.txt" && echo usunieto');
    expect(scratch.text).toContain("usunieto");
  });

  test("porzucenie zmian git wymaga potwierdzenia identyfikatorem wzorca", async () => {
    const blocked = await bench.bash("git reset --hard HEAD");
    expect(blocked.text).toMatch(/^!!! ALARM/);
    expect(blocked.text).toContain('intended: ["git-discard"]');
    const confirmed = await bench.bash("git reset --hard HEAD", { intended: ["git-discard"] });
    expect(confirmed.text).not.toMatch(/^!!! ALARM/);
  });

  test("ścieżka chroniona jest odrzucana przed uruchomieniem", async () => {
    const event = await bench.bash("echo SEKRET=1 > .env");
    expect(event.text).toMatch(/^ERR protected_path/);
    expect(existsSync(join(bench.workspace, ".env"))).toBe(false);
  });

  test("ustawienie Operatora zamienia odrzucenie na alarm z potwierdzeniem", async () => {
    await bench.close();
    bench = createBench({ env: { DANACO_TOOLS_TERMINAL_DESTRUCTIVE: "alarm" } });
    writeFileSync(join(bench.workspace, "a.txt"), "x\n");
    const blocked = await bench.bash("rm a.txt");
    expect(blocked.text).toMatch(/^!!! ALARM/);
    const done = await bench.bash("rm a.txt", { intended: ["a.txt"] });
    expect(done.text).toMatch(/^OK \S+ migawka op-\d+/);
    expect(existsSync(join(bench.workspace, "a.txt"))).toBe(false);
  });
});
