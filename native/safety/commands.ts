// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { plainCommand } from "../core/index.ts";
import { ALARM_MARK } from "./impact.ts";

type CommandDialect = "bash" | "powershell";
type CommandEffect = "edit" | "delete" | "overwrite" | "discard";

/** Wzorzec polecenia o skutku edycji albo usuwania plików poza narzędziami edycji. */
interface CommandPattern {
  id: string;
  dialect: CommandDialect | "any";
  effect: CommandEffect;
  /** Czy polecenie z natury obejmuje wiele plików albo całe drzewo. */
  mass: boolean;
  pattern: RegExp;
  description: string;
  /** Sposób wyznaczania celów: argumenty, argumenty bez skryptu albo grupa 1 wzorca. */
  targets: "arguments" | "after_script" | "capture" | "none";
  /** Wzorzec sprawdzany na całym poleceniu zamiast na pojedynczym członie potoku. */
  whole?: boolean;
}

interface CommandHit {
  id: string;
  effect: CommandEffect;
  mass: boolean;
  description: string;
  /** Człon polecenia, w którym wykryto wzorzec. */
  fragment: string;
  /** Cele wyznaczone z argumentów, bez rozwijania wzorców nazw i zmiennych. */
  targets: string[];
}

interface CommandInspection {
  hits: CommandHit[];
  mass: boolean;
  targets: string[];
}

interface Segment {
  /** Człon w brzmieniu oryginalnym; pozycje znaków odpowiadają polu `bare`. */
  raw: string;
  /** Człon z treścią napisów zastąpioną spacjami. */
  bare: string;
  quoted: string[];
}

