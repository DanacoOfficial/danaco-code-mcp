// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import type { ToolDefinition } from "../core/index.ts";
import { promptAssist } from "./tool.ts";

const tools: readonly ToolDefinition[] = [promptAssist];

export { tools, promptAssist };
export { OperatorGate, hasOperatorRole, requireOperator } from "./access.ts";
export type { Submit as OperatorSubmit } from "./access.ts";
export { ASSISTANT_MODEL, AREA, DEFAULT_ASSISTANT_TOOLS, SERVICES, TOOL_NAME, readAssistSettings } from "./settings.ts";
export type { AssistSettings } from "./settings.ts";
export { SYSTEM_FILE, SKILL_FILE, loadInstructions } from "./instructions.ts";
export type { Instructions } from "./instructions.ts";
export { ModelFailure, buildRequest, requireAssistantModel } from "./model.ts";
export type { AssistantModel, ModelMessage, ModelReply, ModelRequest, ToolCall, ToolSpec } from "./model.ts";
export { cliModel } from "./gateway.ts";
export { renderMainContext } from "./context.ts";
export type { MainContextProvider, MainMessage, MainSessionContext, MainTask } from "./context.ts";
export { createAssistantChecks } from "./checks.ts";
export type { AssistantChecks, AssistantTools, ChecksOptions, ToolOutcome } from "./checks.ts";
export { DISPATCH_COMMAND, OPERATOR_MESSAGE } from "./dispatch.ts";
export type { PromptQueuePort, QueuedPrompt } from "./dispatch.ts";
export { AssistStore, EVENTS_FILE, STATE_FILE } from "./store.ts";
export type { AssistState, EventType, Proposal, ProposalState, Question, SideMessage, Version, WindowEvent, WindowSink } from "./store.ts";
export { windowView } from "./view.ts";
export type { ProposalView, WindowAction, WindowView } from "./view.ts";
