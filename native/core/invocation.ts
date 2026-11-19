// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { bareText, parseCommandLine } from "./cmdline.ts";
import type { CommandDialect, CommandLine, CommandUnit, Word, WordPart } from "./cmdline.ts";

/** Wywołanie programu ustalone statycznie: po zdjęciu cytowania, słów poprzedzających i zagnieżdżeń. */
interface Invocation {
  /** Nazwa programu bez katalogu; w PowerShell małymi literami po rozwinięciu aliasu; pusta dla wyrażenia albo samego przypisania. */
  program: string;
  args: Word[];
  unit: CommandUnit;
  unitIndex: number;
  line: CommandLine;
  dialect: CommandDialect;
  /** Programy poprzedzające i zagnieżdżające, od zewnętrznego. */
  via: string[];
  /** Wejście z potoku, przekierowania albo parametru wejścia. */
  fed: boolean;
  /** Wejście z potoku albo przekierowania zapisanego w poleceniu (bez wejścia przekazanego przez narzędzie). */
  stream: boolean;
  /** Argumenty dostarczane przez program nadrzędny (`xargs`, `find -exec`). */
  supplied: boolean;
  /** Kod wbudowany interpretera (`-c`, `-e`, dokument wbudowany). */
  code: string | null;
  /** Treść wejścia odziedziczona po poleceniu nadrzędnym (dokument wbudowany przy `ssh host bash <<EOF`). */
  input: string | null;
  fragment: string;
}

/** Miejsce, w którym nazwy programu albo treści polecenia nie da się ustalić statycznie. */
interface Unresolved {
  reason: string;
  fragment: string;
}

interface CommandAnalysis {
  dialect: CommandDialect;
  invocations: Invocation[];
  unresolved: Unresolved[];
  /** Rozbiory wszystkich poziomów zagnieżdżenia; pierwszy jest poleceniem źródłowym. */
  lines: CommandLine[];
}

interface AnalysisOptions {
  /** Znane wartości zmiennych środowiska używane do rozwinięcia nazwy programu i celów. */
  env?: Readonly<Record<string, string | undefined>>;
  /** Treść wejścia standardowego przekazana poleceniu przez narzędzie; `true`, gdy treść jest nieznana. */
  stdin?: string | boolean;
}

/** Wejście odziedziczone przez polecenie zagnieżdżone po poleceniu nadrzędnym. */
interface Inherited {
  fed: boolean;
  stream: boolean;
  input: string | null;
}

