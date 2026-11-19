// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import type { ToolDefinition } from "../core/index.ts";
import { bash } from "./bash.ts";
import { powershell } from "./powershell.ts";

/** Narzędzia programu Danaco Terminal wykonujące polecenia; narzędzia Work i Monitor dołącza integrator z podkatalogu `work`. */
const tools: readonly ToolDefinition[] = [bash, powershell] as readonly ToolDefinition[];

export { tools, bash, powershell };
export { listSessions, sessionCwd, stateDirectory } from "./session.ts";
export type { SessionInfo, Dialect } from "./session.ts";
export { readTerminalSettings } from "./settings.ts";
export type { TerminalSettings } from "./settings.ts";
