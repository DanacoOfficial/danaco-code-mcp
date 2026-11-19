// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { ToolError } from "../core/index.ts";
import type { ToolContext, ToolResult } from "../core/index.ts";
import { AREA } from "./model.ts";
import type { MutationLimits } from "./mutations.ts";
import { boardFile } from "./render.ts";
import { TaskStore } from "./store.ts";
import type { StoreHost } from "./store.ts";

/** Interfejsy usług `verify` i `agents` w zakresie potrzebnym programowi `tasks`. */
interface EvidenceItem {
  id: string;
  /** Nazwa dowodu, do której odwołuje się `done_when {evidence}`. */
  name?: string;
  claim: string;
  passed: boolean;
  fresh: boolean;
  command?: string;
}

interface VerifyService {
  evidence(taskId: string): EvidenceItem[] | Promise<EvidenceItem[]>;
}

interface AgentInfo {
  id: string;
  state: string;
  note?: string;
}

interface AgentsService {
  describe(assignee: string): AgentInfo | null | Promise<AgentInfo | null>;
}

const BOARD_FILE = "tasks.md";

/** Usługa innego programu albo `null`, gdy integrator jej nie podłączył. */
function optionalService<T>(context: ToolContext, name: string): T | null {
  try {
    return context.service<T>(name);
  } catch (failure) {
    if (failure instanceof ToolError && failure.code === "service_missing") return null;
    throw failure;
  }
}

/** Otwiera magazyn zadań sesji z zapisem tablicy `tasks.md` po każdej zmianie. */
function openStore(host: StoreHost): TaskStore {
  const store = new TaskStore(host);
  if (!store.settings.boardSync) return store;
  store.onSaved((state, now) => {
    try {
      host.session.write(AREA + "/" + BOARD_FILE, boardFile(state, host.session.id, now, store.settings.progressBar));
      return [];
    } catch (failure) {
      return ["tablica " + BOARD_FILE + " nie została zapisana: " + (failure instanceof Error ? failure.message : String(failure))];
    }
  });
  return store;
}

function limitsOf(store: TaskStore): MutationLimits {
  return { max: store.settings.max, historyKeep: store.settings.historyKeep };
}

/** Składa wynik: tekst zwarty albo JSON danych, z ostrzeżeniami. */
function finish(format: unknown, lines: readonly string[], data: Record<string, unknown>, warnings: readonly string[] = []): ToolResult {
  if (format === "json") return { text: JSON.stringify(warnings.length > 0 ? { ...data, warnings } : data), data };
  return { text: [...lines, ...warnings.map((warning) => "uwaga: " + warning)].join("\n"), data };
}

export { BOARD_FILE, optionalService, openStore, limitsOf, finish };
export type { EvidenceItem, VerifyService, AgentInfo, AgentsService };
