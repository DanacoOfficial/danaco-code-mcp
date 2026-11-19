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

function createFixture(root: string, base = process.env["TMPDIR"] ?? tmpdir()): Fixture {
  const dir = mkdtempSync(join(base, "danaco-bench-"));
  const mcpSession = join(dir, "mcp-session");
  const nativeSession = join(dir, "native-session");
  mkdirSync(mcpSession);
  mkdirSync(nativeSession);
  const text = writeText(join(dir, "data", "text"));
  writeTree(join(dir, "data", "tree"));
  const values = { root, fixture: join(dir, "data"), text, tree: join(dir, "data", "tree"), repo: writeRepository(join(dir, "data", "repo")) };
  return { dir, mcpSession, nativeSession, values, cleanup: () => rmSync(dir, { recursive: true, force: true }) };
}

export { createFixture, TEXT_LINES, TREE_DIRECTORIES, TREE_FILES };
export type { Fixture };
