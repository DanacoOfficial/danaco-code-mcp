// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import type { ToolContext } from "../core/index.ts";
import { agentView, runtimeOf } from "./common.ts";
import type { AgentView } from "./common.ts";
import { launchAgent } from "./start.ts";
import type { StartInput } from "./start.ts";

interface AgentsCost {
  spentUsd: number;
  budgetUsd: number;
  remainingUsd: number | null;
}

interface StartedAgent {
  number: number;
  note: string;
  finished: Promise<AgentView>;
}

/** Usługa `agents` dla innych programów; metody działają w zadaniu wywołania, którego kontekst otrzymują. */
interface AgentsService {
  list(context: ToolContext): AgentView[];
  get(context: ToolContext, number: number): AgentView | null;
  cost(context: ToolContext): AgentsCost;
  start(context: ToolContext, input: StartInput): Promise<StartedAgent>;
}

const agentsService: AgentsService = {
  list: (context) => runtimeOf(context).store.all().map(agentView),
  get: (context, number) => {
    const record = runtimeOf(context).store.find(number);
    return record === null ? null : agentView(record);
  },
  cost: (context) => {
    const runtime = runtimeOf(context);
    const spentUsd = runtime.store.all().reduce((sum, record) => sum + record.costUsd, 0);
    const budgetUsd = runtime.settings.budgetTotalUsd;
    return { spentUsd, budgetUsd, remainingUsd: budgetUsd > 0 ? Math.max(budgetUsd - spentUsd, 0) : null };
  },
  start: async (context, input) => {
    const launched = await launchAgent(context, input);
    return { number: launched.record.number, note: launched.note, finished: launched.turn.then(agentView) };
  },
};

export { agentsService };
export type { AgentsCost, AgentsService, StartedAgent };
