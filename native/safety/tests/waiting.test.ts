// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { describe, expect, test } from "bun:test";
import { ToolError } from "../../core/index.ts";
import { denyWaiting, inspectWaiting } from "../index.ts";
import type { CommandDialect } from "../index.ts";

/** Wiersz tablicy: polecenie i oczekiwana przyczyna (`null` — dozwolone, `?` — nazwa programu nieustalona). */
type Row = readonly [command: string, expected: string | null];

const BASH_DENIED: readonly Row[] = [
  ["sleep 5", "sleep"],
  ["/bin/sleep 5", "sleep"],
  ["./sleep 5", "sleep"],
  ["\\sleep 5", "sleep"],
  ["s\\leep 5", "sleep"],
  ['"sleep" 5', "sleep"],
  ["'sleep' 5", "sleep"],
  ['sl""eep 5', "sleep"],
  ["sl''eep 5", "sleep"],
  ["$'\\x73leep' 5", "sleep"],
  ["busybox sleep 5", "sleep"],
  ["toybox sleep 5", "sleep"],
  ["sudo -u app sleep 5", "sleep"],
  ["env A=1 sleep 5", "sleep"],
  ["env -S 'sleep 5'", "sleep"],
  ["nohup sleep 5 &", "sleep"],
  ["nice -n 5 sleep 5", "sleep"],
  ["command sleep 5", "sleep"],
  ["exec sleep 5", "sleep"],
  ["stdbuf -oL sleep 5", "sleep"],
  ["timeout 30 sleep 20", "sleep"],
  ["time sleep 5", "sleep"],
  ["bash -c 'sleep 5'", "sleep"],
  ["sh -c \"sleep 5\"", "sleep"],
  ["bash -lc 'cd /x && sleep 5'", "sleep"],
  ["bash -c \"bash -c 'sleep 5'\"", "sleep"],
  ['eval "sleep 5"', "sleep"],
  ["eval sleep 5", "sleep"],
  ["echo 5 | xargs sleep", "sleep"],
  ["xargs -I{} sleep {}", "sleep"],
  ["find . -name x -exec sleep 1 \\;", "sleep"],
  ["ssh host 'sleep 5'", "sleep"],
  ["su app -c 'sleep 5'", "sleep"],
  ["docker exec box sh -c 'sleep 9'", "sleep"],
  ["echo a; sleep 1; echo b", "sleep"],
  ["echo a && sleep 1", "sleep"],
  ["(sleep 1)", "sleep"],
  ["{ sleep 1; }", "sleep"],
  ["echo $(sleep 1)", "sleep"],
  ["echo `sleep 1`", "sleep"],
  ['echo "$(sleep 1)"', "sleep"],
  ["diff <(sleep 1) /dev/null", "sleep"],
  ["if true; then sleep 1; fi", "sleep"],
  ["f() { sleep 1; }; f", "sleep"],
  ["trap 'sleep 1' EXIT", "sleep"],
  ["x=sleep; $x 5", "sleep"],
  ["x=sleep; ${x} 5", "sleep"],
  ['x="sleep 5"; $x', "sleep"],
  ["export W=sleep; $W 5", "sleep"],
  ["bash <<EOF\nsleep 5\nEOF", "sleep"],
  ["bash <<< 'sleep 5'", "sleep"],
  ["case x in x) sleep 5;; esac", "sleep"],
  ["a=sl; b=eep; $a$b 5", "sleep"],
  ["alias s=sleep; s 5", "sleep"],
  ["sl\\\neep 5", "sleep"],
  ["$'sl\\145ep' 5", "sleep"],
  ["coproc sleep 5", "sleep"],
  ["ssh host bash <<EOF\nsleep 5\nEOF", "sleep"],
  ["sudo bash <<EOF\nsleep 5\nEOF", "sleep"],
  ["echo sleep 5 | ssh host bash", "?potok albo strumień do interpretera bash"],
  ["node -e \"require('child_process').execSync('sleep 5')\"", "sleep"],
  ["usleep 100", "usleep"],
  ["wait", "wait"],
  ["watch -n 1 date", "watch"],
  ["inotifywait -e modify f", "inotifywait"],
  ["tail -f log", "tail -f"],
  ["tail -n 5 -F log", "tail -f"],
  ["tail --follow=name log", "tail -f"],
  ["read -t 5 x", "read -t"],
  ["gh run watch 12", "gh watch"],
  ["gh pr checks --watch", "gh watch"],
  ["docker wait box", "docker wait"],
  ["docker logs -f box", "śledzenie dziennika"],
  ["kubectl rollout status deploy/x", "kubectl rollout status"],
  ["kubectl get pods -w", "kubectl --watch"],
  ["kubectl logs -f pod", "śledzenie dziennika"],
  ["systemd-run --wait true", "systemd-run --wait"],
  ["journalctl -u x -f", "śledzenie dziennika"],
  ["dmesg -w", "śledzenie dziennika"],
  ["less +F log", "less +F"],
  ["cat", "cat bez pliku"],
  ["cat -", "cat bez pliku"],
  ["timeout 60 cat", "cat bez pliku"],
  ["cat /dev/zero", "odczyt urządzenia nieskończonego"],
  ["cat /dev/urandom > f", "odczyt urządzenia nieskończonego"],
  ["wc -c < /dev/zero", "odczyt urządzenia nieskończonego"],
  ["dd if=/dev/zero of=/dev/null", "odczyt urządzenia nieskończonego"],
  ["yes", "yes bez odbiorcy"],
  ["yes > /dev/null", "yes bez odbiorcy"],
  ["nc -l 8080", "nc -l"],
  ["nc -lk 8080", "nc -l"],
  ["ncat --listen 80", "nc -l"],
  ["ping host", "ping bez limitu"],
  ["ping -c 60 host", "ping z limitem"],
  ["ping -c60 host", "ping z limitem"],
  ["ping -i 5 -c 4 host", "ping z limitem"],
  ["ping -w 120 host", "ping z limitem"],
  ["flock /tmp/l true", "flock czekający"],
  ["flock -w 600 /tmp/l true", "flock czekający"],
  ["flock /tmp/l -c 'echo a'", "flock czekający"],
  ["node -e 'setTimeout(() => {}, 5000)'", "wstrzymanie w kodzie wbudowanym"],
  ["node -e \"setInterval(()=>1,10)\"", "wstrzymanie w kodzie wbudowanym"],
  ["bun -e 'await Bun.sleep(900)'", "wstrzymanie w kodzie wbudowanym"],
  ["python3 -c 'import time; time.sleep(5)'", "wstrzymanie w kodzie wbudowanym"],
  ["python3 - <<EOF\nimport time\ntime.sleep(5)\nEOF", "wstrzymanie w kodzie wbudowanym"],
  ["python3 -c 'import os; os.system(\"sleep 3\")'", "sleep"],
  ["perl -e 'sleep 5'", "wstrzymanie w kodzie wbudowanym"],
  ["perl -e 'select(undef, undef, undef, 2)'", "wstrzymanie w kodzie wbudowanym"],
  ["ruby -e 'sleep 2'", "wstrzymanie w kodzie wbudowanym"],
  ["php -r 'sleep(3);'", "wstrzymanie w kodzie wbudowanym"],
  ["awk 'BEGIN { system(\"sleep 2\") }'", "sleep"],
  ["python3 -c 'while True: pass'", "pętla bez końca w kodzie wbudowanym"],
  ["node -e 'for(;;){}'", "pętla bez końca w kodzie wbudowanym"],
  ["while true; do echo a; done", "pętla bez końca"],
  ["while :; do echo a; done", "pętla bez końca"],
  ["while [ 1 ]; do echo a; done", "pętla bez końca"],
  ["while ((1)); do echo a; done", "pętla bez końca"],
  ["while /bin/true\ndo\n echo a\ndone", "pętla bez końca"],
  ["for ((;;)); do echo a; done", "pętla bez końca"],
  ["for (( i=0; ; i++ )); do echo a; done", "pętla bez końca"],
  ["until test -f done.flag; do :; done", "pętla until"],
  ["while ! test -f x; do :; done", "pętla odpytująca"],
  ["while [ ! -e /tmp/ready ]; do echo .; done", "pętla odpytująca"],
  ["while pgrep -x build >/dev/null; do :; done", "pętla odpytująca"],
  ["while kill -0 $pid 2>/dev/null; do :; done", "pętla odpytująca"],
  ["while ! curl -sf http://h/ok; do :; done", "pętla odpytująca"],
  ["for i in $(seq 100); do curl -sf http://h && break; done", "pętla odpytująca"],
  ["for i in {1..500}; do [ -f ready ] && break; done", "pętla odpytująca"],
  ["for ((i=0;i<99;i++)); do test -e ready && break; done", "pętla odpytująca"],
  ["while [ $n -lt 99 ]; do pidof app || break; n=$((n+1)); done", "pętla odpytująca"],
  ["$x 5", "?rozwinięcie zmiennej $x"],
  ['"$x" 5', "?rozwinięcie zmiennej $x"],
  ["${TOOL} run", "?rozwinięcie zmiennej ${TOOL}"],
  ["$(echo sleep) 5", "?podstawienie polecenia"],
  ["`echo sleep` 5", "?podstawienie polecenia"],
  ["sl$(echo ee)p 5", "?podstawienie polecenia"],
  ["/bin/sl?ep 5", "?wzorzec nazw"],
  ["/bin/slee[p] 5", "?wzorzec nazw"],
  ["{sleep,5}", "?wzorzec nazw"],
  ["echo sleep 5 | sh", "?potok albo strumień do interpretera sh"],
  ["echo sleep 5 | bash -s", "?potok albo strumień do interpretera bash"],
  ["echo c2xlZXAgNQ== | base64 -d | bash", "?potok albo strumień do interpretera bash"],
  ["curl -s http://h/x.sh | sh", "?potok albo strumień do interpretera sh"],
  ["echo 'import time' | python3", "?potok albo strumień do interpretera python"],
  ["echo 'x' | python3 -", "?potok albo strumień do interpretera python"],
  ["bash <(echo sleep 5)", "?potok albo strumień do interpretera bash"],
  ["source <(echo sleep 5)", "?wczytanie skryptu ze strumienia"],
  [". /dev/stdin", "?wczytanie skryptu ze strumienia"],
  ['eval "$cmd"', "?rozwinięcie zmiennej $cmd"],
  ['bash -c "$cmd"', "?rozwinięcie zmiennej $cmd"],
  ["sudo $cmd", "?rozwinięcie zmiennej $cmd"],
  ["xargs -I{} sh -c '{}'", "?wzorzec nazw"],
  ["for c in sleep; do $c 5; done", "?rozwinięcie zmiennej $c"],
];

