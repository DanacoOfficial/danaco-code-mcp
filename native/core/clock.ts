// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

interface Clock {
  now(): number;
  monotonicNow(): number;
  setTimeout(callback: () => void, ms: number, options?: { unref?: boolean }): () => void;
}

const systemClock: Clock = {
  now: () => Date.now(),
  monotonicNow: () => performance.now(),
  setTimeout(callback, ms, options) {
    const timer = setTimeout(callback, ms);
    if (options?.unref === true) timer.unref();
    return () => clearTimeout(timer);
  },
};

function defer(action: () => void): void {
  setImmediate(action);
}

function isoStamp(now: number): string {
  return new Date(now).toISOString().replace(/\.\d{3}Z$/, "Z");
}

function formatDuration(ms: number): string {
  if (ms < 1000) return Math.round(ms) + " ms";
  if (ms < 60_000) return (ms / 1000).toFixed(1) + " s";
  return Math.floor(ms / 60_000) + " min " + Math.round((ms % 60_000) / 1000) + " s";
}

export { systemClock, defer, isoStamp, formatDuration };
export type { Clock };
