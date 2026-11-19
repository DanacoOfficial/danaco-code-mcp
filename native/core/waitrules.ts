// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { ToolError } from "./contract.ts";
import type { CommandDialect, CommandLine, LoopBlock, Word } from "./cmdline.ts";
import { analyzeCommand, hasOption, operands, optionValue } from "./invocation.ts";
import type { AnalysisOptions, CommandAnalysis, Invocation } from "./invocation.ts";

/** Polecenie czekające albo polecenie, którego nazwy programu nie da się ustalić statycznie. */
interface WaitingFinding {
  kind: "waiting" | "unresolved";
  /** Krótka nazwa przyczyny, np. `sleep`, `pętla odpytująca`. */
  name: string;
  fragment: string;
}

interface WaitingOptions extends AnalysisOptions {
  /** Najdłuższy dopuszczalny czas polecenia o znanym limicie (`ping -c`, `flock -w`), w sekundach. */
  maxSeconds?: number;
}

const MAX_SECONDS = 10;

interface RuleContext {
  analysis: CommandAnalysis;
  maxSeconds: number;
}

type WaitRule = (invocation: Invocation, context: RuleContext) => string | null;

const texts = (invocation: Invocation): string[] => invocation.args.map((word) => word.text);
const always: WaitRule = (invocation) => invocation.program.toLowerCase();
const FOLLOW = /^(?:--follow(?:=.*)?|-[a-zA-Z0-9]*[fF][a-zA-Z0-9]*)$/;
const followed = (invocation: Invocation): boolean => hasOption(invocation.args, FOLLOW);

/** Liczba z opcji podanej osobno (`-c 5`) albo łącznie (`-c5`); `undefined`, gdy opcji nie ma. */
function numberOption(args: readonly Word[], letter: string): number | undefined {
  for (let index = 0; index < args.length; index += 1) {
    const text = args[index]?.text ?? "";
    if (text === "-" + letter) return Number(args[index + 1]?.text ?? Number.NaN);
    if (text.startsWith("-" + letter) && /^[\d.]+$/.test(text.slice(2))) return Number(text.slice(2));
  }
  return undefined;
}

/** Czas polecenia `ping` w sekundach; `null`, gdy polecenie nie ma limitu. */
function pingSeconds(invocation: Invocation): number | null {
  const args = invocation.args;
  if (invocation.dialect === "powershell") {
    if (hasOption(args, /^[-/]t$/i)) return null;
    return numberOption(args, "n") ?? 4;
  }
  const count = numberOption(args, "c");
  const deadline = numberOption(args, "w");
  const interval = numberOption(args, "i") ?? 1;
  const total = count === undefined ? null : count * interval;
  if (deadline !== undefined) return total === null ? deadline : Math.min(total, deadline);
  return total;
}

const pingRule: WaitRule = (invocation, context) => {
  const seconds = pingSeconds(invocation);
  if (seconds === null) return "ping bez limitu";
  return seconds > context.maxSeconds || Number.isNaN(seconds) ? "ping z limitem ponad " + context.maxSeconds + " s" : null;
};

const connectionRule: WaitRule = (invocation, context) => {
  if (hasOption(invocation.args, /^-(?:Continuous|Repeat)$/i)) return "Test-Connection bez limitu";
  const count = Number(optionValue(invocation.args, /^-Count$/i)?.text ?? 4);
  const delay = Number(optionValue(invocation.args, /^-Delay$/i)?.text ?? 1);
  return count * delay > context.maxSeconds ? "Test-Connection z limitem ponad " + context.maxSeconds + " s" : null;
};

const flockRule: WaitRule = (invocation, context) => {
  if (hasOption(invocation.args, /^(?:-[a-zA-Z]*[nu][a-zA-Z]*|--nonblock|--nb|--unlock)$/)) return null;
  const limit = Number(optionValue(invocation.args, /^(?:-w|--timeout)$/)?.text ?? Number.NaN);
  return limit <= context.maxSeconds ? null : "flock czekający na blokadę";
};

const INFINITE_DEVICE = /^\/dev\/(?:zero|urandom|random|full)$/;
const STREAM_READERS = new Set(["cat", "tac", "od", "xxd", "hexdump", "strings", "wc", "sort", "uniq", "grep", "egrep", "fgrep", "md5sum", "sha1sum", "sha256sum", "sha512sum", "cksum", "base64", "tr", "cut", "sed", "awk", "tee", "pv", "gzip", "bzip2", "xz", "zstd", "cp", "get-content"]);

