// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import type { VmBackend } from "../backend.ts";

const NOT_BUILT = "local backend not built into this revision";

const createLocalBackend = (): VmBackend => ({
  form: "local",
  capability: async (environment) => ({ form: "local", environment, available: false, reasons: [NOT_BUILT], details: {} }),
  execute: async ({ settings }) => ({ code: settings.numbers.UNAVAILABLE_CODE, stdout: "", stderr: NOT_BUILT, timedOut: false, durationMs: 0 }),
});

export { createLocalBackend };
