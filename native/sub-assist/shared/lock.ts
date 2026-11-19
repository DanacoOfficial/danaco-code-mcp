// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { linkSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { ToolError } from "../../core/index.ts";

interface LockOptions {
  timeoutMs: number;
  staleMs: number;
  now(): number;
}

const RETRY_MS = 5;
const pause = new Int32Array(new SharedArrayBuffer(4));

function processAlive(pid: number): boolean {
  try {
    process.kill(pid, 0);
    return true;
  } catch {
    return false;
  }
}

/** Zakłada blokadę dowiązaniem gotowego pliku, więc plik blokady nigdy nie jest niepełny. */
function tryLock(path: string, now: number): boolean {
  const draft = path + "." + process.pid + ".draft";
  writeFileSync(draft, JSON.stringify({ pid: process.pid, at: now }), { mode: 0o600 });
  try {
    linkSync(draft, path);
    return true;
  } catch (failure) {
    if ((failure as NodeJS.ErrnoException).code === "EEXIST") return false;
    throw failure;
  } finally {
    rmSync(draft, { force: true });
  }
}

/** Treść pliku blokady; plik powstaje kompletny, więc treść nieczytelna nie pochodzi od tego programu. */
function holderOf(raw: string): { pid?: unknown; at?: unknown } {
  try {
    const parsed: unknown = JSON.parse(raw);
    return typeof parsed === "object" && parsed !== null ? (parsed as { pid?: unknown; at?: unknown }) : {};
  } catch {
    return {};
  }
}

function breakStale(path: string, options: LockOptions): void {
  let raw: string;
  try {
    raw = readFileSync(path, "utf8");
  } catch {
    return;
  }
  const holder = holderOf(raw);
  const dead = typeof holder.pid !== "number" || (holder.pid !== process.pid && !processAlive(holder.pid));
  const old = typeof holder.at !== "number" || Math.abs(options.now() - holder.at) > options.staleMs;
  if (dead || old) rmSync(path, { force: true });
}

/** Wykonuje czynność synchroniczną pod blokadą między procesami; blokada trwa wyłącznie przez czas czynności. */
function withFileLock<T>(path: string, options: LockOptions, action: () => T): T {
  const attempts = Math.max(1, Math.ceil(options.timeoutMs / RETRY_MS));
  for (let attempt = 0; ; attempt += 1) {
    if (tryLock(path, options.now())) break;
    breakStale(path, options);
    if (attempt >= attempts) throw new ToolError("state_busy", "Stan asystenta jest zablokowany przez inny proces.", "Ponów polecenie; blokada: " + path + ".");
    Atomics.wait(pause, 0, 0, RETRY_MS);
  }
  try {
    return action();
  } finally {
    rmSync(path, { force: true });
  }
}

export { withFileLock };
export type { LockOptions };
