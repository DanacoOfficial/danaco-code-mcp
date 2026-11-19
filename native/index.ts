// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { resolve } from "node:path";
import { tools as agentsTools } from "./agents/index.ts";
import { disarmSession, tools as orchestrationTools } from "./agents/orchestration/index.ts";
import { tools as reviewTools } from "./agents/review/index.ts";
import { Executor, OPERATOR_RESULTS_DIRECTORY, ToolRegistry, systemClock } from "./core/index.ts";
import type { Clock, DeliveryChannel, DeliveryEvent, EnvSource, PermissionDecision, PermissionRequest, Receipt, SecretsGuard, ToolDefinition } from "./core/index.ts";
import { tools as cronTools } from "./cron/index.ts";
import { tools as deleteTools } from "./files/delete/index.ts";
import { tools as filesTools } from "./files/index.ts";
import { tools as writeTools } from "./files/write/index.ts";
import { tools as gitTools } from "./git/index.ts";
import { tools as codeTools } from "./lsp/code/index.ts";
import { api as lspApi, tools as lspTools } from "./lsp/index.ts";
import { tools as programsTools } from "./programs/index.ts";
import { AREA as ASSIST_AREA, SERVICES as ASSIST_SERVICES, createAssistantChecks, tools as promptAssistTools } from "./prompt-assist/index.ts";
import { AREA as QUEUE_AREA, PromptQueue, createPromptRelease, tools as promptQueryTools } from "./prompt-query/index.ts";
import type { PromptRelease } from "./prompt-query/index.ts";
import { SAFETY_AREA, onRestored, tools as safetyTools } from "./safety/index.ts";
import { RelayChannel, contextualServices, permissionsPreview, toolsCatalog } from "./services.ts";
import { tools as sessionTools } from "./session/index.ts";
import { tools as operatorTools } from "./session/operator/index.ts";
import { tools as dispatchTools } from "./tasks/dispatch/index.ts";
import { tools as tasksTools } from "./tasks/index.ts";
import { tools as terminalTools } from "./terminal/index.ts";
import { createWorkHost, tools as workTools } from "./terminal/work/index.ts";
import type { WorkHost } from "./terminal/work/index.ts";
import { tools as verifyTools } from "./verify/index.ts";
import { tools as vmTools } from "./vm/index.ts";
import { readWebSettings } from "./web/config.ts";
import { tools as webTools } from "./web/index.ts";

/** Narzędzia według programu; podkatalogi programu są dołączone do jego tablicy. */
const programs: Readonly<Record<string, readonly ToolDefinition[]>> = {
  safety: safetyTools,
  files: [...filesTools, ...writeTools, ...deleteTools],
  terminal: [...terminalTools, ...workTools],
  web: webTools,
  tasks: [...tasksTools, ...dispatchTools],
  session: [...sessionTools, ...operatorTools],
  agents: [...agentsTools, ...orchestrationTools, ...reviewTools],
  programs: programsTools,
  vm: vmTools,
  cron: cronTools,
  lsp: [...lspTools, ...codeTools],
  git: gitTools,
  verify: verifyTools,
  "prompt-query": promptQueryTools,
  "prompt-assist": promptAssistTools,
};

/** Wszystkie narzędzia natywne w kolejności programów. */
const tools: readonly ToolDefinition[] = Object.values(programs).flat();

/** Interfejsy między programami niezależne od wykonawcy; `createNative` dokłada `executor`, `work`, `tools` i połączenia programów prompt. */
const services: Readonly<Record<string, unknown>> = contextualServices();

/**
 * Obszary katalogu sesji ze stanem Operatora (kolejka, asystent, wyniki wywołań z rolą Operatora) oraz magazyn migawek,
 * dziennik i kosz warstwy safety: agent nie czyta ich ani nie zapisuje narzędziami plików i terminalem.
 */
