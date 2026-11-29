// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterAll, beforeAll, describe, expect, test } from "bun:test";
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { DESTRUCTIVE_COMMAND_PATTERNS } from "../../safety/index.ts";
import { programOf, rejectInteractive, rejectWaiting, resolveTarget, splitSegments } from "../guard.ts";
import { createBench } from "./helpers.ts";
import type { Bench } from "./helpers.ts";

let bench: Bench;

beforeAll(() => {
  bench = createBench();
  for (const name of ["a.txt", "b.txt", "log.txt"]) writeFileSync(join(bench.workspace, name), "treść\n");
});

afterAll(async () => {
  await bench.close();
});

const BASH_WAITING = [
  "sleep 5",
  "make build && sleep 2",
  "wait",
  "watch -n 1 date",
  "tail -f log.txt",
  "tail --follow log.txt",
  "read -t 5 odpowiedz",
  "inotifywait -e modify log.txt",
  "while true; do date; done",
  "while :; do curl -s localhost; done",
  "until curl -sf localhost:8080; do echo czekam; done",
  "while ! test -f gotowe.flag; do echo czekam; done",
  "while pgrep -x make; do echo trwa; done",
  "while [ ! -e wynik ]; do :; done",
  "journalctl -u usluga -f",
  "docker logs -f kontener",
  "kubectl logs --follow pod",
  "kubectl wait --for=condition=ready pod/x",
  "python3 -c 'import time; time.sleep(5)'",
  "node -e 'setInterval(() => {}, 1000)'",
  "bash -c 'sleep 3'",
  "/bin/sleep 5",
  "\\sleep 5",
  '"sleep" 5',
  "'sleep' 5",
  'sl""eep 5',
  "busybox sleep 5",
  "while sleep 1; do date; done",
  "for ((;;)); do date; done",
  "tail --follow=name log.txt",
  "python3 - <<EOF\nimport time\ntime.sleep(3)\nEOF",
  "perl -e 'select(undef, undef, undef, 5)'",
  "gh run watch 12",
  "gh pr checks --watch",
  "docker wait kontener",
  "kubectl rollout status deploy/x",
  "kubectl get pods -w",
  "systemd-run --wait make",
];

const POWERSHELL_WAITING = [
  "Start-Sleep -Seconds 5",
  "Wait-Process -Name notepad",
  "Wait-Event -Timeout 10",
  "Wait-J" + "ob -Id 1",
  "Receive-J" + "ob -Id 1 -Wait",
  "Get-Content log.txt -Wait",
  "[System.Threading.Thread]::Sleep(1000)",
  "while ($true) { Get-Date }",
  "while (-not (Test-Path gotowe.flag)) { Write-Output czekam }",
  "do { $p = 1 } until (Get-Process -Name x -ErrorAction Ignore)",
  "& 'Start-Sleep' 5",
  "$proces.WaitForExit()",
  "Start-Process notepad -Wait",
  "[Console]::ReadKey()",
];

const BASH_INTERACTIVE = [
  "vim plik.txt",
  "sudo nano /etc/hosts",
  "less log.txt",
  "git log | more",
  "top",
  "htop",
  "ssh serwer",
  "ssh -p 2222 -i klucz uzytkownik@serwer",
  "telnet host 23",
  "sftp host",
  "git rebase -i HEAD~3",
  "git add -p",
  "python3",
  "node",
  "psql -h localhost baza",
  "mysql -u root",
  "sqlite3 baza.db",
  "gdb ./program",
  "passwd",
  "su - admin",
  "crontab -e",
  "tmux",
  "docker exec -it kontener bash",
  "cd /srv && FOO=1 vim x",
];

const BASH_ALLOWED = [
  "top -b -n 1",
  "ssh -o BatchMode=yes -o ConnectTimeout=5 serwer 'uptime'",
  "git rebase main",
  "git add plik.txt",
  "python3 skrypt.py",
  "python3 -c 'print(1)'",
  "python3 < skrypt.py",
  "node --version",
  "psql -c 'select 1'",
  "mysql -e 'select 1'",
  "sqlite3 baza.db 'select 1'",
  "gdb -batch -ex bt ./program",
  "sftp -o ConnectTimeout=5 -b polecenia host",
  "tmux ls",
  "docker exec kontener ls",
  "echo 'vim to edytor, sleep to polecenie'",
  "grep -r 'tail -f' docs",
  "while read -r wiersz; do echo \"$wiersz\"; done < log.txt",
  "for f in *.txt; do wc -l \"$f\"; done",
  "timeout 5 make test",
  "gh pr view -w",
  "cat sleep.txt",
  "grep -n 'sleep' plik.txt",
  "git log --follow plik.txt",
  "git rm --cached plik.txt",
];

