// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { ToolError, hasOperatorRole } from "../core/index.ts";
import type { Receipt, ToolContext } from "../core/index.ts";
import { TOOL_NAME } from "./settings.ts";

function requireOperator(context: ToolContext): void {
  if (hasOperatorRole(context)) return;
  const command = context.call.command ?? "";
  context.audit({ event: "prompt_assist_denied", command });
  throw new ToolError("operator_required", "Polecenie " + command + " wymaga roli Operatora.", "Asystent promptów obsługuje wyłącznie Operatora; agent nie redaguje, nie zatwierdza i nie wysyła w jego imieniu.");
}

/** Zgłoszenie wywołania wykonawcy rdzenia; trzeci argument niesie rolę Operatora. */
type Submit = (tool: string, input: unknown, options?: { role: "operator" }) => Receipt;

/** Zgłasza wywołania z rolą Operatora rdzenia; rolę ma wyłącznie wywołanie przyjęte przez `submit` tej bramki. */
class OperatorGate {
  readonly #issued = new Set<string>();

  submit(submit: Submit, input: Record<string, unknown>): Receipt {
    const receipt = submit(TOOL_NAME, input, { role: "operator" });
    if (receipt.accepted && receipt.id !== null) this.#issued.add(receipt.id);
    return receipt;
  }

  /** Zdarzenia zadań przyjętych tą drogą należą do okna bocznego. */
  owns(id: string): boolean {
    return this.#issued.has(id);
  }
}

export { hasOperatorRole, requireOperator, OperatorGate };
export type { Submit };
