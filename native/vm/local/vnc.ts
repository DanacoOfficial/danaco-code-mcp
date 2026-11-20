// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import type { Clock } from "../../core/index.ts";
import type { PointerAction } from "../requests.ts";

const NOT_BUILT = "VNC client not built into this revision";

/** `clock` odmierza akcje `pause`, `signal` przerywa połączenie. */
interface VncTarget {
  host: string;
  port: number;
  password: string;
  timeoutMs: number;
  clock: Clock;
  signal: AbortSignal;
}

type VncCapture = { ok: true; png: Uint8Array; width: number; height: number } | { ok: false; reason: string };
type VncReplay = { ok: true; done: number } | { ok: false; done: number; reason: string };

async function vncScreenshot(target: VncTarget): Promise<VncCapture> {
  return { ok: false, reason: NOT_BUILT + " (" + target.host + ":" + target.port + ")" };
}

async function vncInput(target: VncTarget, actions: readonly PointerAction[]): Promise<VncReplay> {
  return { ok: false, done: 0, reason: NOT_BUILT + " (" + target.host + ":" + target.port + ", " + actions.length + ")" };
}

export { vncScreenshot, vncInput };
export type { VncTarget, VncCapture, VncReplay };
