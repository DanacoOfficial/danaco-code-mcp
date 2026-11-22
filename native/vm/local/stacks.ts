// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import type { Pool } from "../names.ts";
import { ANDROID_STACK } from "./android.ts";
import { LINUX_STACK } from "./linux.ts";
import type { LocalStack } from "./stack.ts";
import { STUDIO_STACK } from "./studio.ts";
import { WINDOWS_STACK } from "./windows.ts";

const LOCAL_STACKS: Readonly<Record<Pool, LocalStack>> = {
  linux: LINUX_STACK,
  windows: WINDOWS_STACK,
  android: ANDROID_STACK,
  "design-studio": STUDIO_STACK,
};

export { LOCAL_STACKS };
