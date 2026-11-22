// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, beforeEach, expect, test } from "bun:test";
import { symlinkSync, writeFileSync } from "node:fs";
import { ALARM_MARK, DESTRUCTIVE_COMMAND_PATTERNS, candidateFiles, commandAlarm, findReferences, formatReferences, inspectCommand } from "../index.ts";
import { createWorkspace, processRunner } from "./helpers.ts";
import type { Workspace } from "./helpers.ts";

let space: Workspace;

beforeEach(() => {
  space = createWorkspace();
  space.file("src/main.ts", 'import { oldName } from "./old-name.ts";\n\nexport const value = oldName(1); // oldName w komentarzu\nconst text = "oldName";\nconst oldNameExtra = 2;\n');
  space.file("src/old-name.ts", "export function oldName(x: number) { return x; }\n");
  space.file("tests/main.test.ts", 'import { oldName } from "../src/old-name.ts";\ntest("x", () => oldName(1));\n');
  space.file("docs/guide.md", "Funkcja `oldName` liczy.\n");
  space.file("package.json", '{"main": "oldName"}\n');
  space.file("node_modules/pkg/index.js", "oldName();\n");
  space.file("data.bin", "oldName\u0000");
  space.file("other.py", "from mod import oldName\nimport os\n");
});

afterEach(() => space.cleanup());

test("kontrola kompletności: odwołania w kodzie, importach, konfiguracji, dokumentacji, testach i nazwach plików", () => {
  symlinkSync(space.path("src"), space.path("link"));
  const report = findReferences({ name: "oldName", roots: [space.root] });
  expect(report.counts).toEqual({ code: 3, import: 2, config: 1, docs: 1, test: 2, filename: 1 });
  expect(report.total).toBe(10);
  expect(report.truncated).toBe(false);
  expect(report.filesScanned).toBe(7);
  const main = report.references.filter((reference) => reference.path === space.path("src/main.ts"));
  expect(main.map((reference) => reference.category + ":" + String(reference.line) + ":" + reference.region)).toEqual(["import:1:code", "code:3:code", "code:4:string"]);
  expect(report.references.find((reference) => reference.category === "filename")?.path).toBe(space.path("src/old-name.ts"));
  const text = formatReferences(report, 3);
  expect(text.startsWith("Kontrola kompletności: pozostałe odwołania do „oldName”: 10 (kod 3, importy 2, konfiguracja 1, dokumentacja 1, testy 2, nazwy plików 1)\n  kod: ")).toBe(true);
  expect(text).toContain("… oraz 7 kolejnych");
  expect(formatReferences(report, 50)).toEndWith("  nazwy plików: " + space.path("src/old-name.ts"));
  expect(formatReferences(report, 50)).toContain(":4 [napis] const text");
});

test("kontrola kompletności: wykluczenia, strażnica, limit, lista kandydatów, część identyfikatora", () => {
  const main = space.path("src/main.ts");
  const guard = { isProtected: (path: string) => path.endsWith("package.json") };
  const report = findReferences({ name: "oldName", roots: [space.path("src"), space.path("package.json")], exclude: [main], guard, limit: 1 });
  expect(report.total).toBe(2);
  expect(report.references).toHaveLength(1);
  expect(report.truncated).toBe(true);
  expect(findReferences({ name: "oldName", roots: [], candidates: [main, space.path("brak.ts")], wholeIdentifier: false }).counts.code).toBe(3);
  expect(formatReferences(findReferences({ name: "nieznana", roots: [space.root] }))).toBe("Kontrola kompletności: brak pozostałych odwołań do „nieznana”.");
  writeFileSync(space.path("big.txt"), "oldName ".repeat(300_000));
  expect(findReferences({ name: "oldName", roots: [space.path("big.txt")] }).total).toBe(0);
  const commented = space.file("c.ts", "// oldName\n");
  expect(formatReferences(findReferences({ name: "oldName", roots: [commented] }))).toContain(":1 [komentarz] // oldName");
});

test("zawężenie listy plików programem rg", async () => {
  const files = await candidateFiles("oldName", [space.path("src"), space.path("docs")], processRunner);
  expect(files?.sort()).toEqual([space.path("docs/guide.md"), space.path("src/main.ts"), space.path("src/old-name.ts")]);
  expect(await candidateFiles("x", [], async () => ({ exitCode: 127, stdout: "", stderr: "" }))).toBeNull();
  expect(await candidateFiles("x", [], async () => Promise.reject(new Error("brak")))).toBeNull();
  expect(await candidateFiles("x", [], async () => ({ exitCode: 1, stdout: "", stderr: "" }))).toEqual([]);
});