/** Polecenie dla każdego wzorca bash warstwy bezpieczeństwa o skutku edycji albo usuwania. */
const BASH_REJECTED: Record<string, string> = {
  "sed-in-place": "sed -i 's/a/b/' a.txt b.txt",
  "perl-in-place": "perl -pi -e 's/a/b/' a.txt",
  "ruby-in-place": "ruby -i -pe 'gsub(/a/, \"b\")' a.txt",
  "awk-in-place": "gawk -i inplace '{ print }' a.txt",
  "find-delete": "find . -name '*.txt' -delete",
  "find-exec": "find . -name '*.txt' -exec rm {} +",
  "xargs-remove": "ls *.txt | xargs rm",
  "rm-recursive": "rm -rf build",
  rm: "rm a.txt",
  "rsync-delete": "rsync -a --delete src/ dst/",
  "git-remove": "git rm -r katalog",
  "editor-script": "ex -sc '%s/a/b/g|x' a.txt",
};

/** Zapisy maskujące nazwę programu oraz kod wbudowany interpretera o skutku usunięcia. */
const BASH_DISGUISED = [
  "/bin/rm -rf build",
  "\\rm a.txt",
  '"rm" -rf build',
  "r''m a.txt",
  "busybox rm -rf build",
  "/usr/bin/sed -i 's/a/b/' a.txt",
  "python3 -c \"import shutil; shutil.rmtree('build')\"",
  "node -e \"require('fs').rmSync('a.txt')\"",
  "python3 - <<EOF\nimport os\nos.remove('a.txt')\nEOF",
];

/** Polecenie dla każdego wzorca nadpisania albo porzucenia zmian: alarm do potwierdzenia. */
const BASH_ALARMED: Record<string, string> = {
  truncate: "truncate -s 0 log.txt",
  "dd-output": "dd if=/dev/zero of=log.txt bs=1 count=1",
  "tee-overwrite": "echo x | tee log.txt",
  "redirect-overwrite": "echo x > log.txt",
  "git-discard": "git checkout -- .",
};

const POWERSHELL_REJECTED: Record<string, string> = {
  "remove-item": "Remove-Item a.txt",
  "remove-item-recursive": "Remove-Item -Recurse -Force build",
  "replace-pipeline": "(Get-Content a.txt) -replace 'a', 'b' | Set-Content a.txt",
  "foreach-write": "Get-ChildItem *.txt | ForEach-Object { Set-Content $_ 'x' }",
};

const POWERSHELL_ALARMED: Record<string, string> = {
  "set-content": "Set-Content a.txt 'x'",
  "io-file": "[System.IO.File]::WriteAllText('a.txt', 'x')",
  "move-force": "Move-Item b.txt a.txt -Force",
  "tee-object": "'x' | Tee-Object -FilePath a.txt",
};

describe("polecenia czekające", () => {
  test.each(BASH_WAITING)("Bash odrzuca: %s", async (command) => {
    const event = await bench.bash(command);
    expect(event.text).toMatch(/^ERR waiting_command: /);
    expect(event.isError).toBe(true);
  });

  test.each(POWERSHELL_WAITING)("PowerShell odrzuca: %s", async (command) => {
    const event = await bench.run("PowerShell", { command });
    expect(event.text).toMatch(/^ERR waiting_command: /);
  });

  test("podpowiedź mówi o samoczynnym doręczeniu", () => {
    expect(() => rejectWaiting("until false; do date; done", "bash")).toThrow(/pętla until/);
    expect(() => rejectWaiting("echo 'sleep 5'", "bash")).not.toThrow();
  });
});

describe("polecenia interaktywne", () => {
  test.each(BASH_INTERACTIVE)("Bash odrzuca: %s", async (command) => {
    const event = await bench.bash(command);
    expect(event.text).toMatch(/^ERR interactive_command: /);
  });

  test("kod interpretera podany potokiem nie jest interaktywny, ale jego treść jest nieustalona statycznie", () => {
    expect(() => rejectInteractive("echo 'print(1)' | python3", "bash", false)).not.toThrow();
    expect(() => rejectWaiting("echo 'print(1)' | python3", "bash")).toThrow("treść polecenia nieustalona statycznie");
    expect(() => rejectWaiting("python3 -c 'print(1)'", "bash")).not.toThrow();
  });

  test.each(BASH_ALLOWED)("strażnica przepuszcza: %s", (command) => {
    expect(() => {
      rejectWaiting(command, "bash");
      rejectInteractive(command, "bash", false);
    }).not.toThrow();
  });

  test("treść w stdin zastępuje terminal interpretera", () => {
    expect(() => rejectInteractive("python3", "bash", true)).not.toThrow();
    expect(() => rejectInteractive("python3", "bash", false)).toThrow(/python3/);
  });

  test.each(["Read-Host 'Hasło'", "Get-Credential", "$Host.UI.ReadLine()", "Stop-Process -Name x -Confirm", "vim plik.txt"])("PowerShell odrzuca: %s", async (command) => {
    const event = await bench.run("PowerShell", { command });
    expect(event.text).toMatch(/^ERR interactive_command: /);
  });

  test("PowerShell przepuszcza potwierdzenie wyłączone jawnie", () => {
    expect(() => rejectInteractive("Stop-Process -Name x -Confirm:$false", "powershell", false)).not.toThrow();
  });
});

