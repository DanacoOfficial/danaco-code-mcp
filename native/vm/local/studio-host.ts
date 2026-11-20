// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { createHash, randomUUID } from "node:crypto";
import { closeSync, constants, existsSync, fstatSync, mkdirSync, openSync, readdirSync, readFileSync, readSync, renameSync, writeSync } from "node:fs";
import { join } from "node:path";
import type { SpawnOutcome } from "../../core/index.ts";
import type { LocalContext } from "./stack.ts";
import type { StudioSettings } from "./studio-settings.ts";
import { words } from "./studio-settings.ts";

/** Błąd operacji studia opisany dla agenta; `execute` zamienia go na wynik z kodem `ERROR_CODE`. */
class StudioError extends Error {}

/** Przekroczenie limitu czasu operacji; wynik ma `timedOut: true` i kod `TIMEOUT_CODE`. */
class StudioTimeout extends Error {}

/** Jedno wykonanie operacji: kontekst stosu, ustawienia gałęzi, katalog stanu studia i termin całej operacji. */
interface StudioRun {
  local: LocalContext;
  settings: StudioSettings;
  root: string;
  stateKey: string;
  deadline: number;
  warnings: string[];
  user: string[] | null;
}

interface RunOptions {
  stdin?: string;
  timeoutS?: number;
  onLine?: (stream: "stdout" | "stderr", line: string) => void;
}

const TAIL_CHARS = 400;

function shortHash(text: string, length: number): string {
  return createHash("sha256").update(text).digest("hex").slice(0, length);
}

/** Fragment nazwy kontenera: małe litery, cyfry i łączniki. */
function slug(text: string, length: number): string {
  return text.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, length) || "x";
}

function openRun(local: LocalContext, settings: StudioSettings): StudioRun {
  const root = join(local.stateDir, "design-studio");
  const deadline = local.call.context.clock.monotonicNow() + local.call.request.timeoutS * 1000;
  return { local, settings, root, stateKey: shortHash(root, 12), deadline, warnings: [], user: null };
}

function remainingMs(run: StudioRun): number {
  return run.deadline - run.local.call.context.clock.monotonicNow();
}

function tail(text: string): string {
  const flat = text.trim();
  return flat.length <= TAIL_CHARS ? flat : "…" + flat.slice(-TAIL_CHARS);
}

function outcomeText(outcome: SpawnOutcome): string {
  return tail(outcome.stderr.trim() === "" ? outcome.stdout : outcome.stderr);
}

/** Polecenie środowiska kontenerów z limitem czasu: krótszy z limitu polecenia i czasu pozostałego operacji. */
async function runtime(run: StudioRun, args: readonly string[], options: RunOptions = {}): Promise<SpawnOutcome> {
  const left = remainingMs(run);
  if (left <= 0) throw new StudioTimeout("przekroczony limit czasu operacji (" + run.local.call.request.timeoutS + " s)");
  const limit = Math.min(left, (options.timeoutS ?? run.settings.RUNTIME_TIMEOUT_S) * 1000);
  const outcome = await run.local.runtime.run(args, {
    timeoutMs: limit,
    signal: run.local.call.context.signal,
    ...(options.stdin === undefined ? {} : { stdin: options.stdin }),
    ...(options.onLine === undefined ? {} : { onLine: options.onLine }),
  });
  if (outcome.timedOut && limit >= left) throw new StudioTimeout("przekroczony limit czasu operacji (" + run.local.call.request.timeoutS + " s): " + args[0]);
  return outcome;
}

/** Polecenie, którego niepowodzenie przerywa operację komunikatem `what: przyczyna`. */
async function checked(run: StudioRun, args: readonly string[], what: string, options: RunOptions = {}): Promise<SpawnOutcome> {
  const outcome = await runtime(run, args, options);
  if (outcome.timedOut) throw new StudioError(what + ": przekroczony czas polecenia " + run.local.runtime.kind);
  if (outcome.exitCode !== 0) throw new StudioError(what + ": " + (outcomeText(outcome) || "kod " + String(outcome.exitCode)));
  return outcome;
}

/**
 * Użytkownik procesów kontenera: z `USER` albo uid:gid procesu Code CLI; Podman bez uprawnień administratora dostaje
 * `--userns`, a Docker w trybie bez uprawnień administratora pracuje jako root kontenera (to samo konto i grupa plików na hoście).
 */
async function userArguments(run: StudioRun): Promise<string[]> {
  if (run.user !== null) return run.user;
  const uid = process.getuid?.() ?? 0;
  const gid = process.getgid?.() ?? 0;
  let user = run.settings.USER.trim() === "" ? uid + ":" + gid : run.settings.USER.trim();
  const extra: string[] = [];
  if (run.local.runtime.kind === "podman" && uid !== 0 && words(run.settings.PODMAN_USERNS).length > 0) extra.push("--userns=" + run.settings.PODMAN_USERNS.trim());
  if (run.local.runtime.kind === "docker" && run.settings.USER.trim() === "") {
    const info = await runtime(run, ["info", "--format", "{{json .SecurityOptions}}"]);
    if (info.exitCode === 0 && info.stdout.includes("rootless")) user = "0:0";
  }
  run.user = ["--user", user, ...extra];
  return run.user;
}

