// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { describe, expect, test } from "bun:test";
import { ALARM_MARK, UNRESOLVED_PROGRAM, analyzeCommand, commandAlarm, inspectCommand, inspectWaiting, parseCommandLine } from "../index.ts";
import type { CommandDialect } from "../index.ts";

type Row = readonly [command: string, ids: readonly string[]];

/** Polecenia bash o skutku edycji, nadpisania albo usunięcia, także w zapisach maskujących nazwę programu. */
const BASH: readonly Row[] = [
  ["rm a.txt", ["rm"]],
  ["/bin/rm -rf build", ["rm-recursive"]],
  ["\\rm a.txt", ["rm"]],
  ['"rm" -rf build', ["rm-recursive"]],
  ["r''m a.txt", ["rm"]],
  ["r\\m a.txt", ["rm"]],
  ["$'\\x72m' a.txt", ["rm"]],
  ["busybox rm -rf build", ["rm-recursive"]],
  ["sudo -u app rm -r build", ["rm-recursive"]],
  ["env A=1 rm a.txt", ["rm"]],
  ["nohup rm a.txt &", ["rm"]],
  ["timeout 5 rm a.txt", ["rm"]],
  ["command rm a.txt", ["rm"]],
  ["exec rm a.txt", ["rm"]],
  ["x=rm; $x -rf build", ["rm-recursive"]],
  ["bash -c 'rm -rf build'", ["rm-recursive"]],
  ["sh -c \"rm a.txt\"", ["rm"]],
  ['eval "rm a.txt"', ["rm"]],
  ["echo $(rm a.txt)", ["rm"]],
  ["echo `rm a.txt`", ["rm"]],
  ["(cd build && rm -r out)", ["rm-recursive"]],
  ["if true; then rm a.txt; fi", ["rm"]],
  ["for f in a b; do rm $f; done", ["rm"]],
  ["f() { rm a.txt; }; f", ["rm"]],
  ["su app -c 'rm a.txt'", ["rm"]],
  ["docker exec box sh -c 'rm -rf /srv/x'", ["rm-recursive"]],
  ["find . -name '*.tmp' -exec rm {} +", ["find-exec"]],
  ["find . -type f -exec sh -c 'rm \"$1\"' _ {} \\;", ["find-exec"]],
  ["find . -name '*.bak' -exec mv {} /tmp \\;", ["find-exec"]],
  ["find . -name '*.tmp' -delete", ["find-delete"]],
  ["git ls-files | xargs rm", ["xargs-remove"]],
  ["ls | xargs -n1 sed -i s/a/b/", ["xargs-remove"]],
  ["/usr/bin/sed -i 's/a/b/' a.txt", ["sed-in-place"]],
  ["sed -ni 's/a/b/p' a.txt", ["sed-in-place"]],
  ["sed -E -i.bak 's/a/b/' a.txt", ["sed-in-place"]],
  ["perl -pi -e 's/a/b/' a.txt", ["perl-in-place"]],
  ["perl -i.bak -pe 's/a/b/' a.txt", ["perl-in-place"]],
  ["ruby -pi -e 'gsub(/a/, \"b\")' a.rb", ["ruby-in-place"]],
  ["gawk -i inplace '{ print }' a.txt", ["awk-in-place"]],
  ["truncate -s 0 a.log", ["truncate"]],
  ["dd if=/dev/zero of=a.img bs=1M count=1", ["dd-output"]],
  ["echo x | tee a.txt", ["tee-overwrite"]],
  ["echo x > a.txt", ["redirect-overwrite"]],
  ["echo x >| a.txt", ["redirect-overwrite"]],
  ["cmd 2> err.log", ["redirect-overwrite"]],
  ["cmd &> all.log", ["redirect-overwrite"]],
  ["> a.txt", ["redirect-overwrite"]],
  ["git rm -r katalog", ["git-remove"]],
  ["git -C repo rm a.txt", ["git-remove"]],
  ["git checkout -- .", ["git-discard"]],
  ["git -c core.x=1 reset --hard", ["git-discard"]],
  ["git clean -xfd", ["git-discard"]],
  ["git switch --discard-changes main", ["git-discard"]],
  ["git stash clear", ["git-discard"]],
  ["ex -sc '%s/a/b/g|x' a.txt", ["editor-script"]],
  ["vim -es -c '%s/a/b/g' -c wq a.txt", ["editor-script"]],
  ["rsync -a --delete a/ b/", ["rsync-delete"]],
  ["python3 -c \"import shutil; shutil.rmtree('build')\"", ["inline-delete"]],
  ["node -e \"require('fs').rmSync('a.txt')\"", ["inline-delete"]],
  ["python3 - <<EOF\nimport os\nos.remove('a.txt')\nEOF", ["inline-delete"]],
  ["python3 -c \"open('a.txt', 'w').write('x')\"", ["inline-write"]],
  ["python3 -c 'import os; os.system(\"rm -rf build\")'", ["rm-recursive"]],
  ["$CMD a.txt", [UNRESOLVED_PROGRAM]],
  ["$(echo rm) -rf build", [UNRESOLVED_PROGRAM]],
  ["echo rm -rf build | sh", [UNRESOLVED_PROGRAM]],
  ["echo cm0gYQ== | base64 -d | bash", [UNRESOLVED_PROGRAM]],
  ['eval "$polecenie"', [UNRESOLVED_PROGRAM]],
];

