// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import type { ToolDefinition } from "../core/index.ts";
import { fetchTool } from "./fetch.ts";
import type { WebDeps } from "./fetch.ts";
import { searchTool } from "./search.ts";

function webTools(deps: WebDeps = {}): ToolDefinition[] {
  return [fetchTool(deps), searchTool(deps)];
}

const tools: readonly ToolDefinition[] = webTools();

export { tools, webTools };
export type { WebDeps };
