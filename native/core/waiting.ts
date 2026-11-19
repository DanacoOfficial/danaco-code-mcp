// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { ToolError } from "./contract.ts";

const WRAPPERS = "(?:(?:sudo|nohup|time|env|nice|ionice|command|builtin|exec|busybox|toybox|stdbuf|setsid|timeout\\s+\\S+)\\s+(?:-\\S+\\s+)*)*";
const POSITION = "(?:^|[;&|(\\n`{!]|\\$\\(|\\b(?:do|then|else|while|until|if)\\s)\\s*";
/** Katalog przed nazwą programu, np. `/bin/` albo `./`. */
const PROGRAM_PATH = "(?:[\\w.~-]*/)*";
const FOLLOW = "-(?:-follow(?:=\\S+)?|[a-zA-Z0-9]*[fF][a-zA-Z0-9]*)";
const NAMES =
  "sleep|usleep|snooze|wait|watch|start-sleep|wait-process|wait-job|wait-event|inotifywait|fswatch|" +
  "tail\\s+(?:\\S+\\s+)*" + FOLLOW + "|read\\s+(?:\\S+\\s+)*-[a-zA-Z]*t|" +
  "gh\\s+run\\s+watch|gh\\s+(?:\\S+\\s+)*--watch|(?:docker|podman)\\s+wait|kubectl\\s+(?:wait|rollout\\s+status)|" +
  "kubectl\\s+(?:\\S+\\s+)*(?:--watch|-w)|(?:systemctl|systemd-run)\\s+(?:\\S+\\s+)*--wait|start-process\\s+(?:\\S+\\s+)*-wait";

const WAITING_PATTERN = new RegExp(POSITION + WRAPPERS + PROGRAM_PATH + "(?<name>" + NAMES + ")(?=\\s|$|;|&|\\||\\))", "i");

/** Interpreter wykonujący napis jako polecenie; jego argumentów nie wolno pomijać. */
const NESTED_PATTERN = /\b(?:(?:ba|z|da|k)?sh|pwsh|powershell|eval|xargs|watch|iex|invoke-expression)\b/i;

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

function withoutQuoted(command: string): string {
  return command.replace(/'[^']*'/g, "''").replace(/"(?:[^"\\$`]|\\.)*"/g, '""');
}

/** Pętle odpytujące, śledzenie dzienników i polecenia oczekujące rozpoznawane poza pozycją nazwy programu. */
const BASH_WAITING: ReadonlyArray<{ pattern: RegExp; name: string }> = [
  { pattern: /(?:^|[;&|\n]|\bdo\s)\s*(?:while|until)\s+(?:true|:|\(\(\s*1\s*\)\)|\[\s*1\s*\])\s*(?:;|\n)\s*do\b/, name: "pętla bez końca" },
  { pattern: /(?:^|[;&|\n])\s*until\s[^\n;]*;?\s*\n?\s*do\b/, name: "pętla until" },
  { pattern: /(?:^|[;&|\n])\s*while\s[^\n;]*(?:pgrep|pidof|kill\s+-0|\bps\s|\[\s*!?\s*-[edfsS]\s|test\s+!?\s*-[edfsS]\s|curl|wget|\bnc\s|ping|is-active|docker\s+inspect)[^\n;]*;?\s*\n?\s*do\b/, name: "pętla odpytująca" },
  { pattern: /\b(?:journalctl|dmesg)\b[^|;&\n]*\s(?:-[a-zA-Z]*[fw]\b|--follow)/, name: "śledzenie dziennika" },
  { pattern: /\b(?:docker|podman|kubectl|docker-compose)\s[^|;&\n]*\blogs\b[^|;&\n]*\s(?:-[a-zA-Z]*f\b|--follow)/, name: "śledzenie dziennika" },
  { pattern: /\bkubectl\s+wait\b|\bpm2\s+logs\b|\bless\s+\+F\b/, name: "polecenie oczekujące" },
  { pattern: /(?:^|[;&|\n]|\bdo\s)\s*for\s*\(\(\s*;\s*;\s*\)\)/, name: "pętla bez końca" },
];

const INLINE_CODE_WAITING = /\b(?:python[0-9.]*|perl|ruby|node|bun|php|deno)\b[^|;&\n]*(?:\s-(?:c|e|r|-eval)\b|<<)[^]*(?:\bsleep\s*\(|\bsleep\s+\d|Thread\.sleep|setInterval\s*\(|Atomics\.wait|select\s*\(\s*undef)/;

function findWaitingCommand(command: string): string | null {
  const plain = plainCommand(command);
  const subject = NESTED_PATTERN.test(plain) ? plain.replace(/["']/g, " ; ") : withoutQuoted(plain);
  const match = WAITING_PATTERN.exec(subject);
  const name = match?.groups?.["name"];
  if (name !== undefined) return name.replace(/\s+/g, " ").toLowerCase();
  const loop = BASH_WAITING.find((rule) => rule.pattern.test(withoutQuoted(plain)));
  if (loop !== undefined) return loop.name;
  return INLINE_CODE_WAITING.test(command) ? "wstrzymanie w kodzie wbudowanym" : null;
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

export { findWaitingCommand, plainCommand, rejectWaitingCommand };
