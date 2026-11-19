// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { formatDuration } from "./clock.ts";
import type { WorkState } from "./contract.ts";

interface EventBase {
  id: string;
  tool: string;
  command: string | null;
  at: number;
  text: string;
}

interface ResultEvent extends EventBase {
  type: "result";
  state: Exclude<WorkState, "queued" | "running">;
  isError: boolean;
  chars: number;
  omitted: number;
  resultPath: string;
  durationMs: number;
  data?: unknown;
}

interface TimerEvent extends EventBase {
  type: "timer";
  elapsedMs: number;
  intervalMs: number;
}

interface StatusEvent extends EventBase {
  type: "status";
  state: WorkState;
  elapsedMs: number;
  note: string;
}

type DeliveryEvent = ResultEvent | TimerEvent | StatusEvent;

/** Kanał doręczeń do kontekstu agenta; podłącza go Code CLI, w testach kanał w pamięci. */
interface DeliveryChannel {
  deliver(event: DeliveryEvent): void;
}

/** Potwierdzenie przyjęcia wywołania zwracane natychmiast; wynik nadejdzie zdarzeniem. */
interface Receipt {
  accepted: boolean;
  id: string | null;
  tool: string;
  command: string | null;
  state: "queued" | "running" | "rejected";
  text: string;
  error?: { code: string; message: string; hint: string };
}

function label(event: EventBase): string {
  return event.id + " " + event.tool + (event.command === null ? "" : " " + event.command);
}

function timerText(event: Omit<TimerEvent, "text">): string {
  return label({ ...event, text: "" }) + ": działa " + formatDuration(event.elapsedMs) + "; wynik zostanie doręczony samoczynnie, stan co " + formatDuration(event.intervalMs) + ".";
}

function statusText(event: Omit<StatusEvent, "text">): string {
  const state = event.state === "queued" ? "w kolejce" : "działa";
  return label({ ...event, text: "" }) + ": " + state + " " + formatDuration(event.elapsedMs) + (event.note === "" ? "" : "; " + event.note);
}

function eventHeading(event: DeliveryEvent): string {
  if (event.type !== "result") return "";
  return label(event) + " [" + event.state + ", " + formatDuration(event.durationMs) + "]";
}

export { timerText, statusText, eventHeading };
export type { ResultEvent, TimerEvent, StatusEvent, DeliveryEvent, DeliveryChannel, Receipt };
