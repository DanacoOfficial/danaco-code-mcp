// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import type { ToolDefinition } from "../../core/index.ts";
import { deleteTool } from "./delete.ts";

/** Narzędzia podkatalogu `files/delete` dla rejestru zbiorczego. */
const tools: readonly ToolDefinition[] = [deleteTool];

export { tools, deleteTool };
export type { DeletePayload } from "./delete.ts";
export type { Target, DeleteLimits } from "./targets.ts";
