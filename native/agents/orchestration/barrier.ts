// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { formatDuration } from "../../core/index.ts";
import type { Clock } from "../../core/index.ts";
import { firstLine, isFinished, usd } from "./ports.ts";
import type { AgentSnapshot, AgentsPort, ExecutorPort } from "./ports.ts";
import type { RecordStore } from "./store.ts";

type BarrierMode = "all" | "any" | "count";
type BarrierState = "waiting" | "met" | "expired" | "unreachable" | "cancelled";

interface BarrierRecord {
  id: string;
  label: string;
  agents: number[];
  mode: BarrierMode;
  count: number;
  success_only: boolean;
  deadline_at: number | null;
  state: BarrierState;
  created_at: number;
  closed_at: number | null;
  registered_by: string;
  delivery: string;
}

interface BarrierDeps {
  agents: AgentsPort;
  executor: ExecutorPort;
  clock: Clock;
  store: RecordStore<BarrierRecord>;
  sessionDir: string;
  audit(event: Record<string, unknown>): void;
}

interface Armed {
  record: BarrierRecord;
  unsubscribe(): void;
  cancelDeadline(): void;
}

const TOOL = "AgentWait";

/** Bariery uzbrojone w tym procesie, osobno dla każdej usługi agentów; klucz łączy katalog sesji z identyfikatorem. */
const armedByPort = new WeakMap<AgentsPort, Map<string, Armed>>();

function armedMap(port: AgentsPort): Map<string, Armed> {
  const present = armedByPort.get(port);
  if (present !== undefined) return present;
  const created = new Map<string, Armed>();
  armedByPort.set(port, created);
  return created;
}

function barrierKey(deps: BarrierDeps, id: string): string {
  return deps.sessionDir + "\n" + id;
}

function required(record: BarrierRecord): number {
  if (record.mode === "all") return record.agents.length;
  return record.mode === "any" ? 1 : record.count;
}

function counts(record: BarrierRecord, port: AgentsPort): { finished: number; qualifying: number; running: number } {
  const snapshots = record.agents.map((number) => port.get(number));
  const finished = snapshots.filter((snapshot) => snapshot === undefined || isFinished(snapshot));
  const qualifying = record.success_only ? finished.filter((snapshot) => snapshot?.state === "done") : finished;
  return { finished: finished.length, qualifying: qualifying.length, running: snapshots.length - finished.length };
}

/** Ocena warunku na bieżącym stanie agentów; agent nieznany usłudze liczy się jako zakończony bez powodzenia. */
function evaluate(record: BarrierRecord, port: AgentsPort): BarrierState {
  const { qualifying, running } = counts(record, port);
  if (qualifying >= required(record)) return "met";
  return qualifying + running < required(record) ? "unreachable" : "waiting";
}

function disarm(deps: BarrierDeps, id: string): Armed | undefined {
  const map = armedMap(deps.agents);
  const armed = map.get(barrierKey(deps, id));
  if (armed === undefined) return undefined;
  armed.unsubscribe();
  armed.cancelDeadline();
  map.delete(barrierKey(deps, id));
  return armed;
}

/** Zamyka barierę i zleca rdzeniowi jedno wywołanie, którego wynik jest zdarzeniem dla agenta. */
function fire(record: BarrierRecord, state: BarrierState, deps: BarrierDeps): void {
  disarm(deps, record.id);
  if (record.state !== "waiting") return;
  record.state = state;
  record.closed_at = deps.clock.now();
  deps.store.save(record);
  const receipt = deps.executor.submit(TOOL, { action: "status", barrier_id: record.id });
  record.delivery = receipt.id ?? "";
  deps.store.save(record);
  deps.audit({ event: "barrier_closed", barrier: record.id, state, delivery: record.delivery });
}

function arm(record: BarrierRecord, deps: BarrierDeps): void {
  const check = (): void => {
    const state = evaluate(record, deps.agents);
    if (state !== "waiting") fire(record, state, deps);
  };
  const unsubscribe = deps.agents.subscribe((snapshot) => {
    if (record.agents.includes(snapshot.number)) check();
  });
  const remaining = record.deadline_at === null ? null : Math.max(0, record.deadline_at - deps.clock.now());
  const cancelDeadline = remaining === null ? (): void => undefined : deps.clock.setTimeout(() => fire(record, "expired", deps), remaining, { unref: true });
  armedMap(deps.agents).set(barrierKey(deps, record.id), { record, unsubscribe, cancelDeadline });
}

/** Uzbraja bariery zapisane w sesji, których ten proces jeszcze nie prowadzi (po ponownym uruchomieniu). */
function restore(deps: BarrierDeps): number {
  const map = armedMap(deps.agents);
  const orphans = deps.store.list().filter((record) => record.state === "waiting" && !map.has(barrierKey(deps, record.id)));
  for (const record of orphans) {
    const state = record.deadline_at !== null && record.deadline_at <= deps.clock.now() ? "expired" : evaluate(record, deps.agents);
    if (state === "waiting") arm(record, deps);
    else fire(record, state, deps);
  }
  return orphans.length;
}

function cancel(id: string, deps: BarrierDeps): BarrierRecord | undefined {
  const record = disarm(deps, id)?.record ?? deps.store.load(id);
  if (record === undefined || record.state !== "waiting") return record;
  record.state = "cancelled";
  record.closed_at = deps.clock.now();
  deps.store.save(record);
  deps.audit({ event: "barrier_cancelled", barrier: record.id });
  return record;
}

function activeCount(deps: BarrierDeps): number {
  return deps.store.list().filter((record) => record.state === "waiting").length;
}

function modeLabel(record: BarrierRecord): string {
  const base = record.mode === "count" ? record.count + " z " + record.agents.length : record.mode;
  return record.success_only ? base + ", tylko udane" : base;
}

function headLine(record: BarrierRecord, port: AgentsPort, now: number): string {
  const { finished } = counts(record, port);
  const parts = [finished + "/" + record.agents.length + " zakończonych"];
  if (record.state === "waiting" && record.deadline_at !== null) parts.push("termin za " + formatDuration(Math.max(0, record.deadline_at - now)));
  if (record.state !== "waiting") parts.push("po " + formatDuration((record.closed_at ?? now) - record.created_at));
  if (record.label !== "") parts.push(record.label);
  return record.id + " " + record.state + " (" + modeLabel(record) + "): " + parts.join(", ");
}

function agentLine(number: number, snapshot: AgentSnapshot | undefined): string {
  if (snapshot === undefined) return "#" + number + " lost";
  const summary = isFinished(snapshot) ? firstLine(snapshot.result, 120) : "";
  return "#" + number + " " + snapshot.state + (snapshot.cost_usd > 0 ? " " + usd(snapshot.cost_usd) : "") + (summary === "" ? "" : " — " + summary);
}

/** Stan bariery: wiersz z licznikami, a po nim po jednym wierszu na agenta. */
function renderBarrier(record: BarrierRecord, port: AgentsPort, now: number): string {
  return [headLine(record, port, now), ...record.agents.map((number) => agentLine(number, port.get(number)))].join("\n");
}

export { TOOL, evaluate, arm, fire, restore, cancel, activeCount, renderBarrier, headLine, required };
export type { BarrierMode, BarrierState, BarrierRecord, BarrierDeps };