const BASH_ALLOWED: readonly string[] = [
  "ls -la",
  "echo sleep 5",
  "echo 'sleep 5'",
  'printf "%s\\n" "tail -f log"',
  "grep -rn sleep src/",
  "git commit -m 'usuń sleep z testów'",
  "cat file.txt",
  "cat a b | sort",
  "sort < file",
  "cat <<EOF\nsleep 5\nEOF",
  "cat <<'EOF' > out.txt\nwhile true; do :; done\nEOF",
  "echo data | cat",
  "printf 'a\\n' | cat -n",
  "tail -n 20 log",
  "tail -5 log",
  "head -c 16 /dev/urandom | base64",
  "tr -dc a-z < /dev/urandom | head -c 8",
  "dd if=/dev/zero of=blob bs=1M count=3",
  "cat /dev/urandom | head -c 8",
  "yes | head -3",
  "yes | apt-get install pkg",
  "ping -c 3 host",
  "ping -c 5 -i 0.2 host",
  "ping -w 5 host",
  "nc -z -w 3 host 80",
  "flock -n /tmp/l true",
  "flock -w 5 /tmp/l true",
  "timeout 60 make test",
  "node -e 'console.log(1)'",
  "python3 -c 'print(1)'",
  "python3 script.py",
  "cat data.json | python3 -c 'import sys, json; print(json.load(sys.stdin))'",
  "cat data | python3 tool.py",
  "bash script.sh",
  "bash < script.sh",
  "bash -c 'echo ok'",
  "sh -c 'ls | wc -l'",
  "for f in *.ts; do echo $f; done",
  "for f in *.txt; do [ -f $f.bak ] && break; done",
  "for i in 1 2 3; do echo $i; done",
  "while read -r line; do echo $line; done < file",
  "while [ $i -lt 10 ]; do i=$((i+1)); done",
  "if [ -f x ]; then echo yes; fi",
  "[[ $a > $b ]] && echo more",
  "case $1 in start) echo a;; sleep) echo b;; *) echo c;; esac",
  "arr=(sleep 5); echo ${arr[0]}",
  "x=ls; $x -la",
  "PY=python3; $PY -c 'print(1)'",
  "$HOME/bin/tool --version",
  '"$JAVA_HOME/bin/java" -version',
  "${PYTHON:-python3} tool.py",
  "command -v sleep",
  "type sleep",
  "man sleep",
  "which sleep",
  "echo a # sleep 5",
  "constructor x",
  "git log --oneline | cat",
  "find . -name '*.ts' -exec grep -l sleep {} +",
  "echo a | xargs echo",
  "docker logs box",
  "docker ps",
  "kubectl get pods",
  "systemctl status x",
  "journalctl -u x -n 50",
  "gh run view 12",
  "awk '{ print $1 }' file",
  "sed -n 1,5p file",
  "make -j4",
  "bun test",
  "echo $((1 + 2))",
  "(( n++ ))",
  "function g { echo; }; g",
  "export A=1 B=2; env | grep A",
  "trap - EXIT",
];

