// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { EventQueue, isChangingEvent, trimmed } from "./events.ts";
import type { Batch, MainEvent } from "./events.ts";

/** Materiał jednej oceny: partia zdarzeń, a dla oceny po turze także numer tury i raport końcowy. */
interface Assignment {
  turn: number | null;
  batch: Batch;
  report: string | null;
  partial: boolean;
}

interface DriverOptions {
  queueLimit: number;
  textLimit: number;
  /** Czy asystent czuwa; poza czuwaniem zdarzenia czekają na ocenę na żądanie. */
  active(): boolean;
  /** Ocena jednej partii albo tury; sterownik prowadzi najwyżej jedną naraz. */
  evaluate(assignment: Assignment): Promise<void>;
  onFailure(error: unknown, assignment: Assignment): void;
}

interface Driver {
  /** Przyjmuje zdarzenie sesji głównej; wraca od razu i niczego nie wstrzymuje. */
  accept(event: MainEvent): void;
  resume(): void;
  /** Materiał dla oceny na żądanie Operatora albo `null`, gdy nic nie czeka. */
  claim(): Assignment | null;
  readonly busy: boolean;
  readonly pending: number;
  settled(): Promise<void>;
}

/** Wykonuje oceny pojedynczo; kolejną uruchamia po zakończeniu poprzedniej, poza stosem wywołania `accept`. */
class SerialPump {
  readonly #options: Pick<DriverOptions, "active" | "evaluate" | "onFailure">;
  readonly #next: () => Assignment | null;
  #busy = false;
  #scheduled = 0;
  #waiters: Array<() => void> = [];

  constructor(options: Pick<DriverOptions, "active" | "evaluate" | "onFailure">, next: () => Assignment | null) {
    this.#options = options;
    this.#next = next;
  }

  get busy(): boolean {
    return this.#busy;
  }

  schedule(): void {
    this.#scheduled += 1;
    queueMicrotask(() => {
      this.#scheduled -= 1;
      this.#run();
    });
  }

  #run(): void {
    if (this.#busy) return;
    const assignment = this.#active() ? this.#next() : null;
    if (assignment === null) {
      if (this.#scheduled === 0) for (const waiter of this.#waiters.splice(0)) waiter();
      return;
    }
    this.#busy = true;
    let running: Promise<void>;
    try {
      running = this.#options.evaluate(assignment);
    } catch (error) {
      running = Promise.reject(error);
    }
    running
      .catch((error: unknown) => this.#options.onFailure(error, assignment))
      .finally(() => {
        this.#busy = false;
        this.#run();
      });
  }

  /** Błąd odczytu trybu nie przerywa pracy: ocena jest pomijana do następnego zdarzenia. */
  #active(): boolean {
    try {
      return this.#options.active();
    } catch {
      return false;
    }
  }

  settled(): Promise<void> {
    if (!this.#busy && this.#scheduled === 0) return Promise.resolve();
    return new Promise((resolve) => this.#waiters.push(resolve));
  }
}

/** Sterownik równoległy z turą: kolejna partia obejmuje wszystko, co napłynęło w trakcie poprzedniej oceny. */
class ParallelDriver implements Driver {
  readonly #options: DriverOptions;
  readonly #queue: EventQueue;
  readonly #pump: SerialPump;
  #changing = 0;

  constructor(options: DriverOptions) {
    this.#options = options;
    this.#queue = new EventQueue(options.queueLimit);
    this.#pump = new SerialPump(options, () => this.#take());
  }

  get busy(): boolean {
    return this.#pump.busy;
  }

  get pending(): number {
    return this.#queue.size;
  }

  accept(event: MainEvent): void {
    this.#queue.push(trimmed(event, this.#options.textLimit));
    if (isChangingEvent(event)) this.#changing += 1;
    this.#pump.schedule();
  }

  resume(): void {
    this.#pump.schedule();
  }

  /** Partia powstaje dopiero, gdy w kolejce jest zdarzenie inne niż odczyt; same odczyty nie uruchamiają modelu. */
  #take(): Assignment | null {
    return this.#changing === 0 ? null : this.claim();
  }

  claim(): Assignment | null {
    if (this.#queue.size === 0 && this.#queue.summarized === 0) return null;
    this.#changing = 0;
    return { turn: null, batch: this.#queue.take(), report: null, partial: false };
  }

  settled(): Promise<void> {
    return this.#pump.settled();
  }
}

/** Sterownik po zakończonej turze: ocenia całe tury w kolejności ich zakończenia. */
class TurnEndDriver implements Driver {
  readonly #options: DriverOptions & { turnsKeep: number };
  readonly #pump: SerialPump;
  #current: EventQueue;
  #turns: Assignment[] = [];

  constructor(options: DriverOptions & { turnsKeep: number }) {
    this.#options = options;
    this.#current = new EventQueue(options.queueLimit);
    this.#pump = new SerialPump(options, () => this.#turns.shift() ?? null);
  }

  get busy(): boolean {
    return this.#pump.busy;
  }

  get pending(): number {
    return this.#turns.length;
  }

  accept(event: MainEvent): void {
    this.#current.push(trimmed(event, this.#options.textLimit));
    if (event.kind !== "turn_end") return;
    this.#turns.push({ turn: event.turn, batch: this.#current.take(), report: event.text ?? "", partial: false });
    if (!this.#options.active()) this.#turns = this.#turns.slice(-this.#options.turnsKeep);
    this.#pump.schedule();
  }

  resume(): void {
    this.#pump.schedule();
  }

  claim(): Assignment | null {
    const finished = this.#turns.shift();
    if (finished !== undefined) return finished;
    if (this.#current.size === 0 && this.#current.summarized === 0) return null;
    return { turn: null, batch: this.#current.take(), report: null, partial: true };
  }

  settled(): Promise<void> {
    return this.#pump.settled();
  }
}

export { ParallelDriver, TurnEndDriver };
export type { Assignment, DriverOptions, Driver };