/** Czy polecenie samo ogranicza ilość czytanych danych. */
function bounded(invocation: Invocation): boolean {
  const args = texts(invocation);
  const rules: Readonly<Record<string, () => boolean>> = {
    head: () => true,
    read: () => true,
    dd: () => args.some((arg) => arg.startsWith("count=")),
    od: () => args.some((arg) => /^(?:-N|--read-bytes)/.test(arg)),
    hexdump: () => args.some((arg) => /^-n/.test(arg)),
    xxd: () => args.some((arg) => /^-l/.test(arg)),
    grep: () => args.some((arg) => /^(?:-[a-zA-Z]*[mq]|--max-count|--quiet)/.test(arg)),
    sed: () => args.some((arg) => /(?:^|[\d;{\s])q\b/.test(arg)),
    awk: () => args.some((arg) => /\bexit\b/.test(arg)),
  };
  return Object.hasOwn(rules, invocation.program) && rules[invocation.program]?.() === true;
}

/** Czy dalszy człon tego samego potoku kończy czytanie strumienia. */
function boundedDownstream(invocation: Invocation, context: RuleContext): boolean {
  return context.analysis.invocations.some((other) => other.line === invocation.line && other.unit.pipeline === invocation.unit.pipeline && other.unitIndex > invocation.unitIndex && bounded(other));
}

/** Czytanie urządzenia nieskończonego (`/dev/zero`, `/dev/urandom`) bez ograniczenia ilości danych. */
const deviceRule: WaitRule = (invocation, context) => {
  const redirected = invocation.unit.redirects.some((redirect) => redirect.operator === "<" && INFINITE_DEVICE.test(redirect.target?.text ?? ""));
  const named = STREAM_READERS.has(invocation.program) && texts(invocation).some((arg) => INFINITE_DEVICE.test(arg));
  const copied = invocation.program === "dd" && texts(invocation).some((arg) => arg.startsWith("if=") && INFINITE_DEVICE.test(arg.slice(3)));
  if (!redirected && !named && !copied) return null;
  return bounded(invocation) || boundedDownstream(invocation, context) ? null : "odczyt urządzenia nieskończonego";
};

const catRule: WaitRule = (invocation) => {
  if (invocation.dialect === "powershell" || invocation.fed || invocation.supplied) return null;
  return operands(invocation.args).some((word) => word.text !== "-") ? null : "cat bez pliku";
};

const CODE_WAITING = /\bsleep\s*\(|\bsleep\s+[\d.$(]|\b(?:time|asyncio|Bun|Thread|Kernel|IO|timers|gevent|trio)\.sleep\b|\busleep\b|\bsetTimeout\s*\(|\bsetInterval\s*\(|Atomics\.wait|select\s*\(\s*undef|\bsignal\.pause\s*\(|timers\/promises|\bEvent\(\)\.wait|\bstd::thread::sleep/;
const CODE_LOOP = /\bwhile\s*\(?\s*(?:True|true|1)\s*\)?\s*[:{]|\bfor\s*\(\s*;\s*;\s*\)|\bloop\s+(?:do\b|\{)|\bwhile\s+(?:1|true)\s*(?:do\b|;)|\bfor\s*\{/;

const codeRule: WaitRule = (invocation) => {
  if (invocation.code === null) return null;
  if (CODE_WAITING.test(invocation.code)) return "wstrzymanie w kodzie wbudowanym";
  return CODE_LOOP.test(invocation.code) ? "pętla bez końca w kodzie wbudowanym" : null;
};

const containerRule: WaitRule = (invocation) => {
  const words = texts(invocation);
  if (words.includes("logs") && followed(invocation)) return "śledzenie dziennika";
  if (operands(invocation.args)[0]?.text === "wait") return invocation.program + " wait";
  return null;
};

const clusterRule: WaitRule = (invocation) => {
  const plain = operands(invocation.args).map((word) => word.text);
  if (plain[0] === "wait") return "kubectl wait";
  if (plain[0] === "rollout" && plain[1] === "status") return "kubectl rollout status";
  if (plain.includes("logs") && followed(invocation)) return "śledzenie dziennika";
  return hasOption(invocation.args, /^(?:-w|--watch|--watch-only)(?:=true)?$/) ? "kubectl --watch" : null;
};

const option = (pattern: RegExp, name: string): WaitRule => (invocation) => (hasOption(invocation.args, pattern) ? name : null);

const WAIT_RULES = new Map<string, WaitRule>(
  Object.entries({
    sleep: always, usleep: always, snooze: always, wait: always, watch: always, inotifywait: always, fswatch: always, entr: always, pause: always,
    "start-sleep": always, "wait-process": always, "wait-job": always, "wait-event": always, "wait-debugger": always,
    tail: option(FOLLOW, "tail -f"),
    read: option(/^-[a-zA-Z]*t/, "read -t"),
    gh: (invocation) => (texts(invocation).includes("--watch") || /^run watch\b/.test(texts(invocation).join(" ")) ? "gh watch" : null),
    docker: containerRule, podman: containerRule, "docker-compose": containerRule,
    kubectl: clusterRule, oc: clusterRule,
    systemctl: option(/^--wait$/, "systemctl --wait"),
    "systemd-run": option(/^--wait$/, "systemd-run --wait"),
    journalctl: option(FOLLOW, "śledzenie dziennika"),
    dmesg: option(/^(?:-[a-zA-Z]*[wW][a-zA-Z]*|--follow(?:-new)?)$/, "śledzenie dziennika"),
    pm2: (invocation) => (texts(invocation)[0] === "logs" ? "śledzenie dziennika" : null),
    less: option(/^\+F$/, "less +F"),
    "start-process": option(/^-Wait$/i, "start-process -wait"),
    "get-content": option(/^-Wait$/i, "get-content -wait"),
    "receive-job": option(/^-Wait$/i, "receive-job -wait"),
    timeout: option(/^\/t$/i, "timeout /t"),
    cat: catRule,
    yes: (invocation) => (invocation.unit.piped ? null : "yes bez odbiorcy"),
    nc: option(/^(?:-[a-zA-Z]*l[a-zA-Z]*|--listen)$/, "nc -l"),
    ncat: option(/^(?:-[a-zA-Z]*l[a-zA-Z]*|--listen)$/, "nc -l"),
    netcat: option(/^(?:-[a-zA-Z]*l[a-zA-Z]*|--listen)$/, "nc -l"),
    ping: pingRule, ping6: pingRule,
    "test-connection": connectionRule,
    flock: flockRule,
    lockfile: (invocation) => (hasOption(invocation.args, /^-r$/) && !texts(invocation).includes("-1") ? null : "lockfile czekający na blokadę"),
  }),
);

const CMDLET_NAME = /^[A-Za-z]+-[A-Za-z]+$/;

/** Nazwa polecenia PowerShell (`Czasownik-Rzeczownik`) jest rozpoznawana bez względu na wielkość liter także w dialekcie bash. */
function ruleOf(program: string): WaitRule | undefined {
  return WAIT_RULES.get(program) ?? (CMDLET_NAME.test(program) ? WAIT_RULES.get(program.toLowerCase()) : undefined);
}

function invocationFinding(invocation: Invocation, context: RuleContext): string | null {
  return ruleOf(invocation.program)?.(invocation, context) ?? codeRule(invocation, context) ?? deviceRule(invocation, context);
}

const ENDLESS_HEADER = /^while\s+(?:\S*\/)?(?:true|:|\(\(\s*1\s*\)\)|\[\[?\s+1\s+\]\]?|test\s+1)\s*$/;
const ENDLESS_FOR = /^for\s*\(\([^;]*;\s*;/;
const COUNTING_FOR = /\$\(\s*seq\b|`\s*seq\b|\{\d+\.\.\d+|\(\(/;
const STRONG_PROBES = new Set(["pgrep", "pidof", "ps", "curl", "wget", "nc", "ping", "pg_isready", "nslookup", "dig", "ss", "netstat", "lsof"]);
const FILE_TEST = /^-[edfsSprwxLh]$/;

/** Czy polecenie sprawdza stan procesu, sieci albo pliku. */
function probes(invocation: Invocation, files: boolean): boolean {
  const args = texts(invocation);
  if (STRONG_PROBES.has(invocation.program)) return true;
  if (invocation.program === "kill") return args.includes("-0");
  if (invocation.program === "systemctl") return args.some((arg) => /^is-(?:active|enabled|failed)$/.test(arg));
  if (invocation.program === "docker" || invocation.program === "podman") return args.includes("inspect") || args.includes("ps");
  const tests = invocation.program === "[" || invocation.program === "test" || invocation.program === "[[";
  return files && tests && FILE_TEST.test((args[0] === "!" ? args[1] : args[0]) ?? "");
}

function loopFinding(loop: LoopBlock, line: CommandLine, analysis: CommandAnalysis): string | null {
  if (loop.kind === "until") return "pętla until";
  const members = (indexes: readonly number[]): Invocation[] => analysis.invocations.filter((invocation) => invocation.line === line && indexes.includes(invocation.unitIndex));
  const condition = members(loop.condition);
  const body = members(loop.body);
  const leaves = body.some((invocation) => invocation.program === "break" || invocation.program === "exit" || invocation.program === "return");
  if (loop.kind === "for") {
    if (ENDLESS_FOR.test(loop.header)) return "pętla bez końca";
    return leaves && body.some((invocation) => probes(invocation, COUNTING_FOR.test(loop.header))) ? "pętla odpytująca" : null;
  }
  if (ENDLESS_HEADER.test(loop.header) || condition.some((invocation) => invocation.program === "true" || invocation.program === ":")) return "pętla bez końca";
  if (condition.some((invocation) => probes(invocation, true))) return "pętla odpytująca";
  return leaves && body.some((invocation) => probes(invocation, false)) ? "pętla odpytująca" : null;
}

/** Wyrażenia PowerShell poza pozycją nazwy programu; sprawdzane na tekście bez treści napisów. */
const POWER_EXPRESSIONS: ReadonlyArray<{ pattern: RegExp; name: string }> = [
  { pattern: /\.WaitForExit\s*\(|\bReadKey\s*\(|\.WaitOne\s*\(|\bWait-[A-Za-z]+\b/i, name: "polecenie oczekujące" },
  { pattern: /\[(?:System\.)?Threading\.Thread\]::Sleep|\[(?:System\.)?Threading\.Tasks\.Task\]::Delay/i, name: "wstrzymanie wykonania" },
  { pattern: /\bwhile\s*\(\s*(?:\$true|1)\s*\)|\bfor\s*\(\s*;\s*;\s*\)|\buntil\s*\(\s*(?:\$false|0)\s*\)/i, name: "pętla bez końca" },
  { pattern: /\b(?:while|until)\s*\([^)]*(?:Test-Path|Get-Process|Test-Connection|Test-NetConnection|Invoke-WebRequest|Get-[J]ob)\b/i, name: "pętla odpytująca" },
];

function lineFindings(line: CommandLine, analysis: CommandAnalysis, findings: WaitingFinding[]): void {
  for (const loop of line.loops) {
    const name = loopFinding(loop, line, analysis);
    if (name !== null) findings.push({ kind: "waiting", name, fragment: loop.header.trim() });
  }
  if (line.dialect !== "powershell") return;
  for (const rule of POWER_EXPRESSIONS) {
    const match = rule.pattern.exec(line.masked);
    if (match !== null) findings.push({ kind: "waiting", name: rule.name, fragment: match[0] });
  }
}

/** Ustalenia na gotowym rozbiorze polecenia (wspólnym z `inspectAnalysis`). */
function waitingOf(analysis: CommandAnalysis, maxSeconds: number = MAX_SECONDS): WaitingFinding[] {
  const context: RuleContext = { analysis, maxSeconds };
  const findings: WaitingFinding[] = [];
  for (const invocation of analysis.invocations) {
    const name = invocationFinding(invocation, context);
    if (name !== null) findings.push({ kind: "waiting", name, fragment: invocation.fragment });
  }
  for (const line of analysis.lines) lineFindings(line, analysis, findings);
  for (const item of analysis.unresolved) findings.push({ kind: "unresolved", name: item.reason, fragment: item.fragment });
  return findings;
}

/** Wykrywa polecenia czekające i polecenia o nazwie programu nieustalonej statycznie na podstawie rozbioru składni. */
function inspectWaiting(command: string, dialect: CommandDialect = "bash", options: WaitingOptions = {}): WaitingFinding[] {
  return waitingOf(analyzeCommand(command, dialect, options), options.maxSeconds ?? MAX_SECONDS);
}

/** Odrzuca polecenie czekające (`ERR waiting_command`) albo o nazwie programu nieustalonej statycznie (`ERR unresolved_program`). */
function denyWaiting(command: string, dialect: CommandDialect = "bash", options: WaitingOptions = {}): void {
  const finding = inspectWaiting(command, dialect, options)[0];
  if (finding === undefined) return;
  if (finding.kind === "waiting") {
    throw new ToolError("waiting_command", "Polecenie czekające (" + finding.name + ") jest odrzucane.", "Wynik każdego zadania w tle jest doręczany samoczynnie; nie odpytuj i nie wstrzymuj pracy.");
  }
  throw new ToolError("unresolved_program", "Polecenie odrzucone: " + finding.name + " — " + finding.fragment.slice(0, 120) + ".", "Podaj nazwę programu jawnie; strażnica ocenia wyłącznie polecenia o nazwie znanej przed uruchomieniem.");
}

export { inspectWaiting, waitingOf, denyWaiting, MAX_SECONDS };
export type { WaitingFinding, WaitingOptions };