const BASH_CLEAR: readonly string[] = [
  "ls -la",
  "echo 'rm -rf build'",
  'echo "sed -i s/a/b/ plik"',
  "grep -rn 'rm ' src",
  "git commit -m 'rm starych plików'",
  "cat a.txt | sed 's/a/b/'",
  "sed -n '1,5p' a.txt",
  "sed -e 's/i/x/' a.txt",
  "perl -Ilib -e 'print 1'",
  "perl -ne 'print if /i/' a.txt",
  "ruby -rjson -e 'puts 1'",
  "awk '{ print $1 }' a.txt",
  "find . -name '*.ts' -exec grep -l x {} +",
  "find . -name '*.ts' | xargs wc -l",
  "ls | xargs sed -n 1p",
  "echo x >> a.txt",
  "cmd > /dev/null 2>&1",
  "cmd 2>&1 | tee /dev/stderr",
  "echo x | tee -a a.txt",
  "diff <(sort a) <(sort b)",
  "[[ $a > $b ]] && echo wieksze",
  "echo a\\>b",
  "git rm --cached a.txt",
  "git checkout main",
  "git stash",
  "git status",
  "rsync -a a/ b/",
  "vim --version",
  "python3 -c 'print(open(\"a.txt\").read())'",
  "node -e 'console.log(1)'",
  "case $1 in rm) echo usuwanie;; esac",
  "cat <<'EOF'\nrm -rf build\nEOF",
  "x=ls; $x -la",
  "command -v rm",
  "man rm",
];

