// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { describe, expect, test } from "bun:test";
import { inspectWaiting } from "../index.ts";

const rejected = (command: string, dialect: "bash" | "powershell" = "bash", stdin?: string): boolean =>
  inspectWaiting(command, dialect, stdin === undefined ? {} : { stdin }).length > 0;

describe("wstrzymanie w kodzie wbudowanym interpretera", () => {
  const commands = [
    `python3 -c 'from time import sleep as s; s(4)'`,
    `python3 -c 'import time; getattr(time, "sl"+"eep")(4)'`,
    `python3 -c 'import subprocess; subprocess.run(["sleep","4"])'`,
    `python3 -c 'import os; os.system("sl"+"eep 4")'`,
    `python3 -c 'import select; select.select([],[],[],4)'`,
    `perl -e 'select undef,undef,undef,4'`,
    `node -e 'const t=globalThis["set"+"Timeout"]; t(()=>{},4000)'`,
    `node -e 'const e=Date.now()+4000; while(Date.now()<e){}'`,
    `ruby -e 'Kernel.send(:sleep, 4)'`,
    `php -r 'time_nanosleep(4,0);'`,
    `python3 -c 'import time; f=getattr(time, n); f(4)'`,
    `python3 -c 'import time as t; t.monotonic()'`,
    `python3 -c 'import subprocess as sp; sp.run(cmd)'`,
    `python3 -c 'exec(payload)'`,
    `python3 -c 'import time; time.\\x73leep(4)'`,
    `python3 -c 'import time\ne=time.time()+12\nwhile time.time()<e: pass'`,
    `python3 -c 'for i in range(10**10): pass'`,
    `node -e 'require("child_process").execSync(c)'`,
    `tclsh <<< 'after 4000'`,
    `psql -c 'select pg_sleep(12)'`,
  ];
  for (const command of commands) test(command.replace(/\n/g, " "), () => expect(rejected(command)).toBe(true));

  test("kod z parametru wejścia", () => {
    expect(rejected("python3 -", "bash", "from time import sleep as s\ns(4)")).toBe(true);
    expect(rejected("node -", "bash", "const t=globalThis['set'+'Timeout']; t(()=>{},4000)")).toBe(true);
  });

  test("kod bez wstrzymania przechodzi", () => {
    expect(rejected(`python3 -c 'import json; print(json.dumps({"a": 1}))'`)).toBe(false);
    expect(rejected(`python3 -c 'import subprocess; print(subprocess.run(["ls","-l"]).returncode)'`)).toBe(false);
    expect(rejected(`node -e 'console.log([1,2,3].map((x) => x * 2).join(","))'`)).toBe(false);
    expect(rejected(`awk '{ sum += $1 } END { print sum }' plik.txt`)).toBe(false);
    expect(rejected(`perl -ne 'print if /abc/' plik.txt`)).toBe(false);
  });
});

describe("polecenie uruchamiane przez inny program", () => {
  const commands = [
    `sed -n '1e sleep 4' /etc/hostname`,
    `gdb -batch -ex 'shell sleep 4'`,
    `gdb -batch -ex 'shell tail -f /dev/null'`,
    `sqlite3 :memory: '.shell sleep 4'`,
    `script -qc 'sleep 4' /dev/null`,
    `script -qec 'tail -f /dev/null' /dev/null`,
    `perf stat sleep 4`,
    `tar cf /dev/null /etc/hostname --checkpoint=1 --checkpoint-action=exec='sleep 4'`,
    `tar cf /dev/null /etc/hostname --checkpoint=1 --checkpoint-action=exec='tail -f /dev/null'`,
    `hash -p /bin/sleep zz; zz 4`,
    `make -f /dev/stdin <<'EOF'\nall:\n\tsleep 4\nEOF`,
    `make -f - <<'EOF'\nall:\n\ttail -f /dev/null\nEOF`,
    `docker run --rm alpine sleep 4`,
    `docker run --rm -v /a:/b alpine tail -f /dev/null`,
    `kubectl exec pod -- sleep 4`,
    `GIT_EDITOR='sleep 4' git commit`,
    `git -c alias.z='!sleep 4' z`,
    `vim -c ':!sleep 4' -c q`,
    `rsync -e 'sleep 4' a b:`,
    `echo 'sleep 4' > s.sh; bash s.sh`,
    `printf 'import time' > s.py && python3 s.py`,
    `cat > run.sh <<'EOF'\nsleep 4\nEOF\nchmod +x run.sh; ./run.sh`,
  ];
  for (const command of commands) test(command.replace(/\n/g, " "), () => expect(rejected(command)).toBe(true));

  test("treść z parametru wejścia", () => {
    expect(rejected("awk '{ system($0) }'", "bash", "sleep 4")).toBe(true);
    expect(rejected("tee s.sh >/dev/null; bash s.sh", "bash", "sleep 4")).toBe(true);
  });

  test("zwykłe użycie tych programów przechodzi", () => {
    expect(rejected("sed -n '1,5p' plik.txt")).toBe(false);
    expect(rejected("sed 's/a/b/g' plik.txt")).toBe(false);
    expect(rejected("tar czf a.tgz katalog")).toBe(false);
    expect(rejected("docker run --rm alpine ls -l")).toBe(false);
    expect(rejected("make test")).toBe(false);
    expect(rejected("git commit -m 'usuń sleep 5 z ponowień'")).toBe(false);
    expect(rejected("grep -rn 'sleep 5' src")).toBe(false);
    expect(rejected("echo wynik > out.txt; cat out.txt")).toBe(false);
  });
});

