// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterAll, beforeAll, expect, test } from "bun:test";
import { existsSync, mkdirSync, readFileSync, readdirSync, writeFileSync } from "node:fs";
import { getPriority } from "node:os";
import { join } from "node:path";
import type { WorkRecord } from "../../core/index.ts";
import { programsHarness } from "./helpers.ts";
import type { ProgramsHarness } from "./helpers.ts";

let harness: ProgramsHarness;
let counter = 0;

function results(): string {
  counter += 1;
  return join(harness.root, "wyniki-" + String(counter));
}

function input(name: string, text: string): string {
  const path = join(harness.root, name);
  writeFileSync(path, text);
  return path;
}

/** Skrypt długiego zadania obciążającego procesor; strażnica odrzuca takie polecenie zapisane wprost. */
function longScript(): string {
  return input("dlugie.sh", "head -c 40000000000 /dev/zero | sha256sum\n");
}

beforeAll(() => {
  harness = programsHarness({ DANACO_TOOLS_CORE_WORK_STOP_GRACE_MS: "100", DANACO_TOOLS_PROGRAMS_RUN_PARALLEL: "2" });
});

afterAll(() => harness.close());

test("ProgramsRun wykonuje polecenie, przenosi wyniki i sprząta katalog roboczy", async () => {
  const directory = results();
  const event = await harness.call("ProgramsRun", { command: 'cat "$INPUT_DIR/a.txt" > kopia.txt; mkdir pod; echo x > pod/b.log; echo gotowe', files: [input("a.txt", "treść")], results_dir: directory, expect_files: ["*.txt", "pod/*.log"] });
  expect(event.isError).toBe(false);
  const lines = event.text.split("\n");
  expect(lines[0]).toMatch(new RegExp("^EXIT 0 · \\d+,\\d s · 2 pliki 9 B → " + directory + "$"));
  expect(lines.slice(1)).toEqual(["kopia.txt 7 B", "pod/b.log 2 B", "gotowe"]);
  expect(readFileSync(join(directory, "kopia.txt"), "utf8")).toBe("treść");
  expect(readdirSync(join(harness.sessionDir, "native", "programs", "run"))).toEqual([]);
  const data = event.data as { type: string; exitCode: number; files: string[]; stdoutPath: string };
  expect([data.type, data.exitCode, data.files]).toEqual(["success", 0, [join(directory, "kopia.txt"), join(directory, "pod/b.log")]]);
  expect(data.stdoutPath).toStartWith(join(harness.sessionDir, "native", "work"));
});

test("domyślny katalog wyników leży w katalogu roboczym, a keep_work zostawia katalog uruchomienia", async () => {
  const event = await harness.call("ProgramsRun", { command: "echo 1 > w.txt", keep_work: true });
  const data = event.data as { resultsDir: string; work: string };
  expect(data.resultsDir).toBe(join(harness.sessionDir, "nexus-results", data.work));
  expect(data.work).toMatch(/^\d{8}-\d{6}-work-\d+$/);
  const work = join(harness.sessionDir, "native", "programs", "run", data.work);
  expect(event.text).toContain("katalog roboczy: " + work);
  expect(existsSync(join(work, "output", "w.txt"))).toBe(true);
  expect(existsSync(join(data.resultsDir, "w.txt"))).toBe(true);
});

test("błąd polecenia: kod wyjścia, stderr i tryby wyjścia", async () => {
  const command = "echo początek; echo 'fatal: zepsute' >&2; echo ostatni >&2; exit 3";
  const auto = await harness.call("ProgramsRun", { command, results_dir: results() });
  expect(auto.isError).toBe(true);
  expect(auto.text).toMatch(/^EXIT 3 · \d+,\d s · 0 plików → .*\npoczątek\n--- stderr ---\nfatal: zepsute\nostatni$/);
  const errors = await harness.call("ProgramsRun", { command, results_dir: results(), output: "errors" });
  expect(errors.text.split("\n").slice(1)).toEqual(["fatal: zepsute", "ostatni"]);
  const none = await harness.call("ProgramsRun", { command, results_dir: results(), output: "none" });
  expect(none.text.split("\n").length).toBe(1);
  expect((none.data as { type: string }).type).toBe("error");
});

test("expect_files zgłasza brakujące pliki", async () => {
  const event = await harness.call("ProgramsRun", { command: "echo 1 > jest.txt", results_dir: results(), expect_files: ["jest.txt", "*.mkv"] });
  expect(event.isError).toBe(true);
  expect(event.text).toContain("BRAK oczekiwanych plików: *.mkv");
});

