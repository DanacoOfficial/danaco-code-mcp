// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import type { LocalStack } from "./stack.ts";

const NOT_BUILT = "windows local stack not built into this revision";

const WINDOWS_STACK: LocalStack = {
  environment: "windows",
  requirements: () => ({ kvm: false, cpus: 0, memoryMb: 0, diskGb: 0, programs: [] }),
  execute: async ({ call }) => ({ code: call.settings.numbers.UNAVAILABLE_CODE, stdout: "", stderr: NOT_BUILT, timedOut: false, durationMs: 0 }),
};

export { WINDOWS_STACK };
