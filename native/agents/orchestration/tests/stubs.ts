// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import type { AgentRequest, AgentSnapshot, AgentsPort } from "../ports.ts";

type Reply = Partial<AgentSnapshot> | null;

/** Zaślepka usługi `agents`: agent kończy turę od razu według `reply` albo ręcznie przez `finish`. */
class AgentsStub implements AgentsPort {
  readonly requests: AgentRequest[] = [];
  readonly stops: Array<{ number: number; reason: string }> = [];
  readonly snapshots = new Map<number, AgentSnapshot>();
  readonly #listeners = new Set<(snapshot: AgentSnapshot) => void>();
  readonly #startWaiters: Array<{ count: number; resolve: () => void }> = [];
  reply: (request: AgentRequest, number: number) => Reply = () => null;
  failStart: (request: AgentRequest) => boolean = () => false;
  ignoreStop = false;
  onSubscribe: () => void = () => undefined;
  peak = 0;

  async start(request: AgentRequest): Promise<AgentSnapshot> {
    if (this.failStart(request)) throw new Error("odmowa startu agenta");
    const number = this.requests.push(request);
    const snapshot: AgentSnapshot = { number, state: "running", description: request.description ?? "", cost_usd: 0, turns: 0, result: "", result_path: "", write_scope: request.write_scope ?? [] };
    this.snapshots.set(number, snapshot);
    this.peak = Math.max(this.peak, this.running().length);
    const reply = this.reply(request, number);
    if (reply !== null) queueMicrotask(() => this.finish(number, reply));
    for (const waiter of this.#startWaiters.filter((item) => item.count <= this.requests.length)) {
      this.#startWaiters.splice(this.#startWaiters.indexOf(waiter), 1);
      waiter.resolve();
    }
    return { ...snapshot };
  }

  /** Pomoc wyłącznie testowa: spełnia się, gdy uruchomiono co najmniej podaną liczbę agentów. */
  started(count: number): Promise<void> {
    if (this.requests.length >= count) return Promise.resolve();
    return new Promise((resolve) => this.#startWaiters.push({ count, resolve }));
  }

  add(number: number, patch: Partial<AgentSnapshot> = {}): AgentSnapshot {
    const snapshot: AgentSnapshot = { number, state: "running", description: "", cost_usd: 0, turns: 0, result: "", result_path: "", write_scope: [], ...patch };
    this.snapshots.set(number, snapshot);
    return snapshot;
  }

  finish(number: number, patch: Partial<AgentSnapshot> = {}): void {
    const current = this.snapshots.get(number);
    if (current === undefined || current.state !== "running") return;
    const next: AgentSnapshot = { ...current, state: "done", turns: 1, ...patch };
    this.snapshots.set(number, next);
    for (const listener of [...this.#listeners]) listener({ ...next });
  }

  running(): number[] {
    return [...this.snapshots.values()].filter((snapshot) => snapshot.state === "running").map((snapshot) => snapshot.number);
  }

  get(number: number): AgentSnapshot | undefined {
    const found = this.snapshots.get(number);
    return found === undefined ? undefined : { ...found };
  }

  list(): AgentSnapshot[] {
    return [...this.snapshots.values()].map((snapshot) => ({ ...snapshot }));
  }

  stop(number: number, reason: string): void {
    this.stops.push({ number, reason });
    if (!this.ignoreStop) this.finish(number, { state: "stopped" });
  }

  subscribe(listener: (snapshot: AgentSnapshot) => void): () => void {
    this.#listeners.add(listener);
    this.onSubscribe();
    return () => void this.#listeners.delete(listener);
  }

  get listeners(): number {
    return this.#listeners.size;
  }
}

/** Pomoc wyłącznie testowa: oddaje sterowanie do następnego obiegu pętli zdarzeń. */
function settle(): Promise<void> {
  return new Promise((resolve) => setImmediate(resolve));
}

export { AgentsStub, settle };
