// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import type { DeliveryEvent, Receipt, ToolDefinition } from "../core/index.ts";
import type { ToolSpec } from "./model.ts";
import { DEFAULT_ASSISTANT_TOOLS } from "./settings.ts";

interface ToolOutcome {
  text: string;
  is_error: boolean;
}

/** Wąski interfejs narzędzi sprawdzających asystenta; podłącza go integrator. */
interface AssistantTools {
  definitions(): ToolSpec[];
  call(name: string, input: Record<string, unknown>, signal: AbortSignal): Promise<ToolOutcome>;
}

interface ChecksOptions {
  /** Wywołanie wykonawcy rdzenia; wynik wraca zdarzeniem przekazanym do `deliver`. */
  submit(tool: string, input: unknown): Receipt;
  /** Definicje z rejestru integratora; użyte zostaną wyłącznie nazwy z `names`. */
  definitions: readonly ToolDefinition[];
  names?: readonly string[];
  resultChars?: number;
}

interface AssistantChecks {
  service: AssistantTools;
  /** Nazwy pominięte: spoza rejestru albo o skutkach innych niż odczyt i sieć. */
  excluded: string[];
  /** Odbiera zdarzenie kanału; `true` oznacza zdarzenie wywołania asystenta, którego nie przekazuje się agentowi. */
  deliver(event: DeliveryEvent): boolean;
}

const READ_ONLY: readonly string[] = ["read", "network"];
const STOPPED: ToolOutcome = { text: "ERR stopped: sprawdzenie zatrzymano.", is_error: true };

function selectTools(options: ChecksOptions): { specs: ToolSpec[]; excluded: string[] } {
  const specs: ToolSpec[] = [];
  const excluded: string[] = [];
  for (const name of options.names ?? DEFAULT_ASSISTANT_TOOLS) {
    const tool = options.definitions.find((item) => item.name === name);
    if (tool === undefined || !READ_ONLY.includes(tool.sideEffects)) excluded.push(name);
    else specs.push({ name: tool.name, description: tool.description, input_schema: tool.inputSchema });
  }
  return { specs, excluded };
}

/** Łączy asystenta z wykonawcą rdzenia: wywołanie przez `submit`, wynik ze zdarzenia `result`. */
function createAssistantChecks(options: ChecksOptions): AssistantChecks {
  const { specs, excluded } = selectTools(options);
  const pending = new Map<string, (outcome: ToolOutcome) => void>();
  const owned = new Set<string>();
  const service: AssistantTools = {
    definitions: () => specs.map((spec) => ({ ...spec })),
    call(name, input, signal) {
      if (!specs.some((spec) => spec.name === name)) return Promise.resolve({ text: "ERR tool_denied: narzędzie " + name + " jest spoza zestawu asystenta.", is_error: true });
      if (signal.aborted) return Promise.resolve(STOPPED);
      const receipt = options.submit(name, options.resultChars === undefined ? input : { max_chars: options.resultChars, ...input });
      if (!receipt.accepted || receipt.id === null) return Promise.resolve({ text: receipt.text, is_error: true });
      const id = receipt.id;
      owned.add(id);
      return new Promise((resolve) => {
        pending.set(id, resolve);
        signal.addEventListener("abort", () => {
          if (pending.delete(id)) resolve(STOPPED);
        });
      });
    },
  };
  const deliver = (event: DeliveryEvent): boolean => {
    if (!owned.has(event.id)) return false;
    if (event.type !== "result") return true;
    owned.delete(event.id);
    const resolve = pending.get(event.id);
    pending.delete(event.id);
    resolve?.({ text: event.text, is_error: event.isError });
    return true;
  };
  return { service, excluded, deliver };
}

export { createAssistantChecks, selectTools };
export type { ToolOutcome, AssistantTools, ChecksOptions, AssistantChecks };