function readJson<T>(path: string): T | undefined {
  try {
    return JSON.parse(readFileSync(path, "utf8")) as T;
  } catch {
    return undefined;
  }
}

/** Zapis atomowy pliku hosta (plik tymczasowy i zmiana nazwy). */
function writeText(path: string, text: string, mode = 0o600): void {
  const temporary = path + ".tmp-" + randomUUID();
  const descriptor = openSync(temporary, "wx", mode);
  try {
    writeSync(descriptor, text);
  } finally {
    closeSync(descriptor);
  }
  renameSync(temporary, path);
}

function writeJson(path: string, value: unknown, mode = 0o600): void {
  writeText(path, JSON.stringify(value, null, 1), mode);
}

/** Nowy plik o losowej nazwie w katalogu wymiany; flaga `wx` odrzuca dowiązanie podstawione przez kontener. */
function writeExchange(directory: string, extension: string, data: Uint8Array): string {
  const name = randomUUID() + extension;
  const descriptor = openSync(join(directory, name), "wx", 0o640);
  try {
    let offset = 0;
    while (offset < data.byteLength) offset += writeSync(descriptor, data, offset);
  } finally {
    closeSync(descriptor);
  }
  return name;
}

/**
 * Odczyt pliku zapisanego przez kontener: bez podążania za dowiązaniem, bez blokady na potoku, wyłącznie zwykły plik
 * i najwyżej `maxBytes` bajtów, także gdy kontener dopisuje do pliku w trakcie odczytu.
 */
function readExchange(path: string, maxBytes: number): Uint8Array {
  let descriptor: number;
  try {
    descriptor = openSync(path, constants.O_RDONLY | constants.O_NOFOLLOW | constants.O_NONBLOCK);
  } catch (error) {
    throw new StudioError("plik wymiany niedostępny: " + (error instanceof Error ? error.message : String(error)));
  }
  try {
    const stat = fstatSync(descriptor);
    if (!stat.isFile()) throw new StudioError("plik wymiany nie jest zwykłym plikiem");
    if (stat.size > maxBytes) throw new StudioError("plik wymiany przekracza limit " + Math.floor(maxBytes / 1048576) + " MB");
    const buffer = new Uint8Array(stat.size + 1);
    let filled = 0;
    while (filled < buffer.byteLength) {
      const read = readSync(descriptor, buffer, filled, buffer.byteLength - filled, null);
      if (read === 0) break;
      filled += read;
    }
    if (filled > stat.size) throw new StudioError("plik wymiany zmienił rozmiar w trakcie odczytu");
    return buffer.subarray(0, filled);
  } finally {
    closeSync(descriptor);
  }
}

function ensureDirectory(path: string, mode = 0o700): string {
  mkdirSync(path, { recursive: true, mode });
  return path;
}

/** Kosz katalogu stanu studia; wpisy usuwa kontener porządkowy, bo pliki mogą należeć do użytkownika kontenera. */
function trashDirectory(run: StudioRun): string {
  return ensureDirectory(join(run.root, "trash"));
}

/** Przenosi katalog do kosza stanu (zmiana nazwy) i opróżnia kosz kontenerem porządkowym. */
async function discard(run: StudioRun, path: string, image: string): Promise<void> {
  if (existsSync(path)) renameSync(path, join(trashDirectory(run), randomUUID()));
  await purgeTrash(run, image);
}

async function purgeTrash(run: StudioRun, image: string): Promise<void> {
  const trash = trashDirectory(run);
  const entries = readdirSync(trash);
  if (entries.length === 0) return;
  const present = await runtime(run, ["image", "inspect", "--format", "{{.Id}}", image]);
  if (present.exitCode !== 0) return;
  const target = run.settings.EXCHANGE_DIR;
  const args = ["run", "--rm", "--network", "none", ...(await userArguments(run)), "--mount", mountSpec(trash, target, false), image, "rm", "-rf", "--", ...entries.map((name) => target + "/" + name)];
  const outcome = await runtime(run, args);
  if (outcome.exitCode !== 0) run.warnings.push("porządkowanie kosza stanu studia nie powiodło się: " + outcomeText(outcome));
}

/** Zapis `--mount` wiązania katalogu; przecinek w ścieżce rozbiłby zapis, więc jest odrzucany. */
function mountSpec(source: string, target: string, readOnly: boolean): string {
  if (/[,\n]/.test(source) || /[,\n]/.test(target)) throw new StudioError("ścieżka z przecinkiem albo znakiem nowego wiersza nie może być montowana: " + source);
  return "type=bind,source=" + source + ",target=" + target + (readOnly ? ",readonly" : "");
}

/** Wypełnia wzorzec `{nazwa}` wartościami; nieznane pola zostają puste. */
function fill(template: string, values: Record<string, string | number>): string {
  return template.replace(/\{([a-z]+)\}/g, (_match, name: string) => String(values[name] ?? ""));
}

function interpreter(settings: StudioSettings): string[] {
  return words(settings.EXEC_INTERPRETER);
}

export {
  StudioError, StudioTimeout, shortHash, slug, openRun, remainingMs, tail, outcomeText, runtime, checked, userArguments, readJson, writeText, writeJson,
  writeExchange, readExchange, ensureDirectory, discard, purgeTrash, mountSpec, fill, interpreter,
};
export type { StudioRun, RunOptions };
