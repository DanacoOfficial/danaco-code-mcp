// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { mkdirSync, writeFileSync } from "node:fs";
import { dirname } from "node:path";
import { ArchiveError, unpackArchive } from "../archive.ts";
import type { ArchiveLimits, UnpackResult } from "../archive.ts";
import type { VmRequest } from "../requests.ts";
import { CloudError } from "./connection.ts";

interface Outcome {
  code: number;
  stdout: string;
  stderr: string;
  timedOut?: boolean;
}

type Fields = Record<string, unknown>;

function isFields(value: unknown): value is Fields {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

/** Pole `wynik` udanej odpowiedzi jako dokument JSON, jak wypisuje je klient maszyn Danaco. */
function success(result: unknown, warnings = ""): Outcome {
  return { code: 0, stdout: JSON.stringify(result ?? null, null, 2), stderr: warnings };
}

function refusal(message: string): CloudError {
  return new CloudError("refused", message);
}

function poolHeader(pool: string, request: VmRequest, op: string, fields: Fields = {}): Fields {
  return { strefa: pool, ...(request.vmSession === "" ? {} : { zadanie: request.vmSession }), op, ...fields };
}

function writeFile(path: string, data: Uint8Array): void {
  mkdirSync(dirname(path), { recursive: true });
  writeFileSync(path, data);
}

/** Rozpakowuje archiwum odpowiedzi z zastąpieniem zwykłych plików; archiwum odrzucone jest błędem bez zapisu. */
async function unpackInto(data: Uint8Array | undefined, directory: string, limits: ArchiveLimits, what: string): Promise<UnpackResult> {
  if (data === undefined) throw refusal("usługa nie przesłała archiwum " + what);
  try {
    return await unpackArchive(data, directory, limits, true);
  } catch (error) {
    if (error instanceof ArchiveError) throw new CloudError("archive", "pobrane wyniki odrzucone: " + error.message);
    throw error;
  }
}

export { isFields, success, refusal, poolHeader, writeFile, unpackInto };
export type { Outcome, Fields };