describe("masowa edycja i usuwanie", () => {
  test("zestaw obejmuje każdy wzorzec warstwy bezpieczeństwa", () => {
    const covered = new Set([...Object.keys(BASH_REJECTED), ...Object.keys(BASH_ALARMED), ...Object.keys(POWERSHELL_REJECTED), ...Object.keys(POWERSHELL_ALARMED)]);
    expect(DESTRUCTIVE_COMMAND_PATTERNS.map((pattern) => pattern.id).filter((id) => !covered.has(id))).toEqual([]);
  });

  test.each(Object.entries(BASH_REJECTED))("Bash odrzuca %s ze wskazaniem narzędzia", async (_id, command) => {
    const event = await bench.bash(command);
    expect(event.text).toMatch(/^ERR destructive_command: Polecenie odrzucone: .*(Edit|Delete)/);
    expect(existsSync(join(bench.workspace, "a.txt"))).toBe(true);
  });

  test.each(BASH_DISGUISED)("Bash odrzuca zapis maskujący: %s", async (command) => {
    const event = await bench.bash(command);
    expect(event.text).toMatch(/^ERR destructive_command: /);
    expect(existsSync(join(bench.workspace, "a.txt"))).toBe(true);
  });

  test("kod wbudowany zapisujący plik i nadpisanie z pominięciem noclobber wstrzymuje alarm", async () => {
    for (const command of ["python3 -c \"open('a.txt', 'w').write('')\"", "echo x >| a.txt"]) {
      const event = await bench.bash(command);
      expect(event.text).toContain("Polecenie nie zostało uruchomione");
    }
    expect(readFileSync(join(bench.workspace, "a.txt"), "utf8")).not.toBe("");
  });

  test("PowerShell odrzuca usuwanie z potoku i przez Invoke-Expression", async () => {
    for (const command of ["Get-ChildItem *.txt | Remove-Item", "iex 'Remove-Item a.txt'", "& 'Remove-Item' a.txt", "cmd /c del a.txt"]) {
      const event = await bench.run("PowerShell", { command });
      expect(event.text).toMatch(/^ERR destructive_command: /);
    }
  });

  test.each(Object.entries(BASH_ALARMED))("Bash wstrzymuje %s alarmem", async (_id, command) => {
    const event = await bench.bash(command);
    expect(event.text).toMatch(/^!!! ALARM/);
    expect(event.text).toContain("intended: [");
    expect(event.isError).toBe(true);
  });

  test.each(Object.entries(POWERSHELL_REJECTED))("PowerShell odrzuca %s", async (_id, command) => {
    const event = await bench.run("PowerShell", { command });
    expect(event.text).toMatch(/^ERR destructive_command: /);
  });

  test.each(Object.entries(POWERSHELL_ALARMED))("PowerShell wstrzymuje %s alarmem", async (_id, command) => {
    const event = await bench.run("PowerShell", { command });
    expect(event.text).toMatch(/^!!! ALARM/);
  });

  test("polecenie zagnieżdżone w napisie jest rozpoznawane", async () => {
    const event = await bench.bash("bash -c 'rm -rf build'");
    expect(event.text).toMatch(/^ERR destructive_command: /);
  });
});

describe("pomoce strażnicy", () => {
  test("podział na człony uwzględnia napisy, potoki i przekierowanie wejścia", () => {
    const segments = splitSegments("FOO=1 sudo -n /usr/bin/psql 'a;b' | cat; python3 < in.py && echo \"x | y\"");
    expect(segments.map((segment) => programOf(segment).name)).toEqual(["psql", "cat", "python3", "echo"]);
    expect(segments.map((segment) => segment.fed)).toEqual([false, true, true, false]);
    expect(programOf(segments[0] ?? { words: [], fed: false }).args).toEqual(["a;b"]);
  });

  test("cel jest rozwijany znanymi zmiennymi, a wzorce nazw pozostają nierozstrzygnięte", () => {
    const env = { HOME: "/home/u", OUT: "wyniki" };
    expect(resolveTarget("~/a.txt", "/w", env)).toBe("/home/u/a.txt");
    expect(resolveTarget("$OUT/a.txt", "/w", env)).toBe("/w/wyniki/a.txt");
    expect(resolveTarget("${OUT}/../a.txt", "/w", env)).toBe("/w/a.txt");
    expect(resolveTarget("$env:OUT/a.txt", "/w", env)).toBe("/w/wyniki/a.txt");
    expect(resolveTarget("$NIEZNANA/a.txt", "/w", env)).toBeNull();
    expect(resolveTarget("*.txt", "/w", env)).toBeNull();
    expect(resolveTarget("$(date).txt", "/w", env)).toBeNull();
  });
});
