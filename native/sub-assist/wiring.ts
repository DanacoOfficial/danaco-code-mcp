// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { systemClock } from "../core/index.ts";
import type { Clock, DeliveryChannel, DeliveryEvent, EnvSource, SessionAccess, ToolDefinition } from "../core/index.ts";
import type { MainEvent, MainSessionStream } from "./guard/events.ts";
import { Guardian, sessionAudit } from "./guard/guardian.ts";
import type { ExtraRules } from "./guard/guardian.ts";
import type { MainControl } from "./guard/intervention.ts";
import type { PromptQueuePort } from "./prompt/dispatch.ts";
import { OperatorGate } from "./shared/access.ts";
import type { Submit } from "./shared/access.ts";
import { createAssistantChecks } from "./shared/checks.ts";
import type { AssistantChecks } from "./shared/checks.ts";
import type { MainContextProvider } from "./shared/context.ts";
import type { AssistantModel } from "./shared/model.ts";
import { ASSISTANT_IDS, profileOf } from "./shared/profile.ts";
import type { AssistantId } from "./shared/profile.ts";
import { SERVICES, guardService, readAssistSettings, toolsService } from "./shared/settings.ts";
import type { WindowSink } from "./shared/window.ts";

type GuardId = Exclude<AssistantId, "subprom">;

/** Podłączenia dostarczane przez Code CLI; pominięte pozostają niepodłączone. */
interface WiringOptions {
  env: EnvSource;
  session: SessionAccess;
  clock?: Clock;
  /** Wywołanie wykonawcy rdzenia; dozwolone jest odwołanie do wykonawcy tworzonego po złożeniu połączeń. */
  submit: Submit;
  /** Definicje narzędzi rejestru zbiorczego; każdy asystent dostaje wyłącznie zestaw swojego profilu. */
  definitions: readonly ToolDefinition[];
  model?: AssistantModel;
  mainContext?: MainContextProvider;
  window?: WindowSink;
  queue?: PromptQueuePort;
  mainAgent?: DeliveryChannel;
  stream?: MainSessionStream;
  control?: MainControl;
  audit?(event: Record<string, unknown>): void;
  rules?: Partial<Record<GuardId, ExtraRules>>;
}

interface Wiring {
  gate: OperatorGate;
  /** Wpisy do pola `services` wykonawcy rdzenia. */
  services: Record<string, unknown>;
  guardians: Partial<Record<GuardId, Guardian>>;
  /** Nazwy narzędzi pominiętych w zestawach asystentów. */
  excluded: Record<AssistantId, string[]>;
  /** `true` oznacza zdarzenie wywołania asystenta albo jego narzędzia: trafia do okna, nie do agenta głównego. */
  deliver(event: DeliveryEvent): boolean;
  /** Rozpoczyna samodzielną pracę asystentów nadzorujących na strumieniu zdarzeń sesji głównej. */
  start(): void;
  stop(): void;
}

const GUARD_IDS: readonly GuardId[] = ["subcor", "subver"];

function defined(entries: Record<string, unknown>): Record<string, unknown> {
  return Object.fromEntries(Object.entries(entries).filter(([, value]) => value !== undefined));
}

/** Sterowniki asystentów nadzorujących; bez strumienia zdarzeń albo sterowania sesją główną nie powstają. */
function guardiansOf(options: WiringOptions, gate: OperatorGate, checks: Record<AssistantId, AssistantChecks>): Partial<Record<GuardId, Guardian>> {
  const guardians: Partial<Record<GuardId, Guardian>> = {};
  const { stream, control } = options;
  if (stream === undefined || control === undefined) return guardians;
  const clock = options.clock ?? systemClock;
  const audit = options.audit ?? sessionAudit(options.env, clock);
  for (const id of GUARD_IDS) {
    const rules = options.rules?.[id];
    guardians[id] = new Guardian({
      profile: profileOf(id),
      env: options.env,
      clock,
      session: options.session,
      stream,
      control,
      audit,
      tools: checks[id].service,
      sink: options.window ?? null,
      launch: (input) => gate.submit(options.submit, input, id),
      ...(rules === undefined ? {} : { rules }),
    });
  }
  return guardians;
}

/** Składa połączenia trzech asystentów; asystenci i kolejka promptów nie zależą od siebie i nie czekają na siebie. */
function createWiring(options: WiringOptions): Wiring {
  const gate = new OperatorGate();
  const settings = readAssistSettings(options.env);
  const checks = {} as Record<AssistantId, AssistantChecks>;
  for (const id of ASSISTANT_IDS) checks[id] = createAssistantChecks({ profile: profileOf(id), submit: options.submit, definitions: options.definitions, resultChars: settings.toolResultChars });
  const services = defined({
    [SERVICES.operator]: gate.service,
    [SERVICES.model]: options.model,
    [SERVICES.mainContext]: options.mainContext,
    [SERVICES.window]: options.window,
    [SERVICES.queue]: options.queue,
    [SERVICES.mainAgent]: options.mainAgent,
    [SERVICES.mainControl]: options.control,
  });
  for (const id of ASSISTANT_IDS) services[toolsService(id)] = checks[id].service;
  const guardians = guardiansOf(options, gate, checks);
  for (const id of GUARD_IDS) {
    const guardian = guardians[id];
    if (guardian !== undefined) services[guardService(id)] = guardian.port;
  }
  return {
    gate,
    services,
    guardians,
    excluded: { subprom: checks.subprom.excluded, subcor: checks.subcor.excluded, subver: checks.subver.excluded },
    deliver: (event) => ASSISTANT_IDS.some((id) => checks[id].deliver(event)) || gate.owns(event.id),
    start: () => GUARD_IDS.forEach((id) => guardians[id]?.start()),
    stop: () => GUARD_IDS.forEach((id) => guardians[id]?.stop()),
  };
}

export { GUARD_IDS, createWiring };
export type { GuardId, WiringOptions, Wiring, MainEvent };
