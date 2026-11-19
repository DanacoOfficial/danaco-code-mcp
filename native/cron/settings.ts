// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import type { EnvSource } from "../core/index.ts";

/** Ustawienia Operatora programu `cron` (zmienne `DANACO_TOOLS_CRON_<NAZWA>`). */
interface CronSettings {
  maxActive: number;
  minIntervalS: number;
  maxRuntimeS: number;
  timeoutS: number;
  misfireS: number;
  historyKeep: number;
}

const PREFIX = "DANACO_TOOLS_CRON_";

function integer(env: EnvSource, name: string, fallback: number, low: number, high: number): number {
  const raw = env[PREFIX + name];
  const value = raw === undefined || !/^[0-9]+$/.test(raw.trim()) ? fallback : Number(raw.trim());
  return Math.min(high, Math.max(low, value));
}

function readCronSettings(env: EnvSource): CronSettings {
  const maxRuntimeS = integer(env, "MAX_RUNTIME_S", 86_400, 1, 604_800);
  return {
    maxActive: integer(env, "MAX_ACTIVE", 50, 1, 1000),
    minIntervalS: integer(env, "MIN_INTERVAL_S", 30, 1, 86_400),
    maxRuntimeS,
    timeoutS: Math.min(maxRuntimeS, integer(env, "TIMEOUT_S", 900, 1, 604_800)),
    misfireS: integer(env, "MISFIRE_S", 120, 1, 86_400),
    historyKeep: integer(env, "HISTORY_KEEP", 20, 5, 500),
  };
}

export { readCronSettings };
export type { CronSettings };