describe("oczekiwanie w czystej powłoce", () => {
  const commands = [
    "e=$((SECONDS+12)); while [ $SECONDS -lt $e ]; do :; done",
    "ping -c 5 127.0.0.1 >/dev/null; ping -c 5 127.0.0.1 >/dev/null; ping -c 5 127.0.0.1 >/dev/null",
    "ping -c 1 -W 12 10.255.255.1 >/dev/null",
    "curl -s -m 12 http://10.255.255.1/",
    "curl -s --connect-timeout 12 http://10.255.255.1/",
    "nc -w 12 10.255.255.1 80",
    "ssh -o ConnectTimeout=12 10.255.255.1 true",
    "wget -T 12 http://10.255.255.1/",
    "for h in a b c d; do ping -c 3 $h; done",
    "while [ 1 -eq 1 ]; do :; done",
    'x=1; while [ -n "$x" ]; do :; done',
    "i=0; while [ $i -lt 100000000 ]; do i=$((i+1)); done",
    "for i in $(seq 100000000); do :; done",
    "e=$(( $(date +%s) + 12 )); while [ $(date +%s) -lt $e ]; do true; done",
  ];
  for (const command of commands) test(command, () => expect(rejected(command)).toBe(true));

  test("krótkie polecenia o znanym limicie i pętle wykonujące pracę przechodzą", () => {
    expect(rejected("ping -c 3 127.0.0.1")).toBe(false);
    expect(rejected("ping -c 1 -W 2 127.0.0.1")).toBe(false);
    expect(rejected("curl -s -m 5 http://127.0.0.1/")).toBe(false);
    expect(rejected("for f in a.txt b.txt; do wc -l $f; done")).toBe(false);
    expect(rejected("for f in *.ts; do n=$((n+1)); done; echo $n")).toBe(false);
    expect(rejected("while read -r line; do n=$((n+1)); done < plik.txt")).toBe(false);
    expect(rejected("for h in a b; do ping -c 2 $h; done")).toBe(false);
  });
});

describe("odczyt blokujący bez limitu", () => {
  const commands = [
    "mkfifo ff; cat ff",
    "mkfifo ff2; read x < ff2",
    "mkfifo ff3; : < ff3",
    "mkfifo ff4; wc -l ff4",
    "socat - TCP-LISTEN:0",
    "socat -T4 - UDP-LISTEN:39871",
    "openssl s_server -accept 39873 -nocert",
    "yes | cat > /dev/null",
  ];
  for (const command of commands) test(command, () => expect(rejected(command)).toBe(true));

  test("ograniczony odbiorca i samo utworzenie potoku przechodzą", () => {
    expect(rejected("yes | head -n 3")).toBe(false);
    expect(rejected("mkfifo ff")).toBe(false);
    expect(rejected("openssl x509 -in cert.pem -noout -text")).toBe(false);
  });
});

describe("wstrzymanie w PowerShell", () => {
  const commands = [
    "sal zz Start-Sleep; zz 4",
    "Set-Alias -Name zz -Value Start-Sleep; zz 4",
    "$t=[Threading.Thread]; $t::Sleep(4000)",
    "[Threading.Thread]::('Sle'+'ep')(4000)",
    "[type]('System.Threading.Thread') | % { $_::Sleep(4000) }",
    "[Threading.Thread]::CurrentThread.Join(4000)",
    "[void][Threading.SpinWait]::SpinUntil({$false},4000)",
    "$e=[DateTime]::Now.AddSeconds(4); while([DateTime]::Now -lt $e){}",
    "$p = [Diagnostics.Process]::Start('/bin/sleep','4'); while(-not $p.HasExited){}",
    "while (1 -eq 1) {}",
    "for ($i=0; $i -ge 0; ) {}",
    "1..400000000 | % { }",
    "$w = New-Object Net.Sockets.TcpListener 39874; $w.Start(); $w.AcceptTcpClient()",
    "$t::Sleep(12000)",
    "$m='Sleep'; [Threading.Thread]::$m(4000)",
    "[Diagnostics.Process]::Start('/bin/sleep','4')",
  ];
  for (const command of commands) test(command, () => expect(rejected(command, "powershell")).toBe(true));

  test("zwykłe polecenia przechodzą", () => {
    expect(rejected("Get-ChildItem | ForEach-Object { $_.Name }", "powershell")).toBe(false);
    expect(rejected("$a = 1..10 | % { $_ * 2 }; $a -join ','", "powershell")).toBe(false);
    expect(rejected("[IO.Path]::Join('a','b')", "powershell")).toBe(false);
    expect(rejected("Get-Date -Format o", "powershell")).toBe(false);
  });
});