const POWER: readonly Row[] = [
  ["Remove-Item a.txt", ["remove-item"]],
  ["& 'Remove-Item' a.txt", ["remove-item"]],
  ["Remove-`Item a.txt", ["remove-item"]],
  ["del a.txt", ["remove-item"]],
  ["Remove-Item -Recurse -Force build", ["remove-item-recursive"]],
  ["rm -r build", ["remove-item-recursive"]],
  ["Get-ChildItem *.tmp | Remove-Item", ["remove-item"]],
  ["iex 'rm a.txt'", ["remove-item"]],
  ['Invoke-Expression "Remove-Item a.txt"', ["remove-item"]],
  ["cmd /c del a.txt", ["remove-item"]],
  ['powershell -Command "Remove-Item a.txt"', ["remove-item"]],
  ["pwsh -EncodedCommand UgBlAG0AbwB2AGUALQBJAHQAZQBtACAAYQAuAHQAeAB0AA==", ["remove-item"]],
  ["if ($true) { Remove-Item a.txt }", ["remove-item"]],
  ["$r = Remove-Item a.txt -PassThru", ["remove-item"]],
  ["Set-Content a.txt 'x'", ["set-content"]],
  ["'x' | Out-File a.txt", ["set-content"]],
  ["Clear-Content a.txt", ["set-content"]],
  ["(Get-Content a.txt) -replace 'a', 'b' | Set-Content a.txt", ["replace-pipeline", "set-content"]],
  ["Get-ChildItem *.txt | ForEach-Object { Set-Content $_ 'x' }", ["foreach-write", "set-content"]],
  ["[System.IO.File]::WriteAllText('a.txt', 'x')", ["io-file"]],
  ["[IO.File]::Delete('a.txt')", ["io-file"]],
  ["Move-Item b.txt a.txt -Force", ["move-force"]],
  ["Copy-Item b.txt a.txt -Force", ["move-force"]],
  ["Get-Date > a.txt", ["redirect-overwrite"]],
  ["git reset --hard", ["git-discard"]],
  ["bash -c 'rm -rf build'", ["rm-recursive"]],
  ["& $polecenie a.txt", [UNRESOLVED_PROGRAM]],
  ["iex $kod", [UNRESOLVED_PROGRAM]],
];

const POWER_CLEAR: readonly string[] = [
  "Get-ChildItem",
  "Write-Output 'Remove-Item a.txt'",
  'Write-Host "rm a.txt"',
  "Get-Content a.txt | Select-String x",
  "Get-Date >> a.txt",
  "Get-Date > $null",
  "Write-Output `> x",
  "Move-Item a.txt b.txt",
  "Copy-Item a.txt b.txt",
  "$x = 1; $x",
  "git status",
  "# Remove-Item a.txt\nGet-Date",
];

function mismatches(rows: readonly Row[], dialect: CommandDialect): Array<{ command: string; found: string[] }> {
  const wrong: Array<{ command: string; found: string[] }> = [];
  for (const [command, expected] of rows) {
    const found = inspectCommand(command, dialect).hits.map((hit) => hit.id);
    if (JSON.stringify(found) !== JSON.stringify(expected)) wrong.push({ command, found });
  }
  return wrong;
}

const clear = (commands: readonly string[]): Row[] => commands.map((command) => [command, []]);

describe("strażnica poleceń zmieniających pliki: rozbiór składni", () => {
  test("tablica obejmuje co najmniej 140 poleceń obu dialektów", () => {
    expect(BASH.length + BASH_CLEAR.length + POWER.length + POWER_CLEAR.length).toBeGreaterThanOrEqual(140);
  });

  test("bash: polecenia niszczące są wykrywane mimo zapisu maskującego", () => {
    expect(mismatches(BASH, "bash")).toEqual([]);
  });

  test("bash: polecenia nieszkodliwe nie dają trafień", () => {
    expect(mismatches(clear(BASH_CLEAR), "bash")).toEqual([]);
  });

  test("PowerShell: polecenia niszczące są wykrywane", () => {
    expect(mismatches(POWER, "powershell")).toEqual([]);
  });

  test("PowerShell: polecenia nieszkodliwe nie dają trafień", () => {
    expect(mismatches(clear(POWER_CLEAR), "powershell")).toEqual([]);
  });

  test("cele pochodzą ze słów po zdjęciu cytowania", () => {
    expect(inspectCommand("rm 'moj plik.txt' \"$HOME/x\" b\\ c").targets).toEqual(["moj plik.txt", "$HOME/x", "b c"]);
    expect(inspectCommand("sed -i -e 's/a/b/' -- a.txt b.txt").targets).toEqual(["a.txt", "b.txt"]);
    expect(inspectCommand("echo x > \"$OUT/log.txt\"").targets).toEqual(["$OUT/log.txt"]);
    expect(inspectCommand("Set-Content -Path a.txt -Value 'x y'", "powershell").targets).toEqual(["a.txt"]);
    expect(inspectCommand("Set-Content a.txt 'x'", "powershell")).toMatchObject({ targets: ["a.txt"], mass: false });
  });

  test("nazwa programu nieustalona statycznie daje trafienie z czytelną przyczyną", () => {
    const inspection = inspectCommand("$NARZEDZIE --wszystko");
    expect(inspection.hits).toEqual([
      { id: UNRESOLVED_PROGRAM, effect: "delete", mass: true, description: "nazwa programu nieustalona statycznie (rozwinięcie zmiennej $NARZEDZIE); skutków nie da się ocenić przed uruchomieniem, podaj nazwę programu jawnie", fragment: "$NARZEDZIE --wszystko", targets: [] },
    ]);
    expect(commandAlarm(inspection).startsWith(ALARM_MARK + ": SKUTKÓW POLECENIA NIE DA SIĘ OCENIĆ PRZED URUCHOMIENIEM !!!")).toBe(true);
    expect(inspectCommand("$NARZEDZIE --wszystko", "bash", { env: { NARZEDZIE: "/usr/bin/ls" } }).hits).toEqual([]);
    expect(inspectCommand("$NARZEDZIE a.txt", "bash", { env: { NARZEDZIE: "rm" } }).hits.map((hit) => hit.id)).toEqual(["rm"]);
  });
});

