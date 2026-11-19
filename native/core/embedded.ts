// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

/** Ustalenie w kodzie wbudowanym interpretera: wstrzymanie albo treść nieustalona statycznie. */
interface CodeFinding {
  kind: "waiting" | "unresolved";
  name: string;
}

/** Polecenia uruchamiane z kodu: `commands` znane dosłownie, `dynamic` — liczba wywołań z wartością wyliczaną. */
interface CodeLaunches {
  commands: string[];
  dynamic: boolean;
}

const ESCAPE = /\\(?:x([0-9a-fA-F]{2})|u\{?([0-9a-fA-F]{4,6})\}?|([0-3]?[0-7]{2}))/g;
const ADJACENT = /(["'`])\s*(?:\+|\.{1,2}|~)?\s*\1/g;
const MIXED_ADJACENT = /["'`]\s*(?:\+|\.{1,2}|~)\s*["'`]/g;

/** Zapis znaków kodami (`\x73`, `\u0073`, `\163`) zamieniony na znaki. */
function decodeEscapes(code: string): string {
  return code.replace(ESCAPE, (_match, hex: string | undefined, unicode: string | undefined, octal: string | undefined) => {
    const value = hex !== undefined ? Number.parseInt(hex, 16) : unicode !== undefined ? Number.parseInt(unicode, 16) : Number.parseInt(octal ?? "0", 8);
    return value > 0 && value < 0x110000 ? String.fromCodePoint(value) : " ";
  });
}

/** Sąsiednie napisy połączone w jeden: `"sl"+"eep"` staje się `"sleep"`. */
function joinLiterals(code: string): string {
  let text = decodeEscapes(code);
  for (let round = 0; round < 6; round += 1) {
    const next = text.replace(ADJACENT, "").replace(MIXED_ADJACENT, "");
    if (next === text) break;
    text = next;
  }
  return text;
}

/** Kod po połączeniu napisów i zdjęciu cudzysłowów: nazwa złożona z części jest widoczna jako jedno słowo. */
function foldCode(code: string): string {
  return joinLiterals(code).replace(/["'`]/g, "");
}

const WAITING_WORDS: ReadonlyArray<{ pattern: RegExp; name: string }> = [
  { pattern: /sleep|\bsnooze\b|\bdelay\s*\(|\bDelay\b/i, name: "wstrzymanie w kodzie wbudowanym" },
  { pattern: /\bset(?:Timeout|Interval)\b|timers\/promises|\bAtomics\.wait\b|\bscheduler\.(?:wait|postTask)\b/, name: "wstrzymanie w kodzie wbudowanym" },
  { pattern: /\bselect\s*[.(]|\bselect\s+undef\b|\b(?:stream|socket)_select\b|\bIO\.select\b|\bepoll\b|\.poll\s*\(/, name: "wstrzymanie w kodzie wbudowanym" },
  { pattern: /\bsignal\.pause\b|\bpause\s*\(|\bsig(?:wait\w*|timedwait|suspend)\b|\balarm\s*\(/, name: "wstrzymanie w kodzie wbudowanym" },
  { pattern: /\.wait\s*\(|\bwait(?:pid|For\w*|_for)?\s*\(|\bEvent\s*\(\s*\)|\.acquire\s*\(|\b(?:threading|Thread|SpinWait|Condition|Semaphore|Barrier)\b/, name: "wstrzymanie w kodzie wbudowanym" },
  { pattern: /\bafter\s+(?:\d|\$|\[)|\bvwait\b|\btkwait\b/, name: "wstrzymanie w kodzie wbudowanym" },
  { pattern: /\.(?:accept|recv|recvfrom|listen)\s*\(|\b(?:createServer|TCPServer|HTTPServer|serve_forever)\b/, name: "nasłuch gniazda w kodzie wbudowanym" },
  { pattern: /\bwhile\s*\(?\s*(?:True|true|1|!\s*(?:0|false|False)|not\s+(?:0|False))\s*\)?\s*(?:[:{;]|do\b|$)|\bfor\s*\(\s*;\s*;\s*\)|\bloop\s+(?:do\b|\{)|\bfor\s*\{|\buntil\s*\(?\s*(?:false|0|nil)\b|\bwhile\s*\(\s*\)/m, name: "pętla bez końca w kodzie wbudowanym" },
  { pattern: /\b(?:while|until)\b[\s(]*-?[\d.]+\s*(?:[<>]=?|[!=]==?|-(?:eq|ne|lt|gt|le|ge)\b)\s*-?[\d.]+\s*\)?\s*(?:[:{;]|do\b|$)/m, name: "pętla bez końca w kodzie wbudowanym" },
  { pattern: /\b(?:while|for|until|range|times|upto|step|repeat)\b[^\n;{]*(?:\d{8,}|\d\s*\*\*\s*\d|\d[eE]\+?\d)/, name: "pętla o bardzo dużej liczbie obrotów w kodzie wbudowanym" },
];

const LOOP_HEAD = "\\b(?:while|until|for)\\b[^\\n{:]*(?:";
const CLOCK_WORD = /\bDate\.now\b|\bnew\s+Date\b|\b(?:performance|process)\.(?:now|hrtime|uptime)\b|\bhrtime\b|\btime\.(?:time|monotonic|perf_counter|process_time|clock)\w*\b|\b(?:perf_counter|monotonic|time_ns|systime|microtime|clock_gettime|gettimeofday|os\.clock|os\.time|Time\.now|Sys\.time)\b|\btime\s*\(\s*\)|\.(?:now|utcnow|today)\s*\(|\bclock\s+(?:seconds|milliseconds|clicks)\b|\b[Ss]topwatch\b/;

/** Pętla, której warunek odczytuje zegar: zajęte oczekiwanie do wyznaczonej chwili. */
const BUSY_CLOCK = new RegExp(LOOP_HEAD + CLOCK_WORD.source + ")");

const DYNAMIC_CODE: ReadonlyArray<{ pattern: RegExp; name: string }> = [
  { pattern: /(?<![.\w])(?:eval|exec|execfile|Function|__import__|import_module|instance_eval|class_eval|module_eval|call_user_func(?:_array)?|create_function|loadstring|load|dofile|uplevel)\s*\(\s*(?!["'`)\s])/, name: "kod wykonywany z wartości wyliczanej" },
  { pattern: /(?<![.\w])(?:getattr|__getattribute__)\s*\(\s*[^,()]*,\s*(?!["'`:])|\b(?:send|public_send|__send__)\s*\(\s*(?!["'`:)])/, name: "funkcja wybierana nazwą wyliczaną" },
  { pattern: /\b(?:globalThis|global|window|self|process|module|require|__builtins__|__dict__|globals\s*\(\s*\)|locals\s*\(\s*\)|vars\s*\([^)]*\))\s*\[/, name: "funkcja wybierana nazwą wyliczaną" },
  { pattern: /\]\s*\(|\bReflect\.(?:get|apply)\b|\bctypes\b|\bffi\b|\bFiddle\b|\bsyscall\b|\bdlopen\b/i, name: "funkcja wybierana nazwą wyliczaną" },
  { pattern: /\b(?:sleep|usleep|system|popen|run|call|Popen|check_output|check_call|select|wait\w*|exec\w*|spawn\w*|setTimeout|setInterval|time|subprocess|threading|asyncio|os)\s+as\s+\w+|\b(?:execSync|execFileSync|spawnSync|execFile|exec|spawn|setTimeout|setInterval)\s*:\s*[A-Za-z_$]/, name: "funkcja pod nazwą zastępczą" },
];

const LAUNCHER = "(?:os\\.(?:system|popen|exec[lv]p?e?|spawn[lv]p?e?|posix_spawnp?)|subprocess\\.\\w+|commands\\.getoutput|shell_exec|passthru|proc_open|pcntl_exec|execSync|execFileSync|spawnSync|execFile|Bun\\.spawn(?:Sync)?|Bun\\.\\$|Deno\\.Command|IO\\.popen|Open3\\.\\w+|Process\\.spawn|io\\.popen|os\\.execute|(?<![.\\w])(?:system|popen|exec|spawn|check_output|check_call|getoutput|Popen|syscmd|esyscmd))";
const STRING = "(?:\"(?:[^\"\\\\]|\\\\[^])*\"|'(?:[^'\\\\]|\\\\[^])*')";
const LAUNCH_ANY = new RegExp(LAUNCHER + "\\s*(?:\\(|(?=\\s*[\"'\\[$@]))", "g");
const LAUNCH_TEXT = new RegExp("^\\s*(?:new\\s+)?\\(?\\s*(" + STRING + ")\\s*(?:,\\s*\\[((?:\\s*" + STRING + "\\s*,?)*)\\])?");
const LAUNCH_LIST = new RegExp("^\\s*\\(?\\s*\\[((?:\\s*" + STRING + "\\s*,?)+)\\]");
const BACKTICK = /`([^`$\n]*)`|\b(?:qx|%x)\s*[({[/!|]([^)}\]/!|\n]*)[)}\]/!|]/g;
const STRING_ALL = new RegExp(STRING, "g");

function unquote(literal: string): string {
  return literal.slice(1, -1).replace(/\\([^])/g, "$1");
}

function listWords(list: string): string[] {
  return (list.match(STRING_ALL) ?? []).map(unquote);
}

/** Polecenie uruchamiane w miejscu wywołania; `null`, gdy argument nie jest napisem ani listą napisów. */
function launchedAt(rest: string): string | null {
  const text = LAUNCH_TEXT.exec(rest);
  if (text !== null) return [unquote(text[1] ?? "''"), ...listWords(text[2] ?? "")].join(" ");
  const list = LAUNCH_LIST.exec(rest);
  return list === null ? null : listWords(list[1] ?? "").join(" ");
}

/** Polecenia uruchamiane z kodu wbudowanego (`system`, `subprocess`, `execSync`, odwrócone apostrofy). */
function codeLaunches(code: string, backticks: boolean): CodeLaunches {
  const text = joinLiterals(code);
  const commands: string[] = [];
  let dynamic = false;
  for (const match of text.matchAll(LAUNCH_ANY)) {
    const command = launchedAt(text.slice(match.index + match[0].length));
    if (command === null) dynamic = true;
    else commands.push(command);
  }
  if (backticks) for (const match of text.matchAll(BACKTICK)) commands.push(match[1] ?? match[2] ?? "");
  if (/\bsubprocess\b|\bchild_process\b|\bOpen3\b/.test(text) && commands.length === 0) dynamic = true;
  return { commands, dynamic };
}

/** Wstrzymanie, pętla zajęta albo treść wyliczana w kodzie wbudowanym; ocena na kodzie po połączeniu napisów. */
function inspectCode(code: string): CodeFinding | null {
  const folded = foldCode(code);
  const waiting = WAITING_WORDS.find((rule) => rule.pattern.test(folded));
  if (waiting !== undefined) return { kind: "waiting", name: waiting.name };
  if (BUSY_CLOCK.test(folded)) return { kind: "waiting", name: "pętla zajęta z warunkiem czasu w kodzie wbudowanym" };
  const joined = joinLiterals(code);
  const dynamic = DYNAMIC_CODE.find((rule) => rule.pattern.test(joined));
  return dynamic === undefined ? null : { kind: "unresolved", name: dynamic.name };
}

export { inspectCode, codeLaunches, foldCode, joinLiterals };
export type { CodeFinding, CodeLaunches };