const WRAPPERS = "sudo|command|exec|nohup|time|nice|env|then|do|else|builtin|if|while|busybox|toybox|cmd(?:\\.exe)?\\s+/c";
/** Początek polecenia w członie: początek członu, nawias grupy albo słowo poprzedzające (sudo, env, then), z przypisaniami zmiennych. */
const START = "(?:(?:^|[({`])\\s*(?:\\w+=\\S*\\s+)*|(?:^|\\s)(?:" + WRAPPERS + ")\\s+(?:-\\S+\\s+|\\w+=\\S*\\s+)*)(?:[\\w.~-]*/)*";
const COMMAND_WORD = /^(?:sed|perl|ruby|g?awk|rm|unlink|shred|rmdir|truncate|tee|Remove-Item|ri|del|erase|rd|Set-Content|Out-File|Clear-Content|clc|sc|Move-Item|Copy-Item|mv|cp|move|copy)$/i;
const ARGS = "(?:[^|;&]*\\s)?";
const NESTED_DEPTH_MAX = 3;
const NESTING_COMMAND = /(?:^|[\s;|&({\/])(?:bash|sh|zsh|dash|eval|su|ssh|sudo|pwsh|powershell|cmd|xargs|watch|timeout|nohup|iex|invoke-expression)(?:\.exe)?\s/i;
/** Interpreter z kodem podanym w opcji albo w dokumencie wbudowanym. */
const CODE_INTERPRETER = /(?:^|[\s;|&({\/])(?:python[0-9.]*|perl|ruby|node|bun|deno|php)\s/;
const CODE_DELETE = /\b(?:shutil\.rmtree|os\.(?:remove|unlink|rmdir|removedirs)|rmSync|unlinkSync|rmdirSync|fs\.(?:rm|unlink|rmdir)|FileUtils\.rm\w*|File\.(?:delete|unlink))\b|\.unlink\s*\(|\bunlink\s*[(\s]/;
const HEREDOC = /<<-?\s*["'\\]?\w/;
const CODE_WRITE = /\bopen\s*\([^)]*,\s*["'][wax]|\b(?:writeFileSync|writeFile|truncateSync|write_text|write_bytes|File\.write)\b/;
const DEVICE_TARGET = /^(?:\/dev\/(?:null|stdout|stderr|tty|fd\/\d+)|\$null|nul|[&(].*)$/i;
const GLOB_CHARS = /[*?[\]{}]/;
/** Wzorce szczegółowe, przy których ogólne trafienie `rm` w tym samym członie jest pomijane. */
const SUPERSEDING = new Set(["rm-recursive", "remove-item-recursive", "find-exec", "xargs-remove"]);

const bash = (id: string, effect: CommandEffect, mass: boolean, source: string, description: string, targets: CommandPattern["targets"] = "none"): CommandPattern => ({ id, dialect: "bash", effect, mass, pattern: new RegExp(source), description, targets });
const power = (id: string, effect: CommandEffect, mass: boolean, source: string, description: string, targets: CommandPattern["targets"] = "none", whole = false): CommandPattern => ({ id, dialect: "powershell", effect, mass, pattern: new RegExp(source, "i"), description, targets, whole });

/** Wzorce poleceń o skutku masowej edycji, nadpisania albo usunięcia; używane przez strażnice narzędzi Bash i PowerShell. */
const DESTRUCTIVE_COMMAND_PATTERNS: readonly CommandPattern[] = [
  bash("sed-in-place", "edit", true, START + "sed\\s+" + ARGS + "(?:-[a-zA-Z]*i[a-zA-Z.~]*|--in-place(?:=\\S*)?)(?:\\s|$)", "edycja plików w miejscu (sed -i)", "after_script"),
  bash("perl-in-place", "edit", true, START + "perl\\s+" + ARGS + "-[a-zA-Z0-9]*i[a-zA-Z0-9.~]*(?:\\s|$)", "edycja plików w miejscu (perl -pi)", "after_script"),
  bash("ruby-in-place", "edit", true, START + "ruby\\s+" + ARGS + "-[a-zA-Z]*i[a-zA-Z.~]*(?:\\s|$)", "edycja plików w miejscu (ruby -i)", "after_script"),
  bash("awk-in-place", "edit", true, START + "g?awk\\s+" + ARGS + "-i\\s+inplace(?:\\s|$)", "edycja plików w miejscu (awk -i inplace)", "after_script"),
  bash("find-delete", "delete", true, START + "find\\s" + ARGS + "-delete(?:\\s|$)", "usuwanie wyników wyszukiwania (find -delete)"),
  bash("find-exec", "delete", true, START + "find\\s" + ARGS + "-(?:exec|execdir|ok)\\s+(?:rm|sed|perl|mv|shred|truncate|unlink)(?:\\s|$)", "polecenie zmieniające na wynikach wyszukiwania (find -exec)"),
  bash("xargs-remove", "delete", true, START + "xargs\\s" + ARGS + "(?:rm|shred|unlink|sed|perl)(?:\\s|$)", "polecenie zmieniające na liście plików (xargs)"),
  bash("rm-recursive", "delete", true, START + "rm\\s+" + ARGS + "(?:-[a-zA-Z]*[rR][a-zA-Z]*|--recursive)(?:\\s|$)", "usuwanie drzewa katalogów (rm -r)", "arguments"),
  bash("rm", "delete", false, START + "(?:rm|unlink|shred|rmdir)\\s", "usuwanie plików (rm)", "arguments"),
  bash("truncate", "overwrite", false, START + "truncate\\s", "obcięcie treści pliku (truncate)", "arguments"),
  bash("dd-output", "overwrite", false, START + "dd\\s" + ARGS + "of=(\\S+)", "nadpisanie pliku (dd of=)", "capture"),
  bash("tee-overwrite", "overwrite", false, START + "tee\\s+(?!" + ARGS + "(?:-a|--append)(?:\\s|$))", "nadpisanie pliku (tee bez -a)", "arguments"),
  bash("git-remove", "delete", false, START + "git\\s+" + ARGS + "rm\\s(?!" + ARGS + "--cached(?:\\s|$))", "usuwanie plików z drzewa roboczego (git rm)"),
  bash("editor-script", "edit", true, START + "(?:ex|vim?|nvim)\\s+" + ARGS + "-(?:[eE]s|sc|c|s)(?:\\s|$)", "edycja plików skryptem edytora (ex, vim -es)"),
  bash("rsync-delete", "delete", true, START + "rsync\\s" + ARGS + "--delete", "usuwanie plików w katalogu docelowym (rsync --delete)"),
  { id: "git-discard", dialect: "any", effect: "discard", mass: true, pattern: new RegExp(START + "git\\s+" + ARGS + "(?:checkout\\s+" + ARGS + "(?:--\\s|\\.(?:\\s|$))|restore\\s|reset\\s+" + ARGS + "--hard|clean\\s+" + ARGS + "-[a-zA-Z]*f|stash\\s+(?:drop|clear))"), description: "porzucenie zmian w drzewie roboczym (git)", targets: "none" },
  { id: "redirect-overwrite", dialect: "any", effect: "overwrite", mass: false, pattern: /(?:^|[^>&=\-0-9])(?:[012]?>\|?|&>)(?![>&])\s*([^\s;|&>]+)/, description: "przekierowanie nadpisujące plik (>)", targets: "capture" },
  power("remove-item", "delete", false, START + "(?:Remove-Item|ri|rm|rmdir|del|erase|rd)(?:\\s|$)", "usuwanie plików (Remove-Item)", "arguments"),
  power("remove-item-recursive", "delete", true, START + "(?:Remove-Item|ri|rm|rmdir|del|erase|rd)\\s" + ARGS + "-Rec", "usuwanie drzewa katalogów (Remove-Item -Recurse)", "arguments"),
  power("set-content", "overwrite", false, START + "(?:Set-Content|Out-File|Clear-Content|clc|sc)\\s", "nadpisanie treści pliku (Set-Content, Out-File)", "arguments"),
  power("replace-pipeline", "edit", true, "-replace\\b[^|]*\\|[^;]*(?:Set-Content|Out-File)", "edycja pliku potokiem -replace | Set-Content", "none", true),
  power("foreach-write", "edit", true, "(?:ForEach-Object|foreach|%)\\s*[({][^}]*(?:Set-Content|Out-File|Remove-Item)", "zmiana wielu plików w pętli", "none", true),
  power("io-file", "overwrite", false, "\\[(?:System\\.)?IO\\.(?:File|Directory)\\]::(?:WriteAll\\w+|AppendAll\\w+|Delete|Move)", "zapis albo usunięcie przez System.IO", "none", true),
  power("move-force", "overwrite", false, START + "(?:Move-Item|Copy-Item|mv|cp|move|copy)\\s" + ARGS + "-Force", "nadpisanie pliku docelowego (-Force)", "arguments"),
];

interface SplitState {
  segments: Segment[];
  raw: string;
  bare: string;
  quoted: string[];
}

function closeSegment(state: SplitState): void {
  if (state.raw.trim() !== "") state.segments.push({ raw: state.raw, bare: state.bare, quoted: state.quoted });
  state.raw = "";
  state.bare = "";
  state.quoted = [];
}

const BASH_TOKENS = /(\\[^])|'([^']*)'?|"((?:[^"\\]|\\[^])*)"?|>\||([;|&\n])|[^]/g;
const POWERSHELL_TOKENS = /(`[^])|'((?:[^']|'')*)'?|"((?:[^"`]|`[^])*)"?|([;|&\n])|[^]/g;

/** Dzieli polecenie na człony w miejscach `;`, `|`, `&` i końca wiersza poza napisami. */
function splitCommand(command: string, dialect: CommandDialect): Segment[] {
  const state: SplitState = { segments: [], raw: "", bare: "", quoted: [] };
  for (const token of command.matchAll(dialect === "bash" ? BASH_TOKENS : POWERSHELL_TOKENS)) {
    const text = token[0];
    const inner = token[2] ?? token[3];
    if (token[4] !== undefined) {
      closeSegment(state);
      continue;
    }
    state.raw += text;
    if (inner !== undefined) {
      state.quoted.push(inner.replace(/[\\`]([^])/g, "$1"));
      state.bare += text.charAt(0) + " ".repeat(inner.length) + text.slice(1 + inner.length);
    } else {
      state.bare += token[1] === undefined ? text : "  ";
    }
  }
  closeSegment(state);
  return state.segments;
}

/** Argumenty członu po nazwie polecenia: napisy bez cudzysłowów. */
function argumentsOf(segment: Segment, pattern: RegExp): string[] {
  const from = pattern.exec(segment.bare)?.index ?? 0;
  const words: string[] = [];
  for (const match of segment.raw.slice(from).matchAll(/"((?:[^"\\]|\\.)*)"|'([^']*)'|(\S+)/g)) words.push(match[1] ?? match[2] ?? match[3] ?? "");
  return words.slice(words.findIndex((word) => COMMAND_WORD.test(word.replace(/^.*\//, ""))) + 1);
}

/** Cel z grupy 1 wzorca, odczytany z brzmienia oryginalnego (napis w cudzysłowie w całości). */
function capturedTarget(pattern: RegExp, segment: Segment): string[] {
  const match = pattern.exec(segment.bare);
  const captured = match?.[1];
  if (match === null || captured === undefined) return [];
  const start = match.index + match[0].length - captured.length;
  const quote = segment.raw.charAt(start);
  const close = quote === "'" || quote === '"' ? segment.raw.indexOf(quote, start + 1) : -1;
  const target = close === -1 ? segment.raw.slice(start, start + captured.length) : segment.raw.slice(start + 1, close);
  return target === "" || DEVICE_TARGET.test(target) ? [] : [target];
}

function targetsOf(pattern: CommandPattern, segment: Segment): string[] {
  if (pattern.targets === "none") return [];
  if (pattern.targets === "capture") return capturedTarget(pattern.pattern, segment);
  const words = argumentsOf(segment, pattern.pattern);
  const plain: string[] = [];
  const valued = pattern.targets === "after_script" ? /^-[a-zA-Z]*[ef]$/ : pattern.dialect === "powershell" ? /^-(?:Include|Exclude|Filter|Encoding|Value)$/i : /^-s$/;
  let skipNext = false;
  let scriptSeen = pattern.targets !== "after_script" || words.some((word) => /^-[a-zA-Z]*[ef]$/.test(word));
  for (const word of words) {
    if (skipNext) {
      skipNext = false;
    } else if (word.startsWith("-")) {
      skipNext = valued.test(word);
    } else if (!scriptSeen) {
      scriptSeen = true;
    } else {
      plain.push(word);
    }
  }
  return plain;
}

/** Trafienia wzorców sprawdzanych na pojedynczym członie polecenia. */
function segmentHits(segment: Segment, patterns: readonly CommandPattern[], hits: CommandHit[]): void {
  for (const pattern of patterns) {
    if (!pattern.pattern.test(segment.bare)) continue;
    const targets = targetsOf(pattern, segment);
    if (pattern.targets === "capture" && targets.length === 0) continue;
    const mass = pattern.mass || targets.length > 1 || targets.some((target) => GLOB_CHARS.test(target));
    hits.push({ id: pattern.id, effect: pattern.effect, mass, description: pattern.description, fragment: segment.raw.trim(), targets });
  }
}

function inspectSegments(command: string, dialect: CommandDialect, depth: number, hits: CommandHit[]): void {
  const segments = splitCommand(command, dialect);
  const patterns = DESTRUCTIVE_COMMAND_PATTERNS.filter((pattern) => pattern.dialect === "any" || pattern.dialect === dialect);
  const perSegment = patterns.filter((item) => item.whole !== true);
  const whole: Segment = { raw: command.trim(), bare: segments.map((segment) => segment.bare).join(" | "), quoted: [] };
  for (const pattern of patterns.filter((item) => item.whole === true)) {
    if (pattern.pattern.test(whole.bare)) hits.push({ id: pattern.id, effect: pattern.effect, mass: pattern.mass, description: pattern.description, fragment: whole.raw, targets: [] });
  }
  for (const segment of segments) {
    segmentHits(segment, perSegment, hits);
    if (depth < NESTED_DEPTH_MAX && NESTING_COMMAND.test(segment.bare)) for (const inner of segment.quoted) inspectSegments(inner, dialect, depth + 1, hits);
    if (CODE_INTERPRETER.test(segment.bare)) inspectCode(segment.quoted.join("\n"), segment.raw.trim(), hits);
  }
  if (depth === 0 && HEREDOC.test(whole.bare) && CODE_INTERPRETER.test(whole.bare)) inspectCode(command, whole.raw.split("\n")[0] ?? "", hits);
}

/** Kod wbudowany interpretera: usunięcie albo zapis pliku poza narzędziami edycji. */
function inspectCode(code: string, fragment: string, hits: CommandHit[]): void {
  if (CODE_DELETE.test(code)) hits.push({ id: "inline-delete", effect: "delete", mass: false, description: "usuwanie plików w kodzie wbudowanym", fragment, targets: [] });
  if (CODE_WRITE.test(code)) hits.push({ id: "inline-write", effect: "overwrite", mass: false, description: "zapis pliku w kodzie wbudowanym", fragment, targets: [] });
}

/** Wykrywa w poleceniu wzorce o skutku edycji, nadpisania albo usunięcia plików, także w poleceniach zagnieżdżonych w napisach. */
function inspectCommand(command: string, dialect: CommandDialect = "bash"): CommandInspection {
  const found: CommandHit[] = [];
  inspectSegments(plainCommand(command), dialect, 0, found);
  const specific = new Set(found.filter((hit) => SUPERSEDING.has(hit.id)).map((hit) => hit.fragment));
  const hits = found.filter((hit) => !((hit.id === "rm" || hit.id === "remove-item") && specific.has(hit.fragment)));
  return { hits, mass: hits.some((hit) => hit.mass), targets: [...new Set(hits.flatMap((hit) => hit.targets))] };
}

/** Wyróżniony blok alarmu dla polecenia o skutku edycji albo usuwania; pusty napis, gdy polecenie nie pasuje do żadnego wzorca. */
function commandAlarm(inspection: CommandInspection): string {
  if (inspection.hits.length === 0) return "";
  const lines = [ALARM_MARK + ": POLECENIE ZMIENIA ALBO USUWA PLIKI POZA NARZĘDZIAMI EDYCJI !!!"];
  for (const hit of inspection.hits) lines.push("  - " + hit.description + (hit.mass ? " [masowe]" : "") + ": " + hit.fragment.slice(0, 160));
  if (inspection.targets.length > 0) lines.push("Cele: " + inspection.targets.slice(0, 20).join(", "));
  lines.push("!!!");
  return lines.join("\n");
}

export { DESTRUCTIVE_COMMAND_PATTERNS, inspectCommand, commandAlarm };
export type { CommandDialect, CommandEffect, CommandPattern, CommandHit, CommandInspection };
