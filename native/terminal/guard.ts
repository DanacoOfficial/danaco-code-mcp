// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { existsSync, realpathSync } from "node:fs";
import { isAbsolute, resolve, sep } from "node:path";
import { ToolError, plainCommand, rejectWaitingCommand } from "../core/index.ts";
import type { EnvSource, PathGuard } from "../core/index.ts";
import { commandAlarm, inspectCommand } from "../safety/index.ts";
import type { CommandDialect, CommandEffect, CommandHit } from "../safety/index.ts";
import type { DestructivePolicy } from "./settings.ts";

/** Człon polecenia: słowa bez cudzysłowów oraz informacja, czy wejście pochodzi z potoku albo przekierowania. */
interface Segment {
  words: string[];
  fed: boolean;
}

const PREFIX_WORD = /^(?:sudo|env|command|nohup|time|nice|ionice|exec|builtin|then|do|else|if|while|until|!|\{|\(|&)$/;
const ASSIGNMENT = /^[A-Za-z_][A-Za-z0-9_]*=/;

/** Dzieli polecenie na człony w miejscach `;`, `|`, `&`, nawiasów i końców wierszy poza napisami. */
function splitSegments(command: string): Segment[] {
  const segments: Segment[] = [];
  let words: string[] = [];
  let current: string | null = null;
  let fed = false;
  const endWord = (): void => {
    if (current !== null && current !== "") words.push(current);
    current = null;
  };
  const close = (pipe: boolean): void => {
    endWord();
    if (words.length > 0) segments.push({ words, fed: fed || words.some((word) => word.startsWith("<")) });
    words = [];
    fed = pipe;
  };
  for (const token of command.matchAll(/\\[^]|'([^']*)'|"((?:[^"\\]|\\[^])*)"|(\|\||&&|[;|&\n()`])|(\s+)|[^\s;|&()`'"\\]+/g)) {
    if (token[3] !== undefined) close(token[3] === "|");
    else if (token[4] !== undefined) endWord();
    else current = (current ?? "") + (token[1] ?? token[2] ?? token[0]);
  }
  close(false);
  return segments;
}

/** Nazwa programu członu (bez katalogu) i jego argumenty po pominięciu słów poprzedzających i przypisań. */
function programOf(segment: Segment): { name: string; args: string[] } {
  let index = 0;
  let wrapped = false;
  for (; index < segment.words.length; index += 1) {
    const word = segment.words[index] ?? "";
    if (PREFIX_WORD.test(word)) wrapped = true;
    else if (!(ASSIGNMENT.test(word) || (wrapped && word.startsWith("-")))) break;
  }
  const name = (segment.words[index] ?? "").replace(/^.*\//, "");
  return { name, args: segment.words.slice(index + 1) };
}

interface InteractiveRule {
  names: RegExp;
  /** Zwraca prawdę, gdy wywołanie wymaga terminala albo odpowiedzi z klawiatury. */
  interactive(args: string[], segment: Segment): boolean;
  hint: string;
}

const positional = (args: string[]): string[] => args.filter((arg) => !arg.startsWith("-") && !arg.startsWith("<") && !arg.startsWith(">"));
const has = (args: string[], pattern: RegExp): boolean => args.some((arg) => pattern.test(arg));
const SSH_VALUED = /^-[bcDEeFIiJLlmOopQRSWw]$/;

function sshWithoutCommand(args: string[]): boolean {
  let plain = 0;
  for (let index = 0; index < args.length; index += 1) {
    const arg = args[index] ?? "";
    if (SSH_VALUED.test(arg)) index += 1;
    else if (!arg.startsWith("-")) plain += 1;
  }
  return plain < 2;
}

const INTERACTIVE_RULES: readonly InteractiveRule[] = [
  { names: /^(?:vi|vim|nvim|nano|pico|emacs|joe|mcedit|ed)$/, interactive: (args) => !has(args, /^(?:--version|--batch|-batch|-es|--help)$/), hint: "Treść pliku zmienia Edit, a zapisuje Write." },
  { names: /^(?:less|more)$/, interactive: () => true, hint: "Plik odczytuje Read; wyjście polecenia skraca output=tail albo output_filter." },
  { names: /^(?:top|iotop)$/, interactive: (args) => !has(args, /^-[a-zA-Z]*b/), hint: "Wariant nieinteraktywny: top -b -n 1." },
  { names: /^(?:htop|btop|nmon|glances|atop)$/, interactive: () => true, hint: "Wariant nieinteraktywny: top -b -n 1 albo ps aux --sort=-%cpu." },
  { names: /^ssh$/, interactive: sshWithoutCommand, hint: "Podaj polecenie zdalne: ssh -o BatchMode=yes host 'polecenie'." },
  { names: /^(?:telnet|ftp)$/, interactive: () => true, hint: "Użyj programu działającego bez terminala (curl, ssh z poleceniem)." },
  { names: /^sftp$/, interactive: (args) => !has(args, /^-b/), hint: "Wariant nieinteraktywny: sftp -b plik_poleceń host." },
  {
    names: /^git$/,
    interactive: (args) => /^(?:rebase|add|checkout|stash|reset|restore|commit|clean)$/.test(positional(args)[0] ?? "") && has(args, /^(?:-i|-p|--interactive|--patch)$/),
    hint: "Podaj ścieżki jawnie; kolejność rewizji ustaw zmienną GIT_SEQUENCE_EDITOR.",
  },
  {
    names: /^(?:python[0-9.]*|ipython|node|irb|lua|R|ghci|bc|php|redis-cli|mongosh)$/,
    interactive: (args, segment) => !segment.fed && positional(args).length === 0 && !has(args, /^(?:-c|-e|-m|-p|-r|-V|-v|-h|--version|--help|--eval|--print)$/),
    hint: "Podaj skrypt, kod w opcji (-c, -e) albo treść w parametrze stdin.",
  },
  { names: /^psql$/, interactive: (args, segment) => !segment.fed && !has(args, /^(?:-c|-f|-l|--command|--file|--list|--version|--help)/), hint: "Wariant nieinteraktywny: psql -c 'zapytanie' albo psql -f plik." },
  { names: /^(?:mysql|mariadb)$/, interactive: (args, segment) => !segment.fed && !has(args, /^(?:-e|--execute|--version|--help)/), hint: "Wariant nieinteraktywny: mysql -e 'zapytanie'." },
  { names: /^sqlite3$/, interactive: (args, segment) => !segment.fed && positional(args).length < 2 && !has(args, /^-(?:version|help)$/), hint: "Podaj zapytanie jako drugi argument: sqlite3 baza 'zapytanie'." },
  { names: /^gdb$/, interactive: (args) => !has(args, /^--?batch$/), hint: "Wariant nieinteraktywny: gdb -batch -ex 'polecenie' program." },
  { names: /^(?:passwd|visudo|vipw)$/, interactive: () => true, hint: "Polecenie wymaga terminala; nie ma wariantu nieinteraktywnego w sesji narzędzi." },
  { names: /^su$/, interactive: (args) => !has(args, /^(?:-c|--command)$/), hint: "Wariant nieinteraktywny: sudo -n polecenie." },
  { names: /^crontab$/, interactive: (args) => has(args, /^-e$/), hint: "Harmonogram zmienia CronCreate albo crontab plik." },
  { names: /^(?:screen|tmux)$/, interactive: (args) => !has(args, /^(?:-d|-dm|-dmS|-ls|-list|ls|list-sessions|kill-session|send-keys|-V)$/), hint: "Każde polecenie działa w tle bez terminala; uruchom je bezpośrednio." },
  {
    names: /^(?:docker|podman|kubectl)$/,
    interactive: (args) => has(args, /^(?:run|exec|attach)$/) && has(args, /^(?:-it|-ti|--tty|-t)$/),
    hint: "Usuń opcję terminala (-it, -t); polecenie w kontenerze działa bez niej.",
  },
];

const POWERSHELL_INTERACTIVE: ReadonlyArray<{ pattern: RegExp; hint: string }> = [
  { pattern: /\b(?:Read-Host|Get-Credential|Out-GridView|Enter-PSSession|Show-Command)\b|(?:^|[;|{\n])\s*pause\b/i, hint: "Wartość przekaż w poleceniu albo w parametrze stdin." },
  { pattern: /\$Host\.UI\.(?:ReadLine|ReadLineAsSecureString|PromptForChoice|Prompt|RawUI\.ReadKey)/i, hint: "Wartość przekaż w poleceniu albo w parametrze stdin." },
  { pattern: /\s-Confirm(?!\s*:\s*\$false)\b/i, hint: "Pomiń -Confirm albo użyj -Confirm:$false." },
];

/** Treść napisów zastąpiona pustymi cudzysłowami, aby wzorce nie trafiały w dane. */
function withoutQuoted(command: string): string {
  return command.replace(/'[^']*'/g, "''").replace(/"(?:[^"\\$`]|\\.)*"/g, '""');
}

const POWERSHELL_WAITING: ReadonlyArray<{ pattern: RegExp; name: string }> = [
  { pattern: /\bWait-[A-Za-z]+\b|\bReceive-[J]ob\b[^|;\n]*\s-Wait\b|\bGet-Content\b[^|;\n]*\s-Wait\b|\bStart-Process\b[^|;\n]*\s-Wait\b|\.WaitForExit\s*\(|\bReadKey\s*\(/i, name: "polecenie oczekujące" },
  { pattern: /\[(?:System\.)?Threading\.Thread\]::Sleep|\[(?:System\.)?Threading\.Tasks\.Task\]::Delay|\btimeout\s+\/t\b/i, name: "wstrzymanie wykonania" },
  { pattern: /\bwhile\s*\(\s*(?:\$true|1)\s*\)|\bfor\s*\(\s*;\s*;\s*\)/i, name: "pętla bez końca" },
  { pattern: /\b(?:while|until)\s*\([^)]*(?:Test-Path|Get-Process|Test-Connection|Test-NetConnection|Invoke-WebRequest|Get-[J]ob)\b/i, name: "pętla odpytująca" },
];

function waitingError(name: string): ToolError {
  return new ToolError("waiting_command", "Polecenie czekające (" + name + ") jest odrzucane.", "Wynik każdego zadania w tle jest doręczany samoczynnie; uruchom właściwe polecenie bez oczekiwania.");
}

/** Odrzuca polecenia czekające: wzorce rdzenia (także pętle odpytujące i kod wbudowany) oraz wzorce PowerShell. */
function rejectWaiting(command: string, dialect: CommandDialect): void {
  rejectWaitingCommand(command);
  if (dialect !== "powershell") return;
  const bare = withoutQuoted(plainCommand(command));
  const found = POWERSHELL_WAITING.find((rule) => rule.pattern.test(bare));
  if (found !== undefined) throw waitingError(found.name);
}

/** Odrzuca polecenia wymagające terminala albo odpowiedzi z klawiatury i podaje wariant nieinteraktywny. */
function rejectInteractive(command: string, dialect: CommandDialect, hasStdin: boolean): void {
  if (dialect === "powershell") {
    const bare = withoutQuoted(command);
    const found = POWERSHELL_INTERACTIVE.find((rule) => rule.pattern.test(bare));
    if (found !== undefined) throw new ToolError("interactive_command", "Polecenie interaktywne jest odrzucane.", found.hint);
  }
  for (const segment of splitSegments(command)) {
    const program = programOf(segment);
    const rule = INTERACTIVE_RULES.find((item) => item.names.test(program.name));
    if (rule === undefined || !rule.interactive(program.args, { words: segment.words, fed: segment.fed || hasStdin })) continue;
    throw new ToolError("interactive_command", "Polecenie interaktywne (" + program.name + ") jest odrzucane: zadanie w tle nie ma terminala.", rule.hint);
  }
}

const TOOL_HINT: Record<CommandEffect, string> = {
  edit: "Zmianę treści wielu plików wykonuje Edit (zamiana masowa z podglądem).",
  delete: "Pliki i katalogi usuwa Delete (kosz sesji, cofnięcie przez Undo).",
  overwrite: "Plik zapisuje Write, a zmienia Edit.",
  discard: "Zmiany cofa Undo; stan repozytorium zmieniają narzędzia rodziny Git.",
};

interface GuardRequest {
  command: string;
  dialect: CommandDialect;
  hasStdin: boolean;
  intended: readonly string[];
  cwd: string;
  env: EnvSource;
  policy: DestructivePolicy;
  /** Katalogi robocze, w których usuwanie i nadpisywanie nie podlega strażnicy. */
  scratch: readonly string[];
  /** Katalog sesji: razem z katalogiem bieżącym nigdy nie jest zwolniony ze strażnicy, także wewnątrz katalogu roboczego. */
  sessionDir: string;
  paths: PathGuard;
}

interface GuardVerdict {
  /** Treść alarmu wstrzymującego polecenie albo `null`, gdy polecenie wolno uruchomić. */
  alarm: string | null;
  /** Rozwiązane ścieżki celów potwierdzonych, obserwowane w celu cofnięcia zmian. */
  observe: string[];
  /** Trafienia potwierdzone parametrem `intended`. */
  confirmed: CommandHit[];
}

/** Rozwija `~`, `$NAZWA`, `${NAZWA}` i `$env:NAZWA` znanymi wartościami; `null`, gdy cel zawiera wzorzec nazw albo nieznaną zmienną. */
function resolveTarget(target: string, cwd: string, env: EnvSource): string | null {
  let unknown = false;
  const expanded = target
    .replace(/^~(?=\/|$)/, env["HOME"] ?? "~")
    .replace(/\$(?:env:)?\{?([A-Za-z_][A-Za-z0-9_]*)\}?/gi, (_match, name: string) => {
      const value = env[name];
      if (value === undefined) unknown = true;
      return value ?? "";
    });
  if (unknown || /[*?[\]{}$`~]/.test(expanded) || expanded === "") return null;
  return isAbsolute(expanded) ? resolve(expanded) : resolve(cwd, expanded);
}

function isWithin(path: string, root: string): boolean {
  return path === root || path.startsWith(root.endsWith(sep) ? root : root + sep);
}

function realOrSame(path: string): string {
  try {
    return realpathSync(path);
  } catch {
    return path;
  }
}

type ScratchRule = Pick<GuardRequest, "scratch" | "cwd" | "sessionDir">;

/** Cel zwolniony ze strażnicy: leży w katalogu roboczym, poza katalogiem sesji (migawki, kosz, wyniki), i nie jest katalogiem bieżącym ani jego katalogiem nadrzędnym. */
function inScratch(path: string, rule: ScratchRule): boolean {
  const forms = [...new Set([path, realOrSame(path)])];
  if (!forms.some((form) => rule.scratch.some((root) => isWithin(form, root) || isWithin(form, realOrSame(root))))) return false;
  const session = rule.sessionDir === "" ? [] : [...new Set([resolve(rule.sessionDir), realOrSame(rule.sessionDir)])];
  if (forms.some((form) => session.some((root) => isWithin(form, root) || isWithin(root, form)))) return false;
  const current = [...new Set([resolve(rule.cwd), realOrSame(rule.cwd)])];
  return !forms.some((form) => current.some((directory) => isWithin(directory, form)));
}

interface Assessed {
  hit: CommandHit;
  resolved: (string | null)[];
}

/** Czy trafienie wymaga reakcji: pomija cele w katalogach roboczych i nadpisanie tworzące nowy plik. */
function relevant(item: Assessed, scratch: ScratchRule): boolean {
  if (item.hit.targets.length === 0) return true;
  if (item.resolved.every((path) => path !== null && inScratch(path, scratch))) return false;
  const creates = item.hit.effect === "overwrite" && !item.hit.mass && item.resolved.every((path) => path !== null && !existsSync(path));
  return !creates;
}

const confirmKeys = (hit: CommandHit): string[] => (hit.targets.length > 0 ? hit.targets : [hit.id]);

function alarmText(hits: CommandHit[]): string {
  const targets = [...new Set(hits.flatMap((hit) => hit.targets))];
  const keys = [...new Set(hits.flatMap(confirmKeys))];
  const hints = [...new Set(hits.map((hit) => TOOL_HINT[hit.effect]))];
  return [
    commandAlarm({ hits, mass: hits.some((hit) => hit.mass), targets }),
    "Polecenie nie zostało uruchomione. " + hints.join(" "),
    "Kontynuacja wymaga powtórzenia wywołania z intended: " + JSON.stringify(keys) + ".",
  ].join("\n");
}

/** Ocenia skutki polecenia dla plików: odrzuca masową edycję i usuwanie, wstrzymuje nadpisanie do potwierdzenia. */
function assessDestructive(request: GuardRequest): GuardVerdict {
  const inspection = inspectCommand(request.command, request.dialect);
  const located = inspection.hits.map((hit) => ({ hit, resolved: hit.targets.map((target) => resolveTarget(target, request.cwd, request.env)) }));
  for (const item of located) for (const path of item.resolved) if (path !== null && !inScratch(path, request)) request.paths.check("write", path);
  const assessed = located.filter((item) => relevant(item, request));
  const rejected = request.policy === "reject" ? assessed.find((item) => item.hit.effect === "edit" || item.hit.effect === "delete") : undefined;
  if (rejected !== undefined) {
    throw new ToolError("destructive_command", "Polecenie odrzucone: " + rejected.hit.description + " — " + rejected.hit.fragment.slice(0, 120) + ".", TOOL_HINT[rejected.hit.effect]);
  }
  const intended = new Set(request.intended);
  const pending = assessed.filter((item) => !confirmKeys(item.hit).every((key) => intended.has(key)));
  if (pending.length > 0) return { alarm: alarmText(pending.map((item) => item.hit)), observe: [], confirmed: [] };
  const observe = [...new Set(assessed.flatMap((item) => item.resolved).filter((path): path is string => path !== null))];
  return { alarm: null, observe, confirmed: assessed.map((item) => item.hit) };
}

/** Strażnica terminala: polecenia czekające, interaktywne oraz zmieniające i usuwające pliki. */
function guardCommand(request: GuardRequest): GuardVerdict {
  rejectWaiting(request.command, request.dialect);
  rejectInteractive(request.command, request.dialect, request.hasStdin);
  return assessDestructive(request);
}

/** Powód odrzucenia polecenia czekającego albo interaktywnego dla innych programów; `null`, gdy polecenie wolno uruchomić. */
function reviewCommand(command: string, dialect: CommandDialect = "bash"): string | null {
  try {
    rejectWaiting(command, dialect);
    rejectInteractive(command, dialect, false);
    return null;
  } catch (failure) {
    if (failure instanceof ToolError) return failure.message + (failure.hint === "" ? "" : " " + failure.hint);
    throw failure;
  }
}

export { reviewCommand, guardCommand, rejectWaiting, rejectInteractive, assessDestructive, splitSegments, programOf, resolveTarget };
export type { GuardRequest, GuardVerdict, Segment };
