// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { randomUUID } from "node:crypto";
import { mkdirSync, statSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { ArchiveError, packDirectory, unpackArchive } from "../archive.ts";
import type { ArchiveLimits } from "../archive.ts";
import { isPng } from "../png.ts";
import type { OperationOf } from "../requests.ts";
import { MEGABYTE } from "./settings.ts";
import { checked, readExchange, remainingMs, runtime, StudioError, writeExchange } from "./studio-host.ts";
import type { StudioRun } from "./studio-host.ts";
import { brokerProfile } from "./studio-session.ts";
import type { Session } from "./studio-session.ts";

const SHEET_ID = /^[0-9]{8}-[0-9]{6}-[0-9a-f]{6}$/;

function parseResponse(text: string, what: string): Record<string, unknown> {
  try {
    const value: unknown = JSON.parse(text.trim().split("\n").pop() ?? "");
    if (typeof value === "object" && value !== null && !Array.isArray(value)) return value as Record<string, unknown>;
  } catch {
    throw new StudioError(what + ": sandbox zwrócił nieczytelną odpowiedź");
  }
  throw new StudioError(what + ": sandbox zwrócił nieczytelną odpowiedź");
}

function exchangeDirectory(session: Session): string {
  return join(session.dir, "wymiana");
}

function inContainer(run: StudioRun, name: string): string {
  return run.settings.EXCHANGE_DIR + "/" + name;
}

/** Usuwa plik wymiany po stronie kontenera; niepowodzenie zostaje ostrzeżeniem, bo plik nie wpływa na wynik. */
async function dropExchange(run: StudioRun, session: Session, name: string): Promise<void> {
  const outcome = await runtime(run, ["exec", session.record.kontener, "rm", "-f", "--", inContainer(run, name)]);
  if (outcome.exitCode !== 0) run.warnings.push("plik wymiany " + name + " nie został usunięty z sandboxa");
}

/** Pliki z katalogu pracy spakowane w sandboxie (bez dowiązań i pamięci podręcznej Pythona) i odczytane bezpiecznie przez hosta. */
async function fetchArchive(run: StudioRun, session: Session, paths: readonly string[], maxMb: number): Promise<{ data: Uint8Array; response: Record<string, unknown> }> {
  const name = randomUUID() + ".tar.gz";
  const outcome = await checked(run, ["exec", session.record.kontener, run.settings.PROGRAM_PATH, "pobierz", inContainer(run, name), ...paths], "pakowanie wyników w sandboxie", {
    timeoutS: run.local.call.settings.numbers.TRANSFER_TIMEOUT_S,
  });
  const response = parseResponse(outcome.stdout, "pakowanie wyników");
  try {
    return { data: readExchange(join(exchangeDirectory(session), name), maxMb * MEGABYTE), response };
  } finally {
    await dropExchange(run, session, name);
  }
}

async function unpackInto(data: Uint8Array, target: string, limits: ArchiveLimits, overwrite: boolean, what: string): Promise<{ files: number; size: number }> {
  try {
    mkdirSync(target, { recursive: true });
    return await unpackArchive(data, target, limits, overwrite);
  } catch (error) {
    if (error instanceof ArchiveError) throw new StudioError(what + " odrzucone: " + error.message);
    throw error;
  }
}

async function uploadFiles(run: StudioRun, session: Session): Promise<Record<string, unknown>> {
  const operation = run.local.call.request.operation as OperationOf<"upload">;
  let packed: Awaited<ReturnType<typeof packDirectory>>;
  try {
    packed = await packDirectory(operation.sourceDir, { maxBytes: run.settings.UPLOAD_MAX_MB * MEGABYTE, maxFiles: run.local.call.settings.numbers.UPLOAD_MAX_FILES });
  } catch (error) {
    if (error instanceof ArchiveError) throw new StudioError("archiwum odrzucone: " + error.message);
    throw error;
  }
  const name = writeExchange(exchangeDirectory(session), ".tar.gz", packed.bytes);
  run.local.call.progress("kopiowanie " + packed.files + " plików do " + run.settings.WORK_DIR);
  await checked(run, ["exec", session.record.kontener, run.settings.PROGRAM_PATH, "przeslij", inContainer(run, name), operation.replace ? "1" : "0"], "przesłanie plików", {
    timeoutS: run.local.call.settings.numbers.TRANSFER_TIMEOUT_S,
  });
  return {
    plikow: packed.files,
    bajtow: packed.size,
    katalog_pracy: run.settings.WORK_DIR,
    zastapiono: operation.replace,
    ...(packed.skipped.length === 0 ? {} : { pominiete: packed.skipped.slice(0, run.settings.SKIPPED_MAX) }),
  };
}

async function downloadFiles(run: StudioRun, session: Session): Promise<Record<string, unknown>> {
  const operation = run.local.call.request.operation as OperationOf<"download">;
  if (operation.paths.length === 0 || operation.paths.length > run.settings.PATHS_MAX) throw new StudioError("podaj od 1 do " + run.settings.PATHS_MAX + " ścieżek wyników względem " + run.settings.WORK_DIR);
  const { data, response } = await fetchArchive(run, session, operation.paths, run.settings.RESULTS_MAX_MB);
  const unpacked = await unpackInto(data, operation.targetDir, { maxBytes: run.settings.RESULTS_MAX_MB * MEGABYTE, maxFiles: run.settings.RESULTS_MAX_FILES }, true, "wyniki");
  const skipped = Array.isArray(response["pominiete"]) ? response["pominiete"].map(String) : [];
  const cache = typeof response["pamiec_podreczna"] === "number" ? response["pamiec_podreczna"] : 0;
  return { plikow: unpacked.files, bajtow: unpacked.size, pominiete: skipped.slice(0, run.settings.SKIPPED_MAX), ...(cache > 0 ? { pominieta_pamiec_podreczna: cache } : {}) };
}

function writeHostFile(path: string, data: Uint8Array): void {
  mkdirSync(dirname(path), { recursive: true });
  writeFileSync(path, data);
}

function isDirectory(path: string): boolean {
  try {
    return statSync(path).isDirectory();
  } catch {
    return false;
  }
}

/** Arkusz podglądu bieżącej pracy albo wskazanego pliku; obraz PNG trafia do `targetFile` (w katalogu pod nazwą `studio-arkusz-<id>.png`). */
async function buildSheet(run: StudioRun, session: Session): Promise<Record<string, unknown>> {
  const operation = run.local.call.request.operation as OperationOf<"sheet">;
  const settings = run.settings;
  const image = operation.targetFile !== "";
  const name = image ? randomUUID() + ".png" : "";
  const settleMax = Math.max(0, Math.min(settings.SHEET_SETTLE_MAX_S, remainingMs(run) / 1000 - settings.SHEET_TOOL_TIMEOUT_S));
  const order = {
    wyjscie: image ? inContainer(run, name) : "",
    plik: operation.file,
    tylko_stan: !image,
    profil: brokerProfile(session.record.profil),
    stabilizacja_s: settings.SHEET_SETTLE_S,
    stabilizacja_maks_s: settleMax,
  };
  const outcome = await checked(run, ["exec", session.record.kontener, settings.PROGRAM_PATH, "arkusz", JSON.stringify(order)], "arkusz podglądu", { timeoutS: Math.max(1, remainingMs(run) / 1000) });
  const description = parseResponse(outcome.stdout, "arkusz podglądu");
  if (!SHEET_ID.test(String(description["arkusz_id"]))) throw new StudioError("sandbox zwrócił niepoprawny opis arkusza");
  const result: Record<string, unknown> = {
    arkusz_id: description["arkusz_id"],
    czas: description["czas"],
    profil: brokerProfile(session.record.profil),
    zrodlo: String(description["zrodlo"] ?? "").slice(0, 300),
    ...Object.fromEntries(["czas_generowania_s", "opoznienie_od_zapisu_s"].filter((key) => typeof description[key] === "number").map((key) => [key, description[key]])),
    ocena: typeof description["ocena"] === "object" && description["ocena"] !== null ? description["ocena"] : {},
    uzupelnienie: typeof description["uzupelnienie"] === "object" && description["uzupelnienie"] !== null ? description["uzupelnienie"] : {},
    pliki_dodatkowe: typeof description["pliki_dodatkowe"] === "object" && description["pliki_dodatkowe"] !== null ? description["pliki_dodatkowe"] : {},
  };
  if (!image) return result;
  let png: Uint8Array;
  try {
    png = readExchange(join(exchangeDirectory(session), name), settings.SHEET_MAX_MB * MEGABYTE);
  } finally {
    await dropExchange(run, session, name);
  }
  if (!isPng(png)) throw new StudioError("sandbox zwrócił obraz arkusza, który nie jest poprawnym PNG");
  const target = isDirectory(operation.targetFile) ? join(operation.targetFile, "studio-arkusz-" + String(description["arkusz_id"]) + ".png") : operation.targetFile;
  writeHostFile(target, png);
  return { ...result, plik: target };
}

export { parseResponse, fetchArchive, unpackInto, uploadFiles, downloadFiles, writeHostFile, buildSheet };
