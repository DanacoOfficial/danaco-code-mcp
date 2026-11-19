// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

/** Źródło zmiennych środowiska. */
type EnvSource = Record<string, string | undefined>;

const PREFIX = "DANACO_TOOLS_CORE_";

/** Ustawienia rdzenia ze zmiennych `DANACO_TOOLS_CORE_<NAZWA>`; ustawia je Operator. */
interface CoreSettings {
  resultLimit: number;
  resultLimitMax: number;
  parallel: number;
  parallelPerTool: Record<string, number>;
  priorities: Record<string, number>;
  queueMax: number;
  timerThresholdMs: number;
  timerIntervalMs: number;
  stopGraceMs: number;
  maskResults: boolean;
  maskMinValue: number;
  maskMinResultValue: number;
  pathHashLength: number;
  protectedPaths: string;
}

const DEFAULTS: CoreSettings = {
  resultLimit: 1000,
  resultLimitMax: 200_000,
  parallel: 8,
  parallelPerTool: {},
  priorities: {},
  queueMax: 256,
  timerThresholdMs: 60_000,
  timerIntervalMs: 60_000,
  stopGraceMs: 2_000,
  maskResults: true,
  maskMinValue: 8,
  maskMinResultValue: 16,
  pathHashLength: 12,
  protectedPaths: "",
};

function integer(env: EnvSource, name: string, fallback: number, minimum = 0): number {
  const raw = (env[PREFIX + name] ?? "").trim();
  if (!/^\d+$/.test(raw)) return fallback;
  return Math.max(minimum, Number.parseInt(raw, 10));
}

/** Przełącznik wyłączany wyłącznie wartością `0`, `false`, `no` albo `off`. */
function flag(env: EnvSource, name: string, fallback: boolean): boolean {
  const raw = (env[PREFIX + name] ?? "").trim().toLowerCase();
  if (raw === "") return fallback;
  return !["0", "false", "no", "off"].includes(raw);
}

/** Wartości na narzędzie ze zmiennych `<NAZWA>_<NARZĘDZIE>`; klucz wielkimi literami. */
function perTool(env: EnvSource, name: string, minimum: number): Record<string, number> {
  const head = PREFIX + name + "_";
  const found: Record<string, number> = {};
  for (const [key, value] of Object.entries(env)) {
    if (!key.startsWith(head) || value === undefined || !/^-?\d+$/.test(value.trim())) continue;
    found[key.slice(head.length).toUpperCase()] = Math.max(minimum, Number.parseInt(value.trim(), 10));
  }
  return found;
}

function readSettings(env: EnvSource): CoreSettings {
  return {
    resultLimit: integer(env, "RESULT_LIMIT", DEFAULTS.resultLimit),
    resultLimitMax: integer(env, "RESULT_LIMIT_MAX", DEFAULTS.resultLimitMax, 1),
    parallel: integer(env, "WORK_PARALLEL", DEFAULTS.parallel, 1),
    parallelPerTool: perTool(env, "WORK_PARALLEL", 1),
    priorities: perTool(env, "WORK_PRIORITY", -1000),
    queueMax: integer(env, "WORK_QUEUE_MAX", DEFAULTS.queueMax),
    timerThresholdMs: integer(env, "WORK_TIMER_THRESHOLD_MS", DEFAULTS.timerThresholdMs, 1),
    timerIntervalMs: integer(env, "WORK_TIMER_INTERVAL_MS", DEFAULTS.timerIntervalMs, 1),
    stopGraceMs: integer(env, "WORK_STOP_GRACE_MS", DEFAULTS.stopGraceMs),
    maskResults: flag(env, "MASK_RESULTS", DEFAULTS.maskResults),
    maskMinValue: integer(env, "MASK_MIN_VALUE", DEFAULTS.maskMinValue),
    maskMinResultValue: integer(env, "MASK_MIN_RESULT_VALUE", DEFAULTS.maskMinResultValue),
    pathHashLength: integer(env, "PATH_HASH_LEN", DEFAULTS.pathHashLength, 4),
    protectedPaths: env["DANACO_TOOLS_FILES_PATHS_PROTECTED"] ?? "",
  };
}

function toolSetting(map: Record<string, number>, tool: string, fallback: number): number {
  return map[tool.toUpperCase()] ?? fallback;
}

export { DEFAULTS, readSettings, toolSetting };
export type { CoreSettings, EnvSource };
