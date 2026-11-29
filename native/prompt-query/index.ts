// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import type { ToolDefinition } from "../core/index.ts";
import { promptQuery } from "./tool.ts";

const tools: readonly ToolDefinition[] = [promptQuery];

export { tools, promptQuery };
export { ASSISTANT_COMMANDS, OperatorGate, hasAssistantGrant, hasOperatorRole, requireOperator, requireQueueAccess } from "./access.ts";
export type { Submit as OperatorSubmit } from "./access.ts";
export { PromptQueue } from "./queue.ts";
export type { QueueOptions, Change } from "./queue.ts";
export { ASSISTANT_MESSAGE, OPERATOR_MESSAGE, RELEASE_COMMAND, createPromptRelease } from "./release.ts";
export { OPERATOR_ORIGIN } from "./model.ts";
export type { PromptRelease, ReleaseOptions, ReleaseOutcome, ReleaseReason, ReleasedPrompt, TurnSignal } from "./release.ts";
export { AREA, readStoreSettings } from "./store.ts";
export type { StoreSettings } from "./store.ts";
export type { ItemState, PromptItem, QueueState, Scope } from "./model.ts";
