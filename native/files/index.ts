// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import type { ToolDefinition } from "../core/index.ts";
import { read } from "./read.ts";
import { searchContent } from "./searchcontent.ts";
import { searchFile } from "./searchfile.ts";
import { stat } from "./stat.ts";

const tools: readonly ToolDefinition[] = [read, searchFile, searchContent, stat];

export { tools, read, searchFile, searchContent, stat };
export { filesApi } from "./api.ts";
export type { FilesApi } from "./api.ts";
export { lastRead, recordRead, readState } from "./state.ts";
export type { ReadRecord } from "./state.ts";
