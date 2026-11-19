// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { statSync } from "node:fs";
import { ToolError, defineCommandTool, rejectWaitingCommand } from "../core/index.ts";
import type { ToolContext, ToolResult } from "../core/index.ts";
import { commandAlarm, inspectCommand } from "../safety/index.ts";
import { SHARED, present, taskData, taskLine, verbosityOf } from "./render.ts";
import { runTask } from "./run.ts";
import { formatMoment, parseMoment, parseSchedule } from "./schedule.ts";
import { schedulerFor } from "./scheduler.ts";
import type { Scheduler } from "./scheduler.ts";
import { ID_PATTERN, emptyRuntime, statusOf } from "./store.ts";
import type { DeliverMode, OverlapMode, TaskDefinition } from "./store.ts";

const TOOL = "CronCreate";

function text(input: Record<string, unknown>, key: string): string | null {
  const value = input[key];
  return typeof value === "string" && value.trim() !== "" ? value : null;
}

function exactlyOne(input: Record<string, unknown>, first: string, second: string): void {
  if ((text(input, first) === null) === (text(input, second) === null))
    throw new ToolError("invalid_argument", "Wymagane jest dokładnie jedno z pól " + first + " i " + second + ".");
}

/** Strażnica polecenia: odrzuca oczekiwanie, a zmianę i usuwanie plików wstrzymuje do jawnego wskazania wzorców w `intended`. */
function commandAlarmText(command: string, intended: readonly string[]): string {
  rejectWaitingCommand(command);
  const inspection = inspectCommand(command, "bash");
  const pending = [...new Set(inspection.hits.map((hit) => hit.id))].filter((id) => !intended.includes(id));
  if (pending.length === 0) return "";
  return commandAlarm(inspection) + "\nZadanie NIE zostało utworzone: polecenie wykonywane cyklicznie zmienia albo usuwa pliki. Kontynuacja wymaga intended=" + JSON.stringify(pending) + ".";
}

function resolveDirectory(input: Record<string, unknown>, context: ToolContext): string | null {
  const requested = text(input, "cwd");
  if (requested === null) return null;
  const resolved = context.guard.check("cwd", requested, context.cwd);
  const found = statSync(resolved, { throwIfNoEntry: false });
  if (found === undefined || !found.isDirectory()) throw new ToolError("invalid_argument", "Katalog roboczy nie istnieje: " + resolved + ".");
  return resolved;
}

function resolveTimeout(input: Record<string, unknown>, scheduler: Scheduler): number {
  const requested = typeof input["timeout_s"] === "number" ? input["timeout_s"] : scheduler.settings.timeoutS;
  if (requested > scheduler.settings.maxRuntimeS) throw new ToolError("invalid_argument", "timeout_s najwyżej " + scheduler.settings.maxRuntimeS + " (limit Operatora).");
  return requested;
}

function requireCapacity(scheduler: Scheduler, now: number): void {
  const live = scheduler.store.list().filter((task) => ["active", "paused"].includes(statusOf(task, scheduler.store.runtime(task.id), now)));
  if (live.length >= scheduler.settings.maxActive)
    throw new ToolError("limit_reached", "Limit " + scheduler.settings.maxActive + " aktywnych zadań został osiągnięty.", "Usuń zbędne zadania narzędziem CronDelete.");
}

function buildDefinition(input: Record<string, unknown>, context: ToolContext, scheduler: Scheduler, now: number): Omit<TaskDefinition, "id"> {
  const schedule = text(input, "schedule");
  const at = text(input, "at");
  const expires = text(input, "expires");
  const command = text(input, "command");
  return {
    name: text(input, "name"),
    schedule: schedule === null ? null : parseSchedule(schedule, scheduler.settings.minIntervalS).text,
    at: at === null ? null : parseMoment(at, now, "at"),
    command,
    message: text(input, "message"),
    cwd: command === null ? null : resolveDirectory(input, context),
    timeout_s: resolveTimeout(input, scheduler),
    max_runs: typeof input["max_runs"] === "number" ? input["max_runs"] : null,
    expires: expires === null ? null : parseMoment(expires, now, "expires"),
    deliver: (input["deliver"] as DeliverMode | undefined) ?? "always",
    overlap: (input["overlap"] as OverlapMode | undefined) ?? "skip",
    paused: false,
    created_at: now,
  };
}

async function requireConsent(input: Record<string, unknown>, command: string, context: ToolContext): Promise<void> {
  if (input["confirm_command"] !== true)
    throw new ToolError("confirmation_required", "Polecenie wykonywane cyklicznie wymaga confirm_command=true.", "Uruchomienia terminowe nie pytają ponownie o zgodę.");
  const decision = await context.permission({ tool: TOOL, sideEffects: "exec", input, target: command });
  if (decision.behavior !== "allow") throw new ToolError("permission_denied", "Brak zgody na zadanie cykliczne" + (decision.reason === undefined ? "." : ": " + decision.reason + "."));
}