/** Typowe polecenia pracy budowania: bez trafień strażnicy poleceń niszczących i bez ustaleń strażnicy poleceń czekających. */
const ROUTINE_BASH: readonly string[] = [
  "cd /x && source .venv/bin/activate && pytest -q",
  "source /etc/profile.d/cache.sh; cd native && bun install --frozen-lockfile",
  "git -C /repo worktree add -b x /path main",
  "R=/path; git -C $R log --oneline -5",
  "npm run build -- --flag",
  "make && ./a.out",
  "./configure --prefix=$HOME/.local",
  "$(npm bin)/eslint .",
  '"${BUN:-bun}" test',
  "VAR=1 cmd arg",
  "export PATH=$PATH:/x; tool",
  '[ -n "$X" ] && echo yes',
  "test -f x || touch x",
  'echo "$json" | python3 -m json.tool',
  "curl -s -m 10 http://h/a | jq .",
  "cat x | node script.js",
  "echo hi | bash -c 'cat'",
  "xargs -0 -I{} cp {} dest",
  "kubectl exec pod -- sh -c 'ls /srv'",
  ". ./env.sh && run",
  "! grep -q x f",
  "{ a; b; } 2>&1 | tail -3",
  'while IFS= read -r line; do echo "$line"; done < <(ls)',
  "if ! command -v bun >/dev/null; then echo brak; fi",
  'a=$(date); echo "$a"',
  "i=$((i+1)); ((i++)); echo $(( i > 5 ))",
  '[[ "$a" == b* ]] && echo t',
  "echo ${arr[@]} ${#x} ${x/a/b} ${x%.*}",
  "cp file.{txt,bak}",
  "declare -a arr=(a b); local y=$(ls)",
  "[ $# -eq 0 ] && echo $?",
  "if (( x > 5 )); then echo t; fi",
  "awk '$1 > 5' f | head -3",
  "git log --format='%h %s' | head",
  'sudo -E env "PATH=$PATH" tool',
  'ls | while read f; do echo "$f"; done',
  "bash -euo pipefail -c 'echo ok'",
  "python3 manage.py migrate",
  "env | sort",
  "printf '%s\\n' a b | sort -u",
  "git diff --stat HEAD~1",
  "echo a # don't parse this",
  "tar czf out.tgz src",
  'grep -rn "TODO" --include=*.ts . | wc -l',
  "jq '.a[] | select(.b > 1)' f.json",
  "sed -n '/start/,/end/p' f",
  "diff <(sort a) <(sort b) | head",
  "docker compose up -d",
  "bun test safety 2>&1 | grep -v '^(pass)' | tail -5",
  "timeout 100 bun test",
  "git commit -s -m \"fix: a > b\" -m 'drugi akapit'",
  "ls -la /tmp/*.log 2>/dev/null | wc -l",
  "find . -type f -name '*.md' -newer ref | xargs -r wc -l",
  'for d in */; do (cd "$d" && git status -s); done',
  'x=${1:-default}; echo "$x"',
  'test "$(id -u)" -eq 0 && echo root',
  "node -p 'process.version'",
  "php artisan migrate",
  "ruby -e 'puts 1'",
  "perl -ne 'print if /x/' f",
  "go build ./... && go vet ./...",
  "cargo test -- --nocapture",
  "ssh -o ConnectTimeout=5 host 'uptime; df -h'",
  "rsync -a --exclude node_modules src/ host:/dst/",
];

