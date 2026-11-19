// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { appendFileSync, existsSync, mkdirSync, readFileSync, readdirSync, renameSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { ToolError } from "../core/index.ts";

type DeliverMode = "always" | "error" | "change" | "none";
type OverlapMode = "skip" | "queue";
type TaskStatus = "active" | "paused" | "completed" | "expired";
type RunTrigger = "schedule" | "manual";

/** Definicja zadania: treść ustalona przez agenta; zmienia ją wyłącznie wstrzymanie i wznowienie. */
interface TaskDefinition {
  id: string;
  name: string | null;
  schedule: string | null;
  at: number | null;
  command: string | null;
  message: string | null;
  cwd: string | null;
  timeout_s: number;
  max_runs: number | null;
  expires: number | null;
  deliver: DeliverMode;
  overlap: OverlapMode;
  paused: boolean;
  created_at: number;
}

interface RunEntry {
  at: number;
  trigger: RunTrigger;
  state: "ok" | "exit" | "timeout" | "stopped" | "message" | "rejected";
  exit: number | null;
  duration_ms: number;
  work: string | null;
  output: string | null;
}

/** Stan wykonania zadania; osobny plik, aby zmiany liczników nie unieważniały planów usunięcia. */
interface TaskRuntime {
  next_run: number | null;
  last_run: number | null;
  last_exit: number | null;
  run_count: number;
  skipped: number;
  ended: "completed" | "expired" | null;
  running: string | null;
  queued: boolean;
  last_hash: string | null;
  history: RunEntry[];
}

const ID_PATTERN = "^cron-[0-9]+$";

function emptyRuntime(): TaskRuntime {
  return { next_run: null, last_run: null, last_exit: null, run_count: 0, skipped: 0, ended: null, running: null, queued: false, last_hash: null, history: [] };
}

function readJson<T>(path: string): T | null {
  try {
    return JSON.parse(readFileSync(path, "utf8")) as T;
  } catch {
    return null;
  }
}

function writeAtomic(path: string, text: string): void {
  const temporary = path + ".tmp";
  writeFileSync(temporary, text);
  renameSync(temporary, path);
}

function idNumber(id: string): number {
  return Number(id.slice(5));
}

/** Magazyn zadań w obszarze `cron` katalogu sesji: definicje, stan wykonania, licznik identyfikatorów, skrzynka komunikatów. */
class CronStore {
  readonly root: string;
  readonly #tasks: string;
  readonly #state: string;

  constructor(root: string) {
    this.root = root;
    this.#tasks = join(root, "tasks");
    this.#state = join(root, "state");
    mkdirSync(this.#tasks, { recursive: true });
    mkdirSync(this.#state, { recursive: true });
  }

  definitionPath(id: string): string {
    return join(this.#tasks, id + ".json");
  }

  /** Nadaje kolejny identyfikator; numery zadań usuniętych nie wracają do obiegu. */
  nextId(): string {
    const path = join(this.root, "counter");
    const stored = existsSync(path) ? Number(readFileSync(path, "utf8")) : 0;
    const highest = this.list().reduce((top, task) => Math.max(top, idNumber(task.id)), Number.isFinite(stored) ? stored : 0);
    writeAtomic(path, String(highest + 1));
    return "cron-" + (highest + 1);
  }

  save(definition: TaskDefinition): void {
    writeAtomic(this.definitionPath(definition.id), JSON.stringify(definition, null, 1) + "\n");
  }

  find(id: string): TaskDefinition | null {
    return new RegExp(ID_PATTERN).test(id) ? readJson<TaskDefinition>(this.definitionPath(id)) : null;
  }

  load(id: string): TaskDefinition {
    const found = this.find(id);
    if (found === null) throw new ToolError("not_found", "Brak zadania " + id + ".", "Wykaz zadań zwraca CronList.");
    return found;
  }

  list(): TaskDefinition[] {
    const found: TaskDefinition[] = [];
    for (const name of readdirSync(this.#tasks)) {
      const definition = name.endsWith(".json") ? readJson<TaskDefinition>(join(this.#tasks, name)) : null;
      if (definition !== null) found.push(definition);
    }
    return found.sort((left, right) => idNumber(left.id) - idNumber(right.id));
  }

  runtime(id: string): TaskRuntime {
    return { ...emptyRuntime(), ...(readJson<TaskRuntime>(join(this.#state, id + ".json")) ?? {}) };
  }

  saveRuntime(id: string, runtime: TaskRuntime): void {
    writeAtomic(join(this.#state, id + ".json"), JSON.stringify(runtime) + "\n");
  }

  /** Dopisuje komunikat zadania do skrzynki sesji i zwraca jej ścieżkę. */
  appendInbox(entry: Record<string, unknown>): string {
    const path = join(this.root, "inbox.jsonl");
    appendFileSync(path, JSON.stringify(entry) + "\n");
    return path;
  }
}

/** Stan zadania wyliczany z definicji i stanu wykonania; wygaśnięcie nie wymaga osobnego odliczania. */
function statusOf(definition: TaskDefinition, runtime: TaskRuntime, now: number): TaskStatus {
  if (runtime.ended !== null) return runtime.ended;
  if (definition.expires !== null && definition.expires <= now) return "expired";
  return definition.paused ? "paused" : "active";
}

export { CronStore, statusOf, emptyRuntime, ID_PATTERN };
export type { TaskDefinition, TaskRuntime, RunEntry, DeliverMode, OverlapMode, TaskStatus, RunTrigger };