function ids(command: string, dialect: "bash" | "powershell" = "bash"): string[] {
  return inspectCommand(command, dialect).hits.map((hit) => hit.id);
}

test("wzorce poleceń: edycja w miejscu", () => {
  expect(ids("sed -i 's/a/b/' src/a.ts src/b.ts")).toEqual(["sed-in-place"]);
  expect(inspectCommand("sed -i 's/a/b/' src/a.ts src/b.ts").targets).toEqual(["src/a.ts", "src/b.ts"]);
  expect(inspectCommand("sed -i.bak -e 's/a/b/' -e 's/c/d/' f.txt").targets).toEqual(["f.txt"]);
  expect(ids("sed --in-place=.bak s/a/b/ f")).toEqual(["sed-in-place"]);
  expect(ids("sed -n 's/a/b/p' plik.txt")).toEqual([]);
  expect(ids("perl -pi -e 's/a/b/' *.ts")).toEqual(["perl-in-place"]);
  expect(ids("ruby -i -pe 'gsub(/a/, \"b\")' f.rb")).toEqual(["ruby-in-place"]);
  expect(ids("gawk -i inplace '{print}' f")).toEqual(["awk-in-place"]);
  expect(ids("echo 'sed -i x plik'")).toEqual([]);
});

test("wzorce poleceń: usuwanie", () => {
  const recursive = inspectCommand('rm -rf "build dir" dist');
  expect(recursive.hits.map((hit) => hit.id)).toEqual(["rm-recursive"]);
  expect(recursive.targets).toEqual(["build dir", "dist"]);
  expect(recursive.mass).toBe(true);
  expect(inspectCommand("rm plik.txt")).toMatchObject({ mass: false, targets: ["plik.txt"] });
  expect(inspectCommand("rm *.log").mass).toBe(true);
  expect(ids("sudo rm -r /tmp/x && echo ok")).toEqual(["rm-recursive"]);
  expect(ids("find . -name '*.tmp' -delete")).toEqual(["find-delete"]);
  expect(ids("find . -type f -exec rm {} \\;")).toEqual(["find-exec"]);
  expect(ids("git ls-files | xargs rm")).toEqual(["xargs-remove"]);
  expect(ids("rsync -a --delete a/ b/")).toEqual(["rsync-delete"]);
  expect(ids("unlink a; shred b; rmdir c")).toEqual(["rm", "rm", "rm"]);
  expect(ids("bash -c 'rm -rf /tmp/x'")).toEqual(["rm-recursive"]);
  expect(ids("ssh host \"bash -c 'rm -rf x'\"")).toEqual(["rm-recursive"]);
  expect(ids("grep -r rm src")).toEqual([]);
  expect(ids("npm run format")).toEqual([]);
});

test("wzorce poleceń: nadpisanie i porzucenie zmian", () => {
  expect(inspectCommand("echo x > out.txt")).toMatchObject({ targets: ["out.txt"], mass: false });
  expect(ids("echo x > out.txt")).toEqual(["redirect-overwrite"]);
  expect(inspectCommand('cat a > "moj plik.txt"').targets).toEqual(["moj plik.txt"]);
  expect(ids("echo x >> out.txt")).toEqual([]);
  expect(ids("cmd > /dev/null 2>&1")).toEqual([]);
  expect(ids("cmd 2>/dev/null")).toEqual([]);
  expect(ids("cmd 2> err.log")).toEqual(["redirect-overwrite"]);
  expect(ids("cmd &> all.log")).toEqual(["redirect-overwrite"]);
  expect(ids('echo "a > b"')).toEqual([]);
  expect(ids("echo a\\>b")).toEqual([]);
  expect(ids("diff <(a) >(b)")).toEqual([]);
  expect(ids("echo x | tee out.txt")).toEqual(["tee-overwrite"]);
  expect(ids("echo x | tee -a out.txt")).toEqual([]);
  expect(ids("truncate -s 0 log.txt")).toEqual(["truncate"]);
  expect(inspectCommand("dd if=/dev/zero of=disk.img bs=1M").targets).toEqual(["disk.img"]);
  expect(ids("git checkout -- src")).toEqual(["git-discard"]);
  expect(ids("git checkout .")).toEqual(["git-discard"]);
  expect(ids("git reset --hard HEAD~1")).toEqual(["git-discard"]);
  expect(ids("git clean -fd")).toEqual(["git-discard"]);
  expect(ids("git restore src/a.ts")).toEqual(["git-discard"]);
  expect(ids("git stash drop")).toEqual(["git-discard"]);
  expect(ids("git checkout main")).toEqual([]);
  expect(ids("git status")).toEqual([]);
});