const NOTHING: Inherited = { fed: false, stream: false, input: null };
const DEPTH_MAX = 6;
/** Blok PowerShell tworzony z napisu: treści nie da się ocenić przed uruchomieniem. */
const DYNAMIC_BLOCK = /\[scriptblock\]::Create|\.InvokeScript\s*\(/i;

const POWER_ALIASES = new Map<string, string>(Object.entries({
  sleep: "start-sleep", rm: "remove-item", del: "remove-item", erase: "remove-item", rd: "remove-item", ri: "remove-item", rmdir: "remove-item",
  sc: "set-content", clc: "clear-content", ac: "add-content", mv: "move-item", move: "move-item", mi: "move-item", cp: "copy-item", copy: "copy-item", cpi: "copy-item",
  ren: "rename-item", rni: "rename-item", ni: "new-item", gc: "get-content", cat: "get-content", type: "get-content", iex: "invoke-expression", icm: "invoke-command",
  saps: "start-process", start: "start-process", "%": "foreach-object", foreach: "foreach-object", "?": "where-object", where: "where-object",
  iwr: "invoke-webrequest", curl: "invoke-webrequest", wget: "invoke-webrequest", irm: "invoke-restmethod", tee: "tee-object", echo: "write-output", write: "write-output",
  kill: "stop-process", spps: "stop-process", gci: "get-childitem", ls: "get-childitem", dir: "get-childitem", sl: "set-location", cd: "set-location", chdir: "set-location",
  powershell: "pwsh", "pwsh-preview": "pwsh",
}));

function makeWord(text: string): Word {
  return { parts: [{ kind: "literal", value: text }], text, raw: text, quoted: false, start: 0, end: 0 };
}

function baseName(path: string): string {
  return path.replace(/^.*[\\/]/, "");
}

const PART_REASON: Readonly<Record<Exclude<WordPart["kind"], "literal">, string>> = {
  variable: "rozwinięcie zmiennej",
  command: "podstawienie polecenia",
  process: "podstawienie procesu",
  pattern: "wzorzec nazw albo rozwinięcie",
};

type Expander = (invocation: Invocation, resolver: Resolver) => void;

interface WrapperSpec {
  /** Opcje przyjmujące wartość w następnym słowie. */
  valued?: RegExp;
  /** Liczba argumentów pozycyjnych przed nazwą programu. */
  positional?: number;
  /** Czy przed nazwą programu mogą stać przypisania zmiennych. */
  assignments?: boolean;
  /** Opcja, przy której program nie jest uruchamiany. */
  inert?: RegExp;
  /** Czy argumenty programu pochodzą z wejścia. */
  supplied?: boolean;
  /** Słowo kończące polecenie zagnieżdżone. */
  terminator?: RegExp;
}

const ASSIGNMENT_WORD = /^[A-Za-z_]\w*=/;

/** Indeks nazwy programu po opcjach, przypisaniach i argumentach pozycyjnych programu poprzedzającego. */
function commandIndex(args: readonly Word[], spec: WrapperSpec): number {
  let positional = spec.positional ?? 0;
  let index = 0;
  for (; index < args.length; index += 1) {
    const text = args[index]?.text ?? "";
    if (text === "--") return index + 1 + positional;
    if (text.length > 1 && text.startsWith("-")) {
      if (spec.inert?.test(text) === true) return args.length;
      if (spec.valued?.test(text) === true) index += 1;
    } else if (spec.assignments === true && ASSIGNMENT_WORD.test(text)) {
      continue;
    } else if (positional > 0) {
      positional -= 1;
    } else {
      break;
    }
  }
  return index;
}

/** Wartość opcji podanej w następnym słowie albo po znaku `=`; `undefined`, gdy opcji nie ma. */
function optionValue(args: readonly Word[], option: RegExp): Word | undefined {
  const index = args.findIndex((word) => option.test(word.text.replace(/=[^]*$/, "")));
  if (index === -1) return undefined;
  const text = args[index]?.text ?? "";
  const attached = /^--[\w-]+=([^]*)$/.exec(text)?.[1];
  return attached === undefined ? args[index + 1] : makeWord(attached);
}

/** Argumenty pozycyjne: słowa bez myślnika na początku, z pominięciem wartości opcji. */
function operands(args: readonly Word[], valued?: RegExp): Word[] {
  const found: Word[] = [];
  let open = true;
  for (let index = 0; index < args.length; index += 1) {
    const word = args[index];
    if (word === undefined) continue;
    if (open && word.text === "--") open = false;
    else if (open && word.text.length > 1 && word.text.startsWith("-")) index += valued?.test(word.text) === true ? 1 : 0;
    else found.push(word);
  }
  return found;
}

function hasOption(args: readonly Word[], option: RegExp): boolean {
  return args.some((word) => option.test(word.text));
}

const STREAM_OPERAND = /^(?:-|\/dev\/stdin|\/dev\/fd\/\d+|\/proc\/self\/fd\/\d+)$/;
const CODE_CALL = /\b(?:system|popen|exec|execSync|spawnSync|check_output|check_call|run|call|Popen|shell_exec|passthru|getoutput)\s*\(\s*(["'])((?:(?!\1)[^\\]|\\[^])*)\1/g;

/** Rozwiązuje nazwy programów w poleceniu: przypisania, słowa poprzedzające, interpretery i polecenia zagnieżdżone. */
class Resolver {
  readonly invocations: Invocation[] = [];
  readonly unresolved: Unresolved[] = [];
  readonly lines: CommandLine[] = [];
  readonly options: AnalysisOptions;
  readonly #variables = new Map<string, string | null>();

  constructor(options: AnalysisOptions) {
    this.options = options;
  }

  /** Rozbiera tekst polecenia i rozwiązuje jego polecenia proste. */
  script(text: string, dialect: CommandDialect, via: string[], fragment: string, inherited: Inherited = NOTHING): void {
    if (via.length > DEPTH_MAX) {
      this.unresolved.push({ reason: "zagnieżdżenie poleceń głębsze niż " + DEPTH_MAX + " poziomów", fragment });
      return;
    }
    const line = parseCommandLine(text, dialect);
    this.lines.push(line);
    if (dialect === "powershell" && DYNAMIC_BLOCK.test(line.masked)) this.unresolved.push({ reason: "treść polecenia nieustalona statycznie (blok tworzony z napisu)", fragment });
    line.units.forEach((unit, unitIndex) => this.#unit(line, unit, unitIndex, via, inherited));
  }

  #unit(line: CommandLine, unit: CommandUnit, unitIndex: number, via: string[], inherited: Inherited): void {
    const words = [...unit.words, ...unit.assignments.map((item) => item.value), ...unit.redirects.flatMap((redirect) => (redirect.target === null ? [] : [redirect.target]))];
    for (const word of words) this.#substitutions(word, line.dialect, via, unit.raw);
    const stream = unit.fed || inherited.stream;
    const fed = stream || inherited.fed || (via.length === 0 && this.options.stdin !== undefined && this.options.stdin !== false);
    const base: Invocation = { program: "", args: [], unit, unitIndex, line, dialect: line.dialect, via, fed, stream, supplied: false, code: null, input: inherited.input, fragment: unit.raw.trim() };
    if (line.dialect === "powershell") return this.#power(base);
    if (unit.words.length === 0) this.#assign(unit);
    this.launch(base, unit.words);
  }

  #substitutions(word: Word, dialect: CommandDialect, via: string[], fragment: string): void {
    for (const part of word.parts) {
      if (part.kind === "command" || part.kind === "process") this.script(part.body, dialect, [...via, part.kind === "command" ? "$()" : "<()"], fragment);
    }
  }

  #assign(unit: CommandUnit): void {
    for (const assignment of unit.assignments) this.setVariable(assignment.name, this.staticValue(assignment.value));
  }

  setVariable(name: string, value: string | null): void {
    this.#variables.set(name, value);
  }

  /** Wartość słowa, gdy wszystkie jego części są znane statycznie; `null` w pozostałych przypadkach. */
  staticValue(word: Word): string | null {
    let value = "";
    for (const part of word.parts) {
      const piece = part.kind === "literal" ? part.value : part.kind === "variable" ? this.#variable(part) : null;
      if (piece === null) return null;
      value += piece;
    }
    return value;
  }

  #variable(part: Extract<WordPart, { kind: "variable" }>): string | null {
    if (!part.plain && part.fallback === null) return null;
    const known = this.#variables.has(part.name) ? this.#variables.get(part.name) : this.options.env?.[part.name];
    if (known === null) return null;
    return known ?? part.fallback;
  }

  /** Ustala program z listy słów i rozwija go; pusta lista daje wywołanie bez programu. */
  launch(base: Invocation, words: readonly Word[]): void {
    const first = words[0];
    if (first === undefined) {
      this.invocations.push(base);
      return;
    }
    const name = this.#programName(first);
    if (name === null || name.includes("{}")) {
      this.unresolved.push({ reason: name === null ? this.#reason(first) : "nazwa programu nieustalona statycznie (wzorzec nazw albo rozwinięcie {})", fragment: base.fragment });
      return;
    }
    const split = first.parts.some((part) => part.kind === "variable") ? name.trim().split(/\s+/) : [name];
    const extra = split.slice(1).map(makeWord);
    const program = canonicalName(baseName(split[0] ?? ""), base.dialect);
    const invocation: Invocation = { ...base, program, args: [...extra, ...words.slice(1)] };
    this.invocations.push(invocation);
    (EXPANDERS.get(program.toLowerCase()) ?? genericExpander)(invocation, this);
  }

  #programName(word: Word): string | null {
    const value = this.staticValue(word);
    if (value !== null) return value.trim() === "" ? null : value;
    let tail: WordPart[] | null = null;
    for (const part of word.parts) {
      if (part.kind === "literal" && part.value.includes("/")) tail = [{ kind: "literal", value: baseName(part.value) }];
      else if (tail !== null) tail.push(part);
    }
    if (tail === null || tail.some((part) => part.kind !== "literal")) return null;
    const name = tail.map((part) => (part.kind === "literal" ? part.value : "")).join("");
    return name === "" ? null : name;
  }

  #reason(word: Word): string {
    let kind = "wartość pusta";
    for (const part of word.parts) {
      if (part.kind === "literal") continue;
      kind = PART_REASON[part.kind] + " " + part.raw.slice(0, 60);
      break;
    }
    return "nazwa programu nieustalona statycznie (" + kind + ")";
  }

  /** Polecenie zagnieżdżone podane słowami programu nadrzędnego. */
  nested(parent: Invocation, words: readonly Word[], supplied = false): void {
    if (words.length === 0) return;
    this.launch({ ...parent, program: "", args: [], via: [...parent.via, parent.program], supplied: supplied || parent.supplied, code: null }, words);
  }

  /** Polecenie zagnieżdżone podane tekstem (`-c`, `eval`, `ssh`). */
  inner(parent: Invocation, text: string, dialect: CommandDialect): void {
    this.script(text, dialect, [...parent.via, parent.program], parent.fragment, { fed: parent.fed, stream: parent.stream, input: documentBody(parent, this) });
  }

  unknown(parent: Invocation, reason: string): void {
    this.unresolved.push({ reason, fragment: parent.fragment });
  }

  #power(base: Invocation): void {
    let words = base.unit.words;
    if (/^[-+*/]?=$/.test(bareText(words[1]) ?? "") && words[0]?.parts[0]?.kind === "variable") words = words.slice(2);
    const first = words[0];
    if (first === undefined) {
      this.invocations.push(base);
      return;
    }
    if (base.unit.call) {
      if (first.parts.some((part) => part.kind !== "literal")) return this.unknown(base, "operator wywołania z wartością dynamiczną (" + first.raw.slice(0, 60) + ")");
      return this.launch(base, [makeWord(first.text), ...words.slice(1)]);
    }
    const expression = /^["'@]/.test(first.raw) || first.parts[0]?.kind !== "literal" || /^[[@\-\d,.]/.test(first.text);
    if (first.raw === "?") this.launch(base, [makeWord("?"), ...words.slice(1)]);
    else if (expression) this.invocations.push({ ...base, args: [...words] });
    else this.launch(base, words);
  }
}

const PYTHON_NAME = /^(?:python|pypy)[0-9.]*$/;

/** Nazwa programu w postaci wspólnej: bez numeru wersji interpretera, w PowerShell małymi literami po rozwinięciu aliasu. */
function canonicalName(program: string, dialect: CommandDialect): string {
  if (PYTHON_NAME.test(program)) return "python";
  if (dialect !== "powershell") return program;
  const lower = program.toLowerCase().replace(/\.(?:exe|cmd|bat|com)$/, "");
  return PYTHON_NAME.test(lower) ? "python" : (POWER_ALIASES.get(lower) ?? lower);
}

/** Program poprzedzający: reszta słów po opcjach jest poleceniem zagnieżdżonym. */
function wrapper(spec: WrapperSpec = {}): Expander {
  return (invocation, resolver) => {
    let words = invocation.args.slice(commandIndex(invocation.args, spec));
    if (spec.terminator !== undefined) {
      const end = words.findIndex((word) => spec.terminator?.test(word.text) === true);
      if (end !== -1) words = words.slice(0, end);
    }
    resolver.nested(invocation, words, spec.supplied === true);
  };
}

/** Program wykonujący resztę argumentów jako tekst polecenia. */
function joined(spec: WrapperSpec, dialect: CommandDialect | null = null): Expander {
  return (invocation, resolver) => {
    const words = invocation.args.slice(commandIndex(invocation.args, spec));
    if (words.length > 0) resolver.inner(invocation, words.map((word) => word.text).join(" "), dialect ?? invocation.dialect);
  };
}

function documentBody(invocation: Invocation, resolver: Resolver): string | null {
  const body = invocation.unit.redirects.find((redirect) => redirect.body !== null)?.body;
  if (body !== undefined && body !== null) return body;
  if (invocation.input !== null) return invocation.input;
  return invocation.via.length === 0 && typeof resolver.options.stdin === "string" ? resolver.options.stdin : null;
}

/** Czy wejście interpretera pochodzi z potoku albo strumienia, którego treści nie widać w poleceniu. */
function streamFed(invocation: Invocation, operand: Word | undefined): boolean {
  if (operand !== undefined) return operand.parts.some((part) => part.kind === "process") || (STREAM_OPERAND.test(operand.text) && invocation.stream);
  const redirected = invocation.unit.redirects.some((redirect) => redirect.operator === "<" || redirect.operator === "<&");
  return invocation.stream && !redirected;
}

const SHELL_VALUED = /^(?:-o|-O|\+o|\+O|--rcfile|--init-file)$/;

/** Powłoka: kod z opcji `-c`, z dokumentu wbudowanego albo z wejścia. */
const shellExpander: Expander = (invocation, resolver) => {
  const code = optionValue(invocation.args, /^-[a-zA-Z]*c$/);
  if (code !== undefined) return resolver.inner(invocation, code.text, "bash");
  const operand = operands(invocation.args, SHELL_VALUED)[0];
  const body = operand === undefined ? documentBody(invocation, resolver) : null;
  if (body !== null) return resolver.inner(invocation, body, "bash");
  if (streamFed(invocation, operand)) resolver.unknown(invocation, "treść polecenia nieustalona statycznie (potok albo strumień do interpretera " + invocation.program + ")");
};

interface CodeSpec {
  /** Opcja, po której następuje kod. */
  option: RegExp;
  valued?: RegExp;
  /** Czy pierwszy argument pozycyjny jest kodem (awk). */
  positional?: boolean;
  /** Opcja wskazująca program w pliku albo module (`-m`, `-f`); wejście jest wtedy danymi, a nie kodem. */
  scripted?: RegExp;
}

function attachedCode(args: readonly Word[]): string | null {
  for (const word of args) {
    const match = /^-[a-zA-Z0-9]*?[eE]([^]*\s[^]*)$/.exec(word.text);
    if (match !== null) return match[1] ?? null;
    const long = /^--(?:eval|print|source)=([^]*)$/.exec(word.text);
    if (long !== null) return long[1] ?? null;
  }
  return null;
}

/** Kod wbudowany interpretera; `undefined`, gdy treści nie da się ustalić statycznie. */
function inlineCode(invocation: Invocation, spec: CodeSpec, resolver: Resolver): string | null | undefined {
  const option = optionValue(invocation.args, spec.option);
  const direct = option?.text ?? attachedCode(invocation.args);
  if (direct !== null || (spec.scripted !== undefined && hasOption(invocation.args, spec.scripted))) return direct;
  const plain = operands(invocation.args, spec.valued).filter((word) => word.text !== "-");
  if (spec.positional === true) return plain[0]?.text ?? null;
  const body = plain.length === 0 ? documentBody(invocation, resolver) : null;
  if (body !== null) return body;
  return streamFed(invocation, plain[0]) ? undefined : null;
}

/** Interpreter języka: kod z opcji, z dokumentu wbudowanego albo z wejścia; wywołania poleceń w kodzie są rozbierane. */
function codeExpander(spec: CodeSpec): Expander {
  return (invocation, resolver) => {
    const code = inlineCode(invocation, spec, resolver);
    if (code === undefined) return resolver.unknown(invocation, "treść polecenia nieustalona statycznie (potok albo strumień do interpretera " + invocation.program + ")");
    if (code === null) return;
    invocation.code = code;
    for (const call of code.matchAll(CODE_CALL)) resolver.inner(invocation, (call[2] ?? "").replace(/\\([^])/g, "$1"), "bash");
  };
}

const POWER_COMMAND = /^-(?:c|co|com|comm|comma|comman|command)$/i;
const POWER_ENCODED = /^-(?:e|ec|en|enc|enco|encod|encode|encoded|encodedc|encodedco|encodedcom|encodedcomm|encodedcomma|encodedcomman|encodedcommand)$/i;

const powerExpander: Expander = (invocation, resolver) => {
  const index = invocation.args.findIndex((word) => POWER_COMMAND.test(word.text));
  if (index !== -1) {
    const text = invocation.args.slice(index + 1).map((word) => word.text).join(" ");
    if (text.trim() === "-") return resolver.unknown(invocation, "treść polecenia nieustalona statycznie (wejście interpretera pwsh)");
    return resolver.inner(invocation, text, "powershell");
  }
  const encoded = optionValue(invocation.args, POWER_ENCODED);
  if (encoded !== undefined) return resolver.inner(invocation, Buffer.from(encoded.text, "base64").toString("utf16le"), "powershell");
  const body = invocation.args.length === 0 ? documentBody(invocation, resolver) : null;
  if (body !== null) return resolver.inner(invocation, body, "powershell");
  if (invocation.args.length === 0 && streamFed(invocation, undefined)) resolver.unknown(invocation, "treść polecenia nieustalona statycznie (potok do interpretera pwsh)");
};

const consoleExpander: Expander = (invocation, resolver) => {
  const index = invocation.args.findIndex((word) => /^\/[ck]$/i.test(word.text));
  if (index !== -1) resolver.inner(invocation, invocation.args.slice(index + 1).map((word) => word.text).join(" "), "powershell");
};

const evalExpander: Expander = (invocation, resolver) => {
  if (invocation.args.length > 0) resolver.inner(invocation, invocation.args.map((word) => word.text).join(" "), "bash");
};

const expressionExpander: Expander = (invocation, resolver) => {
  const value = operands(invocation.args)[0] ?? optionValue(invocation.args, /^-Command$/i);
  if (value === undefined || value.parts.some((part) => part.kind !== "literal")) {
    return resolver.unknown(invocation, "treść polecenia nieustalona statycznie (Invoke-Expression z wartością dynamiczną)");
  }
  resolver.inner(invocation, value.text, "powershell");
};

const sourceExpander: Expander = (invocation, resolver) => {
  const operand = invocation.args[0];
  if (operand !== undefined && (operand.parts.some((part) => part.kind === "process") || STREAM_OPERAND.test(operand.text))) {
    resolver.unknown(invocation, "treść polecenia nieustalona statycznie (wczytanie skryptu ze strumienia)");
  }
};

const trapExpander: Expander = (invocation, resolver) => {
  const action = operands(invocation.args)[0];
  if (action !== undefined && action.text !== "" && invocation.args.length > 1) resolver.inner(invocation, action.text, "bash");
};

/** `export`, `declare`, `local`, `readonly`: przypisania widoczne dla kolejnych poleceń. */
const declareExpander: Expander = (invocation, resolver) => {
  for (const word of invocation.args) {
    const match = /^([A-Za-z_]\w*)=/.exec(word.raw);
    if (match === null) continue;
    const value = resolver.staticValue(word);
    resolver.setVariable(match[1] ?? "", value === null ? null : value.slice(match[0].length));
  }
};

/** `alias nazwa=polecenie`: treść aliasu jest rozbierana jak polecenie. */
const aliasExpander: Expander = (invocation, resolver) => {
  for (const word of invocation.args) {
    const value = /^[^=\s]+=([^]+)$/.exec(word.text)?.[1];
    if (value !== undefined) resolver.inner(invocation, value, "bash");
  }
};

const FIND_ACTION = /^-(?:exec|execdir|ok|okdir)$/;

const findExpander: Expander = (invocation, resolver) => {
  const args = invocation.args;
  for (let index = 0; index < args.length; index += 1) {
    if (!FIND_ACTION.test(args[index]?.text ?? "")) continue;
    let end = index + 1;
    while (end < args.length && !/^[;+]$/.test(args[end]?.text ?? "")) end += 1;
    resolver.nested(invocation, args.slice(index + 1, end), true);
    index = end;
  }
};

const suExpander: Expander = (invocation, resolver) => {
  const code = optionValue(invocation.args, /^(?:-c|--command|--session-command)$/);
  if (code !== undefined) resolver.inner(invocation, code.text, "bash");
};

const flockExpander: Expander = (invocation, resolver) => {
  const code = optionValue(invocation.args, /^(?:-c|--command)$/);
  if (code !== undefined) return resolver.inner(invocation, code.text, "bash");
  resolver.nested(invocation, invocation.args.slice(commandIndex(invocation.args, { valued: /^(?:-w|-E|--timeout|--conflict-exit-code)$/, positional: 1 })));
};

const startProcessExpander: Expander = (invocation, resolver) => {
  const file = optionValue(invocation.args, /^-FilePath$/i) ?? operands(invocation.args, /^-(?:ArgumentList|WorkingDirectory|Verb|WindowStyle|RedirectStandard\w+|Credential)$/i)[0];
  if (file === undefined) return;
  if (file.parts.some((part) => part.kind !== "literal")) return resolver.unknown(invocation, "nazwa programu nieustalona statycznie (Start-Process z wartością dynamiczną)");
  const list = optionValue(invocation.args, /^-ArgumentList$/i);
  resolver.nested(invocation, [makeWord(file.text), ...(list === undefined ? [] : list.text.split(/[\s,]+/).filter((item) => item !== "").map(makeWord))]);
};

const SHELL_NAMES = /^(?:(?:ba|z|da|k|a)?sh|fish)$/;

/** Program nieznany: powłoka z opcją `-c` wśród argumentów jest rozbierana (`docker exec … sh -c`). */
const genericExpander: Expander = (invocation, resolver) => {
  const args = invocation.args;
  for (let index = 0; index + 2 < args.length; index += 1) {
    if (!SHELL_NAMES.test(baseName(args[index]?.text ?? "")) || !/^-[a-zA-Z]*c$/.test(args[index + 1]?.text ?? "")) continue;
    resolver.inner(invocation, args[index + 2]?.text ?? "", "bash");
    return;
  }
};

const SSH_VALUED = /^-[bcDEeFIiJLlmOopQRSWw]$/;
const bare = wrapper();
const scriptCode = codeExpander({ option: /^-[a-zA-Z0-9]*[eE]$/, valued: /^-[IMmCFx0]$/ });
const nodeCode = codeExpander({ option: /^(?:-[a-zA-Z]*[ep]|--eval|--print)$/, valued: /^(?:-r|--require|--import|--loader|--preload)$/ });
const awkCode = codeExpander({ option: /^(?:-e|--source)$/, valued: /^(?:-[fvFi]|--file|--assign|--field-separator|--include)$/, positional: true, scripted: /^(?:-f|--file)$/ });

const EXPANDERS = new Map<string, Expander>(Object.entries({
  sudo: wrapper({ valued: /^-(?:[CDghpRrTtUu]|-(?:user|group|host|prompt|chdir|role|type|other-user|close-from))$/, assignments: true, inert: /^-(?:[lvkKV]|-list|-validate|-version)$/ }),
  doas: wrapper({ valued: /^-[Cu]$/ }),
  env: (invocation, resolver) => {
    const split = optionValue(invocation.args, /^(?:-S|--split-string)$/);
    if (split !== undefined) return resolver.inner(invocation, split.text, "bash");
    wrapper({ valued: /^-(?:[uC]|-unset|-chdir)$/, assignments: true })(invocation, resolver);
  },
  nohup: bare, setsid: bare, builtin: bare, unbuffer: bare, busybox: bare, toybox: bare, fakeroot: bare, "dumb-init": bare, tini: bare, nsenter: bare, unshare: bare, setpriv: bare, numactl: bare, prlimit: bare, torsocks: bare, eatmydata: bare, catchsegv: bare,
  command: wrapper({ inert: /^-[vV]$/ }),
  exec: wrapper({ valued: /^-a$/ }),
  time: wrapper({ valued: /^-[fo]$/ }),
  nice: wrapper({ valued: /^(?:-n|--adjustment)$/ }),
  ionice: wrapper({ valued: /^-[cnPu]$/, inert: /^-p$/ }),
  stdbuf: wrapper({ valued: /^-[ioe]$/ }),
  chrt: wrapper({ positional: 1, inert: /^-p$/ }),
  taskset: wrapper({ positional: 1, inert: /^-[a-z]*p$/ }),
  timeout: wrapper({ valued: /^(?:-[sk]|--signal|--kill-after)$/, positional: 1 }),
  chroot: wrapper({ valued: /^--(?:userspec|groups)$/, positional: 1 }),
  strace: wrapper({ valued: /^-[eoEpsuaPIObSX]$/ }),
  ltrace: wrapper({ valued: /^-[eoEpsuanl]$/ }),
  "systemd-run": wrapper({ valued: /^(?:-[pEuGM]|--(?:unit|property|setenv|uid|gid|machine|working-directory|slice|description))$/ }),
  xargs: wrapper({ valued: /^(?:-[EILnPsda]|--(?:max-args|max-procs|max-lines|max-chars|delimiter|arg-file|eof|replace|process-slot-var))$/, supplied: true }),
  parallel: wrapper({ valued: /^(?:-[jSaNnL]|--jobs|--sshlogin|--arg-file|--colsep)$/, supplied: true, terminator: /^:{3,4}\+?$/ }),
  watch: joined({ valued: /^(?:-n|--interval)$/ }),
  ssh: joined({ valued: SSH_VALUED, positional: 1 }, "bash"),
  wsl: joined({ valued: /^(?:-d|-u|--distribution|--user|--cd)$/ }, "bash"),
  su: suExpander, runuser: suExpander, script: suExpander,
  flock: flockExpander,
  bash: shellExpander, sh: shellExpander, zsh: shellExpander, dash: shellExpander, ksh: shellExpander, ash: shellExpander, fish: shellExpander,
  eval: evalExpander,
  source: sourceExpander, ".": sourceExpander,
  trap: trapExpander,
  export: declareExpander, declare: declareExpander, local: declareExpander, readonly: declareExpander, typeset: declareExpander,
  alias: aliasExpander,
  find: findExpander,
  pwsh: powerExpander, powershell: powerExpander,
  cmd: consoleExpander,
  "invoke-expression": expressionExpander,
  "start-process": startProcessExpander,
  python: codeExpander({ option: /^-[a-zA-Z]*c$/, valued: /^-[mWXQ]$/, scripted: /^-m$/ }),
  perl: scriptCode, ruby: scriptCode, lua: scriptCode, rscript: scriptCode, Rscript: scriptCode,
  node: nodeCode, nodejs: nodeCode, bun: nodeCode, deno: codeExpander({ option: /^eval$/ }),
  php: codeExpander({ option: /^-r$/, valued: /^-[dcz]$/ }),
  awk: awkCode, gawk: awkCode, mawk: awkCode, nawk: awkCode,
}));

/** Rozbiór polecenia z rozwiązaniem nazw programów na wszystkich poziomach zagnieżdżenia. */
function analyzeCommand(command: string, dialect: CommandDialect = "bash", options: AnalysisOptions = {}): CommandAnalysis {
  const resolver = new Resolver(options);
  resolver.script(command, dialect, [], command.trim());
  return { dialect, invocations: resolver.invocations, unresolved: resolver.unresolved, lines: resolver.lines };
}

export { analyzeCommand, operands, optionValue, hasOption, baseName, makeWord };
export type { Invocation, Unresolved, CommandAnalysis, AnalysisOptions };
