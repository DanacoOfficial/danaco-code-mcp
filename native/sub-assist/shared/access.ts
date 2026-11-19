// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { ToolError, contextual } from "../../core/index.ts";
import type { ContextualService, Receipt, ToolContext } from "../../core/index.ts";
import { ASSISTANT_IDS, profileOf } from "./profile.ts";
import type { AssistantId } from "./profile.ts";
import { SERVICES } from "./settings.ts";

const OPERATOR_SERVICE = SERVICES.operator;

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
  context.audit({ event: "sub_assist_denied", tool: context.call.tool, command });
  throw new ToolError("operator_required", "Polecenie " + command + " wymaga roli Operatora.", "Asystenci boczni obsługują wyłącznie Operatora; agent nie steruje nimi, nie zmienia ich trybu i nie czyta ich stanu.");
}

type Submit = (tool: string, input: unknown) => Receipt;

/** Rolę Operatora mają wyłącznie wywołania przyjęte przez `submit` tej bramki. */
class OperatorGate {
  readonly #granted = new Set<string>();
  readonly #issued = new Set<string>();
  readonly service: ContextualService<OperatorAccess> = contextual((context) => ({ isOperator: () => this.#granted.delete(context.call.id) }));

  /** Wywołanie narzędzia asystenta w roli Operatora; bez wskazania asystenta trafia do asystenta promptu. */
  submit(submit: Submit, input: Record<string, unknown>, assistant: AssistantId = "subprom"): Receipt {
    if (!ASSISTANT_IDS.includes(assistant)) throw new ToolError("invalid_argument", "Nieznany asystent: " + String(assistant) + ".");
    const receipt = submit(profileOf(assistant).tool, input);
    if (receipt.accepted && receipt.id !== null) {
      this.#granted.add(receipt.id);
      this.#issued.add(receipt.id);
    }
    return receipt;
  }

  /** Zdarzenia zadań przyjętych tą drogą należą do okien bocznych. */
  owns(id: string): boolean {
    return this.#issued.has(id);
  }
}

export { OPERATOR_SERVICE, hasOperatorRole, requireOperator, OperatorGate };
export type { OperatorAccess, Submit };
