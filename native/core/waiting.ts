// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import type { CommandDialect } from "./cmdline.ts";
import { denyWaiting, inspectWaiting } from "./waitrules.ts";
import type { WaitingOptions } from "./waitrules.ts";

const PLAIN_WORD = /^(?:(?:[\w.~-]*\/)*[A-Za-z][\w.-]*)?$/;

/**
 * Usuwa zapis maskujący nazwę programu: cudzysłowy wokół pojedynczego słowa, puste cudzysłowy
 * w środku słowa oraz ukośnik wsteczny przed literą na początku słowa. Napisy ze spacjami zostają.
 */
function plainCommand(command: string): string {
  let output = "";
  for (const token of command.matchAll(/'([^']*)'|"((?:[^"\\]|\\[^])*)"|\\[^]|[^'"\\]+|[^]/g)) {
    const inner = token[1] ?? token[2];
    if (inner !== undefined) output += PLAIN_WORD.test(inner) ? inner : token[0];
    else if (token[0].length === 2 && token[0].startsWith("\\") && /[A-Za-z]/.test(token[0].charAt(1)) && !/[\w.:\\]$/.test(output)) output += token[0].charAt(1);
    else output += token[0];
  }
  return output;
}

/** Nazwa pierwszego polecenia czekającego według rozbioru składni; `null`, gdy polecenie nie czeka. */
function findWaitingCommand(command: string, dialect: CommandDialect = "bash", options: WaitingOptions = {}): string | null {
  return inspectWaiting(command, dialect, options).find((finding) => finding.kind === "waiting")?.name ?? null;
}

/** Odrzuca polecenie czekające (`ERR waiting_command`) albo o nazwie programu nieustalonej statycznie (`ERR unresolved_program`). */
function rejectWaitingCommand(command: string, dialect: CommandDialect = "bash", options: WaitingOptions = {}): void {
  denyWaiting(command, dialect, options);
}

export { findWaitingCommand, plainCommand, rejectWaitingCommand };