const POWER_DENIED: readonly Row[] = [
  ["Start-Sleep 5", "start-sleep"],
  ["Start-Sleep -Seconds 5", "start-sleep"],
  ["sleep 5", "start-sleep"],
  ["& 'Start-Sleep' 5", "start-sleep"],
  ['& "Start-Sleep" 5', "start-sleep"],
  ["Start-S`leep 5", "start-sleep"],
  ["Write-Output a; Start-Sleep 1", "start-sleep"],
  ["1..3 | ForEach-Object { Start-Sleep 1 }", "start-sleep"],
  ["if ($true) { Start-Sleep 1 }", "start-sleep"],
  ["iex 'Start-Sleep 5'", "start-sleep"],
  ['Invoke-Expression "Start-Sleep 5"', "start-sleep"],
  ['powershell -Command "Start-Sleep 3"', "start-sleep"],
  ["pwsh -c 'sleep 3'", "start-sleep"],
  ["pwsh -EncodedCommand UwB0AGEAcgB0AC0AUwBsAGUAZQBwACAANQA=", "start-sleep"],
  ["$r = Start-Sleep 2", "start-sleep"],
  ["Write-Output $(Start-Sleep 1)", "start-sleep"],
  ["bash -c 'sleep 5'", "sleep"],
  ["cmd /c timeout /t 5", "timeout /t"],
  ["timeout /t 5", "timeout /t"],
  ["Wait-Process -Name x", "wait-process"],
  ["Wait-Job $j", "wait-job"],
  ["Start-Process notepad -Wait", "start-process -wait"],
  ["Get-Content log.txt -Wait", "get-content -wait"],
  ["Receive-Job $j -Wait", "receive-job -wait"],
  ["$p.WaitForExit()", "polecenie oczekujące"],
  ["[Console]::ReadKey()", "polecenie oczekujące"],
  ["[Threading.Thread]::Sleep(500)", "wstrzymanie wykonania"],
  ["[System.Threading.Tasks.Task]::Delay(500).Wait()", "wstrzymanie wykonania"],
  ["while ($true) { Get-Date }", "pętla bez końca"],
  ["for (;;) { Get-Date }", "pętla bez końca"],
  ["do { Get-Date } until ($false)", "pętla bez końca"],
  ["while (-not (Test-Path ready)) { }", "pętla odpytująca"],
  ["ping -t host", "ping bez limitu"],
  ["ping -n 60 host", "ping z limitem"],
  ["Test-Connection host -Count 60", "Test-Connection z limitem"],
  ["Test-Connection host -Repeat", "Test-Connection bez limitu"],
  ["& $cmd 5", "?operator wywołania z wartością dynamiczną"],
  ['& "$tool" 5', "?operator wywołania z wartością dynamiczną"],
  ["& (Get-Command sleep) 5", "?operator wywołania z wartością dynamiczną"],
  ["Invoke-Command -ScriptBlock ([scriptblock]::Create($kod))", "?blok tworzony z napisu"],
  ['cmd /c "ping -n 60 127.0.0.1"', "ping z limitem"],
  ["iex $code", "?Invoke-Expression z wartością dynamiczną"],
  ['iex "$a $b"', "?Invoke-Expression z wartością dynamiczną"],
  ["Start-Process $prog", "?Start-Process z wartością dynamiczną"],
];

