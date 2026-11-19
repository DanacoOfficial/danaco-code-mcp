// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0
import { readFileSync, statSync } from "node:fs";
import { basename, isAbsolute, relative, resolve, sep } from "node:path";
import { fileURLToPath } from "node:url";
import { ToolError, childEnvironment } from "../core/index.ts";
import { candidateFiles, contextRunner, findReferences } from "../safety/index.ts";
import type { ReferenceReport } from "../safety/index.ts";
import type { Clock, ToolContext } from "../core/index.ts";
import { fileUri } from "./client.ts";
import type { LspClient } from "./client.ts";
import { findServer, isDirectory, languageFor, languageId, projectRoot, whichIn } from "./languages.ts";
import type { Which } from "./languages.ts";
import { ServerPool } from "./pool.ts";
import { processLauncher } from "./protocol.ts";
import type { Launcher } from "./protocol.ts";
import { readLspSettings } from "./settings.ts";
import type { LspSettings } from "./settings.ts";
import { SymbolIndex } from "./symbol-index.ts";
import type { LoadedIndex } from "./symbol-index.ts";
import { fileSymbols } from "./symbols.ts";
import type { CodeSymbol } from "./symbols.ts";

/** Zależności wymienialne w testach: uruchamianie serwera języka i wyszukiwanie programów. */
interface LspOptions {
  launcher?: Launcher;
  which?: Which;
}

/** Miejsce w kodzie; `role` wypełnia klasyfikacja odwołań. */
interface Position {
  path: string;
  line: number;
  column: number;
  text: string;
  role?: string;
}

/** Wynik operacji przed złożeniem tekstu: wiersz podsumowania, treść pełna i skrócona oraz dane strukturalne. */
interface Report {
  summary: string;
  body: string[];
  brief: string[];
  data: Record<string, unknown>;
}

const IDENTIFIER = /[A-Za-z_$][\w$]*/g;
const INITIALIZE_MS = 120_000;
const SKIPPED_PATH = /(?:^|\/)(?:\.git|node_modules|__pycache__|venv|\.venv)\//;

/** Stan programu wspólny dla wywołań: pule serwerów języka według katalogu sesji i indeks symboli. */
class LspRuntime {
  readonly index = new SymbolIndex();
  readonly #options: LspOptions;
  readonly #pools = new Map<string, ServerPool>();

  constructor(options: LspOptions = {}) {
    this.#options = options;
  }

