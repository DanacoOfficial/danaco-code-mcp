// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { readFileSync } from "node:fs";
import type { Scenario, ScenarioFile, SideCall } from "./types.ts";

const DEFAULT_REPEAT = 5;
const DEFAULT_WARMUP = 1;
const SCENARIO_ID = /^[a-z0-9][a-z0-9-]*$/;
const PLACEHOLDER = /\{([a-z]+)\}/g;

class ScenarioError extends Error {}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function positiveInteger(value: unknown, fallback: number, label: string): number {
  if (value === undefined) return fallback;
  if (typeof value !== "number" || !Number.isInteger(value) || value < 0) throw new ScenarioError(label + ": wymagana liczba całkowita nieujemna");
  return value;
}

function parseCall(value: unknown, label: string): SideCall | undefined {
  if (value === undefined || value === null) return undefined;
  if (!isRecord(value) || typeof value["tool"] !== "string" || value["tool"] === "") throw new ScenarioError(label + ": wymagane pole tool");
  const input = value["arguments"] ?? {};
  if (!isRecord(input)) throw new ScenarioError(label + ": pole arguments musi być obiektem");
  return { tool: value["tool"], arguments: input };
}

function parseScenario(value: unknown, index: number): Scenario {
  const label = "scenariusz " + String(index + 1);
  if (!isRecord(value)) throw new ScenarioError(label + ": wymagany obiekt");
  const id = value["id"];
  if (typeof id !== "string" || !SCENARIO_ID.test(id)) throw new ScenarioError(label + ": id musi pasować do " + String(SCENARIO_ID));
  const scenario: Scenario = { id, title: typeof value["title"] === "string" ? value["title"] : id };
  const mcp = parseCall(value["mcp"], id + ".mcp");
  const native = parseCall(value["native"], id + ".native");
  if (mcp === undefined && native === undefined) throw new ScenarioError(id + ": wymagana co najmniej jedna strona (mcp albo native)");
  if (mcp !== undefined) scenario.mcp = mcp;
  if (native !== undefined) scenario.native = native;
  if (value["repeat"] !== undefined) scenario.repeat = Math.max(1, positiveInteger(value["repeat"], DEFAULT_REPEAT, id + ".repeat"));
  return scenario;
}

/** Sprawdza treść pliku scenariuszy i zwraca ją w postaci typowanej; błąd wskazuje scenariusz i pole. */
function parseScenarioFile(text: string): ScenarioFile {
  let raw: unknown;
  try {
    raw = JSON.parse(text);
  } catch (error) {
    throw new ScenarioError("plik scenariuszy nie jest poprawnym JSON: " + String(error instanceof Error ? error.message : error));
  }
  if (!isRecord(raw) || raw["version"] !== 1) throw new ScenarioError("plik scenariuszy: wymagane version równe 1");
  if (!Array.isArray(raw["scenarios"]) || raw["scenarios"].length === 0) throw new ScenarioError("plik scenariuszy: wymagana niepusta tablica scenarios");
  const defaults = isRecord(raw["defaults"]) ? raw["defaults"] : {};
  const scenarios = raw["scenarios"].map(parseScenario);
  const duplicate = scenarios.find((item, index) => scenarios.findIndex((other) => other.id === item.id) !== index);
  if (duplicate !== undefined) throw new ScenarioError("plik scenariuszy: powtórzone id " + duplicate.id);
  return {
    version: 1,
    defaults: {
      repeat: Math.max(1, positiveInteger(defaults["repeat"], DEFAULT_REPEAT, "defaults.repeat")),
      warmup: positiveInteger(defaults["warmup"], DEFAULT_WARMUP, "defaults.warmup"),
    },
    scenarios,
  };
}

function loadScenarioFile(path: string): ScenarioFile {
  let text: string;
  try {
    text = readFileSync(path, "utf8");
  } catch {
    throw new ScenarioError("nie można odczytać pliku scenariuszy " + path);
  }
  return parseScenarioFile(text);
}

function substitute(value: unknown, values: Record<string, string | null>, missing: Set<string>): unknown {
  if (typeof value === "string") {
    return value.replace(PLACEHOLDER, (whole, name: string) => {
      const found = values[name];
      if (found === undefined) return whole;
      if (found === null) missing.add(name);
      return found ?? whole;
    });
  }
  if (Array.isArray(value)) return value.map((item) => substitute(item, values, missing));
  if (isRecord(value)) return Object.fromEntries(Object.entries(value).map(([key, item]) => [key, substitute(item, values, missing)]));
  return value;
}

/** Podstawia symbole `{nazwa}` w argumentach; `missing` wymienia symbole, których wartość jest niedostępna. */
function resolveCall(call: SideCall, values: Record<string, string | null>): { call: SideCall; missing: string[] } {
  const missing = new Set<string>();
  const input = substitute(call.arguments, values, missing) as Record<string, unknown>;
  return { call: { tool: call.tool, arguments: input }, missing: [...missing] };
}

export { ScenarioError, parseScenarioFile, loadScenarioFile, resolveCall, DEFAULT_REPEAT, DEFAULT_WARMUP };
