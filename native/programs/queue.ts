// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

/** Kolejka zadań ciężkich jednego procesu: najwyżej `limit` zadań naraz, pozostałe czekają w kolejności zgłoszeń. */
class SlotQueue {
  #active = 0;
  #waiting: Array<(granted: boolean) => void> = [];

  get waiting(): number {
    return this.#waiting.length;
  }

  /** Zwraca prawdę po przydzieleniu miejsca, fałsz po zatrzymaniu zadania w kolejce. */
  acquire(limit: number, signal: AbortSignal, onWait: (position: number) => void): Promise<boolean> {
    if (signal.aborted) return Promise.resolve(false);
    if (this.#active < limit) {
      this.#active += 1;
      return Promise.resolve(true);
    }
    return new Promise((resolve) => {
      const grant = (granted: boolean): void => {
        signal.removeEventListener("abort", cancel);
        resolve(granted);
      };
      const cancel = (): void => {
        this.#waiting = this.#waiting.filter((item) => item !== grant);
        resolve(false);
      };
      signal.addEventListener("abort", cancel, { once: true });
      this.#waiting.push(grant);
      onWait(this.#waiting.length);
    });
  }

  release(): void {
    const next = this.#waiting.shift();
    if (next === undefined) this.#active -= 1;
    else next(true);
  }
}

export { SlotQueue };
