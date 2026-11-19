// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { hostname } from "node:os";
import { join } from "node:path";
import type { EnvSource } from "../core/index.ts";

const NEXUS_CATALOG = "/danaco-nexus/danaco-programs/catalog";
const DEFAULT_EXCHANGE = "/danaco-nexus/danaco-cache/system/programs-jobs";
const DATA_DIRECTORY = join(import.meta.dir, "data");

type CardGate = "block" | "warn" | "off";

/** Ustawienia programu odczytane ze środowiska wywołania; nazwy zmiennych katalogu są zgodne z MCP. */
interface ProgramsSettings {
  nexus: string;
  remote: boolean;
  catalog: string;
  nexusCatalog: string;
  exchange: string;
  assignmentFile: string;
  subcategoriesFile: string;
  lineChars: number;
  runParallel: number;
  cardGate: CardGate;
  login: boolean;
  syncIntervalMs: number;
  syncRetryMs: number;
}

function numberSetting(env: EnvSource, name: string, fallback: number, minimum: number): number {
  const value = Number(env["DANACO_TOOLS_PROGRAMS_" + name] ?? "");
  return Number.isFinite(value) && value >= minimum && env["DANACO_TOOLS_PROGRAMS_" + name] !== "" ? Math.floor(value) : fallback;
}

function cardGate(env: EnvSource): CardGate {
  const value = (env["DANACO_TOOLS_PROGRAMS_CARD_GATE"] ?? "").toLowerCase();
  return value === "warn" || value === "off" ? value : "block";
}

/** `area` to obszar programu w katalogu sesji; w trybie zdalnym leży w nim kopia katalogu. */
function readProgramsSettings(env: EnvSource, area: string): ProgramsSettings {
  const nexus = env["DANACO_NEXUS_HOST"] || "danaco-nexus";
  const mode = (env["DANACO_PROGRAMS_MODE"] ?? "").toLowerCase() || (hostname() === nexus ? "local" : "remote");
  const remote = mode !== "local";
  return {
    nexus,
    remote,
    catalog: env["DANACO_CATALOG"] || (remote ? join(area, "catalog") : NEXUS_CATALOG),
    nexusCatalog: env["DANACO_TOOLS_PROGRAMS_NEXUS_CATALOG"] || NEXUS_CATALOG,
    exchange: env["DANACO_EXCHANGE_DIR"] || DEFAULT_EXCHANGE,
    assignmentFile: env["DANACO_ASSIGNMENT"] ?? "",
    subcategoriesFile: env["DANACO_TOOLS_PROGRAMS_SUBCATEGORIES_FILE"] || join(DATA_DIRECTORY, "subcategories.json"),
    lineChars: numberSetting(env, "LINE_CHARS", 90, 20),
    runParallel: numberSetting(env, "RUN_PARALLEL", 1, 1),
    cardGate: cardGate(env),
    login: (env["DANACO_TOOLS_PROGRAMS_RUN_LOGIN"] ?? "1") !== "0",
    syncIntervalMs: numberSetting(env, "SYNC_INTERVAL_S", 600, 0) * 1000,
    syncRetryMs: numberSetting(env, "SYNC_RETRY_S", 180, 0) * 1000,
  };
}

export { NEXUS_CATALOG, DATA_DIRECTORY, readProgramsSettings };
export type { ProgramsSettings, CardGate };