const POWER_ALLOWED: readonly string[] = [
  "Get-ChildItem",
  "Write-Output 'Start-Sleep 5'",
  'Write-Host "sleep 5"',
  "Get-Content log.txt -Tail 5",
  "Get-Process | Where-Object { $_.CPU -gt 1 }",
  "$x = Get-Date; $x.ToString()",
  "ping host",
  "ping -n 2 host",
  "Test-Connection host -Count 2",
  "Start-Process notepad",
  "& 'C:\\Program Files\\tool.exe' --version",
  "foreach ($f in Get-ChildItem) { $f.Name }",
  "while ($i -lt 3) { $i++ }",
  "'sleep' | Out-File note.txt",
  "Select-String -Pattern 'Start-Sleep' -Path *.ps1",
  "git status",
  "# Start-Sleep 5\nGet-Date",
];

function names(command: string, dialect: CommandDialect): string[] {
  return inspectWaiting(command, dialect).map((finding) => (finding.kind === "unresolved" ? "?" : "") + finding.name);
}

/** Wiersze tablicy, których wynik różni się od oczekiwanego. */
function mismatches(rows: readonly Row[], dialect: CommandDialect): Array<{ command: string; found: string[] }> {
  const wrong: Array<{ command: string; found: string[] }> = [];
  for (const [command, expected] of rows) {
    const found = names(command, dialect);
    const unresolved = expected?.startsWith("?") === true;
    const fits = expected === null ? found.length === 0 : found.some((name) => name.startsWith("?") === unresolved && name.includes(unresolved ? expected.slice(1) : expected));
    if (!fits) wrong.push({ command, found });
  }
  return wrong;
}

