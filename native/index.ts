// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { tools as agentsTools } from "./agents/index.ts";
import { tools as orchestrationTools } from "./agents/orchestration/index.ts";
import { tools as reviewTools } from "./agents/review/index.ts";
import { Executor, ToolRegistry, systemClock } from "./core/index.ts";
import type { Clock, DeliveryChannel, EnvSource, PermissionDecision, PermissionRequest, Receipt, SecretsGuard, ToolDefinition } from "./core/index.ts";
import { startCron, stopCron, tools as cronTools } from "./cron/index.ts";
import { tools as deleteTools } from "./files/delete/index.ts";
import { tools as filesTools } from "./files/index.ts";
import { tools as writeTools } from "./files/write/index.ts";
import { tools as gitTools } from "./git/index.ts";
import { tools as codeTools } from "./lsp/code/index.ts";
import { api as lspApi, tools as lspTools } from "./lsp/index.ts";
import { tools as programsTools } from "./programs/index.ts";
import { tools as safetyTools } from "./safety/index.ts";
import { AgentHub, RelayChannel, contextualServices, permissionsPreview, toolsCatalog } from "./services.ts";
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
};

/** Wszystkie narzędzia natywne w kolejności programów. */
const tools: readonly ToolDefinition[] = Object.values(programs).flat();

/** Centrala zmian stanu agentów wspólna dla procesu. */
const agentHub = new AgentHub();

/** Interfejsy między programami niezależne od wykonawcy; `createNative` dokłada `executor`, `work` i `tools`. */
const services: Readonly<Record<string, unknown>> = contextualServices(agentHub);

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
  /** Interfejsy dostarczane przez Code CLI (`usage`, `hooks`, `vm_client`) albo zastępujące domyślne. */
  services?: Record<string, unknown>;
}

/** Złożone narzędzia natywne jednej sesji: rejestr, wykonawca w tle i interfejsy między programami. */
interface Native {
  registry: ToolRegistry;
  executor: Executor;
  work: WorkHost;
  /** Przyjmuje wywołanie narzędzia i wraca natychmiast; wynik nadejdzie zdarzeniem kanału doręczeń. */
  submit(tool: string, input: unknown): Receipt;
  attach(channel: DeliveryChannel): void;
  /** Zatrzymuje harmonogram, subskrypcje, serwery języka i wszystkie zadania w tle. */
  shutdown(reason?: string): Promise<void>;
}

/** Rejestr wszystkich narzędzi; SearchWeb jest pomijane, gdy Operator wyłączył wyszukiwanie w sieci. */
function createRegistry(env: EnvSource = {}): ToolRegistry {
  const registry = new ToolRegistry();
  const searchEnabled = readWebSettings(env).SEARCH_ENABLED;
  for (const [program, list] of Object.entries(programs)) registry.registerAll(program, searchEnabled ? list : list.filter((tool) => tool.name !== "SearchWeb"));
  return registry;
}

/** Składa narzędzia natywne dla sesji Code CLI i wznawia harmonogram zadań zapisanych w katalogu sesji. */
function createNative(options: NativeOptions): Native {
  const clock = options.clock ?? systemClock;
  const registry = createRegistry(options.env);
  const relay = new RelayChannel(agentHub, options.channel ?? null);
  const wired: Record<string, unknown> = { ...services };
  const executor = new Executor({
    registry,
    env: options.env,
    clock,
    channel: relay,
    services: wired,
    ...(options.cwd === undefined ? {} : { cwd: options.cwd }),
    ...(options.permission === undefined ? {} : { permission: options.permission }),
    ...(options.secrets === undefined ? {} : { secrets: options.secrets }),
  });
  const work = createWorkHost({ executor, channel: relay, env: options.env, clock });
  const submit = (tool: string, input: unknown): Receipt => work.submit(tool, input);
  Object.assign(wired, { executor: { submit }, work, tools: toolsCatalog(registry, () => executor.settings.resultLimit) });
  if (options.permissionPreview !== undefined) wired["permissions"] = permissionsPreview(options.permissionPreview);
  Object.assign(wired, options.services ?? {});
  startCron({ sessionDir: executor.session.dir, clock, env: options.env, host: { submit }, work: { list: () => executor.works(), get: (id) => executor.work(id), stop: (id, reason) => executor.stop(id, reason) } });
  return {
    registry,
    executor,
    work,
    submit,
    attach: (channel) => relay.attach(channel),
    async shutdown(reason) {
      stopCron();
      work.monitors.close();
      await executor.shutdown(reason);
      lspApi.shutdown();
    },
  };
}

export { programs, tools, services, agentHub, createRegistry, createNative };
export type { Native, NativeOptions };
