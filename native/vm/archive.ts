// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { randomUUID } from "node:crypto";
import { closeSync, constants, lstatSync, mkdirSync, openSync, readdirSync, readFileSync, renameSync, writeSync } from "node:fs";
import { join } from "node:path";

const FORBIDDEN_CHARACTERS = /[\x00-\x1f<>:"|?*\\]/;
const NAME_MAX = 200;
const MEGABYTE = 1024 * 1024;
const GZIP_LEVEL = 3;
const FILE_MODE = 0o664;
const BLOCK = 512;
const NAME_FIELD = { start: 0, length: 100 };
const SIZE_FIELD = { start: 124, length: 12 };
const TYPE_OFFSET = 156;
/** Typy wpisów odrzucane razem z całym archiwum: dowiązanie twarde i symboliczne, urządzenia, potok. */
const REFUSED_TYPES = new Set(["1", "2", "3", "4", "6"]);

class ArchiveError extends Error {}

interface ArchiveLimits {
  maxBytes: number;
  maxFiles: number;
}

interface PackResult {
  bytes: Uint8Array;
  files: number;
  size: number;
  skipped: string[];
}

interface UnpackResult {
  files: number;
  size: number;
}

interface Collected {
  entries: Record<string, Uint8Array>;
  files: number;
  size: number;
  skipped: string[];
}

/** Ścieżka względna bez `..`, bez korzenia i bez znaków, których Windows nie przyjmie w nazwie. */
function relativeParts(text: string): string[] {
  const normalized = text.replaceAll("\\", "/").trim();
  if (normalized === "" || normalized.startsWith("/") || /^[A-Za-z]:/.test(normalized)) throw new ArchiveError("ścieżka musi być względna: " + JSON.stringify(text));
  const parts = normalized.split("/").filter((part) => part !== "" && part !== ".");
  if (parts.length === 0 || parts.includes("..")) throw new ArchiveError("ścieżka nie może wychodzić poza katalog: " + JSON.stringify(text));
  for (const part of parts) {
    if (FORBIDDEN_CHARACTERS.test(part) || part.endsWith(" ") || part.endsWith(".") || part.length > NAME_MAX) throw new ArchiveError("niedozwolona nazwa w ścieżce: " + JSON.stringify(part));
  }
  return parts;
}

function megabytes(bytes: number): number {
  return Math.floor(bytes / MEGABYTE);
}

function readRegular(path: string): Uint8Array {
  const descriptor = openSync(path, constants.O_RDONLY | constants.O_NOFOLLOW);
  try {
    return readFileSync(descriptor);
  } finally {
    closeSync(descriptor);
  }
}

/** Zwykłe pliki katalogu w porządku nazw; dowiązania i pliki specjalne trafiają do wykazu pominiętych. */
function collect(source: string, prefix: string, limits: ArchiveLimits, found: Collected): void {
  for (const name of readdirSync(source).sort()) {
    const path = join(source, name);
    const relative = prefix === "" ? name : prefix + "/" + name;
    const stat = lstatSync(path);
    if (stat.isDirectory()) {
      collect(path, relative, limits, found);
      continue;
    }
    if (!stat.isFile()) {
      found.skipped.push(relative);
      continue;
    }
    found.size += stat.size;
    if (found.size > limits.maxBytes) throw new ArchiveError("pliki przekraczają limit " + megabytes(limits.maxBytes) + " MB");
    found.files += 1;
    if (found.files > limits.maxFiles) throw new ArchiveError("za dużo plików (ponad " + limits.maxFiles + ")");
    found.entries[relative] = readRegular(path);
  }
}

/** Pakuje zwykłe pliki katalogu do tar.gz (bez `compress` do zwykłego tar) bez wchodzenia w dowiązania. */
async function packDirectory(source: string, limits: ArchiveLimits, compress = true): Promise<PackResult> {
  const found: Collected = { entries: {}, files: 0, size: 0, skipped: [] };
  collect(source, "", limits, found);
  const archive = new Bun.Archive(found.entries, compress ? { compress: "gzip", level: GZIP_LEVEL } : {});
  return { bytes: await archive.bytes(), files: found.files, size: found.size, skipped: found.skipped };
}

function fieldText(header: Uint8Array, field: { start: number; length: number }): string {
  const bytes = header.subarray(field.start, field.start + field.length);
  const end = bytes.indexOf(0);
  return new TextDecoder().decode(end < 0 ? bytes : bytes.subarray(0, end));
}

function entrySize(header: Uint8Array): number {
  const bytes = header.subarray(SIZE_FIELD.start, SIZE_FIELD.start + SIZE_FIELD.length);
  if (((bytes[0] ?? 0) & 0x80) !== 0) return bytes.subarray(1).reduce((total, byte) => total * 256 + byte, 0);
  const text = fieldText(header, SIZE_FIELD).trim();
  const size = text === "" ? 0 : Number.parseInt(text, 8);
  if (!Number.isFinite(size) || size < 0) throw new ArchiveError("uszkodzony nagłówek archiwum: " + JSON.stringify(fieldText(header, NAME_FIELD)));
  return size;
}

/** Przegląd nagłówków tar przed zapisem czegokolwiek: dowiązanie albo plik specjalny odrzuca całe archiwum. */
function refuseSpecialEntries(data: Uint8Array): void {
  const tar = data[0] === 0x1f && data[1] === 0x8b ? Bun.gunzipSync(new Uint8Array(data)) : data;
  for (let offset = 0; offset + BLOCK <= tar.length; ) {
    const header = tar.subarray(offset, offset + BLOCK);
    if (header.every((byte) => byte === 0)) return;
    if (REFUSED_TYPES.has(String.fromCharCode(header[TYPE_OFFSET] ?? 0))) throw new ArchiveError("archiwum zawiera dowiązanie albo plik specjalny: " + JSON.stringify(fieldText(header, NAME_FIELD)));
    offset += BLOCK + Math.ceil(entrySize(header) / BLOCK) * BLOCK;
  }
}

async function archiveFiles(data: Uint8Array): Promise<Map<string, File>> {
  try {
    refuseSpecialEntries(data);
    return await new Bun.Archive(data).files();
  } catch (error) {
    if (error instanceof ArchiveError) throw error;
    throw new ArchiveError("archiwum nieczytelne: " + (error instanceof Error ? error.message : String(error)));
  }
}

function refuseLinks(target: string, parts: readonly string[]): void {
  let current = target;
  for (const part of parts.slice(0, -1)) {
    current = join(current, part);
    const stat = lstatSync(current, { throwIfNoEntry: false });
    if (stat === undefined) return;
    if (stat.isSymbolicLink()) throw new ArchiveError("dowiązanie na ścieżce: " + current);
  }
}

function writeExclusive(path: string, data: Uint8Array): void {
  const descriptor = openSync(path, constants.O_WRONLY | constants.O_CREAT | constants.O_EXCL | constants.O_NOFOLLOW, FILE_MODE);
  try {
    let offset = 0;
    while (offset < data.byteLength) offset += writeSync(descriptor, data, offset);
  } finally {
    closeSync(descriptor);
  }
}

/** Zastąpienie przez zmianę nazwy pliku tymczasowego: dowiązanie twarde w katalogu docelowym nie przenosi zapisu dalej. */
function writeEntry(path: string, data: Uint8Array, overwrite: boolean): void {
  if (!overwrite || lstatSync(path, { throwIfNoEntry: false })?.isFile() !== true) {
    writeExclusive(path, data);
    return;
  }
  const temporary = path + ".part-" + randomUUID();
  writeExclusive(temporary, data);
  renameSync(temporary, path);
}

/** Rozpakowuje tar albo tar.gz po sprawdzeniu wszystkich nazw i limitów; `overwrite` zastępuje wyłącznie zwykłe pliki. */
async function unpackArchive(data: Uint8Array, target: string, limits: ArchiveLimits, overwrite: boolean): Promise<UnpackResult> {
  const files = await archiveFiles(data);
  if (files.size > limits.maxFiles) throw new ArchiveError("za dużo plików w archiwum (ponad " + limits.maxFiles + ")");
  const checked: [string[], File][] = [];
  let size = 0;
  for (const [name, file] of files) {
    size += file.size;
    if (size > limits.maxBytes) throw new ArchiveError("archiwum przekracza limit " + megabytes(limits.maxBytes) + " MB");
    checked.push([relativeParts(name), file]);
  }
  mkdirSync(target, { recursive: true });
  for (const [parts, file] of checked) {
    refuseLinks(target, parts);
    mkdirSync(join(target, ...parts.slice(0, -1)), { recursive: true });
    writeEntry(join(target, ...parts), new Uint8Array(await file.arrayBuffer()), overwrite);
  }
  return { files: checked.length, size };
}

export { ArchiveError, relativeParts, packDirectory, unpackArchive };
export type { ArchiveLimits, PackResult, UnpackResult };