async function createTask(input: Record<string, unknown>, context: ToolContext): Promise<ToolResult> {
  exactlyOne(input, "schedule", "at");
  exactlyOne(input, "command", "message");
  const scheduler = schedulerFor(context);
  const now = context.clock.now();
  const command = text(input, "command");
  const intended = Array.isArray(input["intended"]) ? (input["intended"] as string[]) : [];
  const alarm = command === null ? "" : commandAlarmText(command, intended);
  if (alarm !== "") return { text: alarm, isError: true, data: { created: false, alarm: true } };
  const draft = buildDefinition(input, context, scheduler, now);
  requireCapacity(scheduler, now);
  if (!scheduler.connected) throw new ToolError("service_missing", "Interfejs executor nie został podłączony.", "Harmonogram wymaga wykonawcy rdzenia podłączonego przez integratora.");
  if (command !== null) await requireConsent(input, command, context);
  const definition: TaskDefinition = { id: scheduler.store.nextId(), ...draft };
  const runtime = { ...emptyRuntime(), next_run: scheduler.first(definition, now) };
  scheduler.store.save(definition);
  scheduler.store.saveRuntime(definition.id, runtime);
  context.audit({ event: "cron_create", cron: definition.id, schedule: definition.schedule, at: definition.at, action: command === null ? "message" : "command" });
  const started = input["run_now"] === true ? " ręcznie " + scheduler.submitRun(definition.id) : "";
  scheduler.sync();
  const when = definition.schedule === null ? " jednorazowo " + formatMoment(definition.at, now) : " " + definition.schedule + " następne " + formatMoment(runtime.next_run, now);
  const line = verbosityOf(input) === "normal" ? definition.id + when + started : taskLine(definition, runtime, now, verbosityOf(input)) + started;
  return present(input, [taskData(definition, runtime, now)], [line]);
}

const cronCreate = defineCommandTool({
  name: TOOL,
  description:
    "Tworzy zadanie harmonogramu sesji: powtarzalne (wyrażenie cron z pięcioma polami w czasie lokalnym albo interwał: every 10m, 30s, 2h, 1d) lub jednorazowe (at). " +
    "Akcją jest dokładnie jedno: command (polecenie bash) albo message (przypomnienie). Wynik każdego uruchomienia trafia do kontekstu samoczynnie; niczego nie trzeba odpytywać. " +
    "Polecenie wymaga confirm_command=true; polecenia czekające są odrzucane, a zmieniające albo usuwające pliki wstrzymuje alarm do wskazania wzorców w intended. " +
    "Zadanie nie uruchamia agentów AI. Terminy spóźnione o ponad 2 minuty nie są nadrabiane. NIE należy używać do jednorazowego polecenia wykonywanego od razu; służy do tego Bash. " +
    "Wykaz zwraca CronList, usuwa i wstrzymuje CronDelete.",
  sideEffects: "exec",
  defaultCommand: "create",
  shared: SHARED,
  keep: "both",
  commands: {
    create: {
      description: "tworzy zadanie i zwraca wiersz: identyfikator, harmonogram, następny termin",
      properties: {
        schedule: { type: "string", minLength: 1, maxLength: 200, description: "Wyrażenie cron z pięcioma polami (minuta godzina dzień miesiąc dzień_tygodnia) albo interwał (every 10m, 30s, 2h, 1d); wyklucza at. Domyślnie brak." },
        at: { type: "string", minLength: 1, maxLength: 64, description: "Jednorazowe uruchomienie: czas względny (10m, 2h, 1d) albo data ISO 8601; wyklucza schedule. Domyślnie brak." },
        command: { type: "string", minLength: 1, maxLength: 20000, description: "Polecenie bash uruchamiane w terminie; wyklucza message. Domyślnie brak." },
        message: { type: "string", minLength: 1, maxLength: 4000, description: "Przypomnienie doręczane do kontekstu w terminie i dopisywane do inbox.jsonl sesji; wyklucza command. Domyślnie brak." },
        confirm_command: { type: "boolean", description: "Jawna zgoda na polecenie wykonywane cyklicznie bez ponownego pytania o zgodę (wymagana z command). Domyślnie false." },
        intended: { type: "array", items: { type: "string", minLength: 1 }, maxItems: 30, description: "Identyfikatory wzorców zmiany albo usuwania plików wymienione w alarmie, uznane za zamierzone. Domyślnie brak." },
        timeout_s: { type: "integer", minimum: 1, maximum: 604800, description: "Limit czasu jednego uruchomienia polecenia w sekundach. Domyślnie 900." },
        cwd: { type: "string", minLength: 1, description: "Katalog roboczy polecenia. Domyślnie katalog roboczy sesji." },
        max_runs: { type: "integer", minimum: 1, description: "Liczba uruchomień terminowych, po której zadanie się kończy. Domyślnie bez limitu." },
        expires: { type: "string", minLength: 1, maxLength: 64, description: "Wygaśnięcie: czas względny (2h, 1d) albo data ISO 8601. Domyślnie bez wygaśnięcia." },
        name: { type: "string", minLength: 1, maxLength: 60, description: "Krótka nazwa zadania w wykazie. Domyślnie brak." },
        deliver: { type: "string", enum: ["always", "error", "change", "none"], description: "Kiedy wyjście polecenia trafia do kontekstu: always, error (tylko błąd), change (tylko gdy różni się od poprzedniego), none (sam wiersz stanu). Domyślnie always." },
        overlap: { type: "string", enum: ["skip", "queue"], description: "Termin w czasie trwania poprzedniego uruchomienia: skip (pominięcie) albo queue (jedno uruchomienie zaraz po zakończeniu). Domyślnie skip." },
        run_now: { type: "boolean", description: "Uruchamia zadanie od razu po utworzeniu, poza terminami i limitem max_runs. Domyślnie false." },
      },
      run: createTask,
    },
    run: {
      description: "uruchamia istniejące zadanie od razu, poza terminami i limitem max_runs",
      properties: { id: { type: "string", pattern: ID_PATTERN, description: "Identyfikator zadania (cron-N). Domyślnie brak (wymagany)." } },
      required: ["id"],
      run: runTask,
    },
  },
});

export { cronCreate };
