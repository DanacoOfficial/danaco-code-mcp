// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { existsSync, readFileSync, statSync } from "node:fs";
import { dirname, isAbsolute, join, relative } from "node:path";
import { ToolError } from "../core/index.ts";
import type { EnvSource, SpawnRequest, ToolContext } from "../core/index.ts";
import { isSensitive } from "./policy.ts";
import { readGitSettings } from "./settings.ts";
import type { GitSettings } from "./settings.ts";

/** Tryb wywołania: odczyt (bez haków, filtrów i blokad), zapis (pełna konfiguracja repozytorium), operacja wewnętrzna (zapis bez haków i filtrów). */
type Mode = "read" | "write" | "plumbing";

interface RunOptions {
  mode?: Mode;
  allowFailure?: boolean;
  stdin?: string;
  env?: EnvSource;
  timeoutMs?: number;
}

interface Completed {
  code: number;
  stdout: string;
  stderr: string;
}

const REVISION = /^[A-Za-z0-9_./~^@{}+,-]+$/;
const BASE_CONFIG = ["core.quotepath=off", "color.ui=never", "core.fsmonitor=false"];
const SAFE_CONFIG = ["core.hooksPath=/dev/null", "core.untrackedCache=false"];
const BASE_ENV: EnvSource = { LC_ALL: "C.UTF-8", GIT_TERMINAL_PROMPT: "0", GIT_EDITOR: "true", GIT_PAGER: "cat" };
const READ_ENV: EnvSource = { GIT_OPTIONAL_LOCKS: "0", GIT_CONFIG_NOSYSTEM: "1", GIT_ATTR_NOSYSTEM: "1" };
const DIFF_FLAGS = ["--no-color", "--no-ext-diff", "--no-textconv"];
const ERROR_MAX_CHARS = 400;
const OPERATIONS: ReadonlyArray<readonly [string, string]> = [
  ["rebase-merge", "rebase"],
  ["rebase-apply", "rebase"],
  ["MERGE_HEAD", "merge"],
  ["CHERRY_PICK_HEAD", "cherry-pick"],
  ["REVERT_HEAD", "revert"],
  ["BISECT_LOG", "bisect"],
];

function isDirectory(path: string): boolean {
  return existsSync(path) && statSync(path).isDirectory();
}

const FILTER_LISTING = ["config", "--name-only", "--get-regexp", "^filter\\."];

/** Zamienia wykaz kluczy `filter.*` na ustawienia zerujące sterowniki filtrów. */
function filterEntries(listing: string): string[] {
  const names: string[] = [];
  for (const line of listing.split("\n")) {
    const driver = /^filter\.(.+)\.[a-z]+$/.exec(line.trim())?.[1];
    if (driver === undefined) continue;
    for (const variable of ["clean", "smudge", "process", "required"]) {
      const entry = "filter." + driver + "." + variable + "=" + (variable === "required" ? "false" : "");
      if (!names.includes(entry)) names.push(entry);
    }
  }
  return names;
}

/** Warstwa wywołań git przez `context.spawn`: bez powłoki, z limitem czasu i konfiguracją wyłączającą wykonywanie kodu z repozytorium przy odczycie. */
class Git {
  readonly context: ToolContext;
  readonly settings: GitSettings;
  readonly #filters = new Map<string, string[]>();
  readonly #directories = new Map<string, string>();

  constructor(context: ToolContext) {
    this.context = context;
    this.settings = readGitSettings(context.env);
  }