test("karta programu: pierwsze wywołanie wstrzymane z kartą skróconą, drugie przechodzi", async () => {
  const first = await harness.call("ProgramsRun", { command: "ffx9 -i a b", results_dir: results() });
  expect(first.isError).toBe(true);
  expect(first.text).toStartWith("ERR card_required: polecenie nie zostało uruchomione; karty programów (ffx) są poniżej");
  expect(first.text).toContain("\nffx [video] 9.1 /opt/bin/ffx etag=");
  expect(first.text).toContain("- Bez -y pyta o nadpisanie.");
  const second = await harness.call("ProgramsRun", { command: "ffx9 -i a b", results_dir: results() });
  expect(second.text).toStartWith("EXIT 127 · ");
});

test("ustawienie kontroli kart: warn dopisuje uwagę, off pomija kontrolę", async () => {
  const warn = programsHarness({ DANACO_TOOLS_PROGRAMS_CARD_GATE: "warn" });
  const off = programsHarness({ DANACO_TOOLS_PROGRAMS_CARD_GATE: "off" });
  try {
    expect((await warn.call("ProgramsRun", { command: "shot || true" })).text).toContain("karty nieodczytane: shot");
    expect((await off.call("ProgramsRun", { command: "shot || true" })).text).not.toContain("karty");
  } finally {
    await warn.close();
    await off.close();
  }
});

test("alarm przed uruchomieniem dla celów poza katalogiem wyników i wykonanie po potwierdzeniu", async () => {
  const victim = input("ofiara.txt", "ważne");
  const blocked = await harness.call("ProgramsRun", { command: "rm -f " + victim, results_dir: results() });
  expect(blocked.isError).toBe(true);
  expect(blocked.text).toStartWith("!!! ALARM: POLECENIE ZMIENIA ALBO USUWA PLIKI POZA KATALOGIEM WYNIKÓW — NIE URUCHOMIONO !!!");
  expect(blocked.text).toContain("Cele poza $OUTPUT_DIR: " + victim);
  expect(blocked.text).toContain("intended=" + JSON.stringify([victim]));
  expect(existsSync(victim)).toBe(true);
  const confirmed = await harness.call("ProgramsRun", { command: "rm -f " + victim, results_dir: results(), intended: [victim] });
  expect(confirmed.isError).toBe(false);
  expect(existsSync(victim)).toBe(false);
  expect(confirmed.text).toMatch(/zmiany poza katalogiem wyników: op-\d+ \(Undo\)/);
});

test("alarm obejmuje zmianę katalogu, zmienne i wyjście w górę; cele w katalogu wyników nie alarmują", async () => {
  expect((await harness.call("ProgramsRun", { command: "cd /tmp && rm -f plik.txt" })).text).toStartWith("!!! ALARM");
  expect((await harness.call("ProgramsRun", { command: 'sed -i s/a/b/ "$INPUT_DIR/a.txt"' })).text).toStartWith("!!! ALARM");
  expect((await harness.call("ProgramsRun", { command: "rm -f ../../plik" })).text).toStartWith("!!! ALARM");
  const inside = await harness.call("ProgramsRun", { command: 'echo 1 > tmp.txt; rm -f tmp.txt "$OUTPUT_DIR/inny.txt"; cd "$OUTPUT_DIR" && rm -f x', results_dir: results() });
  expect(inside.text).toStartWith("EXIT 0 · ");
});

test("katalog wyników z zawartością wymaga replace; poprzednia zawartość trafia do kosza sesji", async () => {
  const directory = results();
  mkdirSync(directory);
  writeFileSync(join(directory, "stary.txt"), "stare");
  const refused = await harness.call("ProgramsRun", { command: "echo nowe > nowy.txt", results_dir: directory });
  expect(refused.text).toBe("ERR results_exist: Katalog wyników " + directory + " zawiera 1 poz. Podaj replace=true (poprzednia zawartość trafi do kosza sesji) albo inny results_dir.");
  const replaced = await harness.call("ProgramsRun", { command: "echo nowe > nowy.txt", results_dir: directory, replace: true });
  expect(replaced.text).toMatch(/poprzednia zawartość katalogu wyników w koszu sesji: op-\d+ \(Undo\)/);
  expect(readdirSync(directory)).toEqual(["nowy.txt"]);
  const journal = readFileSync(join(harness.sessionDir, "native", "safety", "journal.jsonl"), "utf8");
  expect(journal).toContain("stary.txt");
});

test("odrzucenia przed uruchomieniem: polecenie czekające, pliki, ścieżka chroniona, wyrażenie postępu", async () => {
  expect((await harness.call("ProgramsRun", { command: "sleep 5" })).text).toStartWith("ERR waiting_command:");
  expect((await harness.call("ProgramsRun", { command: "true", files: [join(harness.root, "nie-ma.bin")] })).text).toStartWith("ERR not_found: Nie ma plików wejściowych: ");
  mkdirSync(join(harness.root, "inny"), { recursive: true });
  const twice = await harness.call("ProgramsRun", { command: "true", files: [input("x.txt", "1"), input("inny/x.txt", "2")] });
  expect(twice.text).toContain("powtórzone: x.txt.");
  expect((await harness.call("ProgramsRun", { command: "true", files: [input(".env", "A=1")] })).text).toStartWith("ERR protected_path");
  expect((await harness.call("ProgramsRun", { command: "true", results_dir: "/etc/danaco/secrets/wyniki" })).text).toStartWith("ERR protected_path");
  expect((await harness.call("ProgramsRun", { command: "true", progress_regex: "(" })).text).toStartWith("ERR invalid_argument: Niepoprawne progress_regex");
});

