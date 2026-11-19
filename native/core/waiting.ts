// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { ToolError } from "./contract.ts";

const WRAPPERS = "(?:(?:sudo|nohup|time|env|nice|command|builtin|exec|timeout\\s+\\S+)\\s+(?:-\\S+\\s+)*)*";
const POSITION = "(?:^|[;&|(\\n`{]|\\$\\(|\\b(?:do|then|else)\\s)\\s*";
const NAMES =
  "sleep|usleep|wait|watch|start-sleep|wait-process|wait-job|wait-event|inotifywait|" +
  "tail\\s+(?:\\S+\\s+)*-(?:-follow|[a-zA-Z0-9]*[fF][a-zA-Z0-9]*)\\b|read\\s+(?:\\S+\\s+)*-[a-zA-Z]*t";

const WAITING_PATTERN = new RegExp(POSITION + WRAPPERS + "(?<name>" + NAMES + ")(?=\\s|$|;|&|\\||\\))", "i");

/** Interpreter wykonujący napis jako polecenie; jego argumentów nie wolno pomijać. */
const NESTED_PATTERN = /\b(?:(?:ba|z|da|k)?sh|pwsh|powershell|eval|xargs|watch)\b/i;

function withoutQuoted(command: string): string {
  return command.replace(/'[^']*'/g, "''").replace(/"(?:[^"\\$`]|\\.)*"/g, '""');
}

function findWaitingCommand(command: string): string | null {
  const subject = NESTED_PATTERN.test(command) ? command.replace(/["']/g, " ; ") : withoutQuoted(command);
  const match = WAITING_PATTERN.exec(subject);
  const name = match?.groups?.["name"];
  return name === undefined ? null : name.replace(/\s+/g, " ").toLowerCase();
}

function rejectWaitingCommand(command: string): void {
  const name = findWaitingCommand(command);
  if (name === null) return;
  throw new ToolError(
    "waiting_command",
    "Polecenie czekające (" + name + ") jest odrzucane.",
    "Wynik każdego zadania w tle jest doręczany samoczynnie; nie odpytuj i nie wstrzymuj pracy.",
  );
}

export { findWaitingCommand, rejectWaitingCommand };
