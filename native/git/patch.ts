// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { sha256 } from "../safety/index.ts";
import { signed } from "./common.ts";

interface Hunk {
  header: string;
  oldStart: number;
  oldCount: number;
  newStart: number;
  newCount: number;
  lines: string[];
  added: number;
  removed: number;
}

type FileStatus = "A" | "D" | "M" | "R";

/** Zmiana jednego pliku: nagłówek różnicy, fragmenty i liczniki wierszy. */
interface PatchFile {
  path: string;
  from: string;
  status: FileStatus;
  binary: boolean;
  header: string[];
  hunks: Hunk[];
  added: number;
  removed: number;
}

interface AddedLine {
  line: number;
  text: string;
}

interface RenderOptions {
  statOnly?: boolean;
  hidden?: number;
  moved?: boolean;
  quiet?: boolean;
}

const HUNK = /^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@/;
const LOCKS = new Set(["package-lock.json", "bun.lock", "bun.lockb", "yarn.lock", "pnpm-lock.yaml", "Cargo.lock", "poetry.lock", "uv.lock", "go.sum", "composer.lock", "Gemfile.lock", "flake.lock"]);
const GENERATED = [/\.min\.(js|css)$/, /\.map$/, /\.snap$/, /\.pb\.go$/, /_pb2\.py$/, /\.generated\./, /(^|\/)(dist|build|node_modules|vendor|__snapshots__)\//];
const MOVED_MIN_LINES = 3;

function emptyFile(header: string): PatchFile {
  const path = /^diff --git a\/(.*) b\/\1$/.exec(header)?.[1] ?? "";
  return { path, from: "", status: "M", binary: false, header: [header], hunks: [], added: 0, removed: 0 };
}

function readHeaderLine(file: PatchFile, line: string): void {
  if (line.startsWith("new file mode")) file.status = "A";
  else if (line.startsWith("deleted file mode")) file.status = "D";
  else if (line.startsWith("rename from ")) {
    file.status = "R";
    file.from = line.slice(12);
  } else if (line.startsWith("rename to ")) file.path = line.slice(10);
  else if (line.startsWith("+++ b/")) file.path = line.slice(6);
  else if (line.startsWith("--- a/") && file.path === "") file.path = line.slice(6);
  else if (line.startsWith("Binary files ") || line === "GIT binary patch") file.binary = true;
}

function openHunk(line: string, match: RegExpExecArray): Hunk {
  return { header: line, oldStart: Number(match[1]), oldCount: Number(match[2] ?? 1), newStart: Number(match[3]), newCount: Number(match[4] ?? 1), lines: [], added: 0, removed: 0 };
}

function readHunkLine(file: PatchFile, hunk: Hunk, line: string): void {
  hunk.lines.push(line);
  if (line.startsWith("+")) {
    hunk.added += 1;
    file.added += 1;
  } else if (line.startsWith("-")) {
    hunk.removed += 1;
    file.removed += 1;
  }
}

/** Dzieli różnicę unified na pliki i fragmenty. */
function splitPatch(patch: string): PatchFile[] {
  const files: PatchFile[] = [];
  const lines = patch.split("\n");
  if (lines[lines.length - 1] === "") lines.pop();
  let file: PatchFile | undefined;
  let hunk: Hunk | undefined;
  for (const line of lines) {
    if (line.startsWith("diff --git ")) {
      file = emptyFile(line);
      hunk = undefined;
      files.push(file);
      continue;
    }
    if (file === undefined) continue;
    const match = HUNK.exec(line);
    if (match !== null) {
      hunk = openHunk(line, match);
      file.hunks.push(hunk);
    } else if (hunk === undefined) {
      file.header.push(line);
      readHeaderLine(file, line);
    } else readHunkLine(file, hunk, line);
  }
  return files;
}

/** Wiersze dodane fragmentu z numerami w nowej wersji pliku. */
function addedLines(hunk: Hunk): AddedLine[] {
  const result: AddedLine[] = [];
  let line = hunk.newStart;
  for (const entry of hunk.lines) {
    if (entry.startsWith("+")) result.push({ line, text: entry.slice(1) });
    if (!entry.startsWith("-") && !entry.startsWith("\\")) line += 1;
  }
  return result;
}

/** Rodzaj pliku zwijanego do jednego wiersza albo pusty napis. */
function noiseKind(file: PatchFile): string {
  if (file.binary) return "binarny";
  const name = file.path.split("/").pop() ?? "";
  if (LOCKS.has(name)) return "blokada zależności";
  return GENERATED.some((pattern) => pattern.test(file.path)) ? "generowany" : "";
}

function fileLabel(file: PatchFile): string {
  const name = file.status === "R" && file.from !== "" ? file.from + "→" + file.path : file.path;
  const noise = noiseKind(file);
  return file.status + " " + name + (file.binary ? "" : " " + signed(file.added, file.removed)) + (noise === "" ? "" : " (zwinięty: " + noise + ")");
}

/** Odcisk fragmentu: sześć znaków skrótu treści, odporny na przesunięcie numerów wierszy. */
function hunkHash(hunk: Hunk): string {
  return sha256(hunk.lines.join("\n")).slice(0, 6);
}

function hunkId(file: PatchFile, index: number): string {
  const hunk = file.hunks[index];
  return file.path + "#" + String(index + 1) + (hunk === undefined ? "" : ":" + hunkHash(hunk));
}

/** Składa poprawną różnicę jednego pliku z wybranych fragmentów. */
function buildPatch(file: PatchFile, hunks: readonly Hunk[]): string {
  return [...file.header, ...hunks.flatMap((hunk) => [hunk.header, ...hunk.lines])].join("\n") + "\n";
}

interface Run {
  hunk: Hunk;
  file: PatchFile;
  start: number;
  length: number;
  sign: string;
  line: number;
  key: string;
}

function hunkRuns(file: PatchFile, hunk: Hunk): Run[] {
  const runs: Run[] = [];
  let oldLine = hunk.oldStart;
  let newLine = hunk.newStart;
  let index = 0;
  while (index < hunk.lines.length) {
    const sign = (hunk.lines[index] ?? "")[0] ?? " ";
    let end = index;
    while (end < hunk.lines.length && (hunk.lines[end] ?? "")[0] === sign) end += 1;
    const length = end - index;
    if ((sign === "+" || sign === "-") && length >= MOVED_MIN_LINES) {
      const key = hunk.lines.slice(index, end).map((line) => line.slice(1).trim()).join("\n");
      if (key.replace(/\s/g, "").length > 0) runs.push({ hunk, file, start: index, length, sign, line: sign === "+" ? newLine : oldLine, key });
    }
    if (sign !== "+") oldLine += sign === "\\" ? 0 : length;
    if (sign !== "-") newLine += sign === "\\" ? 0 : length;
    index = end;
  }
  return runs;
}

/** Zastępuje bloki przeniesione (usunięte w jednym miejscu, dodane w innym) jednym wierszem opisu; zwraca liczbę bloków. */
function markMoved(files: PatchFile[]): number {
  const runs = files.flatMap((file) => file.hunks.flatMap((hunk) => hunkRuns(file, hunk)));
  const removed = new Map<string, Run>();
  for (const run of runs) if (run.sign === "-" && !removed.has(run.key)) removed.set(run.key, run);
  const pairs: Array<[Run, Run]> = [];
  for (const run of runs) {
    const source = run.sign === "+" ? removed.get(run.key) : undefined;
    if (source === undefined) continue;
    removed.delete(run.key);
    pairs.push([source, run]);
  }
  const replacements = pairs.flatMap(([source, target]) => [
    { run: source, note: "~ przeniesiono " + String(source.length) + " w. → " + target.file.path + ":" + String(target.line) },
    { run: target, note: "~ przeniesiono " + String(target.length) + " w. ← " + source.file.path + ":" + String(source.line) },
  ]);
  replacements.sort((left, right) => right.run.start - left.run.start);
  for (const { run, note } of replacements) run.hunk.lines.splice(run.start, run.length, note);
  return pairs.length;
}

/** Zostawia fragmenty obejmujące wskazany zakres wierszy nowej wersji pliku. */
function hunksInRange(file: PatchFile, firstLine: number, lastLine: number): Hunk[] {
  return file.hunks.filter((hunk) => hunk.newStart <= lastLine && hunk.newStart + Math.max(hunk.newCount, 1) - 1 >= firstLine);
}

function totals(files: readonly PatchFile[]): { added: number; removed: number } {
  return files.reduce((sum, file) => ({ added: sum.added + file.added, removed: sum.removed + file.removed }), { added: 0, removed: 0 });
}

function summaryLine(files: readonly PatchFile[], hidden: number, moved: number): string {
  const sum = totals(files);
  return "pliki " + String(files.length) + " | " + signed(sum.added, sum.removed) + (moved > 0 ? " | przeniesione bloki " + String(moved) : "") + (hidden > 0 ? " | ukryte polityką " + String(hidden) : "");
}

/** Zwięzła postać różnicy: wiersz sumy, zestawienie plików, potem fragmenty bez nagłówków git; pliki generowane, blokad i binarne w jednym wierszu. */
function renderFiles(files: PatchFile[], options: RenderOptions = {}): string {
  const hidden = options.hidden ?? 0;
  if (files.length === 0) return hidden > 0 ? "brak zmian | ukryte polityką " + String(hidden) : "brak zmian";
  const moved = options.moved === true ? markMoved(files) : 0;
  const lines = [summaryLine(files, hidden, moved)];
  if (options.quiet === true) return lines.join("\n");
  const single = files.length === 1;
  if (!single || options.statOnly === true) lines.push(...files.map(fileLabel));
  if (options.statOnly === true) return lines.join("\n");
  for (const file of files) {
    if (noiseKind(file) !== "") {
      if (single) lines.push(fileLabel(file));
      continue;
    }
    lines.push(single ? fileLabel(file) : "--- " + file.path);
    for (const hunk of file.hunks) lines.push(hunk.header, ...hunk.lines);
  }
  return lines.join("\n");
}

/** Czyta wynik `--numstat -z` jako pliki bez fragmentów. */
function parseNumstat(output: string): PatchFile[] {
  const files: PatchFile[] = [];
  const records = output.split("\0");
  for (let index = 0; index < records.length; index += 1) {
    const match = /^(-|\d+)\t(-|\d+)\t(.*)$/s.exec(records[index] ?? "");
    if (match === null) continue;
    const binary = match[1] === "-";
    const file: PatchFile = { path: match[3] ?? "", from: "", status: "M", binary, header: [], hunks: [], added: binary ? 0 : Number(match[1]), removed: binary ? 0 : Number(match[2]) };
    if (file.path === "") {
      file.from = records[index + 1] ?? "";
      file.path = records[index + 2] ?? "";
      file.status = "R";
      index += 2;
    }
    files.push(file);
  }
  return files;
}

function fileData(file: PatchFile): Record<string, unknown> {
  return { path: file.path, from: file.from, status: file.status, binary: file.binary, added: file.added, removed: file.removed, hunks: file.hunks.length };
}

export { splitPatch, addedLines, noiseKind, fileLabel, hunkHash, hunkId, buildPatch, markMoved, hunksInRange, totals, renderFiles, parseNumstat, fileData };
export type { Hunk, PatchFile, FileStatus, AddedLine, RenderOptions };
