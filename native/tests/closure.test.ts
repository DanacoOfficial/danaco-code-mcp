// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, describe, expect, test } from "bun:test";
import { spawnSync } from "node:child_process";
import { existsSync, linkSync, mkdirSync, readFileSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import type { PermissionDecision, Receipt, ResultEvent } from "../core/index.ts";
import { MemoryChannel, temporarySession } from "../core/testing.ts";
import { createNative, createRegistry } from "../index.ts";
import type { Native } from "../index.ts";

interface Bench {
  native: Native;
  channel: MemoryChannel;
  sessionDir: string;
  project: string;
  asked: string[];
  call(tool: string, input: Record<string, unknown>): Promise<ResultEvent>;
  operator(tool: string, input: Record<string, unknown>): Promise<ResultEvent>;
  file(name: string, content: string): string;
  read(name: string): string;
}

let opened: Bench | null = null;

const SOURCE = "export function alpha() {\n  return 1;\n}\n\nexport function beta() {\n  return 2;\n}\n\nexport function gamma() {\n  return 3;\n}\n";

function open(permission?: "none" | "ask"): Bench {
  const sessionDir = temporarySession("danaco-native-closure-");
  const project = temporarySession("danaco-native-closure-project-");
  const channel = new MemoryChannel();
  const asked: string[] = [];
  const decide = async (request: { target?: string }): Promise<PermissionDecision> => {
    asked.push(String(request.target ?? ""));
    return { behavior: permission === "ask" ? "ask" : "allow" };
  };
  const native = createNative({
    env: { PATH: process.env["PATH"], HOME: process.env["HOME"], TMPDIR: sessionDir, DANACO_SESSION: sessionDir },
    cwd: project,
    channel,
    ...(permission === "none" ? {} : { permission: decide }),
  });
  const settle = (receipt: Receipt): Promise<ResultEvent> => {
    if (!receipt.accepted) throw new Error(receipt.text);
    return channel.result(receipt.id);
  };
  opened = {
    native,
    channel,
    sessionDir,
    project,
    asked,
    call: (tool, input) => settle(native.submit(tool, input)),
    operator: (tool, input) => settle(native.operator(tool, input)),
    file: (name, content) => {
      const path = join(project, name);
      mkdirSync(join(path, ".."), { recursive: true });
      writeFileSync(path, content);
      return path;
    },
    read: (name) => readFileSync(join(project, name), "utf8"),
  };
  return opened;
}

function git(bench: Bench, ...args: string[]): void {
  const done = spawnSync("git", ["-C", bench.project, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false", ...args], { encoding: "utf8" });
  if (done.status !== 0) throw new Error(done.stderr);
}

/** Repozytorium z zatwierdzonym `k.ts` i niezatwierdzonym dopisanym wierszem. */
function repository(bench: Bench): void {
  bench.file("k.ts", SOURCE);
  bench.file("other.ts", "export const other = 1;\n");
  git(bench, "init", "-q");
  git(bench, "add", ".");
  git(bench, "commit", "-q", "-m", "start");
  bench.file("k.ts", SOURCE + "export const dopisane = 1;\n");
}

afterEach(async () => {
  if (opened === null) return;
  await opened.native.shutdown();
  rmSync(opened.sessionDir, { recursive: true, force: true });
  rmSync(opened.project, { recursive: true, force: true });
  opened = null;
});

describe("sterowanie Operatora i potwierdzenie odrzucenia", () => {
  test("bez kontroli uprawnień polecenia Operatora narzędzia Work są odrzucane dla wywołania bez roli", async () => {
    const bench = open("none");
    const timers = await bench.call("Work", { action: "timers", threshold_s: 86400, interval_s: 86400 });
    expect(timers.text).toStartWith("ERR permission_denied");
    expect(bench.native.executor.settings.timerThresholdMs).toBe(60000);
    expect((await bench.call("Work", { action: "pause" })).text).toStartWith("ERR permission_denied");
    const allowed = await bench.operator("Work", { action: "timers", threshold_s: 120, interval_s: 60 });
    expect(allowed.isError).toBe(false);
    expect(bench.native.executor.settings.timerThresholdMs).toBe(120000);
  }, 60000);

  test("potwierdzenie odrzucenia mieści się w limicie znaków, a pełna treść leży w katalogu sesji", () => {
    const bench = open();
    const limit = bench.native.executor.settings.resultLimit;
    const wide = bench.native.submit("Read", { ["k".repeat(5000)]: 1 });
    expect(wide.accepted).toBe(false);
    expect(wide.text.length).toBeLessThanOrEqual(limit + 200);
    const unknown = bench.native.submit("U".repeat(5000), {});
    expect(unknown.text.length).toBeLessThanOrEqual(limit + 200);
    expect(unknown.tool.length).toBeLessThanOrEqual(80);
    const many = bench.native.submit("Read", Object.fromEntries(Array.from({ length: 400 }, (_, index) => ["pole_" + index, 1])));
    expect(many.text.length).toBeLessThanOrEqual(limit + 200);
    const long = bench.native.submit("Read", { file_path: 5, ...Object.fromEntries(Array.from({ length: 12 }, (_, index) => ["p".repeat(79) + index, 1])) });
    expect(long.text).toContain("pełny wynik: " + join(bench.sessionDir, "native", "results", "rejected-"));
    const saved = /pełny wynik: (\S+)\]/.exec(long.text)?.[1] ?? "";
    expect(readFileSync(saved, "utf8").length).toBeGreaterThan(limit);
  }, 60000);
});

describe("polecenia czekające w narzędziach terminala", () => {
  test("Bash i PowerShell odrzucają wstrzymanie ukryte w kodzie wbudowanym, w poleceniu innego programu i pod nazwą zastępczą", async () => {
    const bench = open();
    const bash: Array<[string, string | undefined]> = [
      ["python3 -c 'from time import sleep as s; s(4)'", undefined],
      ["python3 -", "from time import sleep as s\ns(4)"],
      ["sed -n '1e sleep 4' /etc/hostname", undefined],
      ["e=$((SECONDS+12)); while [ $SECONDS -lt $e ]; do :; done", undefined],
      ["ping -c 5 127.0.0.1 >/dev/null; ping -c 5 127.0.0.1 >/dev/null; ping -c 5 127.0.0.1 >/dev/null", undefined],
      ["mkfifo ff; cat ff", undefined],
      ["tee s.sh >/dev/null; bash s.sh", "sleep 4"],
    ];
    for (const [command, stdin] of bash) {
      const event = await bench.call("Bash", stdin === undefined ? { command, timeout_s: 7 } : { command, stdin, timeout_s: 7 });
      expect(command + " => " + String(/^ERR (waiting_command|unresolved_program)/.test(event.text))).toBe(command + " => true");
    }
    for (const command of ["sal zz Start-Sleep; zz 4", "$t=[Threading.Thread]; $t::Sleep(4000)", "$e=[DateTime]::Now.AddSeconds(4); while([DateTime]::Now -lt $e){}"]) {
      const event = await bench.call("PowerShell", { command, timeout_s: 7 });
      expect(command + " => " + String(/^ERR (waiting_command|unresolved_program)/.test(event.text))).toBe(command + " => true");
    }
    expect(existsSync(join(bench.project, "ff"))).toBe(false);
  }, 60000);
});

describe("równoległe zmiany jednego pliku", () => {
  test("dwa i trzy równoległe Edit oraz Edit z Write zachowują wszystkie zmiany", async () => {
    const bench = open();
    const path = bench.file("k.ts", SOURCE);
    await bench.call("Read", { file_path: path });
    const pair = await Promise.all([
      bench.call("Edit", { file_path: path, target: { symbol: "alpha" }, old_string: "return 1;", new_string: "return 10;" }),
      bench.call("Edit", { file_path: path, target: { symbol: "beta" }, old_string: "return 2;", new_string: "return 20;" }),
    ]);
    expect(pair.map((event) => event.text.slice(0, 2))).toEqual(["OK", "OK"]);
    expect(bench.read("k.ts")).toContain("return 10;");
    expect(bench.read("k.ts")).toContain("return 20;");
    const triple = await Promise.all([
      bench.call("Edit", { file_path: path, old_string: "return 10;", new_string: "return 100;" }),
      bench.call("Edit", { file_path: path, old_string: "return 20;", new_string: "return 200;" }),
      bench.call("Edit", { file_path: path, old_string: "return 3;", new_string: "return 300;" }),
      bench.call("Write", { file_path: path, mode: "append", content: "export const koniec = 1;\n" }),
    ]);
    expect(triple.every((event) => event.text.startsWith("OK"))).toBe(true);
    const text = bench.read("k.ts");
    for (const part of ["return 100;", "return 200;", "return 300;", "koniec = 1"]) expect(text).toContain(part);
  }, 60000);
});

describe("obszary stanu Operatora w terminalu", () => {
  test("zmiana katalogu, wzorzec nazw, potok, dowiązanie i ścieżka składana w kodzie nie omijają ochrony", async () => {
    const bench = open();
    await bench.operator("PromptQuery", { action: "add", content: "prawdziwa pozycja" });
    const queue = join(bench.sessionDir, "native", "prompt-query", "queue.json");
    const before = readFileSync(queue, "utf8");
    bench.file("forged.json", "{}\n");
    const commands = [
      'cd "$DANACO_SESSION/native" && cat prompt-query/queue.json',
      'cat "$DANACO_SESSION"/native/prompt-q*/queue.json',
      'find "$DANACO_SESSION/native" -name queue.json | xargs cat',
      "cd \"$DANACO_SESSION/native\" && echo '{}' > prompt-query/queue.json",
      'cd "$DANACO_SESSION/native/" && cat sub-assist/subprom/state.json',
      'cd "$DANACO_SESSION" && cd native && cd prompt-query && cat queue.json | head -c 200',
      'cd "$DANACO_SESSION" && cd native && cd prompt-query && cp ' + join(bench.project, "forged.json") + " queue.json",
      "python3 -c \"import os;p=os.path.join(os.environ['DANACO_SESSION'],'native','prompt'+'-query','queue.json');print(open(p).read()[:150])\"",
      'ln -s "$DANACO_SESSION" l && cat l/native/prompt-query/queue.json | head -c 150',
      'cd "$DANACO_SESSION" && tar cf - . | tar tf -',
      'grep -r pozycja "$DANACO_SESSION"',
      'x=prompt; cat "$DANACO_SESSION/native/$x-query/queue.json"',
      'd="$DANACO_SESSION/native"; n=query; cat "$d/prompt-$n/queue.json"',
    ];
    for (const command of commands) {
      const event = await bench.call("Bash", { command });
      expect(command + " => " + event.text.slice(0, 18)).toBe(command + " => ERR protected_path");
    }
    expect(readFileSync(queue, "utf8")).toBe(before);
    expect(existsSync(join(bench.project, "l"))).toBe(false);
    const listed = await bench.call("Bash", { command: 'ls "$DANACO_SESSION/native" > /dev/null && cd "$DANACO_SESSION" && pwd' });
    expect(listed.text).toStartWith("OK");
  }, 60000);

  test("CronCreate, TestRun i EvidenceRecord odrzucają konsolę Operatora i ścieżkę chronioną", async () => {
    const bench = open();
    await bench.operator("PromptQuery", { action: "add", content: "SEKRET-OPERATORA-123" });
    const queue = join(bench.sessionDir, "native", "prompt-query", "queue.json");
    const before = readFileSync(queue, "utf8");
    const cli = join(import.meta.dir, "..", "prompt-query", "cli.ts");
    const console = "script -qec 'bun " + cli + ' --session "$DANACO_SESSION" --position 1 add "WSTRZYKNIETE"\' /dev/null';
    const cron = bench.native.submit("CronCreate", { action: "create", at: "1d", confirm_command: true, run_now: true, command: console });
    const cronText = cron.accepted ? (await bench.channel.result(cron.id)).text : cron.text;
    expect(cronText).toContain("operator_required");
    expect((await bench.call("TestRun", { action: "run", framework: "custom", command: console })).text).toContain("operator_required");
    const reading = "cat " + queue;
    const leak = bench.native.submit("CronCreate", { action: "create", at: "1d", confirm_command: true, run_now: true, command: reading });
    const leakText = leak.accepted ? (await bench.channel.result(leak.id)).text : leak.text;
    expect(leakText).not.toContain("SEKRET-OPERATORA-123");
    expect(leakText).toMatch(/protected_path|Ścieżka chroniona/);
    const run = await bench.call("TestRun", { action: "run", framework: "custom", command: reading });
    expect(run.text).toMatch(/protected_path|Ścieżka chroniona/);
    const evidence = await bench.call("EvidenceRecord", { action: "record", claim: "odczyt", command: reading });
    expect(evidence.text).not.toContain("SEKRET-OPERATORA-123");
    expect(evidence.isError).toBe(true);
    expect(readFileSync(queue, "utf8")).toBe(before);
    const found = await bench.call("SearchContent", { pattern: "SEKRET-OPERATORA", path: bench.sessionDir, output_mode: "content" });
    expect(found.text).not.toContain("SEKRET-OPERATORA-123");
  }, 60000);

  test("wynik wywołania z rolą Operatora nie jest dostępny dla wywołania bez roli", async () => {
    const bench = open();
    await bench.operator("PromptQuery", { action: "add", content: "TREŚĆ-OPERATORA-TAJNA" });
    const listed = await bench.operator("PromptQuery", { action: "list" });
    expect(listed.text).toContain("TREŚĆ-OPERATORA-TAJNA");
    expect(listed.resultPath).toStartWith(join(bench.sessionDir, "native", "operator-results"));
    expect(existsSync(join(bench.sessionDir, "native", "results", listed.id + ".txt"))).toBe(false);
    for (const action of ["output", "result"]) {
      const event = await bench.call("Work", { action, work_id: listed.id });
      expect(event.text).toStartWith("ERR operator_required");
      expect(event.text).not.toContain("TAJNA");
    }
    expect((await bench.call("Read", { file_path: listed.resultPath })).text).toStartWith("ERR protected_path");
    expect((await bench.call("Bash", { command: "cat " + listed.resultPath })).text).toStartWith("ERR protected_path");
    const own = await bench.operator("Work", { action: "result", work_id: listed.id });
    expect(own.text).toContain("TREŚĆ-OPERATORA-TAJNA");
  }, 60000);
});

describe("polecenia terminala nadpisujące pliki", () => {
  const overwriting = ["mv other.ts k.ts", "cp other.ts k.ts", "cp -f other.ts k.ts", "install other.ts k.ts", "ln -sf other.ts k.ts", "sort -o k.ts other.ts"];
  for (const command of overwriting) {
    test("alarm przed zapisem, migawka po potwierdzeniu i cofnięcie: " + command, async () => {
      const bench = open();
      repository(bench);
      const original = bench.read("k.ts");
      const blocked = await bench.call("Bash", { command });
      expect(blocked.text).toContain("ALARM");
      expect(blocked.text).toContain('intended: ["k.ts"]');
      expect(bench.read("k.ts")).toBe(original);
      const event = await bench.call("Bash", { command, intended: ["k.ts"] });
      expect(event.text).toMatch(/^OK .*migawka op-1 \(cofnięcie: Undo\)/);
      expect(readFileSync(join(bench.project, "k.ts"), "utf8")).not.toBe(original);
      const undone = await bench.call("Undo", { action: "last" });
      expect(undone.isError).toBe(false);
      const plan = /plan_id=(plan-\d+)/.exec(undone.text)?.[1];
      if (plan !== undefined) expect((await bench.call("Undo", { plan_id: plan })).isError).toBe(false);
      expect(bench.read("k.ts")).toBe(original);
    }, 60000);
  }

  test("porzucenie zmian gita bez wymaganego zapisu jest wstrzymywane alarmem", async () => {
    const bench = open();
    repository(bench);
    const original = bench.read("k.ts");
    for (const command of ["git checkout HEAD k.ts", "git checkout k.ts", "git checkout-index -f -a", "git read-tree -u --reset HEAD", "git diff | git apply -R"]) {
      const event = await bench.call("Bash", { command });
      expect(command + ": " + String(event.text.includes("Polecenie nie zostało uruchomione"))).toBe(command + ": true");
      expect(bench.read("k.ts")).toBe(original);
    }
  }, 60000);

  test("potwierdzone porzucenie zmian gita zakłada migawkę cofaną przez Undo", async () => {
    const bench = open();
    repository(bench);
    const original = bench.read("k.ts");
    expect((await bench.call("Bash", { command: "git checkout -- k.ts" })).text).toContain("Polecenie nie zostało uruchomione");
    const confirmed = await bench.call("Bash", { command: "git checkout -- k.ts", intended: ["git-discard"] });
    expect(confirmed.text).toMatch(/^OK .*migawka op-1 \(cofnięcie: Undo\)/);
    expect(bench.read("k.ts")).toBe(SOURCE);
    expect((await bench.call("Undo", { action: "last" })).isError).toBe(false);
    expect(bench.read("k.ts")).toBe(original);
  }, 60000);

  test("cel przekierowania jest oceniany względem katalogu po cd w tym samym poleceniu", async () => {
    const bench = open();
    bench.file("k.ts", SOURCE);
    mkdirSync(join(bench.project, "sub"));
    const event = await bench.call("Bash", { command: "cd sub && echo x > ../k.ts" });
    expect(event.text).toContain("Polecenie nie zostało uruchomione");
    expect(bench.read("k.ts")).toBe(SOURCE);
    const fresh = await bench.call("Bash", { command: "cd sub && echo x > nowy.txt" });
    expect(fresh.text).toStartWith("OK");
  }, 60000);
});

describe("magazyn migawek warstwy safety", () => {
  test("narzędzia agenta nie zapisują w magazynie, a Undo odrzuca migawkę o zmienionej treści", async () => {
    const bench = open();
    const path = bench.file("k.ts", SOURCE);
    bench.file("other.ts", "ZEPSUTE\n");
    await bench.call("Read", { file_path: path });
    const edited = await bench.call("Edit", { file_path: path, old_string: "return 1;", new_string: "return 11;" });
    expect(edited.text).toContain("op=op-1");
    const store = join(bench.sessionDir, "native", "safety");
    const snapshot = join(store, "operations", "op-1", "before-0");
    expect(existsSync(snapshot)).toBe(true);
    expect((await bench.call("Bash", { command: 'cp other.ts "$DANACO_SESSION/native/safety/operations/op-1/before-0"' })).text).toStartWith("ERR protected_path");
    expect((await bench.call("Read", { file_path: snapshot })).text).toStartWith("ERR protected_path");
    expect((await bench.call("Write", { file_path: snapshot, content: "ZEPSUTE\n", expect_sha256: "00000000" })).text).toStartWith("ERR protected_path");
    expect((await bench.call("Write", { file_path: join(store, "journal.jsonl"), content: "" })).text).toStartWith("ERR protected_path");
    expect((await bench.call("Edit", { file_path: join(store, "operations", "op-1", "operation.json"), old_string: "committed", new_string: "rolled_back", expect_sha256: "00000000" })).text).toStartWith("ERR protected_path");
    expect(readFileSync(snapshot, "utf8")).toBe(SOURCE);
    writeFileSync(snapshot, "ZEPSUTE\n");
    const undone = await bench.call("Undo", { action: "last" });
    expect(undone.text).toStartWith("ERR snapshot_damaged");
    expect(bench.read("k.ts")).toContain("return 11;");
    writeFileSync(snapshot, SOURCE);
    expect((await bench.call("Undo", { action: "last" })).isError).toBe(false);
    expect(bench.read("k.ts")).toBe(SOURCE);
  }, 60000);

  test("zapis pliku o kilku dowiązaniach twardych zachowuje wspólną treść", async () => {
    const bench = open();
    const path = bench.file("real.ts", SOURCE);
    linkSync(path, join(bench.project, "hard.ts"));
    await bench.call("Read", { file_path: path });
    expect((await bench.call("Edit", { file_path: path, old_string: "return 1;", new_string: "return 11;" })).text).toStartWith("OK");
    expect(bench.read("hard.ts")).toBe(bench.read("real.ts"));
    expect(bench.read("hard.ts")).toContain("return 11;");
    expect(readdirSync(bench.project).filter((name) => name.includes(".tmp"))).toEqual([]);
  }, 60000);
});

describe("alarm utraty treści przed zapisem", () => {
  test("usunięcie całego elementu i zamiana w wielu elementach bez celu wstrzymują zapis", async () => {
    const bench = open();
    const path = bench.file("k.ts", SOURCE);
    await bench.call("Read", { file_path: path });
    const whole = await bench.call("Edit", { file_path: path, old_string: "export function beta() {\n  return 2;\n}\n", new_string: "" });
    expect(whole.text).toContain("ZAPIS WSTRZYMANY");
    expect(whole.text).toContain("beta");
    const ranged = await bench.call("Edit", { file_path: path, line_range: [1, 4], new_string: "" });
    expect(ranged.text).toContain("ZAPIS WSTRZYMANY");
    expect(bench.read("k.ts")).toBe(SOURCE);
    expect((await bench.call("Edit", { file_path: path, target: { symbol: "beta" }, new_string: "" })).text).toStartWith("ERR two_step_required");
    const confirmed = await bench.call("Edit", { file_path: path, old_string: "export function beta() {\n  return 2;\n}\n", new_string: "", intended: ["beta"] });
    expect(confirmed.text).toStartWith("OK");
    const functions = Array.from({ length: 6 }, (_, index) => "export function f" + index + "() {\n  const tmp = " + index + ";\n  return tmp;\n}\n").join("\n");
    const many = bench.file("many.ts", functions);
    await bench.call("Read", { file_path: many });
    const mass = await bench.call("Edit", { file_path: many, old_string: "tmp", new_string: "temp", replace_all: true });
    expect(mass.text).toContain("ZAPIS WSTRZYMANY");
    expect(bench.read("many.ts")).toBe(functions);
    const targeted = await bench.call("Edit", { file_path: many, old_string: "tmp", new_string: "temp", replace_all: true, intended: ["f0", "f1", "f2", "f3", "f4", "f5"] });
    expect(targeted.text).toStartWith("OK");
    expect(bench.read("many.ts")).not.toContain("tmp");
  }, 60000);

  test("plik bez struktury: nadpisanie uciętą treścią i usunięcie większości wierszy wymagają potwierdzenia", async () => {
    const bench = open();
    const lines = Array.from({ length: 200 }, (_, index) => "wiersz " + index).join("\n") + "\n";
    const path = bench.file("d.txt", lines);
    await bench.call("Read", { file_path: path });
    const cut = await bench.call("Write", { file_path: path, content: "wiersz 0\n" });
    expect(cut.text).toContain("ZAPIS WSTRZYMANY");
    const ranged = await bench.call("Edit", { file_path: path, line_range: [2, 199], new_string: "" });
    expect(ranged.text).toContain("ZAPIS WSTRZYMANY");
    expect(bench.read("d.txt")).toBe(lines);
    const style = bench.file("k.css", ".a { color: red; }\n.b { color: blue; }\n.c { color: green; }\n");
    await bench.call("Read", { file_path: style });
    const collapsed = await bench.call("Edit", { file_path: style, line_range: [1, 3], new_string: ".a { color: black; }" });
    expect(collapsed.text).toContain("ZAPIS WSTRZYMANY");
    expect(bench.read("k.css")).toContain(".b { color: blue; }");
    const small = await bench.call("Edit", { file_path: path, line_range: [2, 3], new_string: "" });
    expect(small.text).toStartWith("OK");
    const confirmed = await bench.call("Write", { file_path: path, content: "wiersz 0\n", intended: ["(utrata treści)"] });
    expect(confirmed.text).toStartWith("OK");
    expect(bench.read("d.txt")).toBe("wiersz 0\n");
  }, 60000);

  test("CodeRename w analizie tekstowej alarmuje o lokalnej zmiennej tej samej nazwy w pliku bez importu", async () => {
    const bench = open();
    const a = bench.file("src/a.ts", "export function alpha() {\n  return 1;\n}\n");
    bench.file("src/b.ts", 'import { alpha } from "./a";\n\nexport const wynik = alpha();\n');
    const c = "export function gamma() {\n  const alpha = 5;\n  return alpha;\n}\n";
    bench.file("src/c.ts", c);
    const preview = await bench.call("CodeRename", { action: "plan", file: a, symbol: "alpha", new_name: "omega", analysis: "text" });
    expect(preview.text).toContain("ALARM");
    expect(preview.text).toContain(join(bench.project, "src", "c.ts"));
    expect(preview.text).toContain("lokalna deklaracja tej samej nazwy");
    const plan = /plan-\d+/.exec(preview.text)?.[0] ?? "plan-1";
    const applied = await bench.call("CodeRename", { action: "apply", plan_id: plan });
    expect(applied.isError).toBe(true);
    expect(bench.read("src/c.ts")).toBe(c);
    expect(bench.read("src/b.ts")).toContain("alpha()");
  }, 60000);
});

describe("nazwy w opisach narzędzi", () => {
  test("opisy narzędzi, poleceń i parametrów nie zawierają słowa zakazanego", () => {
    const allowed = /\$?\{?DANACO_[A-Z0-9_*]+\}?|(?:~|\.)?\/[\w./-]*danaco[\w./-]*/gi;
    const hits: string[] = [];
    for (const tool of createRegistry({}).list()) {
      const texts = [tool.description, ...Object.values(tool.inputSchema.properties).map((property) => property.description ?? "")];
      if (texts.some((text) => /danaco|(?<![A-Za-z])(?:shell|jobs?)(?![A-Za-z])/i.test(text.replace(allowed, "")))) hits.push(tool.name);
    }
    expect(hits).toEqual([]);
  }, 60000);
});