const OPERATOR_AREAS: readonly string[] = [QUEUE_AREA, ASSIST_AREA, OPERATOR_RESULTS_DIRECTORY, SAFETY_AREA];
const PROTECTED_VARIABLE = "DANACO_TOOLS_FILES_PATHS_PROTECTED";
/** Obszar stanu programu i narzędzie odczytu, które po przywróceniu pliku przez Undo odświeża terminy albo tablicę zadań. */
const RESTORE_REFRESH: ReadonlyArray<[string, string]> = [
  ["cron", "CronList"],
  ["tasks", "TaskList"],
];
/** Limit znaków wyniku narzędzi sprawdzających asystenta promptów. */
const ASSISTANT_RESULT_CHARS = 8000;

interface NativeOptions {
  /** Środowisko sesji; wymaga `DANACO_SESSION`. */
  env: EnvSource;
  cwd?: string;
  clock?: Clock;
  channel?: DeliveryChannel;
  permission?: (request: PermissionRequest) => Promise<PermissionDecision>;
  /** Podgląd decyzji bramki uprawnień bez pytania Operatora (interfejs `permissions` narzędzia SessionPolicy). */
  permissionPreview?: (request: PermissionRequest) => PermissionDecision | Promise<PermissionDecision>;
  secrets?: SecretsGuard | null;
  /** Stały identyfikator rozmowy Code CLI; bez niego zadania utracone są zgłaszane jako obce. */
  origin?: string;
  /** Interfejsy dostarczane przez Code CLI (`usage`, `hooks`, `vm_client`, `prompt_assist_model`, `prompt_assist_main_context`, `prompt_assist_window`) albo zastępujące domyślne. */
  services?: Record<string, unknown>;
}

/** Złożone narzędzia natywne jednej sesji: rejestr, wykonawca w tle i interfejsy między programami. */
interface Native {
  registry: ToolRegistry;
  executor: Executor;
  work: WorkHost;
  /** Przyjmuje wywołanie narzędzia i wraca natychmiast; wynik nadejdzie zdarzeniem kanału doręczeń. */
  submit(tool: string, input: unknown): Receipt;
  /** Polecenie wpisane przez Operatora w Code CLI albo oknie bocznym: wywołanie z rolą Operatora rdzenia. Nigdy dla wywołań modelu. */
  operator(tool: string, input: unknown): Receipt;
  /** Czy zadanie przyjęto z rolą Operatora; jego zdarzenia należą do Operatora, nie do kontekstu agenta. */
  isOperatorWork(id: string): boolean;
  /** Wydawanie pozycji kolejki PromptQuery po zakończonej turze; wiadomość nadchodzi zdarzeniem `operator`. */
  promptRelease: PromptRelease;
  attach(channel: DeliveryChannel): void;
  /** Zatrzymuje subskrypcje, bariery agentów, serwery języka i wszystkie zadania w tle. */
  shutdown(reason?: string): Promise<void>;
}

/** Rejestr wszystkich narzędzi; SearchWeb jest pomijane, gdy Operator wyłączył wyszukiwanie w sieci. */
function createRegistry(env: EnvSource = {}): ToolRegistry {
  const registry = new ToolRegistry();
  const searchEnabled = readWebSettings(env).SEARCH_ENABLED;
  for (const [program, list] of Object.entries(programs)) registry.registerAll(program, searchEnabled ? list : list.filter((tool) => tool.name !== "SearchWeb"));
  return registry;
}

/** Środowisko sesji z obszarami stanu Operatora dopisanymi do ścieżek chronionych strażnicy. */
function guardedEnv(env: EnvSource): EnvSource {
  const session = (env["DANACO_SESSION"] ?? "").trim();
  if (session === "") return env;
  const areas = OPERATOR_AREAS.map((area) => resolve(session, "native", area));
  const current = (env[PROTECTED_VARIABLE] ?? "").split(":").filter((entry) => entry.trim() !== "");
  return { ...env, [PROTECTED_VARIABLE]: [...new Set([...current, ...areas])].join(":") };
}

