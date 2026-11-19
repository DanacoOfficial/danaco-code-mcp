// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { ToolError, contextual } from "../core/index.ts";
import type { ContextualService, Receipt, ToolContext } from "../core/index.ts";
import { TOOL_NAME } from "./settings.ts";

const OPERATOR_SERVICE = "prompt_assist_operator";

interface OperatorAccess {
  isOperator(): boolean;
}

/** Brak interfejsu albo jego błąd oznacza brak roli. */
function hasOperatorRole(context: ToolContext): boolean {
  try {
    return context.service<OperatorAccess>(OPERATOR_SERVICE).isOperator() === true;
  } catch {
    return false;
  }
}

function requireOperator(context: ToolContext): void {
  if (hasOperatorRole(context)) return;
  const command = context.call.command ?? "";
  context.audit({ event: "prompt_assist_denied", command });
  throw new ToolError("operator_required", "Polecenie " + command + " wymaga roli Operatora.", "Asystent promptów obsługuje wyłącznie Operatora; agent nie redaguje, nie zatwierdza i nie wysyła w jego imieniu.");
}

type Submit = (tool: string, input: unknown) => Receipt;

/** Rolę Operatora mają wyłącznie wywołania przyjęte przez `submit` tej bramki. */
class OperatorGate {
  readonly #granted = new Set<string>();
  readonly #issued = new Set<string>();
  readonly service: ContextualService<OperatorAccess> = contextual((context) => ({ isOperator: () => this.#granted.delete(context.call.id) }));

  submit(submit: Submit, input: Record<string, unknown>): Receipt {
    const receipt = submit(TOOL_NAME, input);
    if (receipt.accepted && receipt.id !== null) {
      this.#granted.add(receipt.id);
      this.#issued.add(receipt.id);
    }
    return receipt;
  }

  /** Zdarzenia zadań przyjętych tą drogą należą do okna bocznego. */
  owns(id: string): boolean {
    return this.#issued.has(id);
  }
}

export { OPERATOR_SERVICE, hasOperatorRole, requireOperator, OperatorGate };
export type { OperatorAccess };