  async #spawn(root: string, config: string[], args: string[], options: RunOptions): Promise<Completed> {
    const mode = options.mode ?? "read";
    const request: SpawnRequest = {
      argv: ["git", ...config.flatMap((item) => ["-c", item]), ...args],
      cwd: root,
      env: { ...BASE_ENV, ...(mode === "read" ? READ_ENV : {}), ...options.env },
      timeoutMs: options.timeoutMs ?? this.settings.timeoutMs,
      captureChars: this.settings.captureChars,
    };
    if (options.stdin !== undefined) request.stdin = options.stdin;
    const outcome = await this.context.spawn(request);
    if (outcome.timedOut) throw new ToolError("timeout", "Polecenie git przekroczyło limit " + String(Math.round((request.timeoutMs ?? 0) / 1000)) + " s.");
    if (outcome.stopped) throw new ToolError("stopped", "Zadanie zatrzymane przed zakończeniem polecenia git.");
    const stdout = outcome.stdoutChars > outcome.stdout.length ? readFileSync(outcome.stdoutPath, "utf8") : outcome.stdout;
    return { code: outcome.exitCode ?? -1, stdout, stderr: outcome.stderr };
  }

  /** Ustawienia zerujące sterowniki filtrów z konfiguracji repozytorium, aby odczyt nie uruchamiał obcych programów. */
  async #filterOverrides(root: string): Promise<string[]> {
    const known = this.#filters.get(root);
    if (known !== undefined) return known;
    const names = filterEntries((await this.#spawn(root, [...BASE_CONFIG, ...SAFE_CONFIG], FILTER_LISTING, {})).stdout);
    this.#filters.set(root, names);
    return names;
  }

  async exec(root: string, args: string[], options: RunOptions = {}): Promise<Completed> {
    const safe = (options.mode ?? "read") !== "write";
    const config = safe ? [...BASE_CONFIG, ...SAFE_CONFIG, ...(await this.#filterOverrides(root))] : BASE_CONFIG;
    return this.#spawn(root, config, args, options);
  }

  /** Wykonuje `git <args>` i zwraca stdout; kod różny od zera bez `allowFailure` jest błędem `git_failed`. */
  async run(root: string, args: string[], options: RunOptions = {}): Promise<string> {
    const done = await this.exec(root, args, options);
    if (done.code !== 0 && options.allowFailure !== true) {
      const message = (done.stderr.trim() || done.stdout.trim() || "git zakończył się kodem " + String(done.code)).slice(0, ERROR_MAX_CHARS);
      throw new ToolError("git_failed", message);
    }
    return done.stdout;
  }

  /** Katalog główny repozytorium zawierającego wskazaną ścieżkę; ścieżki chronione odrzuca strażnica. */
  async resolve(repo: unknown, op = "read"): Promise<string> {
    const cwd = this.context.cwd;
    const real = this.context.guard.check(op, typeof repo === "string" && repo !== "" ? repo : cwd, cwd);
    const directory = isDirectory(real) ? real : dirname(real);
    if (!isDirectory(directory)) throw new ToolError("not_found", "Katalog nie istnieje: " + directory + ".");
    const [located, listing] = await Promise.all([
      this.#spawn(directory, [...BASE_CONFIG, ...SAFE_CONFIG], ["rev-parse", "--show-toplevel", "--absolute-git-dir"], {}),
      this.#spawn(directory, [...BASE_CONFIG, ...SAFE_CONFIG], FILTER_LISTING, {}),
    ]);
    const [top = "", gitDirectory = ""] = located.stdout.split("\n");
    if (located.code !== 0 || top === "") throw new ToolError("not_found", "Brak repozytorium git w: " + directory + ".", "Wskaż w polu repo katalog repozytorium.");
    const root = this.context.guard.check(op, top, cwd);
    this.#directories.set(root, gitDirectory);
    this.#filters.set(root, filterEntries(listing.stdout));
    return root;
  }

  async gitDirectory(root: string): Promise<string> {
    const known = this.#directories.get(root);
    if (known !== undefined && known !== "") return known;
    const found = (await this.run(root, ["rev-parse", "--absolute-git-dir"])).trim();
    this.#directories.set(root, found);
    return found;
  }

  /** Ścieżki względem korzenia repozytorium po kontroli strażnicy; ścieżka spoza repozytorium jest odrzucana. */
  relativePaths(root: string, paths: readonly string[], op = "read"): string[] {
    return paths.map((item) => {
      const real = this.context.guard.check(op, item, root);
      const inside = relative(root, real);
      if (inside.startsWith("..") || isAbsolute(inside)) throw new ToolError("invalid_argument", "Ścieżka leży poza repozytorium: " + item + ".");
      return inside === "" ? "." : inside;
    });
  }

  /** Wzorce pathspec traktowane dosłownie względem korzenia repozytorium. */
  specs(paths: readonly string[]): string[] {
    return paths.map((path) => (path === "." ? ":(top)" : ":(top,literal)" + path));
  }

  excludeSpecs(paths: readonly string[]): string[] {
    return paths.map((path) => ":(exclude,top,literal)" + path);
  }

  /** Czy plik jest ukryty polityką: ścieżka chroniona strażnicą albo plik z poświadczeniami. */
  isHidden(root: string, path: string): boolean {
    return isSensitive(path) || this.context.guard.isProtected(join(root, path), root);
  }

  revision(value: string, field = "rev"): string {
    const name = value.trim();
    if (name === "" || name.startsWith("-") || !REVISION.test(name)) throw new ToolError("invalid_argument", "Pole " + field + " zawiera niedozwoloną rewizję: " + JSON.stringify(value) + ".");
    return name;
  }

  /** Pełny skrót rewizji; obiekt inny niż rewizja i nazwa nieznana są odrzucane. */
  async commitOf(root: string, value: string, field = "rev"): Promise<string> {
    const name = this.revision(value, field);
    const resolved = (await this.run(root, ["rev-parse", "--verify", "--quiet", "--end-of-options", name + "^{commit}"], { allowFailure: true })).trim();
    if (resolved === "") throw new ToolError("invalid_argument", "Pole " + field + " nie wskazuje rewizji: " + JSON.stringify(value) + ".");
    return resolved;
  }

  async branchName(root: string, value: string, field = "name"): Promise<string> {
    const name = value.trim();
    if (name === "" || name.startsWith("-")) throw new ToolError("invalid_argument", "Pole " + field + " zawiera niedozwoloną nazwę gałęzi: " + JSON.stringify(value) + ".");
    const checked = await this.exec(root, ["check-ref-format", "--branch", name]);
    if (checked.code !== 0) throw new ToolError("invalid_argument", "Pole " + field + " zawiera niedozwoloną nazwę gałęzi: " + JSON.stringify(value) + ".");
    return name;
  }

  /** Nazwa gałęzi bieżącej albo pusty napis przy odłączonym HEAD. */
  async headBranch(root: string): Promise<string> {
    return (await this.run(root, ["symbolic-ref", "--quiet", "--short", "HEAD"], { allowFailure: true })).trim();
  }

  /** Skrót rewizji HEAD albo pusty napis w repozytorium bez rewizji. */
  async head(root: string): Promise<string> {
    return (await this.run(root, ["rev-parse", "--verify", "--quiet", "HEAD"], { allowFailure: true })).trim();
  }

  /** Nazwa operacji w toku (rebase, merge, cherry-pick, revert, bisect) albo pusty napis. */
  async operation(root: string): Promise<string> {
    const directory = await this.gitDirectory(root);
    return OPERATIONS.find(([marker]) => existsSync(join(directory, marker)))?.[1] ?? "";
  }
}

export { Git, DIFF_FLAGS, REVISION };
export type { Mode, RunOptions, Completed };