  pool(sessionDir: string, clock: Clock): ServerPool {
    const known = this.#pools.get(sessionDir);
    if (known !== undefined) return known;
    const pool = new ServerPool(this.#options.launcher ?? processLauncher, clock);
    this.#pools.set(sessionDir, pool);
    return pool;
  }

  which(context: ToolContext): Which {
    return this.#options.which ?? whichIn(context.env);
  }

  /** Zamyka wszystkie serwery języka; wywołuje integrator przy zamykaniu Code CLI. Zwraca liczbę zamkniętych. */
  shutdown(): number {
    let closed = 0;
    for (const pool of this.#pools.values()) closed += pool.stop();
    this.#pools.clear();
    return closed;
  }
}

function isLspFailure(error: unknown): error is ToolError {
  return error instanceof ToolError && error.code.startsWith("lsp_");
}

/** Kontekst roboczy jednego wywołania: odczyt plików przez strażnicę, budżet czasu, dostęp do serwera języka i indeksu. */
class Workbench {
  readonly context: ToolContext;
  readonly runtime: LspRuntime;
  readonly settings: LspSettings;
  /** Uwagi o przejściu na analizę lokalną; trafiają do podsumowania wyniku. */
  readonly notes: string[] = [];
  readonly #texts = new Map<string, string | null>();
  readonly #symbols = new Map<string, CodeSymbol[]>();
  readonly #deadline: number;

  constructor(runtime: LspRuntime, context: ToolContext, timeoutS?: number) {
    this.runtime = runtime;
    this.context = context;
    this.settings = readLspSettings(context.env);
    const seconds = Math.min(timeoutS ?? this.settings.timeoutS, this.settings.timeoutMaxS);
    this.#deadline = context.clock.monotonicNow() + seconds * 1000;
  }

  remainingMs(): number {
    return Math.max(1, this.#deadline - this.context.clock.monotonicNow());
  }

  resolvePath(path: string): string {
    return this.context.guard.check("read", isAbsolute(path) ? path : resolve(this.context.cwd, path));
  }

  /** Treść pliku albo `null`, gdy plik jest chroniony, nieczytelny, binarny lub większy od limitu Operatora. */
  text(path: string): string | null {
    if (this.#texts.has(path)) return this.#texts.get(path) ?? null;
    let text: string | null = null;
    try {
      if (!this.context.guard.isProtected(path) && statSync(path).size <= this.settings.fileBytesMax) text = readFileSync(path, "utf8");
      if (text !== null && text.includes("\u0000")) text = null;
    } catch {
      text = null;
    }
    this.#texts.set(path, text);
    return text;
  }

  requireText(path: string): string {
    const text = this.text(path);
    if (text === null) throw new ToolError("unreadable", "Nie można odczytać pliku " + path + ".", "Plik nie istnieje, jest binarny albo przekracza limit rozmiaru.");
    return text;
  }

  lineText(path: string, line: number): string {
    return (this.text(path) ?? "").split(/\r\n|\r|\n/)[line - 1] ?? "";
  }

  symbols(path: string): CodeSymbol[] {
    const known = this.#symbols.get(path);
    if (known !== undefined) return known;
    const text = this.text(path);
    const symbols = text === null ? [] : fileSymbols(path, text, languageFor(path) ?? "");
    this.#symbols.set(path, symbols);
    return symbols;
  }

  index(root: string): Promise<LoadedIndex> {
    return this.runtime.index.load(this.context, root, this.settings);
  }

  /** Wystąpienia nazwy pod korzeniem z podziałem na kod, importy, konfigurację, dokumentację i testy; bez katalogów zależności. */
  async scan(name: string, root: string, limit: number): Promise<ReferenceReport> {
    const listed = await candidateFiles(name, [root], contextRunner(this.context));
    const report = findReferences({ name, roots: [root], guard: this.context.guard, limit: listed === null ? limit * 4 : limit, ...(listed === null ? {} : { candidates: listed.filter((path) => !SKIPPED_PATH.test(path)) }) });
    if (listed !== null) return report;
    const references = report.references.filter((reference) => !SKIPPED_PATH.test(reference.path));
    return { ...report, references, total: references.length };
  }

  serverCommand(language: string): string[] | null {
    return findServer(language, this.settings, this.runtime.which(this.context));
  }

  /** Wykonuje pracę na serwerze języka; `null` oznacza brak serwera, błąd serwera albo przekroczony limit czasu (wtedy uwaga w `notes`). */
  async withServer<T>(language: string, root: string, work: (client: LspClient) => Promise<T>): Promise<T | null> {
    const argv = this.serverCommand(language);
    if (argv === null) return null;
    const pool = this.runtime.pool(this.context.session.dir, this.context.clock);
    const starting = pool.acquire({ argv, root, env: childEnvironment(this.context.env), idleMs: this.settings.idleMs, maxServers: this.settings.maxServers, initializeMs: INITIALIZE_MS, initOptions: this.settings.initOptions[language], retryMs: this.settings.retryMs });
    try {
      const client = await this.#within(starting, basename(argv[0] ?? ""));
      client.onProgress = (note) => this.context.emit(note.slice(0, 200));
      return await work(client);
    } catch (error) {
      if (!isLspFailure(error)) throw error;
      this.notes.push(error.code === "lsp_timeout" ? "serwer " + basename(argv[0] ?? "") + " przekroczył limit czasu, wynik z analizy lokalnej" : "serwer " + basename(argv[0] ?? "") + ": " + clip(error.message.replace(/\s+/g, " "), 120));
      return null;
    }
  }

  #within<T>(promise: Promise<T>, server: string): Promise<T> {
    return new Promise<T>((resolvePromise, reject) => {
      const cancel = this.context.clock.setTimeout(() => reject(new ToolError("lsp_timeout", "Serwer języka " + server + " nie odpowiedział w limicie czasu.")), this.remainingMs());
      promise.then(
        (value) => {
          cancel();
          resolvePromise(value);
        },
        (error: unknown) => {
          cancel();
          reject(error instanceof Error ? error : new Error(String(error)));
        },
      );
    });
  }

  /** Synchronizuje treść pliku z serwerem i zwraca jego identyfikator URI. */
  open(client: LspClient, path: string, text?: string): void {
    client.sync(path, languageId(path, languageFor(path) ?? ""), text ?? this.requireText(path));
  }

  /** Miejsce z odpowiedzi serwera (`Location` albo `LocationLink`); `null` dla pliku chronionego albo spoza systemu plików. */
  position(raw: unknown): Position | null {
    const item = raw as { uri?: string; range?: RawRange; targetUri?: string; targetSelectionRange?: RawRange; targetRange?: RawRange };
    const uri = item.uri ?? item.targetUri;
    const start = (item.range ?? item.targetSelectionRange ?? item.targetRange)?.start;
    if (typeof uri !== "string" || !uri.startsWith("file:") || start === undefined) return null;
    const path = fileURLToPath(uri);
    if (this.context.guard.isProtected(path)) return null;
    return { path, line: start.line + 1, column: start.character + 1, text: this.lineText(path, start.line + 1).trim() };
  }

  positions(raw: unknown): Position[] {
    const items = raw === null || raw === undefined ? [] : Array.isArray(raw) ? raw : [raw];
    const seen = new Set<string>();
    const found: Position[] = [];
    for (const item of items) {
      const position = this.position(item);
      const key = position === null ? "" : position.path + ":" + String(position.line) + ":" + String(position.column);
      if (position === null || seen.has(key)) continue;
      seen.add(key);
      found.push(position);
    }
    return found;
  }
}

interface RawRange {
  start: { line: number; character: number };
  end: { line: number; character: number };
}

/** Cel operacji pozycyjnej: plik, język, korzeń projektu, pozycja i identyfikator pod pozycją. */
interface Target {
  path: string;
  language: string;
  root: string;
  line: number;
  column: number;
  word: string;
}

interface TargetInput {
  file?: string | undefined;
  line?: number | undefined;
  column?: number | undefined;
  symbol?: string | undefined;
  language?: string | undefined;
  root?: string | undefined;
}

function wordAt(lineText: string, column: number): { word: string; column: number } {
  for (const match of lineText.matchAll(IDENTIFIER)) {
    const start = match.index + 1;
    if (column >= start && column <= start + match[0].length) return { word: match[0], column: start };
  }
  return { word: "", column };
}

function firstWordColumn(lineText: string): number {
  const match = /[A-Za-z_$]/.exec(lineText);
  return match === null ? 1 : match.index + 1;
}

function matchesSelector(symbol: CodeSymbol, selector: string): boolean {
  return symbol.name === selector || (symbol.container === "" ? symbol.name : symbol.container + "." + symbol.name) === selector;
}

function describeSymbol(symbol: CodeSymbol, root: string): string {
  return symbol.kind + " " + (symbol.container === "" ? "" : symbol.container + ".") + symbol.name + " " + displayPath(symbol.path, root) + ":" + String(symbol.line);
}

/** Ścieżka względem korzenia, gdy plik w nim leży; w przeciwnym razie bezwzględna. */
function displayPath(path: string, root: string): string {
  const inside = relative(root, path);
  return inside !== "" && !inside.startsWith("..") && !isAbsolute(inside) ? inside.split(sep).join("/") : path;
}

function pickSymbol(candidates: readonly CodeSymbol[], selector: string, root: string): CodeSymbol {
  const first = candidates[0];
  if (first === undefined) throw new ToolError("symbol_not_found", "Nie znaleziono definicji symbolu " + selector + ".", "Sprawdź nazwę poleceniem SearchCode albo podaj file, line i column.");
  if (candidates.length > 1)
    throw new ToolError("symbol_ambiguous", "Symbol " + selector + " ma " + String(candidates.length) + " definicje: " + candidates.slice(0, 8).map((item) => describeSymbol(item, root)).join("; ") + ".", "Podaj file albo nazwę z kontenerem (Kontener.nazwa).");
  return first;
}

function rootFor(bench: Workbench, input: TargetInput, path: string | null): string {
  if (input.root !== undefined) {
    const root = bench.resolvePath(input.root);
    if (!isDirectory(root)) throw new ToolError("invalid_argument", "root: " + root + " nie jest katalogiem.");
    return root;
  }
  return projectRoot(path ?? bench.context.cwd);
}

function languageOfTarget(input: TargetInput, path: string): string {
  const language = input.language ?? languageFor(path);
  if (language === null) throw new ToolError("unsupported_language", "Nieobsługiwane rozszerzenie pliku " + path + ".", "Podaj language.");
  return language;
}

/** Wyznacza cel operacji z `file`, `line`, `column` albo z nazwy symbolu (pozycję definicji znajduje narzędzie). */
async function resolveTarget(bench: Workbench, input: TargetInput): Promise<Target> {
  const file = input.file === undefined ? null : bench.resolvePath(input.file);
  const root = rootFor(bench, input, file);
  if (input.symbol !== undefined) {
    const selector = input.symbol;
    const pool = file === null ? (await bench.index(root)).symbols : bench.symbols(file);
    const symbol = pickSymbol(pool.filter((item) => matchesSelector(item, selector)), selector, root);
    return { path: symbol.path, language: languageOfTarget(input, symbol.path), root, line: symbol.line, column: symbol.column, word: symbol.name };
  }
  if (file === null) throw new ToolError("invalid_argument", "Operacja wymaga parametru file albo symbol.");
  const line = input.line ?? 1;
  const lineText = bench.requireText(file).split(/\r\n|\r|\n/)[line - 1];
  if (lineText === undefined) throw new ToolError("invalid_argument", "line: plik " + file + " ma mniej niż " + String(line) + " wierszy.");
  const found = wordAt(lineText, input.column ?? firstWordColumn(lineText));
  return { path: file, language: languageOfTarget(input, file), root, line, column: found.column, word: found.word };
}

function lspPosition(target: Target): { textDocument: { uri: string }; position: { line: number; character: number } } {
  return { textDocument: { uri: fileUri(target.path) }, position: { line: target.line - 1, character: target.column - 1 } };
}

function clip(text: string, max: number): string {
  return text.length > max ? text.slice(0, max - 1) + "…" : text;
}

export { LspRuntime, Workbench, resolveTarget, rootFor, displayPath, describeSymbol, matchesSelector, lspPosition, clip, isLspFailure };
export type { LspOptions, Position, Report, Target, TargetInput, RawRange };