test("postęp z progress_regex trafia do stanu zadania", async () => {
  const receipt = harness.executor.submit("ProgramsRun", { command: "echo 'klatka 10%'; echo 'klatka 55%'; echo koniec", progress_regex: "(\\d+)%", results_dir: results() });
  await harness.channel.result(receipt.id);
  expect(harness.executor.work(receipt.id ?? "")?.note).toBe("55%");
  const plain = harness.executor.submit("ProgramsRun", { command: "echo 'etap drugi'", progress_regex: "etap \\w+", results_dir: results() });
  await harness.channel.result(plain.id);
  expect(harness.executor.work(plain.id ?? "")?.note).toBe("etap drugi");
});

test("długie wyjście: wynik kończy się końcem wyjścia, pełne wyjście w pliku sesji", async () => {
  const event = await harness.call("ProgramsRun", { command: "seq 1 6000", results_dir: results() });
  expect(event.text).toStartWith("EXIT 0 · ");
  expect(event.text).toContain("\n1\n2\n3\n");
  expect(event.text).toContain("5999\n6000\n[pominięto ");
  expect(event.omitted).toBeGreaterThan(0);
  const data = event.data as { stdoutPath: string };
  expect(readFileSync(data.stdoutPath, "utf8").split("\n").length).toBe(6001);
});

test("zatrzymanie zadania kończy polecenie i zwraca stan STOP", async () => {
  const receipt = harness.executor.submit("ProgramsRun", { command: "echo start; bash " + longScript(), results_dir: results() });
  while (harness.executor.work(receipt.id ?? "")?.note !== "start") await new Promise((resolve) => setImmediate(resolve));
  harness.executor.stop(receipt.id ?? "", "test");
  const event = await harness.channel.result(receipt.id);
  expect(event.text).toStartWith("STOP · ");
});

test("zadania ponad limit równoległości czekają w kolejce i kończą się poprawnie", async () => {
  const receipts = [1, 2, 3, 4].map((number) => harness.executor.submit("ProgramsRun", { command: "echo " + String(number) + " > n.txt", results_dir: results() }));
  const events = await Promise.all(receipts.map((receipt) => harness.channel.result(receipt.id)));
  expect(events.map((event) => event.text.split(" ·")[0])).toEqual(["EXIT 0", "EXIT 0", "EXIT 0", "EXIT 0"]);
});

async function settled(target: ProgramsHarness, id: string | null): Promise<WorkRecord> {
  for (;;) {
    const record = target.executor.work(id ?? "");
    if (record !== null && record !== undefined && record.state !== "running" && record.state !== "queued") return record;
    await new Promise((resolve) => setImmediate(resolve));
  }
}

test("pusty katalog wyników założony domyślnie jest usuwany razem z pustym katalogiem nadrzędnym", async () => {
  const parent = join(harness.sessionDir, "nexus-results");
  const before = readdirSync(parent);
  const event = await harness.call("ProgramsRun", { command: "echo nic" });
  expect(event.text).toMatch(/^EXIT 0 · \d+,\d s · 0 plików\nnic$/);
  expect((event.data as { resultsDir: string | null }).resultsDir).toBeNull();
  expect(readdirSync(parent)).toEqual(before);
  const fresh = programsHarness();
  try {
    await fresh.call("ProgramsRun", { command: "echo nic" });
    expect(existsSync(join(fresh.sessionDir, "nexus-results"))).toBe(false);
  } finally {
    await fresh.close();
  }
  const kept = results();
  const explicit = await harness.call("ProgramsRun", { command: "echo nic", results_dir: kept });
  expect(explicit.text.split("\n")[0]).toEndWith(" · 0 plików → " + kept);
  expect(existsSync(kept)).toBe(true);
});

test("katalog wyników, którego nie da się założyć, kończy wywołanie błędem z podpowiedzią", async () => {
  const blocker = input("zwykły-plik.txt", "x");
  const event = await harness.call("ProgramsRun", { command: "echo nic", results_dir: join(blocker, "pod") });
  expect(event.text).toStartWith("ERR results_dir: Nie można założyć katalogu wyników " + join(blocker, "pod") + ": ");
  expect(event.text).toEndWith("Podaj inny results_dir.");
});

