// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import type { ToolDefinition } from "../../core/index.ts";
import type { ExtraRules } from "../guard/guardian.ts";
import { defineGuardTool } from "../guard/tool.ts";
import type { GuardExtension } from "../guard/tool.ts";
import { profileOf } from "../shared/profile.ts";

const extension: GuardExtension = {};

const rules: ExtraRules | undefined = undefined;

const subcorAssist: ToolDefinition = defineGuardTool(profileOf("subcor"), extension);

const tools: readonly ToolDefinition[] = [subcorAssist];

export { tools, subcorAssist, extension, rules };
