// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import type { EnvSource } from "../../core/index.ts";
import { guardOf } from "../shared/profile.ts";
import type { AssistantProfile, GuardAutonomy, GuardMode } from "../shared/profile.ts";
import { PREFIX, numberSetting } from "../shared/settings.ts";

/** Wybór Operatora zapisany w stanie okna; `null` oznacza wartość ze zmiennej albo z profilu. */
interface ModeChoice {
  mode: GuardMode | null;
  autonomy: GuardAutonomy | null;
  changed_at: number | null;
}

type ModeSource = "session" | "variable" | "profile";

interface EffectiveModes {
  mode: GuardMode;
  autonomy: GuardAutonomy;
  source: { mode: ModeSource; autonomy: ModeSource };
}

/** Ustawienia Operatora mechanizmu guard; żadne nie zmienia modelu ani limitu tokenów. */
interface GuardSettings {
  queueEvents: number;
  eventChars: number;
  batchChars: number;
  assessTimeS: number;
  turnsKeep: number;
  historyKeep: number;
}

const MODES: readonly GuardMode[] = ["watch", "on_demand"];
const AUTONOMIES: readonly GuardAutonomy[] = ["auto", "consent"];
const MODE_LABELS: Record<GuardMode, string> = { watch: "czuwanie", on_demand: "na żądanie" };
const AUTONOMY_LABELS: Record<GuardAutonomy, string> = { auto: "samodzielnie", consent: "za zgodą Operatora" };

/** Nazwy zmiennych trybu asystenta, np. `DANACO_TOOLS_SUB_ASSIST_SUBCOR_MODE`. */
function modeVariables(profile: AssistantProfile): { mode: string; autonomy: string } {
  const stem = PREFIX + profile.id.toUpperCase() + "_";
  return { mode: stem + "MODE", autonomy: stem + "AUTONOMY" };
}

function chosen<T extends string>(raw: string | undefined, allowed: readonly T[]): T | null {
  const value = (raw ?? "").trim().toLowerCase();
  return allowed.includes(value as T) ? (value as T) : null;
}

/** Tryb obowiązujący: wybór Operatora w sesji, potem zmienna środowiska, potem wartość domyślna profilu. */
function effectiveModes(profile: AssistantProfile, env: EnvSource, choice: ModeChoice): EffectiveModes {
  const guard = guardOf(profile);
  const names = modeVariables(profile);
  const fromEnv = { mode: chosen(env[names.mode], MODES), autonomy: chosen(env[names.autonomy], AUTONOMIES) };
  return {
    mode: choice.mode ?? fromEnv.mode ?? guard.mode,
    autonomy: choice.autonomy ?? fromEnv.autonomy ?? guard.autonomy,
    source: {
      mode: choice.mode !== null ? "session" : fromEnv.mode !== null ? "variable" : "profile",
      autonomy: choice.autonomy !== null ? "session" : fromEnv.autonomy !== null ? "variable" : "profile",
    },
  };
}

function modesText(modes: EffectiveModes): string {
  return "tryb: " + MODE_LABELS[modes.mode] + "; interwencje: " + AUTONOMY_LABELS[modes.autonomy];
}

function readGuardSettings(env: EnvSource): GuardSettings {
  return {
    queueEvents: numberSetting(env, "GUARD_QUEUE_EVENTS", 200),
    eventChars: numberSetting(env, "GUARD_EVENT_CHARS", 2000),
    batchChars: numberSetting(env, "GUARD_BATCH_CHARS", 120_000),
    assessTimeS: numberSetting(env, "GUARD_ASSESS_TIME_S", 600),
    turnsKeep: numberSetting(env, "GUARD_TURNS_KEEP", 20),
    historyKeep: numberSetting(env, "GUARD_HISTORY_KEEP", 200),
  };
}

export { MODES, AUTONOMIES, MODE_LABELS, AUTONOMY_LABELS, modeVariables, effectiveModes, modesText, readGuardSettings };
export type { ModeChoice, ModeSource, EffectiveModes, GuardSettings };
