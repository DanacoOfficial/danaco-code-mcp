// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { existsSync, lstatSync, readdirSync } from "node:fs";
import type { Dirent } from "node:fs";
import { dirname, isAbsolute, join, resolve, sep } from "node:path";
import type { ToolContext } from "../core/index.ts";

type EntryType = "f" | "d" | "l";

/** Wpis drzewa przed odczytem metadanych: ścieżka względna wobec korzenia i typ. */
interface Candidate {
  rel: string;
  type: EntryType;
}

/** Wpis z metadanymi `lstat`. */
interface Entry extends Candidate {
  path: string;
  size: number;
  mtimeMs: number;
  mode: number;
}

interface ListOptions {
  root: string;
  includeHidden: boolean;
  /** Największa głębokość podkatalogów; 0 oznacza brak limitu. */
  maxDepth: number;
  blockedNames: ReadonlySet<string>;
  excluded: (rel: string) => boolean;
  maxEntries: number;
}

interface Listing {
  candidates: Candidate[];
  scanned: number;
  truncated: boolean;
  /** Źródło wykazu: przejście drzewa albo indeks repozytorium git. */
  source: "walk" | "git";
}

const EXCLUDE_PRESETS: Readonly<Record<string, readonly string[]>> = {
  vcs: [".git", ".hg", ".svn", ".jj"],
  deps: ["node_modules", ".venv", "venv", "vendor", "bower_components", ".tox", "site-packages"],
  build: ["dist", "build", "target", "out", ".next", ".nuxt", ".output", "coverage"],
  cache: ["__pycache__", ".cache", ".mypy_cache", ".pytest_cache", ".ruff_cache", ".gradle", ".turbo", ".parcel-cache"],
};
const GLOB_CHARS = /[*?[\]{}]/;
const YIELD_EVERY = 4000;
const PROGRESS_EVERY = 20_000;
const GIT_CAPTURE_CHARS = 64_000_000;

/** Rozdziela wzorzec na katalog stały i część z symbolami wieloznacznymi; wzorzec bezwzględny wyznacza własny korzeń. */
function splitPattern(pattern: string, base: string): { root: string; pattern: string } {
  const parts = pattern.split("/");
  const fixed: string[] = [];
  while (parts.length > 1 && !GLOB_CHARS.test(parts[0] ?? "")) fixed.push(parts.shift() ?? "");
  const prefix = fixed.join("/");
  if (isAbsolute(pattern)) return { root: resolve(prefix === "" ? "/" : prefix), pattern: parts.join("/") };
  return { root: prefix === "" ? base : resolve(base, prefix), pattern: parts.join("/") };
}

function hasHiddenSegment(pattern: string): boolean {
  return pattern.split("/").some((part) => part.startsWith(".") && part !== "." && part !== "..");
}

