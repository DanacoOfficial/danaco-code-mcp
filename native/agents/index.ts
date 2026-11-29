// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import type { ToolDefinition } from "../core/index.ts";
import { agentList } from "./list.ts";
import { agentResult } from "./result.ts";
import { agentSend } from "./send.ts";
import { agentStart } from "./start.ts";
import { agentStop } from "./stop.ts";

const tools: readonly ToolDefinition[] = [agentStart, agentResult, agentSend, agentStop, agentList] as readonly ToolDefinition[];

export { tools };
export { agentsService } from "./api.ts";
export type { AgentWorkspace, AgentsCost, AgentsService, StartedAgent } from "./api.ts";
export { AGENT_POOL } from "./common.ts";
export type { AgentView, GitService, TasksService } from "./common.ts";
export type { StartInput } from "./start.ts";