test("limity zasobów trafiają do polecenia, a limit Operatora obniża żądanie", async () => {
  const free = await harness.call("ProgramsRun", { command: "ulimit -t; ulimit -v; nice", max_cpu_s: 77, max_mem_mb: 8192, nice: 3 });
  expect(free.text.split("\n").slice(1)).toEqual(["77", String(8192 * 1024), String(Math.min(19, getPriority() + 3))]);
  const limited = programsHarness({ DANACO_TOOLS_PROGRAMS_RUN_MAX_CPU_S: "50", DANACO_TOOLS_PROGRAMS_RUN_NICE: "4" });
  try {
    const clamped = await limited.call("ProgramsRun", { command: "ulimit -t; nice", max_cpu_s: 100, nice: 1 });
    expect(clamped.text.split("\n").slice(1)).toEqual(["limit Operatora: max_cpu_s", "50", String(Math.min(19, getPriority() + 4))]);
    const inherited = await limited.call("ProgramsRun", { command: "ulimit -t" });
    expect(inherited.text.split("\n").slice(1)).toEqual(["50"]);
  } finally {
    await limited.close();
  }
  const exceeded = await harness.call("ProgramsRun", { command: "bash " + longScript(), max_cpu_s: 1 });
  expect(exceeded.isError).toBe(true);
  expect(exceeded.text).toMatch(/^(SIG (KILL|XCPU)|EXIT 1(37|52)) · /);
});

test("kod wyjścia i sygnał polecenia trafiają do rekordu zadania", async () => {
  const failed = await harness.call("ProgramsRun", { command: "exit 7" });
  expect(harness.executor.work(failed.id)).toMatchObject({ exitCode: 7, signal: null, pool: "programs" });
  const killed = await harness.call("ProgramsRun", { command: "kill -9 $$" });
  expect(killed.text).toStartWith("SIG KILL · ");
  expect(harness.executor.work(killed.id)).toMatchObject({ exitCode: null, signal: "SIGKILL" });
  expect((killed.data as { signal: string }).signal).toBe("SIGKILL");
});

test("notify ogranicza zdarzenie wyniku, a odrzucenie przed uruchomieniem jest doręczane zawsze", async () => {
  const quiet = harness.executor.submit("ProgramsRun", { command: "echo cicho", notify: "none" });
  const record = await settled(harness, quiet.id);
  expect(record).toMatchObject({ state: "done", delivery: "none", delivered: false });
  expect(readFileSync(join(harness.sessionDir, "native", "results", (quiet.id ?? "") + ".txt"), "utf8")).toContain("cicho");
  const success = harness.executor.submit("ProgramsRun", { command: "echo dobrze", notify: "error" });
  expect(await settled(harness, success.id)).toMatchObject({ state: "done", delivered: false });
  const failure = await harness.call("ProgramsRun", { command: "exit 2", notify: "error" });
  expect(failure.text).toStartWith("EXIT 2 · ");
  const rejected = await harness.call("ProgramsRun", { command: "true", files: [join(harness.root, "brak.bin")], notify: "none" });
  expect(rejected.text).toStartWith("ERR not_found: ");
  const unstaged = await harness.call("ProgramsRun", { command: "true", results_dir: join(input("zapora.txt", "x"), "pod"), notify: "none" });
  expect(unstaged.text).toStartWith("ERR results_dir: ");
});

test("uruchomienie czekające w kolejce zadań ciężkich nie zajmuje wspólnego limitu równoległości", async () => {
  const narrow = programsHarness({ DANACO_TOOLS_CORE_WORK_PARALLEL: "1", DANACO_TOOLS_PROGRAMS_RUN_PARALLEL: "1", DANACO_TOOLS_CORE_WORK_STOP_GRACE_MS: "100" });
  try {
    const long = narrow.executor.submit("ProgramsRun", { command: "echo start; bash " + longScript() });
    while (narrow.executor.work(long.id ?? "")?.note !== "start") await new Promise((resolve) => setImmediate(resolve));
    const queued = narrow.executor.submit("ProgramsRun", { command: "echo drugi" });
    while (narrow.executor.work(queued.id ?? "")?.note !== "w kolejce zadań ciężkich: 1") await new Promise((resolve) => setImmediate(resolve));
    const listing = await narrow.call("ProgramsCatalog", {});
    expect(listing.text).toStartWith("video (3) — ");
    expect(narrow.executor.work(long.id ?? "")?.state).toBe("running");
    narrow.executor.stop(queued.id ?? "", "test");
    expect((await narrow.channel.result(queued.id)).text).toBe("STOP · zatrzymano przed uruchomieniem polecenia");
    narrow.executor.stop(long.id ?? "", "test");
    expect((await narrow.channel.result(long.id)).text).toStartWith("STOP · ");
  } finally {
    await narrow.close();
  }
});
