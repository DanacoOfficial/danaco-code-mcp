// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import type { ToolDefinition } from "../core/index.ts";
import { bash } from "./bash.ts";
import { powershell } from "./powershell.ts";

const tools: readonly ToolDefinition[] = [bash, powershell] as readonly ToolDefinition[];

export { tools, bash, powershell };
export { reviewCommand } from "./guard.ts";
export { listSessions, sessionsService, sessionCwd, stateDirectory } from "./session.ts";
export type { SessionInfo, SessionEntry, Dialect } from "./session.ts";
export { readTerminalSettings } from "./settings.ts";
export type { TerminalSettings } from "./settings.ts";