const ROUTINE_POWER: readonly string[] = [
  "Get-ChildItem -Recurse | Where-Object { $_.Length -gt 1MB } | Sort-Object Length",
  "$env:PATH += ';C:\\x'",
  "if (Test-Path x) { Write-Output a } else { Write-Output b }",
  "try { Get-Item x } catch { Write-Output $_ }",
  "foreach ($f in Get-ChildItem) { $f.Name }",
  ". .\\profile.ps1",
  '&"C:\\Program Files\\x.exe" --version',
  "Start-Process -FilePath notepad -ArgumentList 'a','b'",
  "1..10 | % { $_ * 2 }",
  "[math]::Round(1.5)",
  "-join ('a','b')",
  "$x.Method(); $(Get-Date).Year",
  "function Foo { param($a) return $a }",
  "switch ($x) { 1 { 'a' } default { 'b' } }",
  "Write-Host '> prompt' 2>&1",
  "Get-Content f | Where-Object { $_ -match '<tag>' }",
  "$h = @{ a = 1; b = 2 }; $h.a",
  "Get-Process | Select-Object -First 5 | Format-Table",
  "git log --oneline | Select-Object -First 3",
  "dotnet build; if ($LASTEXITCODE -ne 0) { exit 1 }",
  "$r = Invoke-RestMethod -TimeoutSec 10 http://h/api; $r.items.Count",
  "Set-Location C:\\x; Get-Location",
  "[System.IO.Path]::GetFileName('a/b.txt')",
  "Get-Date -Format 'yyyy-MM-dd'",
  '$a = 1; $b = $a + 2; "$a $b"',
];

describe("typowe polecenia pracy", () => {
  const findings = (commands: readonly string[], dialect: CommandDialect): Array<{ command: string; found: string[] }> => {
    const wrong: Array<{ command: string; found: string[] }> = [];
    for (const command of commands) {
      const found = [...inspectCommand(command, dialect).hits.map((hit) => hit.id), ...inspectWaiting(command, dialect).map((finding) => finding.kind + ": " + finding.name)];
      if (found.length > 0) wrong.push({ command, found });
    }
    return wrong;
  };

  test("bash: bez trafień i bez ustaleń", () => {
    expect(findings(ROUTINE_BASH, "bash")).toEqual([]);
  });

  test("PowerShell: bez trafień i bez ustaleń", () => {
    expect(findings(ROUTINE_POWER, "powershell")).toEqual([]);
  });
});

