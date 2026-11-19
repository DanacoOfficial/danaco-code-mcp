// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { publicView } from "./get.ts";
import { isReady } from "./graph.ts";
import { cleanId } from "./model.ts";
import type { Status } from "./model.ts";
import { applyUpdate } from "./mutations.ts";
import type { UpdateFields } from "./mutations.ts";
import { isOverdue } from "./render.ts";
import { limitsOf, openStore } from "./runtime.ts";
import type { StoreHost } from "./store.ts";

/** Zmiana zadania dostępna innym programom: status, przypisanie, postęp, komentarz i podsumowanie. */
interface TaskPatch {
  status?: Status;
  owner?: string;
  progress?: number;
  comment?: string;
  done_summary?: string;
}

/**
 * Usługa `tasks` dla programów `agents`, `verify` i `session`; integrator podłącza ją pod nazwą `tasks`.
 * Odczyt zwraca widok publiczny zadania, zmiana przechodzi przez ten sam magazyn co narzędzia.
 */
interface TasksService {
  get(taskId: string): Record<string, unknown> | null;
  list(): Record<string, unknown>[];
  ready(): string[];
  /** Numery zadań otwartych po terminie. */
  overdue(): string[];
  rev(): number;
  update(taskId: string, patch: TaskPatch): { rev: number; unblocked: string[] };
}

function createTasksService(host: StoreHost): TasksService {
  const store = () => openStore(host);
  return {
    get(taskId) {
      const state = store().read();
      const task = state.tasks[cleanId(taskId)];
      return task === undefined ? null : publicView(task, state.tasks, task.history);
    },
    list() {
      const state = store().read();
      return Object.values(state.tasks).map((task) => publicView(task, state.tasks));
    },
    ready() {
      const state = store().read();
      return Object.values(state.tasks).filter((task) => isReady(task, state.tasks)).map((task) => task.id);
    },
    overdue() {
      const state = store().read();
      const now = host.clock.now();
      return Object.values(state.tasks).filter((task) => isOverdue(task, now)).map((task) => task.id);
    },
    rev: () => store().read().rev,
    update(taskId, patch) {
      const { owner, ...rest } = patch;
      const fields: UpdateFields = { ...rest, ...(owner === undefined ? {} : { assignee: owner }) };
      const opened = store();
      const outcome = opened.mutate((state, now) => applyUpdate(state, [{ ids: [cleanId(taskId)], fields }], limitsOf(opened), now));
      return { rev: outcome.state.rev, unblocked: outcome.value.unblocked };
    },
  };
}

export { createTasksService };
export type { TaskPatch, TasksService };
