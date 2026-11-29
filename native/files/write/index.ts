// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import type { ToolDefinition } from "../../core/index.ts";
import { edit } from "./edit.ts";
import { notebookEdit } from "./notebook.ts";
import { write } from "./write.ts";

/** Narzędzia zapisu programu `files` dla rejestru zbiorczego. */
const tools: readonly ToolDefinition[] = [write, edit, notebookEdit];

export { tools, write, edit, notebookEdit };
export { readWriteSettings } from "./common.ts";
export type { DiagnosticsProvider, ReadLedger } from "./common.ts";
