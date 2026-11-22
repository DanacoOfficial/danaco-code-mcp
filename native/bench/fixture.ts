// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { spawnSync } from "node:child_process";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const TEXT_LINES = 400;
const TREE_DIRECTORIES = 10;
const TREE_FILES = 20;
const SIDES = ["mcp", "native"];
const EDIT_FILES = 24;
const GIT_IDENTITY = ["-c", "user.name=Danaco Bench", "-c", "user.email=bench@danaco.invalid", "-c", "commit.gpgsign=false"];

/** Dane próbne pomiaru: katalog roboczy, sesje obu stron i wartości symboli zastępczych scenariuszy. */
interface Fixture {
  dir: string;
  mcpSession: string;
  nativeSession: string;
  values: Record<string, string | null>;
  cleanup(): void;
}

function writeText(dir: string): string {
  mkdirSync(dir, { recursive: true });
  const lines = Array.from({ length: TEXT_LINES }, (_unused, index) => "wiersz " + String(index + 1) + ": pomiar odczytu pliku tekstowego o stałej treści");
  const path = join(dir, "sample.txt");
  writeFileSync(path, lines.join("\n") + "\n");
  return path;
}

function writeTree(dir: string): void {
  for (let folder = 0; folder < TREE_DIRECTORIES; folder += 1) {
    const target = join(dir, "module-" + String(folder).padStart(2, "0"));
    mkdirSync(target, { recursive: true });
    for (let file = 0; file < TREE_FILES; file += 1) {
      const marker = file % 5 === 0 ? "  return benchNeedle(" + String(folder * 100 + file) + ");\n" : "  return " + String(file) + ";\n";
      writeFileSync(join(target, "unit-" + String(file).padStart(2, "0") + ".ts"), "export function unit" + String(file) + "(): number {\n" + marker + "}\n");
    }
  }
}

function git(repo: string, args: string[]): boolean {
  const outcome = spawnSync("git", [...GIT_IDENTITY, ...args], { cwd: repo, encoding: "utf8", env: { ...process.env, LC_ALL: "C", GIT_TERMINAL_PROMPT: "0" } });
  return outcome.status === 0;
}

/** Tworzy repozytorium z jedną rewizją, plikiem zmienionym i plikiem nieśledzonym; null, gdy git jest niedostępny. */
function writeRepository(repo: string): string | null {
  mkdirSync(repo, { recursive: true });
  for (const name of ["alpha.txt", "beta.txt", "gamma.txt"]) writeFileSync(join(repo, name), name + "\n");
  const created = git(repo, ["init", "--quiet", "--initial-branch=bench"]) && git(repo, ["add", "."]) && git(repo, ["commit", "--quiet", "-m", "chore: stan wyjściowy"]);
  if (!created) return null;
  writeFileSync(join(repo, "beta.txt"), "beta.txt\nzmiana\n");
  writeFileSync(join(repo, "delta.txt"), "nowy plik\n");
  return repo;
}

function notebook(): string {
  const cells = ["import math", "value = math.sqrt(16)", "print(value)"].map((source, index) => ({ cell_type: "code", id: "cell-" + String(index), metadata: {}, execution_count: null, outputs: [], source: [source] }));
  return JSON.stringify({ cells, metadata: { kernelspec: { name: "python3", display_name: "Python 3", language: "python" } }, nbformat: 4, nbformat_minor: 5 }, null, 1) + "\n";
}

/** Pliki zmieniane w scenariuszach zapisu: osobny plik kodu i notatnik na każdą stronę i każdy numer pomiaru. */
function writeEditable(dir: string): void {
  const code = "export function benchTarget(input: number): number {\n  const factor = 2;\n  return input * factor;\n}\n\nexport function benchOther(): string {\n  return \"other\";\n}\n";
  for (const side of SIDES) {
    mkdirSync(join(dir, side), { recursive: true });
    for (let index = 0; index < EDIT_FILES; index += 1) {
      for (const series of ["f", "g"]) writeFileSync(join(dir, side, series + "-" + String(index) + ".ts"), code);
      writeFileSync(join(dir, side, "nb-" + String(index) + ".ipynb"), notebook());
    }
  }
}

function writePython(dir: string): string {
  mkdirSync(dir, { recursive: true });
  const path = join(dir, "sample.py");
  writeFileSync(path, "def bench_add(left: int, right: int) -> int:\n    return left + right\n\n\nclass BenchBox:\n    def total(self) -> int:\n        return bench_add(1, 2)\n");
  return path;
}

/** Dane scenariuszy maszyn: plik instalacyjny, katalog projektu sandboxa i katalogi wyników obu stron. */
function writeMachineData(dir: string): void {
  for (const side of SIDES) mkdirSync(join(dir, side), { recursive: true });
  mkdirSync(join(dir, "project"));
  writeFileSync(join(dir, "project", "scene.txt"), "projekt próbny pomiaru\n");
  writeFileSync(join(dir, "app.apk"), "plik instalacyjny próbny pomiaru\n");
}

function createFixture(root: string, base = process.env["TMPDIR"] ?? tmpdir()): Fixture {
  const dir = mkdtempSync(join(base, "danaco-bench-"));
  const mcpSession = join(dir, "mcp-session");
  const nativeSession = join(dir, "native-session");
  mkdirSync(mcpSession);
  mkdirSync(nativeSession);
  const text = writeText(join(dir, "data", "text"));
  writeTree(join(dir, "data", "tree"));
  writeEditable(join(dir, "data", "edit"));
  writeMachineData(join(dir, "data", "vm"));
  for (const side of SIDES) writeRepository(join(dir, "data", "repo-" + side));
  const values = { root, fixture: join(dir, "data"), text, tree: join(dir, "data", "tree"), repo: writeRepository(join(dir, "data", "repo")), py: writePython(join(dir, "data", "python")), notebook: join(dir, "data", "edit", "mcp", "nb-" + String(EDIT_FILES - 1) + ".ipynb") };
  return { dir, mcpSession, nativeSession, values, cleanup: () => rmSync(dir, { recursive: true, force: true }) };
}

export { createFixture, TEXT_LINES, TREE_DIRECTORIES, TREE_FILES, EDIT_FILES };
export type { Fixture };