/** Kanał wiadomości Operatora: treść wydana przez PromptQuery albo zatwierdzona w PromptAssist trafia do agenta zdarzeniem `operator`. */
function operatorChannel(executor: Executor, fallback: DeliveryChannel): DeliveryChannel {
  return {
    deliver(event: DeliveryEvent): void {
      if (event.type !== "result") return fallback.deliver(event);
      executor.operatorMessage({ id: event.id, text: event.text, tool: event.tool, command: event.command, messagePath: event.resultPath, data: event.data });
    },
  };
}

/** Interfejs `prompt_assist_queue`: zatwierdzony prompt trafia do kolejki PromptQuery. */
function queuePort(queue: PromptQueue) {
  return {
    async add(content: string, position?: number): Promise<{ id: string; number: number }> {
      const change = await queue.add([content], position);
      const item = change.items[0];
      if (item === undefined) throw new Error("Kolejka nie przyjęła pozycji.");
      return { id: item.id, number: change.state.pending.findIndex((entry) => entry.id === item.id) + 1 };
    },
  };
}

/** Po cofnięciu zmiany pliku stanu programu zgłasza ciche wywołanie odczytu, które uzgadnia terminy i tablicę zadań. */
function refreshOnRestore(executor: Executor): () => void {
  const areas = RESTORE_REFRESH.map(([area, tool]): [string, string] => [executor.session.path(area) + "/", tool]);
  return onRestored((paths) => {
    for (const [prefix, tool] of areas) if (paths.some((path) => path.startsWith(prefix))) executor.submit(tool, {}, { delivery: "none" });
  });
}

/** Składa narzędzia natywne dla sesji Code CLI; terminy zadań cyklicznych i odroczonych wznawia rdzeń. */
function createNative(options: NativeOptions): Native {
  const clock = options.clock ?? systemClock;
  const env = guardedEnv(options.env);
  const registry = createRegistry(env);
  const relay = new RelayChannel(options.channel ?? null);
  const wired: Record<string, unknown> = { ...services };
  const executor = new Executor({
    registry,
    env,
    clock,
    channel: relay,
    services: wired,
    ...(options.cwd === undefined ? {} : { cwd: options.cwd }),
    ...(options.origin === undefined ? {} : { origin: options.origin }),
    ...(options.permission === undefined ? {} : { permission: options.permission }),
    ...(options.secrets === undefined ? {} : { secrets: options.secrets }),
  });
  const work = createWorkHost({ executor, channel: relay, env, clock });
  const submit = (tool: string, input: unknown): Receipt => work.submit(tool, input);
  const checks = createAssistantChecks({ submit: (tool, input) => executor.submit(tool, input), definitions: registry.list(), resultChars: ASSISTANT_RESULT_CHARS });
  relay.intercept((event) => checks.deliver(event));
  const messages = operatorChannel(executor, relay);
  Object.assign(wired, {
    executor: { submit },
    work,
    tools: toolsCatalog(registry, () => executor.settings.resultLimit),
    [ASSIST_SERVICES.tools]: checks.service,
    [ASSIST_SERVICES.queue]: queuePort(new PromptQueue({ env, clock })),
    [ASSIST_SERVICES.mainAgent]: messages,
  });
  if (options.permissionPreview !== undefined) wired["permissions"] = permissionsPreview(options.permissionPreview);
  Object.assign(wired, options.services ?? {});
  const stopRefresh = refreshOnRestore(executor);
  return {
    registry,
    executor,
    work,
    submit,
    operator: (tool, input) => executor.submit(tool, input, { role: "operator" }),
    isOperatorWork: (id) => executor.work(id)?.role === "operator",
    promptRelease: createPromptRelease({ env, clock, channel: messages }),
    attach: (channel) => relay.attach(channel),
    async shutdown(reason) {
      work.monitors.close();
      stopRefresh();
      disarmSession(executor.session.dir);
      await executor.shutdown(reason);
      lspApi.shutdown();
    },
  };
}

export { programs, tools, services, createRegistry, createNative };
export type { Native, NativeOptions };
