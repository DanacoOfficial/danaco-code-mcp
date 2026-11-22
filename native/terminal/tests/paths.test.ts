// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, expect, test } from "bun:test";
import { existsSync, mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { ToolError } from "../../core/index.ts";
import { WAITING_CHECKS, hintOf, pathCandidates, reviewCommand } from "../guard.ts";
import type { WaitingCheck } from "../guard.ts";
import { createBench } from "./helpers.ts";
import type { Bench } from "./helpers.ts";

let bench: Bench | null = null;

afterEach(async () => {
  await bench?.close();
  bench = null;
});

test("polecenie wymieniające ścieżkę chronioną jest odrzucane przed uruchomieniem", async () => {
  bench = createBench();
  writeFileSync(join(bench.workspace, ".env"), "KLUCZ=tajne\n");
  mkdirSync(join(bench.workspace, ".ssh"));
  writeFileSync(join(bench.workspace, ".ssh", "id_ed25519"), "klucz\n");
  const commands = [
    "cat /etc/danaco/secrets/klucz",
    "cat .env",
    "grep KLUCZ ./.env | head -1",
    "cat < .ssh/id_ed25519",
    "cp .ssh/id_ed25519 kopia.txt",
    "tar czf kopia.tgz --directory=.ssh .",
    "python3 -c \"print(open('/etc/shadow').read())\"",
    "echo \"$(cat /root/notatka)\"",
    "ls /etc/danaco/secrets/*",
    "X=$HOME/.ssh/id_rsa; cat \"$X\"",
    "head -c 10 " + join(bench.workspace, ".env"),
  ];
  for (const command of commands) {
    const event = await bench.bash(command);
    expect(event.text).toMatch(/^ERR protected_path: /);
  }
  expect(existsSync(join(bench.workspace, "kopia.txt"))).toBe(false);
  const powershell = await bench.run("PowerShell", { command: "Get-Content $env:HOME/.ssh/id_rsa" });
  expect(powershell.text).toMatch(/^ERR protected_path: /);
});

test("zwykłe ścieżki, adresy i szablony plików środowiska przechodzą strażnicę ścieżek", async () => {
  bench = createBench();
  writeFileSync(join(bench.workspace, ".env.example"), "TRYB=test\n");
  const event = await bench.bash("cat .env.example; echo https://example.com/.env /etc/hostname ./src/a.ts; ls /etc/hosts");
  expect(event.text).toMatch(/^OK \S+ 3L\nTRYB=test\nhttps:\/\/example\.com\/\.env \/etc\/hostname \.\/src\/a\.ts\n\/etc\/hosts$/);
});

test("katalog sesji terminala wskazujący katalog chroniony zatrzymuje kolejne polecenia do restartu", async () => {
  bench = createBench();
  const moved = await bench.bash("n=$(printf .ss); mkdir \"${n}h\"; cd \"${n}h\"");
  expect(moved.text).toMatch(/^OK \S+ cwd=.*\/\.ssh$/);
  expect((await bench.bash("pwd")).text).toMatch(/^ERR protected_path: /);
  const restarted = await bench.bash("pwd", { restart: true });
  expect(restarted.text).toMatch(new RegExp("^OK \\S+ 1L\\n" + bench.workspace + "$"));
});

test("wykaz napisów sprawdzanych jako ścieżki obejmuje przekierowania, wartości opcji i kod wbudowany", () => {
  const found = pathCandidates("VAR=/a/b tool --out=/c/d 2>/e/f <g.txt 'h i/j' && node -e \"require('/k/l')\" https://x.y/z");
  for (const expected of ["/a/b", "/c/d", "/e/f", "g.txt", "h i/j", "/k/l"]) expect(found).toContain(expected);
  expect(found.some((candidate) => candidate.includes("x.y"))).toBe(false);
});

test("przegląd polecenia dla innych programów odrzuca ścieżkę chronioną, gdy dostaje zakres", async () => {
  bench = createBench();
  const refuse = (): string => {
    throw new ToolError("protected_path", "Ścieżka chroniona.");
  };
  const paths = { check: refuse, isProtected: (path: unknown) => String(path).includes("/sekret") };
  const scope = { cwd: bench.workspace, env: {}, paths: paths as never };
  expect(reviewCommand("cat dane.txt", "bash", scope)).toBeNull();
  expect(reviewCommand("cat /etc/danaco/secrets/x")).toBeNull();
  expect(reviewCommand("cat /sekret/x", "bash", scope)).toBe("Ścieżka chroniona.");
  expect(reviewCommand("sleep 5", "bash", scope)).toContain("czekające");
});

test("kontrola dołączona do listy poleceń czekających dostaje polecenie, dialekt i dane analizatora", async () => {
  const seen: unknown[] = [];
  const check: WaitingCheck = (command, dialect, options) => {
    seen.push({ command, dialect, stdin: options.stdin, tmp: options.env?.["TMPDIR"] });
    if (command.includes("zabronione")) throw new ToolError("unresolved_program", "Polecenie odrzucone.");
  };
  WAITING_CHECKS.push(check);
  try {
    bench = createBench();
    expect((await bench.bash("echo dozwolone", { stdin: "x" })).text).toMatch(/^OK /);
    expect((await bench.bash("echo zabronione")).text).toBe("ERR unresolved_program: Polecenie odrzucone.");
    expect(seen[0]).toEqual({ command: "echo dozwolone", dialect: "bash", stdin: "x", tmp: bench.scratch });
  } finally {
    WAITING_CHECKS.splice(WAITING_CHECKS.indexOf(check), 1);
  }
});

test("skutek nieznany tej wersji programu dostaje wskazanie ogólne zamiast pustego tekstu", () => {
  expect(hintOf("delete")).toContain("Delete");
  expect(hintOf("move")).toBe("Zmianę plików wykonują Edit, Write i Delete; cofnięcie przez Undo.");
});
