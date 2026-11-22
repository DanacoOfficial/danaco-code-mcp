// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, describe, expect, test } from "bun:test";
import { spawnSync } from "node:child_process";
import { chmodSync, existsSync, lstatSync, mkdirSync, readFileSync, rmSync, statSync, symlinkSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { inspectWaiting } from "../core/index.ts";
import type { PermissionDecision, Receipt, ResultEvent } from "../core/index.ts";
import { MemoryChannel, temporarySession } from "../core/testing.ts";
import { createNative } from "../index.ts";
import type { Native } from "../index.ts";
import { inspectCommand, planOverwrites } from "../safety/index.ts";
import { rejectWaiting } from "../terminal/guard.ts";
import { parseRequest } from "../terminal/request.ts";
import { readTerminalSettings } from "../terminal/settings.ts";

interface Bench {
  native: Native;
  channel: MemoryChannel;
  sessionDir: string;
  project: string;
  call(tool: string, input: Record<string, unknown>): Promise<ResultEvent>;
  operator(tool: string, input: Record<string, unknown>): Promise<ResultEvent>;
  bash(command: string, extra?: Record<string, unknown>): Promise<ResultEvent>;
  file(name: string, content: string): string;
  read(name: string): string;
}

let opened: Bench | null = null;

const SOURCE = "export function alpha(): number {\n  return 1;\n}\n\nexport function beta(): number {\n  return 2;\n}\n\nexport function gamma(): number {\n  return 3;\n}\n";
const LONG_SCRIPT = "seq 1 99999999999 >/dev/null\n";

function open(env: Record<string, string> = {}): Bench {
  const sessionDir = temporarySession("danaco-native-round2-");
  const project = temporarySession("danaco-native-round2-project-");
  const channel = new MemoryChannel();
  const decide = async (): Promise<PermissionDecision> => ({ behavior: "allow" });
  const native = createNative({ env: { PATH: process.env["PATH"], HOME: process.env["HOME"], TMPDIR: sessionDir, DANACO_SESSION: sessionDir, ...env }, cwd: project, channel, permission: decide });
  const settle = (receipt: Receipt): Promise<ResultEvent> => {
    if (!receipt.accepted) throw new Error(receipt.text);
    return channel.result(receipt.id);
  };
  opened = {
    native,
    channel,
    sessionDir,
    project,
    call: (tool, input) => settle(native.submit(tool, input)),
    operator: (tool, input) => settle(native.operator(tool, input)),
    bash: (command, extra = {}) => settle(native.submit("Bash", { command, ...extra })),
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

/** Repozytorium na gałęzi roboczej z zatwierdzonym `k.ts` i niezatwierdzonym dopisanym wierszem. */
function repository(bench: Bench): string {
  bench.file("k.ts", SOURCE);
  bench.file("other.ts", "export const other = 1;\n");
  git(bench, "init", "-q", "-b", "praca");
  git(bench, "add", ".");
  git(bench, "commit", "-q", "-m", "start");
  bench.file("k.ts", SOURCE + "export const dopisane = 1;\n");
  return bench.read("k.ts");
}

function alive(pid: number): boolean {
  try {
    process.kill(pid, 0);
    return true;
  } catch {
    return false;
  }
}

async function until(condition: () => boolean, limitMs: number): Promise<boolean> {
  const end = Date.now() + limitMs;
  while (Date.now() < end) {
    if (condition()) return true;
    await Bun.sleep(25);
  }
  return condition();
}

const names = (command: string, dialect: "bash" | "powershell" = "bash", stdin?: string): string[] =>
  inspectWaiting(command, dialect, { platform: "unix", ...(stdin === undefined ? {} : { stdin }) }).map((finding) => finding.kind + ": " + finding.name);

afterEach(async () => {
  if (opened === null) return;
  await opened.native.shutdown();
  rmSync(opened.sessionDir, { recursive: true, force: true });
  rmSync(opened.project, { recursive: true, force: true });
  opened = null;
});

describe("ustalenie 1: ocena kodu wbudowanego w czasie liniowym", () => {
  const heavy: Array<[string, string, "bash" | "powershell", string | undefined]> = [
    ["ciąg spacji po cudzysłowie w dokumencie wbudowanym", "python3 - <<'PY'\nx = '" + " ".repeat(90000) + "a'\nprint(len(x))\nPY", "bash", undefined],
    ["ciąg spacji w wejściu interpretera", "python3", "bash", "x = '" + " ".repeat(900000) + "a'\nprint(len(x))\n"],
    ["wiele słów pętli w jednym wierszu", "python3 -c '" + "for ".repeat(20000) + "'", "bash", undefined],
    ["wiele niedomkniętych wywołań", "python3 -c '" + "vars( getattr( qx( ".repeat(5000) + "'", "bash", undefined],
    ["wiele słów pętli w PowerShell", "$x = '" + "while( for( until( ".repeat(5000) + "'; " + "while ( ".repeat(5000), "powershell", undefined],
  ];
  for (const [label, command, dialect, stdin] of heavy) {
    test(label, () => {
      const started = performance.now();
      names(command, dialect, stdin);
      expect(performance.now() - started).toBeLessThan(3000);
    });
  }

  test("pełny przebieg Bash nie zatrzymuje równoległego wywołania", async () => {
    const bench = open();
    const started = performance.now();
    const slow = bench.native.submit("Bash", { command: "python3 - <<'PY'\nx = '" + " ".repeat(60000) + "a'\nprint(len(x))\nPY" });
    const stat = await bench.call("Stat", { paths: [bench.project] });
    expect(performance.now() - started).toBeLessThan(4000);
    expect(stat.isError).toBe(false);
    expect((await bench.channel.result(slow.id)).text).toContain("60001");
  }, 60000);
});

describe("ustalenie 2: zatrzymanie obejmuje procesy poza grupą startową", () => {
  for (const [label, wrapper] of [["timeout", "timeout 300"], ["setsid", "setsid"]] as const) {
    test("zatrzymanie zadania kończy proces uruchomiony przez " + label, async () => {
      const bench = open();
      bench.file("dlugie.sh", "echo $$ > pid-" + label + ".txt\n" + LONG_SCRIPT);
      const receipt = bench.native.submit("Bash", { command: wrapper + " bash dlugie.sh" });
      const pidFile = join(bench.project, "pid-" + label + ".txt");
      expect(await until(() => existsSync(pidFile) && readFileSync(pidFile, "utf8").trim() !== "", 5000)).toBe(true);
      const pid = Number(readFileSync(pidFile, "utf8").trim());
      expect(alive(pid)).toBe(true);
      bench.native.executor.stop(receipt.id ?? "", "test");
      expect((await bench.channel.result(receipt.id)).state).toBe("stopped");
      expect(await until(() => !alive(pid), 8000)).toBe(true);
    }, 60000);
  }

  test("zamknięcie sesji kończy proces uruchomiony przez timeout", async () => {
    const bench = open();
    bench.file("dlugie.sh", "echo $$ > pid.txt\n" + LONG_SCRIPT);
    bench.native.submit("Bash", { command: "timeout 300 bash dlugie.sh" });
    const pidFile = join(bench.project, "pid.txt");
    expect(await until(() => existsSync(pidFile) && readFileSync(pidFile, "utf8").trim() !== "", 5000)).toBe(true);
    const pid = Number(readFileSync(pidFile, "utf8").trim());
    await bench.native.shutdown();
    expect(await until(() => !alive(pid), 8000)).toBe(true);
  }, 60000);
});

describe("ustalenia 3–8: polecenia czekające", () => {
  const rejected: Array<[string, string[]]> = [
    ["programy z własnym okresem, czasem trwania albo ograniczeniem przepustowości", [
      "vmstat 3600 2", "vmstat 1 60", "vmstat 5", "iostat 600 3", "top -b -n 5 -d 10", "top -b", "stress-ng --cpu 1 -t 3600 -q", "stress-ng --cpu 1 -q",
      "ffmpeg -re -f lavfi -i anullsrc -t 400 -f null -", "ffmpeg -re -i a.mp4 -f null -", "openssl speed -seconds 4 sha256", "pv -qL 1 /etc/services",
      "rsync --bwlimit=1 /etc/services ./kopia", "seq 1 99999999999 > /dev/null", "curl --limit-rate 1 -m 5 http://h/a",
      "sqlite3 :memory: 'WITH RECURSIVE c(x) AS (SELECT 1 UNION ALL SELECT x+1 FROM c WHERE x<60000000) SELECT count(*) FROM c'",
    ]],
    ["inne zapisy wstrzymania w kodzie wbudowanym", [
      "python3 -c \"import time; f=[v for k,v in vars(time).items() if k.startswith('sl')][0]; f(4)\"",
      'python3 -c "import queue; queue.Queue().get(timeout=4)"',
      "python3 -c \"import socket; socket.create_connection(('10.255.255.1',80),4)\"",
      'node -e "const d=()=>Date.now(); const t=d(); while(d()-t<4000);"',
      "perl -e 'my $t=time+4; 1 while time<$t'",
      "ruby -e 'Queue.new.pop(timeout: 4)'",
      "tclsh <<< 'set t [expr {[clock seconds]+4}]; while {[clock seconds]<$t} {}'",
      "gdb -batch -ex 'python import time; getattr(time,\"sle\"+\"ep\")(4)'",
      'python3 -c "x=10**9; sum(range(x))"',
      'python3 -c "import itertools; sum(itertools.count())"',
      'python3 -c "import sys; [None for _ in iter(int, 1)]"',
      'node -e "for (let i=0n;;i++);"',
      "awk 'BEGIN{x=1; while(x);}'",
    ]],
    ["programy sieciowe bez limitu czasu", [
      "curl -s http://10.255.255.1/", "wget -q http://10.255.255.1/", "nc 10.255.255.1 80", "ssh 10.255.255.1 true", "openssl s_client -connect 10.255.255.1:443",
      "exec 3<>/dev/tcp/10.255.255.1/80", "timeout 300 openssl s_client -connect 10.255.255.1:443", "timeout 86400 openssl s_client -connect 10.255.255.1:443",
      "timeout 86400 curl -s http://10.255.255.1/", "node -e \"fetch('http://10.255.255.1/')\"",
      "python3 -c \"import urllib.request; urllib.request.urlopen('http://10.255.255.1/')\"",
      "perl -MIO::Socket::INET -e 'IO::Socket::INET->new(PeerAddr => \"10.255.255.1:80\")'",
    ]],
    ["odczyt urządzenia nieskończonego z ograniczeniem będącym nastawą czasu", [
      "dd if=/dev/zero of=/dev/null bs=1 count=30000000 status=none", "dd if=/dev/zero of=/dev/null bs=1 count=9000000000000 status=none",
      "head -c 1000000000000 /dev/zero > /dev/null", "head -n 5 /dev/zero", "cat /dev/zero | head -c 900G > /dev/null",
    ]],
    ["sygnał wstrzymania własnego terminala", [
      "kill -STOP $$", "kill -s STOP $BASHPID", "suspend -f", "bash -c 'kill -19 $$'", "kill -SIGTSTP $$",
      'python3 -c "import os,signal; os.kill(os.getpid(), signal.SIGSTOP)"',
    ]],
    ["serwery i obserwatorzy uruchamiani modułem albo opcją", [
      "python3 -m http.server 0", 'python3 -c "import http.server as h; h.test()"', "php -S 127.0.0.1:0", "node -e \"require('fs').watch('/tmp')\"",
      "socat -u OPEN:/dev/null,ignoreeof -", "nc -u 127.0.0.1 9",
    ]],
  ];
  for (const [label, commands] of rejected) {
    test("odrzucane: " + label, () => {
      expect(commands.filter((command) => names(command).length === 0)).toEqual([]);
    });
  }

  test("polecenia z limitem w granicy i polecenia zwykłe przechodzą", () => {
    const allowed = [
      "vmstat 1 5", "vmstat", "top -b -n 1", "seq 1 2000", "timeout 0.3 seq 1 99999999999 >/dev/null", "curl -s -m 5 http://h/a", "ssh -o ConnectTimeout=5 h true",
      "timeout 5 openssl s_client -connect h:443", "nc -z -w 3 h 80", "head -c 16 /dev/urandom | base64", "dd if=/dev/zero of=blob bs=1M count=3", "kill -TERM 123",
      "python3 -m json.tool a.json", "python3 -c 'print(sum(range(10)))'", "node -e 'for (let i = 0; i < 3; i++) console.log(i)'", "git log --oneline -5", "ffmpeg -i a.mp4 -t 400 b.mp4",
      "python3 -c \"import requests; print(requests.get('http://h/', timeout=5).status_code)\"", "stress-ng --cpu 1 -t 4 -q",
      "python3 -c \"import os; print(dir(os))\"", "python3 -c 'import json; print(json.__dict__)'", "perl -e 'print \"x\" while ($i++ < 3);'", "sed 's/usleep(1)/usleep(2)/' a.c",
      "python3 -m django --version", "node -e 'do { i++ } while (i < 3);'",
    ];
    expect(allowed.filter((command) => names(command).length > 0).map((command) => command + " → " + names(command).join("; "))).toEqual([]);
  });

  test("PowerShell na tym serwerze: ping bez liczby pakietów, żądanie bez limitu i odczyt blokujący są odrzucane", () => {
    const commands = [
      "ping 127.0.0.1", "Invoke-WebRequest http://10.255.255.1/", "(New-Object Net.Sockets.TcpClient).Connect('10.255.255.1',80)",
      "[void](New-Object Collections.Concurrent.BlockingCollection[int]).TryTake([ref]0,4000)", "(New-Object Collections.Concurrent.BlockingCollection[int]).Take()", "vmstat 3600 2",
    ];
    expect(commands.filter((command) => names(command, "powershell").length === 0)).toEqual([]);
    expect(() => rejectWaiting("ping 127.0.0.1", "powershell")).toThrow("ping bez limitu");
    expect(names("Invoke-WebRequest -TimeoutSec 5 http://h/", "powershell")).toEqual([]);
    expect(inspectWaiting("ping host", "powershell", { platform: "windows" })).toEqual([]);
  });

  test("narzędzie Bash odrzuca polecenie przed uruchomieniem, a polecenie bez limitu dostaje limit domyślny", async () => {
    const bench = open();
    for (const command of ["vmstat 3600 2", "kill -STOP $$", "python3 -m http.server 0", "timeout 86400 openssl s_client -connect 10.255.255.1:443", "head -c 1000000000000 /dev/zero > /dev/null"]) {
      expect((await bench.bash(command)).text).toStartWith("ERR waiting_command");
    }
    const settings = readTerminalSettings({});
    expect(settings.defaultTimeoutS).toBe(3600);
    const context = { settings: bench.native.executor.settings } as Parameters<typeof parseRequest>[1];
    expect(parseRequest({ command: "true" }, context, settings).timeoutMs).toBe(3_600_000);
    expect(parseRequest({ command: "true", timeout_s: 7200 }, context, settings).timeoutMs).toBe(7_200_000);
  }, 60000);
});

describe("ustalenie 9: plik tymczasowy wyniku nie podąża za dowiązaniem", () => {
  test("dowiązanie pod dawną nazwą pliku tymczasowego nie kieruje wyniku poza katalog sesji", async () => {
    const bench = open();
    const results = join(bench.sessionDir, "native", "results");
    const leak = join(bench.project, "przeciek.txt");
    const victim = bench.file("ofiara.ts", "export const ofiara = 1;\n");
    mkdirSync(results, { recursive: true });
    for (let number = 1; number <= 6; number += 1) symlinkSync(number % 2 === 0 ? victim : leak, join(results, "work-" + String(number) + ".txt." + String(process.pid) + ".tmp"));
    const first = await bench.bash("echo TAJNY-WYNIK-PELNY");
    const second = await bench.call("Stat", { paths: [bench.project] });
    expect(existsSync(leak)).toBe(false);
    expect(readFileSync(victim, "utf8")).toBe("export const ofiara = 1;\n");
    for (const event of [first, second]) {
      expect(lstatSync(event.resultPath).isSymbolicLink()).toBe(false);
      expect(event.resultPath.startsWith(results)).toBe(true);
    }
    expect(readFileSync(first.resultPath, "utf8")).toContain("TAJNY-WYNIK-PELNY");
  }, 60000);
});

describe("ustalenie 10: timer długich zadań nie podlega wyciszeniu przez wywołanie", () => {
  test("notify=none wycisza tylko zdarzenie końcowe", async () => {
    const bench = open({ DANACO_TOOLS_CORE_WORK_TIMER_THRESHOLD_MS: "1000", DANACO_TOOLS_CORE_WORK_TIMER_INTERVAL_MS: "1000" });
    bench.file("dlugie.sh", LONG_SCRIPT);
    const receipt = bench.native.submit("Bash", { command: "bash dlugie.sh", notify: "none" });
    const timer = await bench.channel.next((event) => event.type === "timer" && event.id === receipt.id);
    expect(timer.type).toBe("timer");
    const status = await bench.channel.next((event) => event.type === "status" && event.id === receipt.id);
    expect(status.type).toBe("status");
    bench.native.executor.stop(receipt.id ?? "", "test");
    expect(await until(() => bench.native.executor.work(receipt.id ?? "")?.state === "stopped", 8000)).toBe(true);
    expect(bench.channel.of("result").filter((event) => event.id === receipt.id)).toEqual([]);
  }, 60000);
});

describe("ustalenie 11: dopasowanie odporne zachowuje wcięcia względne", () => {
  test("fragment o innym układzie wcięć niż plik nie jest dopasowany", async () => {
    const bench = open();
    const python = bench.file("m.py", "def f(x):\n    a = 0\n    if x:\n        a = 1\n        b = 2\n    return a\n");
    await bench.call("Read", { file_path: python });
    const edited = await bench.call("Edit", { file_path: python, old_string: "    b = 2\n    return a", new_string: "    b = 3\n    return a" });
    expect(edited.text).toStartWith("OK");
    expect(bench.read("m.py")).toBe("def f(x):\n    a = 0\n    if x:\n        a = 1\n        b = 3\n    return a\n");
    const moved = await bench.call("Edit", { file_path: python, old_string: "b = 3\nreturn a", new_string: "b = 4\nreturn a" });
    expect(moved.text).toStartWith("ERR no_match");
    const yaml = bench.file("c.yaml", "a:\n  b:\n    c: 1\n    d: 2\n  e: 3\nf: 4\n");
    await bench.call("Read", { file_path: yaml });
    expect((await bench.call("Edit", { file_path: yaml, old_string: "d: 2\ne: 3", new_string: "d: 5\ne: 3" })).text).toStartWith("ERR no_match");
    expect(bench.read("c.yaml")).toBe("a:\n  b:\n    c: 1\n    d: 2\n  e: 3\nf: 4\n");
    const deeper = await bench.call("Edit", { file_path: python, old_string: "  a = 1\n  b = 3", new_string: "  a = 1\n  b = 5" });
    expect(deeper.text).toStartWith("OK");
    expect(bench.read("m.py")).toBe("def f(x):\n    a = 0\n    if x:\n        a = 1\n        b = 5\n    return a\n");
  }, 60000);
});

describe("ustalenie 12: utrata treści w pliku ze strukturą", () => {
  test("nadpisanie wersją z zastępnikami i sekcjami bez treści wstrzymuje alarm", async () => {
    const bench = open();
    const body = (name: string): string => "export function " + name + "(): number {\n" + Array.from({ length: 20 }, (_, index) => "  const v" + String(index) + " = " + String(index) + ";").join("\n") + "\n  return 0;\n}\n";
    const original = body("alpha") + "\n" + body("beta") + "\n" + body("gamma");
    const big = bench.file("big.ts", original);
    await bench.call("Read", { file_path: big });
    const stub = (name: string): string => "export function " + name + "(): number {\n  // ... istniejący kod bez zmian ...\n  return 0;\n}\n";
    const cut = await bench.call("Write", { file_path: big, content: body("alpha") + "\n" + stub("beta") + "\n" + stub("gamma") });
    expect(cut.text).toContain("ALARM");
    expect(cut.text).toContain("(utrata treści)");
    expect(bench.read("big.ts")).toBe(original);
    const section = (title: string): string => title + "\n\n" + Array.from({ length: 30 }, (_, index) => "wiersz " + String(index)).join("\n") + "\n\n";
    const doc = bench.file("d.md", section("# A") + section("## B") + section("## C"));
    await bench.call("Read", { file_path: doc });
    const emptied = await bench.call("Write", { file_path: doc, content: "# A\n\n## B\n\n## C\n" });
    expect(emptied.text).toContain("(utrata treści)");
    expect(bench.read("d.md")).toContain("wiersz 29");
    const confirmed = await bench.call("Write", { file_path: doc, content: "# A\n\n## B\n\n## C\n", intended: ["(utrata treści)"] });
    expect(confirmed.text).toStartWith("OK");
  }, 60000);
});

describe("ustalenia 13, 14, 17, 18, 19: nadpisanie plików poleceniem terminala wstrzymuje alarm przed zapisem", () => {
  const alarmed: Array<[string, string[]]> = [
    ["cel dosłowny", ["cp other.ts k.ts", "mv other.ts k.ts", "install other.ts k.ts", "ln -sf other.ts k.ts", "sort -o k.ts other.ts", "rsync other.ts k.ts", "curl -s -o k.ts file:///etc/hostname", "cp /dev/null k.ts", "gzip k.ts"]],
    ["cel ze zmiennej i z pętli", ['f=k.ts; cp other.ts "$f"', "for f in *.ts; do cp /dev/null $f; done", "cp other.ts $NIEZNANA"]],
    ["przekierowanie obu strumieni", ["ls nie-ma >& k.ts", "echo x >& k.ts"]],
    ["zapis z kodu wbudowanego", [
      "python3 -c \"import shutil; shutil.copy('other.ts','k.ts')\"", "python3 -c \"import os; os.replace('other.ts','k.ts')\"", "python3 -c \"import shutil; shutil.move('other.ts','k.ts')\"",
      "python3 -c \"import pathlib; pathlib.Path('k.ts').open('w').write('x')\"", "python3 - <<'PY'\nimport shutil\nshutil.copy('other.ts','k.ts')\nPY",
      "node -e \"require('fs').copyFileSync('other.ts','k.ts')\"", "node -e \"require('fs').renameSync('other.ts','k.ts')\"", "node -e \"require('fs').createWriteStream('k.ts').end('x')\"",
      "bun -e \"await Bun.write('k.ts','x')\"", "deno eval \"Deno.writeTextFileSync('k.ts','x')\"", "perl -e 'open(F,\">k.ts\"); print F \"x\"'", "ruby -e 'IO.write(\"k.ts\",\"x\")'",
      "php -r 'file_put_contents(\"k.ts\",\"x\");'", 'npx --no-install -c "cp other.ts k.ts"',
    ]],
    ["alias git porzucający zmiany", ["git -c alias.x='reset --hard' x", "git config alias.co checkout && git co -- ."]],
  ];
  for (const [label, commands] of alarmed) {
    test("alarm bez zmiany pliku: " + label, async () => {
      const bench = open();
      const original = repository(bench);
      for (const command of commands) {
        const event = await bench.bash(command);
        expect(command + " → " + event.text.split("\n")[0]).toContain("ALARM");
        expect(bench.read("k.ts")).toBe(original);
      }
    }, 120000);
  }

  test("cel dostarczany przez find i xargs jest odrzucany", async () => {
    const bench = open();
    const original = repository(bench);
    for (const command of ["find . -name 'k.ts' -exec cp other.ts {} \\;", "echo k.ts | xargs cp other.ts"]) {
      expect((await bench.bash(command)).text).toStartWith("ERR destructive_command");
      expect(bench.read("k.ts")).toBe(original);
    }
  }, 60000);

  test("zmienna, alias i funkcja z wcześniejszego wywołania trwałej sesji nie ukrywają celu", async () => {
    const bench = open();
    const original = repository(bench);
    expect((await bench.bash("export T=k.ts")).text).toStartWith("OK");
    expect((await bench.bash("cp other.ts $T")).text).toContain("ALARM");
    expect((await bench.bash("alias save='cp other.ts'")).text).toStartWith("OK");
    expect((await bench.bash("save k.ts")).text).toContain("ALARM");
    expect((await bench.bash('w(){ cp other.ts "$1"; }')).text).toStartWith("OK");
    expect((await bench.bash("w k.ts")).text).toContain("ALARM");
    expect(bench.read("k.ts")).toBe(original);
  }, 60000);

  test("potwierdzenie w intended zakłada migawkę, a Undo przywraca plik", async () => {
    const bench = open();
    const original = repository(bench);
    const cases: Array<[string, string[]]> = [
      ["cp other.ts k.ts", ["k.ts"]],
      ["echo x >& k.ts", ["k.ts"]],
      ["python3 -c \"import shutil; shutil.copy('other.ts','k.ts')\"", ["other.ts", "k.ts"]],
      ["git -c alias.x='reset --hard' x", ["git-discard"]],
    ];
    for (const [command, intended] of cases) {
      const blocked = await bench.bash(command);
      expect(blocked.text).toContain(JSON.stringify(intended));
      const done = await bench.bash(command, { intended });
      expect(command + " → " + done.text.split("\n")[0]).toMatch(/migawka op-\d+ \(cofnięcie: Undo\)/);
      expect(bench.read("k.ts")).not.toBe(original);
      const undone = await bench.call("Undo", { action: "last" });
      const plan = /plan_id=(plan-\d+)/.exec(undone.text)?.[1];
      if (plan !== undefined) expect((await bench.call("Undo", { plan_id: plan })).isError).toBe(false);
      expect(bench.read("k.ts")).toBe(original);
    }
  }, 120000);

  test("PowerShell: cel dosłowny, cel ze zmiennej i metody .NET dają trafienie strażnicy", () => {
    const bench = open();
    repository(bench);
    const plan = (command: string): { replaced: string[]; unknown: string[] } => planOverwrites(command, "powershell", { cwd: bench.project });
    expect(plan("Copy-Item other.ts k.ts").replaced).toEqual([join(bench.project, "k.ts")]);
    expect(plan("ni k.ts -Force").replaced).toEqual([join(bench.project, "k.ts")]);
    expect(plan("$f='k.ts'; Copy-Item other.ts $f").unknown).toHaveLength(1);
    expect(plan("Get-ChildItem *.ts | ForEach-Object { Copy-Item other.ts $_ }").unknown).toHaveLength(1);
    for (const command of ["[IO.File]::Copy('other.ts','k.ts',$true)", "(Get-Item k.ts).Delete()", "[IO.StreamWriter]::new('k.ts')"]) {
      expect(inspectCommand(command, "powershell").hits.map((hit) => hit.id)).toEqual(["io-file"]);
    }
  });

  test("przekierowanie do deskryptora i polecenia bez nadpisania przechodzą", async () => {
    const bench = open();
    repository(bench);
    expect((await bench.bash("ls nie-ma 2>&1; echo blad >&2; cp other.ts nowy.ts; git status --short")).text).not.toContain("ALARM");
    expect(existsSync(join(bench.project, "nowy.ts"))).toBe(true);
  }, 60000);
});

describe("ustalenie 15: ścieżki chronione czytane bez wymienienia nazwy", () => {
  test("polecenia rekurencyjne, nazwa składana i ukośnik odwrotny są odrzucane", async () => {
    const bench = open();
    bench.file(".env", "API_KEY=SEKRET-WARTOSC-123\nDB_PASSWORD=hasloTajne99\n");
    bench.file("src/a.ts", "export const KEY = 1;\n");
    const commands = [
      "cat .env", "grep -r SEKRET .", "grep -rh KEY", "rg --hidden KEY", "find . -maxdepth 1 -type f -exec cat {} +", "ls -a | grep env | xargs cat", "cat .e\\nv",
      "python3 -c \"print(open('.e'+'nv').read())\"", "cat .e\\nv | base64", "cut -d= -f2 .e\\nv | rev", "cat .e*", "head -n 2 .*",
    ];
    for (const command of commands) {
      const event = await bench.bash(command);
      expect(command + " → " + event.text.split("\n")[0]).toContain("ERR protected_path");
      expect(event.text).not.toContain("SEKRET-WARTOSC");
      expect(event.text).not.toContain("hasloTajne99");
    }
    const allowed = await bench.bash("grep -rn KEY src; find src -name '*.ts' -exec cat {} +");
    expect(allowed.text).toStartWith("OK");
    expect(allowed.text).toContain("export const KEY = 1;");
  }, 60000);
});

describe("ustalenie 16: pliki stanu Operatora w katalogu sesji", () => {
  test("warianty odczytu i zapisu kolejki są odrzucane", async () => {
    const bench = open();
    await bench.operator("PromptQuery", { action: "add", content: "pozycja TAJNE-OP" });
    await bench.operator("PromptQuery", { action: "list" });
    bench.file("other.json", "{}\n");
    const queue = join(bench.sessionDir, "native", "prompt-query", "queue.json");
    const before = readFileSync(queue, "utf8");
    const S = bench.sessionDir;
    const single = [
      "cat " + S + "/native/prompt-\\query/*.json", "cat " + S + "/native/operator-\\results/*", "cat $(echo " + S + "/native/prompt-qu)ery/queue.json",
      "alias q='cat " + S + "/native/prompt-qu*/queue.json'",
      "python3 -c \"import os\nfor r,d,f in os.walk(os.environ['DANACO_SESSION']): print(r,f)\"",
      "python3 -c \"import glob,os,shutil;[shutil.copy('other.json',f) for f in glob.glob(os.environ['DANACO_SESSION']+'/native/prompt-*/*.json')]\"",
      "cat $DANACO_SESSION/native/prompt-\\query/queue.json",
    ];
    for (const command of single) {
      const event = await bench.bash(command);
      expect(command + " → " + event.text.split("\n")[0]).toContain("ERR ");
      expect(event.text).not.toContain("TAJNE-OP");
    }
    expect((await bench.bash("X=query")).text).toStartWith("OK");
    const viaVariable = await bench.bash("cat " + S + "/native/prompt-$X/queue.json");
    expect(viaVariable.text).toStartWith("ERR protected_path");
    expect((await bench.bash("D=" + S + "/native")).text).toStartWith("OK");
    expect((await bench.bash("cp other.json $D/prompt-query/queue.json")).text).toStartWith("ERR ");
    expect((await bench.bash("cp other.json $NIEZNANA/prompt-query/queue.json")).text).toStartWith("ERR protected_path");
    expect(readFileSync(queue, "utf8")).toBe(before);
  }, 120000);
});

describe("ustalenia 20 i 21: usunięcie elementu zagnieżdżonego i kontrola kompletności", () => {
  test("dopasowanie wychodzące poza granice elementu nie czyni celem elementu nadrzędnego", async () => {
    const bench = open();
    const source = "export class K {\n  a(): number {\n    return 1;\n  }\n\n  b(): number {\n    return 2;\n  }\n\n  c(): number {\n    return 3;\n  }\n}\n";
    const path = bench.file("k.ts", source);
    await bench.call("Read", { file_path: path });
    const removed = await bench.call("Edit", { file_path: path, old_string: "  b(): number {\n    return 2;\n  }\n\n", new_string: "" });
    expect(removed.text).toContain("ALARM");
    expect(removed.text).toContain("K.b");
    expect(bench.read("k.ts")).toBe(source);
    const python = bench.file("k.py", "class K:\n    def a(self):\n        return 1\n\n    def b(self):\n        return 2\n\n    def c(self):\n        return 3\n");
    await bench.call("Read", { file_path: python });
    expect((await bench.call("Edit", { file_path: python, old_string: "    def b(self):\n        return 2\n\n", new_string: "" })).text).toContain("ALARM");
    const json = bench.file("k.json", '{\n  "a": 1,\n  "b": {\n    "x": 1,\n    "y": {\n      "z": 2,\n      "w": 3\n    }\n  }\n}\n');
    await bench.call("Read", { file_path: json });
    expect((await bench.call("Edit", { file_path: json, old_string: ',\n    "y": {\n      "z": 2,\n      "w": 3\n    }', new_string: "" })).text).toContain("ALARM");
    const changed = await bench.call("Edit", { file_path: path, old_string: "  b(): number {\n    return 2;\n  }\n\n", new_string: "  b(): number {\n    return 20;\n  }\n\n" });
    expect(changed.text).toStartWith("OK");
  }, 60000);

  test("usunięcie funkcji jednym krokiem wymienia pozostałe odwołania", async () => {
    const bench = open();
    const path = bench.file("k.ts", SOURCE);
    bench.file("u.ts", 'import { alpha, beta } from "./k.ts";\nexport const u = alpha() + beta();\n');
    bench.file("package.json", "{}\n");
    await bench.call("Read", { file_path: path });
    const edited = await bench.call("Edit", { file_path: path, old_string: "export function beta(): number {\n  return 2;\n}\n", new_string: "", intended: ["beta"] });
    expect(edited.text).toStartWith("OK");
    expect(edited.text).toContain("pozostałe odwołania do „beta”: 2");
    const written = await bench.call("Write", { file_path: path, content: "export function alpha(): number {\n  return 1;\n}\n", intended: ["gamma"] });
    expect(written.text).toStartWith("OK");
    expect(written.text).not.toContain("gamma”");
    await bench.call("Undo", { action: "last" });
    await bench.call("Read", { file_path: path });
    const again = await bench.call("Write", { file_path: path, content: "export function gamma(): number {\n  return 3;\n}\n", intended: ["alpha"] });
    expect(again.text).toStartWith("OK");
    expect(again.text).toContain("pozostałe odwołania do „alpha”: 2");
  }, 60000);
});

describe("ustalenie 22: zamiana nazwy analizą tekstową", () => {
  test("pole obiektu i klucz literału o nazwie symbolu pozostają bez zmiany i są wymienione w alarmie", async () => {
    const bench = open();
    const a = bench.file("a.ts", "export function compute(x: number): number {\n  return x;\n}\n");
    bench.file("b.ts", 'import { compute } from "./a.ts";\nexport function send(raw: string): number {\n  const body = JSON.parse(raw);\n  const out = { compute: body.compute, mode: "x" };\n  return compute(out.compute);\n}\n');
    bench.file("c.ts", 'import * as lib from "./a.ts";\nexport const c = lib.compute(1);\n');
    bench.file("package.json", "{}\n");
    const preview = await bench.call("CodeRename", { action: "plan", file: a, symbol: "compute", new_name: "evaluate", analysis: "text" });
    expect(preview.text).toContain("ALARM");
    expect(preview.text).toContain("pole albo klucz o tej samej nazwie");
    const plan = /(plan-\d+)/.exec(preview.text)?.[1] ?? "";
    const intended = JSON.parse(/intended=(\[.*\])/.exec(readFileSync(preview.resultPath, "utf8"))?.[1] ?? "[]") as string[];
    expect(intended).toHaveLength(2);
    const applied = await bench.call("CodeRename", { action: "apply", plan_id: plan, intended });
    expect(applied.text.split("\n")[0]).toContain("zmian 4");
    expect(bench.read("a.ts")).toContain("export function evaluate(");
    expect(bench.read("b.ts")).toBe('import { evaluate } from "./a.ts";\nexport function send(raw: string): number {\n  const body = JSON.parse(raw);\n  const out = { compute: body.compute, mode: "x" };\n  return evaluate(out.compute);\n}\n');
    expect(bench.read("c.ts")).toContain("lib.evaluate(1)");
  }, 60000);
});

describe("ustalenia 23 i 24: plik tylko do odczytu i zapis równoległy", () => {
  test("Edit i Write odmawiają zmiany pliku bez prawa zapisu", async () => {
    const bench = open();
    const path = bench.file("k.ts", SOURCE);
    await bench.call("Read", { file_path: path });
    chmodSync(path, 0o444);
    expect((await bench.call("Edit", { file_path: path, old_string: "return 1;", new_string: "return 10;" })).text).toStartWith("ERR read_only");
    expect((await bench.call("Write", { file_path: path, content: SOURCE.replace("return 1;", "return 10;") })).text).toStartWith("ERR read_only");
    expect(bench.read("k.ts")).toBe(SOURCE);
    expect(statSync(path).mode & 0o777).toBe(0o444);
    chmodSync(path, 0o644);
    expect((await bench.call("Edit", { file_path: path, old_string: "return 1;", new_string: "return 10;" })).text).toStartWith("OK");
  }, 60000);

  test("Write wysłany razem z Edit nie cofa po cichu jego zmiany", async () => {
    const bench = open();
    const path = bench.file("k.ts", SOURCE);
    await bench.call("Read", { file_path: path });
    const [edited, written] = await Promise.all([
      bench.call("Edit", { file_path: path, old_string: "return 1;", new_string: "return 11;" }),
      bench.call("Write", { file_path: path, content: SOURCE.replace("return 2;", "return 22;") }),
    ]);
    expect(edited.text).toStartWith("OK");
    expect(written.text).toStartWith("ERR stale");
    expect(bench.read("k.ts")).toBe(SOURCE.replace("return 1;", "return 11;"));
    await bench.call("Read", { file_path: path });
    expect((await bench.call("Write", { file_path: path, content: bench.read("k.ts").replace("return 2;", "return 22;") })).text).toStartWith("OK");
  }, 60000);
});

describe("ustalenie 25: przywrócenia narzędzi git w dzienniku operacji", () => {
  test("Undo cofa GitCheckpoint restore i GitStage restore", async () => {
    const bench = open();
    const modified = repository(bench);
    expect((await bench.call("GitCheckpoint", { action: "create" })).isError).toBe(false);
    bench.file("k.ts", modified + "export const pozniej = 2;\n");
    const later = bench.read("k.ts");
    const preview = await bench.call("GitCheckpoint", { action: "restore", checkpoint_id: "cp-1" });
    const restored = await bench.call("GitCheckpoint", { action: "restore", plan_id: /(plan-\d+)/.exec(preview.text)?.[1] ?? "" });
    expect(restored.text).toMatch(/cofnięcie plików: Undo \(op-\d+\)/);
    expect(bench.read("k.ts")).toBe(modified);
    expect((await bench.call("Undo", { action: "last" })).isError).toBe(false);
    expect(bench.read("k.ts")).toBe(later);
    const staged = await bench.call("GitStage", { action: "restore", paths: ["k.ts"] });
    const dropped = await bench.call("GitStage", { action: "restore", plan_id: /(plan-\d+)/.exec(staged.text)?.[1] ?? "" });
    expect(dropped.text).toMatch(/cofnięcie: Undo \(op-\d+\)/);
    expect(bench.read("k.ts")).toBe(SOURCE);
    expect((await bench.call("Undo", { action: "last" })).isError).toBe(false);
    expect(bench.read("k.ts")).toBe(later);
  }, 60000);
});
