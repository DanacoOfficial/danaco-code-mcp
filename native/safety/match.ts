// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { ToolError } from "../core/index.ts";
import { detectEol, indentOf, indentUnit, lineAt, lineStarts, splitLines, toEol } from "./text.ts";

/** Tryb, w którym odnaleziono fragment, od najściślejszego: dokładny, końce wierszy, spacje końcowe, wcięcia, białe znaki. */
type MatchMode = "exact" | "eol" | "trailing" | "indent" | "whitespace";

interface TextMatch {
  start: number;
  end: number;
  text: string;
  mode: MatchMode;
  line: number;
  /** Czy dopasowanie obejmuje pełne wiersze (wcięcie zamiennika jest wtedy dostosowywane). */
  wholeLines: boolean;
}

interface ReplaceOptions {
  /** Zamiana wszystkich dopasowań. Domyślnie `false`. */
  all?: boolean;
  /** Numer dopasowania do zamiany, od 1. Domyślnie brak. */
  occurrence?: number;
}

interface ReplaceOutcome {
  text: string;
  mode: MatchMode;
  replaced: number;
  matches: TextMatch[];
}

const TOKENS_MAX = 2000;
const LINE_MODES: readonly MatchMode[] = ["trailing", "indent", "whitespace"];

function escapeRegExp(text: string): string {
  return text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

function normalizeLine(line: string, mode: MatchMode): string {
  if (mode === "trailing") return line.trimEnd();
  if (mode === "indent") return line.trim();
  return line.trim().replace(/\s+/g, " ");
}

function exactMatches(text: string, needle: string, starts: readonly number[]): TextMatch[] {
  const matches: TextMatch[] = [];
  for (let index = text.indexOf(needle); index !== -1; index = text.indexOf(needle, index + needle.length)) {
    matches.push({ start: index, end: index + needle.length, text: needle, mode: "exact", line: lineAt(starts, index), wholeLines: false });
  }
  return matches;
}

function regexMatches(text: string, pattern: RegExp, mode: MatchMode, starts: readonly number[]): TextMatch[] {
  const matches: TextMatch[] = [];
  for (const match of text.matchAll(pattern)) {
    if (match[0] === "") continue;
    matches.push({ start: match.index, end: match.index + match[0].length, text: match[0], mode, line: lineAt(starts, match.index), wholeLines: false });
  }
  return matches;
}

/** Dopasowanie oknem pełnych wierszy po normalizacji zależnej od trybu. */
function windowMatches(text: string, needle: string, mode: MatchMode, starts: readonly number[]): TextMatch[] {
  const wanted = splitLines(needle).map((line) => normalizeLine(line, mode));
  const lines = splitLines(text).map((line) => normalizeLine(line, mode));
  const matches: TextMatch[] = [];
  if (wanted.length === 0 || wanted.every((line) => line === "")) return matches;
  for (let row = 0; row + wanted.length <= lines.length; row += 1) {
    if (!wanted.every((line, offset) => line === lines[row + offset])) continue;
    const start = starts[row] as number;
    const nextStart = starts[row + wanted.length] ?? text.length;
    const end = needle.endsWith("\n") ? nextStart : nextStart - (text.slice(start, nextStart).match(/\r?\n$/)?.[0].length ?? 0);
    matches.push({ start, end, text: text.slice(start, end), mode, line: row + 1, wholeLines: true });
    row += wanted.length - 1;
  }
  return matches;
}

/** Odnajduje fragment w tekście, przechodząc do trybu łagodniejszego dopiero po braku wyniku w ściślejszym. */
function locate(text: string, needle: string): TextMatch[] {
  if (needle === "") return [];
  const starts = lineStarts(text);
  const exact = exactMatches(text, needle, starts);
  if (exact.length > 0) return exact;
  const unified = needle.replace(/\r\n/g, "\n");
  const eol = regexMatches(text, new RegExp(unified.split("\n").map(escapeRegExp).join("\\r?\\n"), "g"), "eol", starts);
  if (eol.length > 0) return eol;
  for (const mode of LINE_MODES) {
    const found = windowMatches(text, unified, mode, starts);
    if (found.length > 0) return found;
  }
  const tokens = unified.trim().split(/\s+/).filter((token) => token !== "");
  if (tokens.length === 0 || tokens.length > TOKENS_MAX) return [];
  return regexMatches(text, new RegExp(tokens.map(escapeRegExp).join("\\s+"), "g"), "whitespace", starts);
}

function firstIndent(text: string): string {
  return indentOf(splitLines(text).find((line) => line.trim() !== "") ?? "");
}

function convertUnit(relative: string, from: string, to: string): string {
  if (from === to || relative === "" || relative.length % from.length !== 0 || relative !== from.repeat(relative.length / from.length)) return relative;
  return to.repeat(relative.length / from.length);
}

/** Przenosi wcięcie zamiennika z układu wzorca do układu dopasowanego miejsca w pliku. */
function reindent(replacement: string, needle: string, match: TextMatch, text: string): string {
  const needleBase = firstIndent(needle);
  const fileBase = firstIndent(match.text);
  const needleUnit = indentUnit(needle + "\n" + replacement);
  const fileUnit = indentUnit(text);
  if (needleBase === fileBase && needleUnit === fileUnit) return replacement;
  return replacement
    .split("\n")
    .map((line) => {
      if (line.trim() === "") return line;
      const lead = indentOf(line);
      const relative = lead.startsWith(needleBase) ? lead.slice(needleBase.length) : "";
      return fileBase + convertUnit(relative, needleUnit, fileUnit) + line.slice(lead.length);
    })
    .join("\n");
}

/** Dopisuje wcięcie wiersza dopasowania do kolejnych wierszy zamiennika, gdy dopasowanie zaczyna się po samym wcięciu. */
function hangingIndent(replacement: string, match: TextMatch, text: string): string {
  const hanging = text.slice(text.lastIndexOf("\n", match.start - 1) + 1, match.start);
  if (hanging === "" || hanging.trim() !== "") return replacement;
  return replacement
    .split("\n")
    .map((line, index) => (index === 0 || line.trim() === "" ? line : hanging + line))
    .join("\n");
}

/** Dostosowuje zamiennik do stylu pliku: końce wierszy zawsze, wcięcia przy dopasowaniu pełnych wierszy w trybie łagodnym albo po samym wcięciu. */
function adaptReplacement(replacement: string, needle: string, match: TextMatch, text: string): string {
  const unified = replacement.replace(/\r\n/g, "\n");
  const reshape = match.wholeLines && match.mode !== "trailing";
  const shaped = reshape ? reindent(unified, needle.replace(/\r\n/g, "\n"), match, text) : match.wholeLines ? unified : hangingIndent(unified, match, text);
  return toEol(shaped, text.includes("\n") ? detectEol(text) : "\n");
}

function chooseMatches(matches: TextMatch[], options: ReplaceOptions): TextMatch[] {
  if (matches.length === 0) throw new ToolError("no_match", "Nie znaleziono fragmentu w pliku, także po pominięciu różnic wcięć, białych znaków i końców wierszy.", "Odczytaj aktualną treść pliku i podaj fragment ponownie.");
  if (options.all === true) return matches;
  if (options.occurrence !== undefined) {
    const chosen = matches[options.occurrence - 1];
    if (chosen === undefined) throw new ToolError("no_match", "Dopasowań jest " + String(matches.length) + ", brak dopasowania numer " + String(options.occurrence) + ".");
    return [chosen];
  }
  if (matches.length > 1) {
    const lines = matches.slice(0, 10).map((match) => String(match.line)).join(", ");
    throw new ToolError("ambiguous_match", "Fragment występuje " + String(matches.length) + " razy (wiersze: " + lines + ").", "Rozszerz fragment o sąsiednie wiersze, wskaż numer dopasowania albo zamień wszystkie.");
  }
  return matches;
}

/** Zamienia fragment odporne na różnice wcięć, białych znaków i końców wierszy, zachowując styl pliku. */
function replaceTolerant(text: string, needle: string, replacement: string, options: ReplaceOptions = {}): ReplaceOutcome {
  const chosen = chooseMatches(locate(text, needle), options);
  const parts: string[] = [];
  let cursor = 0;
  for (const match of chosen) {
    parts.push(text.slice(cursor, match.start), adaptReplacement(replacement, needle, match, text));
    cursor = match.end;
  }
  parts.push(text.slice(cursor));
  return { text: parts.join(""), mode: (chosen[0] as TextMatch).mode, replaced: chosen.length, matches: chosen };
}

export { locate, adaptReplacement, replaceTolerant };
export type { MatchMode, TextMatch, ReplaceOptions, ReplaceOutcome };
