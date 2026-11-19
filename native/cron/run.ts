// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { createHash } from "node:crypto";
import { ToolError, cleanOutput, formatDuration } from "../core/index.ts";
import type { ToolContext, ToolResult } from "../core/index.ts";
import { runWord } from "./render.ts";
import { schedulerFor } from "./scheduler.ts";
import type { Scheduler } from "./scheduler.ts";
import type { RunEntry, TaskDefinition, TaskRuntime } from "./store.ts";

const CAPTURE_CHARS = 200_000;

interface Execution {
  state: RunEntry["state"];
  exit: number | null;
  durationMs: number;
  body: string;
  output: string | null;
}

async function executeCommand(definition: TaskDefinition, command: string, context: ToolContext): Promise<Execution> {
  const directory = definition.cwd === null ? context.cwd : context.guard.check("cwd", definition.cwd);
  const outcome = await context.spawn({
    argv: ["bash", "-c", command],
    cwd: directory,
    timeoutMs: definition.timeout_s * 1000,
    captureChars: CAPTURE_CHARS,
    onLine: (_stream, line) => context.emit(line),
  });
  const state = outcome.timedOut ? "timeout" : outcome.stopped ? "stopped" : outcome.exitCode === 0 ? "ok" : "exit";
  const captured = [outcome.stdout, outcome.stderr].filter((text) => text.trim() !== "").join("\n");
  const clipped = outcome.stdoutChars + outcome.stderrChars > outcome.stdout.length + outcome.stderr.length;
  const body = cleanOutput(captured).trim() + (clipped ? "\n[pełne wyjście: " + outcome.stdoutPath + "]" : "");
  return { state, exit: outcome.exitCode, durationMs: outcome.durationMs, body, output: outcome.stdoutPath };
}

function executeMessage(definition: TaskDefinition, message: string, scheduler: Scheduler, context: ToolContext): Execution {
  scheduler.store.appendInbox({ id: definition.id, name: definition.name, at: context.clock.now(), message });
  return { state: "message", exit: null, durationMs: 0, body: message, output: null };
}

/** Rozstrzyga, czy wyjście trafia do kontekstu; uruchomienie ręczne pokazuje je zawsze. */
function showsOutput(definition: TaskDefinition, execution: Execution, changed: boolean, scheduled: boolean): boolean {
  if (!scheduled || definition.deliver === "always") return true;
  if (definition.deliver === "error") return execution.state !== "ok";
  return definition.deliver === "change" && changed;
}

function resultText(definition: TaskDefinition, execution: Execution, label: string, show: boolean, unchanged: boolean): string {
  if (execution.state === "message") return definition.id + ": " + execution.body;
  const head = definition.id + " " + label + " " + runWord(execution) + " " + formatDuration(execution.durationMs);
  if (show) return execution.body === "" ? head : head + "\n" + execution.body;
  return head + (unchanged ? " bez zmian" : "");
}

function record(scheduler: Scheduler, id: string, runtime: TaskRuntime, entry: RunEntry, hash: string | null): void {
  runtime.history = [...runtime.history, entry].slice(-scheduler.settings.historyKeep);
  runtime.last_run = entry.at;
  runtime.last_exit = entry.exit;
  if (hash !== null) runtime.last_hash = hash;
  runtime.running = null;
  scheduler.store.saveRuntime(id, runtime);
}

/**
 * Wykonuje jedno uruchomienie zadania. Wywołanie zlecone przez harmonogram rozpoznaje po identyfikatorze zadania w tle
 * zapisanym w stanie; każde inne jest uruchomieniem ręcznym, które nie zużywa limitu `max_runs`.
 */
async function runTask(input: Record<string, unknown>, context: ToolContext): Promise<ToolResult> {
  const id = String(input["id"]);
  const scheduler = schedulerFor(context);
  const before = scheduler.store.runtime(id);
  const scheduled = before.running === context.call.id;
  const definition = scheduler.store.find(id);
  if (definition === null) {
    if (!scheduled) throw new ToolError("not_found", "Brak zadania " + id + ".", "Wykaz zadań zwraca CronList.");
    scheduler.store.saveRuntime(id, { ...before, running: null });
    return { text: id + " usunięte, uruchomienie pominięte" };
  }
  if (!scheduled) {
    if (scheduler.isRunning(before)) throw new ToolError("busy", "Zadanie " + id + " właśnie trwa (" + before.running + ").", "Wynik uruchomienia zostanie doręczony samoczynnie.");
    scheduler.store.saveRuntime(id, { ...before, running: context.call.id });
  }
  const startedAt = context.clock.now();
  const settle = (execution: Execution): string => {
    const runtime = scheduler.store.runtime(id);
    const hash = definition.command === null ? null : createHash("sha256").update(execution.state + "\n" + execution.exit + "\n" + execution.body).digest("hex");
    const changed = hash !== runtime.last_hash;
    const entry: RunEntry = { at: startedAt, trigger: scheduled ? "schedule" : "manual", state: execution.state, exit: execution.exit, duration_ms: execution.durationMs, work: context.call.id, output: execution.output };
    record(scheduler, id, runtime, entry, hash);
    context.audit({ event: "cron_run", cron: id, trigger: entry.trigger, state: entry.state, exit: entry.exit });
    scheduler.finished(id);
    const show = showsOutput(definition, execution, changed, scheduled);
    return resultText(definition, execution, scheduled ? "#" + runtime.run_count : "ręcznie", show, definition.deliver === "change" && !changed);
  };
  let execution: Execution;
  try {
    execution = definition.command === null ? executeMessage(definition, definition.message ?? "", scheduler, context) : await executeCommand(definition, definition.command, context);
  } catch (failure) {
    settle({ state: "stopped", exit: null, durationMs: 0, body: "", output: null });
    throw failure;
  }
  const failed = execution.state !== "ok" && execution.state !== "message";
  return { text: settle(execution), isError: failed, keep: "both", data: { id, trigger: scheduled ? "schedule" : "manual", state: execution.state, exit: execution.exit, duration_ms: execution.durationMs, output: execution.output } };
}

export { runTask };