const allowed = (commands: readonly string[]): Row[] => commands.map((command) => [command, null]);

describe("strażnica poleceń czekających: rozbiór składni", () => {
  test("tablica obejmuje co najmniej 150 poleceń obu dialektów", () => {
    expect(BASH_DENIED.length + BASH_ALLOWED.length + POWER_DENIED.length + POWER_ALLOWED.length).toBeGreaterThanOrEqual(150);
  });

  test("bash: polecenia czekające i o nazwie nieustalonej są wykrywane", () => {
    expect(mismatches(BASH_DENIED, "bash")).toEqual([]);
  });

  test("bash: polecenia dozwolone nie dają ustaleń", () => {
    expect(mismatches(allowed(BASH_ALLOWED), "bash")).toEqual([]);
  });

  test("PowerShell: polecenia czekające i o nazwie nieustalonej są wykrywane", () => {
    expect(mismatches(POWER_DENIED, "powershell")).toEqual([]);
  });

  test("PowerShell: polecenia dozwolone nie dają ustaleń", () => {
    expect(mismatches(allowed(POWER_ALLOWED), "powershell")).toEqual([]);
  });

  test("obejścia z przeglądu (O1) są odrzucane", () => {
    const bypasses = ["x=sleep; $x 5", "$(echo sleep) 5", "echo sleep 5 | sh", "s\\leep 5", "cat /dev/zero", "yes", "nc -l 9000", "ping -c 60 host", "timeout 60 cat", "flock /tmp/l true", "node -e 'setTimeout(()=>{}, 9000)'", "for i in $(seq 9); do curl -s h && break; done"];
    for (const command of bypasses) expect({ command, count: inspectWaiting(command, "bash").length > 0 }).toEqual({ command, count: true });
  });
});

describe("strażnica poleceń czekających: opcje i odmowa", () => {
  test("znana zmienna środowiska rozwiązuje nazwę programu", () => {
    expect(inspectWaiting("$BUN test", "bash", { env: { BUN: "/opt/bin/bun" } })).toEqual([]);
    expect(names("$TOOL 5", "bash").length).toBe(1);
    expect(inspectWaiting("$TOOL 5", "bash", { env: { TOOL: "sleep" } }).map((finding) => finding.name)).toEqual(["sleep"]);
  });

  test("treść wejścia przekazana przez narzędzie jest rozbierana jak skrypt", () => {
    expect(inspectWaiting("bash", "bash", { stdin: "echo ok" })).toEqual([]);
    expect(inspectWaiting("bash", "bash", { stdin: "sleep 5" }).map((finding) => finding.name)).toEqual(["sleep"]);
    expect(inspectWaiting("python3", "bash", { stdin: "import time\ntime.sleep(2)" }).map((finding) => finding.name)).toEqual(["wstrzymanie w kodzie wbudowanym"]);
    expect(inspectWaiting("cat", "bash", { stdin: true })).toEqual([]);
    expect(inspectWaiting("python3", "bash", { stdin: true })).toEqual([]);
    expect(inspectWaiting("bash -c 'cat | sort'", "bash", { stdin: true })).toEqual([]);
  });

  test("próg czasu poleceń z limitem jest ustawialny", () => {
    expect(inspectWaiting("ping -c 60 host", "bash", { maxSeconds: 120 })).toEqual([]);
    expect(inspectWaiting("ping -c 5 host", "bash", { maxSeconds: 2 }).length).toBe(1);
  });

  test("zagnieżdżenie ponad limit jest zgłaszane jako nieustalone", () => {
    let command = "echo ok";
    for (let level = 0; level < 9; level += 1) command = "bash -c " + JSON.stringify(command);
    expect(names(command, "bash").some((name) => name.startsWith("?zagnieżdżenie"))).toBe(true);
  });

  test("denyWaiting zgłasza kod błędu zależny od rodzaju ustalenia", () => {
    const code = (command: string): string => {
      try {
        denyWaiting(command, "bash");
        return "";
      } catch (failure) {
        return failure instanceof ToolError ? failure.code : "inny";
      }
    };
    expect(code("ls")).toBe("");
    expect(code("s\\leep 1")).toBe("waiting_command");
    expect(code("$x 1")).toBe("unresolved_program");
  });
});
