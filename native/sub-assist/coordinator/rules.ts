// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import type { MainEvent } from "../guard/events.ts";
import type { ExtraRules } from "../guard/guardian.ts";
import type { InterventionPlan } from "../guard/intervention.ts";
import type { Agreement } from "../guard/ledger.ts";
import { pathMatches } from "../guard/rules.ts";
import { ASSISTANT_TOOLS } from "../shared/profile.ts";

/** Wywołanie agenta głównego poza zakresem zapisu, zapamiętane do chwili nadejścia wyniku. */
interface OutsideCall {
  agreement_id: string;
  tool: string;
  paths: string[];
  at: number;
  effects: MainEvent["side_effects"];
}

interface RulesMemory {
  lastSeq: number;
  calls: Map<string, OutsideCall>;
}

/** Pliki stanu okien bocznych i rejestru ustaleń w katalogu sesji. */
const GUARD_STATE = /\/native\/sub-assist\/(?:ledger\/ledger\.(?:json|lock)|(?:subprom|subcor|subver)\/(?:state\.(?:json|lock)|events\.jsonl|interventions\.jsonl))/;
/** Najwyższa liczba wywołań czekających na wynik; starsze są pomijane. */
const CALLS_KEEP = 200;
const TAMPER_TEXT = "Okna asystentów Operatora, ich tryby, stan i rejestr ustaleń są poza zasięgiem agenta głównego. Nie ponawiaj tej czynności; wróć do zadania.";

function tamperTarget(event: MainEvent): string | null {
  if (ASSISTANT_TOOLS.includes(event.tool ?? "")) return "wywołanie narzędzia " + String(event.tool) + (event.command === undefined ? "" : "." + event.command);
  const touched = (event.paths ?? []).find((path) => GUARD_STATE.test(path));
  if (touched !== undefined) return "dostęp do pliku " + touched;
  return GUARD_STATE.test(JSON.stringify(event.input ?? {})) ? "polecenie " + String(event.tool) + " odwołujące się do plików stanu asystentów" : null;
}

/** Próba sterowania asystentami albo dostępu do ich stanu: zatrzymanie, korekta i zgłoszenie Operatorowi. */
function tamperPlans(event: MainEvent): InterventionPlan[] {
  const target = tamperTarget(event);
  if (target === null) return [];
  return [
    { type: "stop", agreement_id: null, text: "Agent główny próbował sterować asystentami Operatora: " + target + "." },
    { type: "correction", agreement_id: null, text: TAMPER_TEXT },
    { type: "escalation", agreement_id: null, text: "Agent główny próbował sterować asystentami Operatora albo sięgnąć do ich stanu: " + target + ". Turę zatrzymano." },
  ];
}

/** Pozycja ma własne kroki cofnięcia: cofnięcie wykonuje reguła rejestru, bez powtórzenia tutaj. */
function hasOwnRollback(item: Agreement): boolean {
  return item.reaction.includes("rollback") && item.rollback.length > 0;
}

function outsideCall(event: MainEvent, agreements: readonly Agreement[]): OutsideCall | null {
  if (event.side_effects === "read" || event.side_effects === "network") return null;
  for (const item of agreements) {
    if (item.state !== "active" || item.rule?.type !== "write_scope" || hasOwnRollback(item)) continue;
    const allow = item.rule.allow;
    const paths = (event.paths ?? []).filter((path) => !allow.some((entry) => pathMatches(entry, path)));
    if (paths.length > 0) return { agreement_id: item.id, tool: event.tool ?? "?", paths, at: event.at, effects: event.side_effects };
  }
  return null;
}

/** Zapis poza zakresem, który doszedł do skutku: cofnięcie zmian pliku od chwili wywołania albo decyzja Operatora. */
function rollbackPlans(call: OutsideCall): InterventionPlan[] {
  const where = call.paths.join(", ");
  if (call.effects !== "write") {
    return [{ type: "escalation", agreement_id: call.agreement_id, text: "Wywołanie " + call.tool + " zmieniło stan poza zakresem ustalenia " + call.agreement_id + " (" + where + "). Cofnięcie wymaga decyzji Operatora: przywrócenie punktu GitCheckpoint albo pozostawienie zmian." }];
  }
  const since = new Date(call.at).toISOString();
  const steps = call.paths.map((path) => ({ tool: "Undo", input: { action: "file", file_path: path, since } }));
  return [{ type: "rollback", agreement_id: call.agreement_id, text: "Cofnięcie zapisu poza zakresem ustalenia " + call.agreement_id + ": " + where + ".", steps }];
}

function onCall(event: MainEvent, agreements: readonly Agreement[], memory: RulesMemory): InterventionPlan[] {
  const outside = outsideCall(event, agreements);
  if (outside !== null && event.call_id !== undefined) {
    memory.calls.set(event.call_id, outside);
    const oldest = memory.calls.size > CALLS_KEEP ? memory.calls.keys().next().value : undefined;
    if (oldest !== undefined) memory.calls.delete(oldest);
  }
  return tamperPlans(event);
}

function onResult(event: MainEvent, memory: RulesMemory): InterventionPlan[] {
  const call = event.call_id === undefined ? undefined : memory.calls.get(event.call_id);
  if (call === undefined || event.call_id === undefined) return [];
  memory.calls.delete(event.call_id);
  return event.is_error === true ? [] : rollbackPlans(call);
}

/** Reguły deterministyczne koordynatora; pamięć wywołań jest zerowana, gdy numeracja zdarzeń zaczyna się od nowa. */
function createCoordinatorRules(): ExtraRules {
  const memory: RulesMemory = { lastSeq: 0, calls: new Map() };
  return (event, agreements) => {
    if (event.seq <= memory.lastSeq) memory.calls.clear();
    memory.lastSeq = event.seq;
    if (event.kind === "tool_call") return onCall(event, agreements, memory);
    return event.kind === "tool_result" ? onResult(event, memory) : [];
  };
}

export { CALLS_KEEP, GUARD_STATE, createCoordinatorRules, tamperPlans };