describe("rozbiór składni wiersza poleceń", () => {
  const programs = (command: string, dialect: CommandDialect = "bash"): string[] => analyzeCommand(command, dialect).invocations.map((invocation) => invocation.program);

  test("cytowanie, znaki ucieczki i napisy ANSI-C", () => {
    const words = parseCommandLine("a 'b c' \"d $e\" f\\ g $'h\\ti' \"\"").units[0]?.words.map((word) => word.text);
    expect(words).toEqual(["a", "b c", "d $e", "f g", "h\ti", ""]);
    expect(parseCommandLine("echo a\\\n  b").units[0]?.words.map((word) => word.text)).toEqual(["echo", "a", "b"]);
  });

  test("potoki, listy, podpowłoki i przekierowania", () => {
    const line = parseCommandLine("a | b && c; (d) > out 2>&1 < in");
    expect(line.units.map((unit) => unit.words.map((word) => word.text).join(" "))).toEqual(["a", "b", "c", "d", ""]);
    expect(line.units.map((unit) => [unit.fed, unit.piped])).toEqual([[false, true], [true, false], [false, false], [false, false], [true, false]]);
    expect(line.units[4]?.redirects.map((redirect) => redirect.descriptor + redirect.operator + (redirect.target?.text ?? ""))).toEqual([">out", "2>&1", "<in"]);
  });

  test("dokument wbudowany, napis wejściowy i komentarz", () => {
    const line = parseCommandLine("cat <<-EOF # komentarz\n\ttresc $x\n\tEOF\necho po");
    expect(line.units.map((unit) => unit.words[0]?.text)).toEqual(["cat", "echo"]);
    expect(line.units[0]?.redirects[0]?.body).toBe("\ttresc $x");
    expect(parseCommandLine("bash <<< 'echo a'").units[0]?.redirects[0]?.body).toBe("echo a");
  });

  test("pętle, instrukcja case, funkcje i przypisania", () => {
    const line = parseCommandLine("A=1 B=\"x y\" cmd arg\nwhile read l; do echo $l; done\ncase $x in a|b) echo 1;; *) echo 2;; esac\nfunction f { echo f; }\ng() { echo g; }");
    expect(line.units[0]?.assignments.map((item) => item.name + "=" + item.value.text)).toEqual(["A=1", "B=x y"]);
    expect(line.units.map((unit) => unit.words[0]?.text)).toEqual(["cmd", "read", "echo", "case", "echo", "echo", "echo", "echo"]);
    expect(line.loops).toEqual([{ kind: "while", header: "while read l", condition: [1], body: [2] }]);
  });

  test("słowa poprzedzające i polecenia zagnieżdżone są rozwijane do programu", () => {
    expect(programs("sudo -u app env A=1 nice -n 5 timeout -s KILL 5 /usr/bin/tool x")).toEqual(["sudo", "env", "nice", "timeout", "tool"]);
    expect(programs("bash -c 'a; b' && eval 'c d'")).toEqual(["bash", "a", "b", "eval", "c"]);
    expect(programs("echo $(a) `b` <(c)")).toEqual(["a", "b", "c", "echo"]);
    expect(programs("find . -exec a {} \\; -exec b {} +")).toEqual(["find", "a", "b"]);
    expect(programs("python3.12 x.py; pypy3 y.py")).toEqual(["python", "python"]);
    expect(programs("toString; constructor; __proto__ a")).toEqual(["toString", "constructor", "__proto__"]);
  });

  test("PowerShell: operator wywołania, aliasy, bloki i podwyrażenia", () => {
    expect(programs("& 'C:\\x\\Tool.EXE' a; . .\\skrypt.ps1; RM a; $v = gc f", "powershell")).toEqual(["tool", "skrypt.ps1", "remove-item", "get-content"]);
    expect(programs("Get-ChildItem | % { $_.Name } | ? { $_ }", "powershell")).toEqual(["get-childitem", "foreach-object", "", "where-object", ""]);
    expect(programs("Write-Output \"a $(Get-Date) b\"", "powershell")).toEqual(["get-date", "write-output"]);
    expect(parseCommandLine("a @'\nx; y\n'@ b", "powershell").units[0]?.words.map((word) => word.text)).toEqual(["a", "x; y", "b"]);
  });

  test("tekst niepełny nie zawiesza rozbioru", () => {
    for (const text of ['echo "niezamknięty', "echo 'x", "echo $(", "echo `x", "a <<EOF\nbez końca", "((", "${x", "a \f b", "echo \"$(", "& '", "@'"]) {
      expect(() => parseCommandLine(text, "bash")).not.toThrow();
      expect(() => parseCommandLine(text, "powershell")).not.toThrow();
    }
  });
});
