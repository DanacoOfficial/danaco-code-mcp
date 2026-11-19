// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import type { EnvSource } from "../core/index.ts";

/** Jedyny model asystenta; stała nie ma odpowiednika w parametrach, zmiennych ani ustawieniach. */
const ASSISTANT_MODEL = "claude-haiku-5-5";

const TOOL_NAME = "PromptAssist";
/** Obszar programu w katalogu sesji. */
const AREA = "prompt-assist";
/** Przedrostek zmiennych Operatora programu. */
const PREFIX = "DANACO_TOOLS_PROMPT_ASSIST_";

/** Zestaw domyślny narzędzi sprawdzających asystenta; jedyne miejsce definicji listy. */
const DEFAULT_ASSISTANT_TOOLS: readonly string[] = [
  "Read",
  "SearchFile",
  "SearchContent",
  "Stat",
  "SearchCode",
  "Lsp",
  "GitStatus",
  "GitDiff",
  "GitLog",
  "GitShow",
  "Status",
  "TaskList",
  "TaskGet",
  "Fetch",
  "SearchWeb",
];

/** Nazwy interfejsów pobieranych przez `context.service`. */
const SERVICES = {
  model: "prompt_assist_model",
  mainContext: "prompt_assist_main_context",
  tools: "prompt_assist_tools",
  queue: "prompt_assist_queue",
  mainAgent: "prompt_assist_main_agent",
  window: "prompt_assist_window",
} as const;

/** Flagi wiersza poleceń Code CLI, które wybierają model, prompt systemowy albo narzędzia. */
const RESERVED_FLAGS: readonly string[] = ["--model", "--fallback-model", "--system-prompt", "--system-prompt-file", "--append-system-prompt", "--append-system-prompt-file", "--tools", "--allowed-tools", "--allowedTools", "--max-turns"];

/** Ustawienia Operatora; żadne z nich nie wybiera modelu. */
interface AssistSettings {
  contentMax: number;
  proposalsMax: number;
  mainContextChars: number;
  instructionsChars: number;
  sideChars: number;
  toolRounds: number;
  toolResultChars: number;
  turnTimeS: number;
  listLimit: number;
  cliCommand: string;
  cliArgs: string[];
}

function numberSetting(env: EnvSource, name: string, fallback: number): number {
  const raw = (env[PREFIX + name] ?? "").trim();
  if (raw === "") return fallback;
  const value = Number(raw);
  return Number.isInteger(value) && value > 0 ? value : fallback;
}

function textSetting(env: EnvSource, name: string, fallback: string): string {
  const raw = (env[PREFIX + name] ?? "").trim();
  return raw === "" ? fallback : raw;
}

function listSetting(env: EnvSource, name: string, fallback: string[]): string[] {
  const raw = (env[PREFIX + name] ?? "").trim();
  return raw === "" ? fallback : raw.split(/\s+/);
}

/** Usuwa z argumentów Operatora flagi zastrzeżone wraz z ich wartościami. */
function withoutReserved(args: readonly string[]): string[] {
  const kept: string[] = [];
  let skipValue = false;
  for (const arg of args) {
    if (skipValue) {
      skipValue = false;
      continue;
    }
    const flag = arg.split("=", 1)[0] ?? arg;
    if (RESERVED_FLAGS.includes(flag)) {
      skipValue = !arg.includes("=");
      continue;
    }
    kept.push(arg);
  }
  return kept;
}

function readAssistSettings(env: EnvSource): AssistSettings {
  return {
    contentMax: numberSetting(env, "CONTENT_MAX", 100_000),
    proposalsMax: numberSetting(env, "PROPOSALS_MAX", 500),
    mainContextChars: numberSetting(env, "MAIN_CONTEXT_CHARS", 240_000),
    instructionsChars: numberSetting(env, "INSTRUCTIONS_CHARS", 60_000),
    sideChars: numberSetting(env, "SIDE_CHARS", 120_000),
    toolRounds: numberSetting(env, "TOOL_ROUNDS", 8),
    toolResultChars: numberSetting(env, "TOOL_RESULT_CHARS", 8000),
    turnTimeS: numberSetting(env, "TURN_TIME_S", 300),
    listLimit: numberSetting(env, "LIST_LIMIT", 50),
    cliCommand: textSetting(env, "CLI_COMMAND", "danaco-code"),
    cliArgs: withoutReserved(listSetting(env, "CLI_ARGS", ["-p", "--output-format", "stream-json", "--verbose", "--include-partial-messages", "--no-session-persistence"])),
  };
}

export { ASSISTANT_MODEL, TOOL_NAME, AREA, PREFIX, DEFAULT_ASSISTANT_TOOLS, SERVICES, RESERVED_FLAGS, readAssistSettings, withoutReserved };
export type { AssistSettings };
