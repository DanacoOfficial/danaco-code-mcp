// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import type { LocalStack } from "./stack.ts";

const NOT_BUILT = "design-studio local stack not built into this revision";

const STUDIO_STACK: LocalStack = {
  environment: "design-studio",
  requirements: () => ({ kvm: false, cpus: 0, memoryMb: 0, diskGb: 0, programs: [] }),
  execute: async ({ call }) => ({ code: call.settings.numbers.UNAVAILABLE_CODE, stdout: "", stderr: NOT_BUILT, timedOut: false, durationMs: 0 }),
};

export { STUDIO_STACK };