test("wzorce poleceń PowerShell", () => {
  expect(ids("Remove-Item -Recurse -Force .\\build", "powershell")).toEqual(["remove-item-recursive"]);
  expect(inspectCommand("Remove-Item a.txt, b.txt", "powershell").hits[0]).toMatchObject({ id: "remove-item", mass: true });
  expect(inspectCommand("del plik.txt", "powershell")).toMatchObject({ mass: false, targets: ["plik.txt"] });
  expect(inspectCommand("Remove-Item -Include *.log -Path logs", "powershell").targets).toEqual(["logs"]);
  expect(ids("Set-Content -Path a.txt -Value 'x'", "powershell")).toEqual(["set-content"]);
  expect(ids("(Get-Content a.txt) -replace 'a','b' | Set-Content a.txt", "powershell")).toEqual(["replace-pipeline", "set-content"]);
  expect(ids("Get-ChildItem *.ts | ForEach-Object { Set-Content $_ 'x' }", "powershell")).toEqual(["foreach-write", "set-content"]);
  expect(ids("[System.IO.File]::WriteAllText('a.txt', 'x')", "powershell")).toEqual(["io-file"]);
  expect(ids("Move-Item a.txt b.txt -Force", "powershell")).toEqual(["move-force"]);
  expect(ids("Get-Content a.txt > b.txt", "powershell")).toEqual(["redirect-overwrite"]);
  expect(ids("Write-Output `> x", "powershell")).toEqual([]);
  expect(ids("Get-ChildItem . | Select-Object Name", "powershell")).toEqual([]);
  expect(ids("git reset --hard", "powershell")).toEqual(["git-discard"]);
  expect(ids("sed -i s/a/b/ f", "powershell")).toEqual(["sed-in-place"]);
});

test("alarm polecenia i wykaz wzorców", () => {
  const alarm = commandAlarm(inspectCommand("sed -i 's/a/b/' *.ts && rm -rf build"));
  expect(alarm.startsWith(ALARM_MARK + ": POLECENIE ZMIENIA ALBO USUWA PLIKI POZA NARZĘDZIAMI EDYCJI !!!")).toBe(true);
  expect(alarm).toContain("  - edycja plików w miejscu (sed -i) [masowe]: sed -i 's/a/b/' *.ts");
  expect(alarm).toContain("  - usuwanie drzewa katalogów (rm -r) [masowe]: rm -rf build");
  expect(alarm).toContain("Cele: *.ts, build");
  expect(commandAlarm(inspectCommand("ls -la"))).toBe("");
  expect(commandAlarm(inspectCommand("git clean -f"))).not.toContain("Cele:");
  expect(inspectCommand('echo "niezamknięty').hits).toEqual([]);
  expect(new Set(DESTRUCTIVE_COMMAND_PATTERNS.map((pattern) => pattern.id)).size).toBe(DESTRUCTIVE_COMMAND_PATTERNS.length);
  for (const required of ["sed-in-place", "perl-in-place", "find-delete", "rm-recursive", "redirect-overwrite"]) expect(DESTRUCTIVE_COMMAND_PATTERNS.some((pattern) => pattern.id === required)).toBe(true);
});

test("zapis maskujący nazwę programu i kod wbudowany interpretera są wykrywane, a polecenia bez skutku dla plików nie", () => {
  expect(ids("/bin/rm -rf build")).toEqual(["rm-recursive"]);
  expect(ids("\\rm a.txt")).toEqual(["rm"]);
  expect(ids("r''m a.txt")).toEqual(["rm"]);
  expect(ids("busybox rm -rf build")).toEqual(["rm-recursive"]);
  expect(ids("/usr/bin/sed -i 's/a/b/' a.txt")).toEqual(["sed-in-place"]);
  expect(ids("echo x >| a.txt")).toEqual(["redirect-overwrite"]);
  expect(ids("git rm -r katalog")).toEqual(["git-remove"]);
  expect(ids("git rm --cached a.txt")).toEqual([]);
  expect(ids("python3 -c \"import shutil; shutil.rmtree('build')\"")).toEqual(["inline-delete"]);
  expect(ids("node -e \"require('fs').writeFileSync('a.txt', '')\"")).toEqual(["inline-write"]);
  expect(ids("python3 - <<EOF\nimport os\nos.remove('a.txt')\nEOF")).toEqual(["inline-delete"]);
  expect(ids("iex 'Remove-Item a.txt'", "powershell")).toContain("remove-item");
  expect(ids("Get-ChildItem *.log | Remove-Item", "powershell")).toEqual(["remove-item"]);
  for (const command of ["ls /bin/rm", "echo 'rm -rf build'", "python3 -c 'print(1)'", "git commit -m \"rm stary plik\"", "grep -rn unlink src", "cat a.txt | wc -l"]) expect(ids(command)).toEqual([]);
});