/** Buduje test wykluczeń w składni zbliżonej do gitignore: nazwa bez ukośnika dotyczy dowolnego członu ścieżki. */
function excludeTest(patterns: readonly string[]): (rel: string) => boolean {
  const names: Bun.Glob[] = [];
  const paths: Bun.Glob[] = [];
  for (const raw of patterns) {
    const pattern = raw.replace(/^\//, "").replace(/\/$/, "");
    if (pattern === "") continue;
    if (pattern.includes("/")) paths.push(new Bun.Glob(pattern), new Bun.Glob(pattern + "/**"));
    else names.push(new Bun.Glob(pattern));
  }
  if (names.length === 0 && paths.length === 0) return () => false;
  return (rel) => paths.some((glob) => glob.match(rel)) || rel.split("/").some((part) => names.some((glob) => glob.match(part)));
}

function blockedNames(presets: readonly string[]): Set<string> {
  return new Set(presets.flatMap((preset) => EXCLUDE_PRESETS[preset] ?? []));
}

function typeOf(entry: Dirent): EntryType | null {
  if (entry.isSymbolicLink()) return "l";
  if (entry.isDirectory()) return "d";
  return entry.isFile() ? "f" : null;
}

function readDirectory(path: string): Dirent[] {
  try {
    return readdirSync(path, { withFileTypes: true });
  } catch {
    return [];
  }
}

function pause(): Promise<void> {
  return new Promise((done) => setImmediate(done));
}

/** Przechodzi drzewo katalogów bez wchodzenia w dowiązania; kończy po limicie wpisów Operatora albo sygnale zatrzymania. */
async function listTree(context: ToolContext, options: ListOptions): Promise<Listing> {
  const candidates: Candidate[] = [];
  const stack: Array<{ rel: string; depth: number }> = [{ rel: "", depth: 0 }];
  let scanned = 0;
  let truncated = false;
  let nextPause = YIELD_EVERY;
  let nextProgress = PROGRESS_EVERY;
  while (stack.length > 0 && !truncated) {
    const directory = stack.pop() as { rel: string; depth: number };
    for (const entry of readDirectory(join(options.root, directory.rel))) {
      const type = typeOf(entry);
      const rel = directory.rel === "" ? entry.name : directory.rel + "/" + entry.name;
      if (type === null || (!options.includeHidden && entry.name.startsWith(".")) || (type === "d" && options.blockedNames.has(entry.name)) || options.excluded(rel)) continue;
      scanned += 1;
      candidates.push({ rel, type });
      if (type === "d" && (options.maxDepth === 0 || directory.depth < options.maxDepth)) stack.push({ rel, depth: directory.depth + 1 });
      if (scanned >= options.maxEntries) {
        truncated = true;
        break;
      }
    }
    if (scanned >= nextProgress) {
      nextProgress = scanned + PROGRESS_EVERY;
      context.emit("przejrzano wpisów: " + String(scanned));
    }
    if (scanned < nextPause) continue;
    nextPause = scanned + YIELD_EVERY;
    await pause();
    if (context.signal.aborted) truncated = true;
  }
  return { candidates, scanned, truncated, source: "walk" };
}

/** Katalog główny repozytorium git obejmującego ścieżkę albo `null`. */
function gitRoot(path: string): string | null {
  let current = path;
  for (;;) {
    if (existsSync(join(current, ".git"))) return current;
    const parent = dirname(current);
    if (parent === current) return null;
    current = parent;
  }
}

function keptByNames(rel: string, options: ListOptions): boolean {
  const parts = rel.split("/");
  if (options.maxDepth > 0 && parts.length - 1 > options.maxDepth) return false;
  if (!options.includeHidden && parts.some((part) => part.startsWith("."))) return false;
  return !parts.slice(0, -1).some((part) => options.blockedNames.has(part)) && !options.excluded(rel);
}

/** Wykaz plików z indeksu git (śledzone i nieśledzone nieignorowane); `null`, gdy polecenie git zawiodło. */
async function listGit(context: ToolContext, options: ListOptions, timeoutMs: number): Promise<Listing | null> {
  const outcome = await context.spawn({ argv: ["git", "-C", options.root, "ls-files", "-co", "--exclude-standard", "-z"], timeoutMs, captureChars: GIT_CAPTURE_CHARS });
  if (outcome.exitCode !== 0 || outcome.stdoutChars > GIT_CAPTURE_CHARS) return null;
  const candidates: Candidate[] = [];
  let scanned = 0;
  for (const rel of outcome.stdout.split("\0")) {
    if (rel === "" || !keptByNames(rel, options)) continue;
    scanned += 1;
    candidates.push({ rel, type: "f" });
    if (scanned >= options.maxEntries) return { candidates, scanned, truncated: true, source: "git" };
  }
  return { candidates, scanned, truncated: false, source: "git" };
}

/** Metadane wpisu bez podążania za dowiązaniem; wpis usunięty w trakcie pracy daje `null`. */
function describe(root: string, candidate: Candidate): Entry | null {
  const path = candidate.rel === "" ? root : root + sep + candidate.rel.split("/").join(sep);
  try {
    const stats = lstatSync(path);
    const type: EntryType = stats.isSymbolicLink() ? "l" : stats.isDirectory() ? "d" : "f";
    return { rel: candidate.rel, type, path, size: stats.size, mtimeMs: stats.mtimeMs, mode: stats.mode };
  } catch {
    return null;
  }
}

/** Ocena trafności ścieżki względem zapytania: nazwa pliku waży więcej niż katalogi, zgodność ciągła więcej niż rozproszona. */
function fuzzyScore(query: string, rel: string): number {
  const needle = query.toLowerCase();
  const path = rel.toLowerCase();
  const name = path.slice(path.lastIndexOf("/") + 1);
  if (needle === "") return 0;
  if (name === needle || name.replace(/\.[^.]*$/, "") === needle) return 1000;
  if (name.startsWith(needle)) return 800;
  const inName = name.indexOf(needle);
  if (inName >= 0) return 600 - Math.min(100, inName);
  if (path.includes(needle)) return 400;
  return subsequenceScore(needle, name, 200) || subsequenceScore(needle, path, 60);
}

function subsequenceScore(needle: string, text: string, base: number): number {
  let position = -1;
  let gaps = 0;
  for (const char of needle) {
    const found = text.indexOf(char, position + 1);
    if (found < 0) return 0;
    if (position >= 0) gaps += found - position - 1;
    position = found;
  }
  return Math.max(1, base - Math.min(base - 1, gaps * 4));
}

export { EXCLUDE_PRESETS, GLOB_CHARS, splitPattern, hasHiddenSegment, excludeTest, blockedNames, listTree, listGit, gitRoot, describe, fuzzyScore };
export type { EntryType, Candidate, Entry, ListOptions, Listing };
