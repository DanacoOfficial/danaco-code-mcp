#!/usr/bin/env bun
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { Executor, ToolRegistry, errorText } from "../core/index.ts";
import type { DeliveryChannel, DeliveryEvent, EnvSource, ResultEvent } from "../core/index.ts";
import { OPERATOR_SERVICE, OperatorGate } from "./access.ts";
import type { MainContextProvider, MainSessionContext } from "./context.ts";
import type { PromptQueuePort, QueuedPrompt } from "./dispatch.ts";
import { AREA, PREFIX, SERVICES } from "./settings.ts";
import type { WindowEvent, WindowSink } from "./store.ts";
import { promptAssist } from "./tool.ts";

const USAGE = [
  "Użycie: bun native/prompt-assist/cli.ts [opcje] <polecenie> [argument]",
  "",
  "  status                    stan okna, propozycji i pytań",
  "  open | close              otwiera albo zamyka okno boczne",
  "  compose TREŚĆ             przekazuje treść do redakcji; „-” czyta treść ze standardowego wejścia",
  "  revise [UWAGI]            przycisk Popraw: nowa wersja według uwag; bez uwag ponawia redakcję po błędzie",
  "  edit TREŚĆ                przycisk Zmień: własne brzmienie propozycji; --handoff oddaje je asystentowi",
  "  approve queue|main        przycisk Zatwierdź: wysyła do kolejki (--position N) albo od razu do agenta głównego",
  "  reject [POWÓD]            przycisk Odrzuć",
  "  answer ODPOWIEDŹ          odpowiada na pytanie asystenta",
  "  list [all|open|closed]    wykaz propozycji",
  "  show                      podgląd propozycji (--version N)",
  "  events                    zdarzenia okna bocznego (--after N)",
  "",
  "Opcje: --session KATALOG, --proposal proposal-N, --question question-N, --position N, --version N, --after N,",
  "       --handoff, --context PLIK.json (kontekst sesji głównej), --queue-command POLECENIE (dodanie do kolejki).",
  "Sesję wskazuje --session albo zmienna DANACO_SESSION. Polecenia wymagają terminala Operatora.",
].join("\n");

const COMMANDS: readonly string[] = ["status", "open", "close", "compose", "revise", "edit", "approve", "reject", "answer", "list", "show", "events"];
/** Polecenia z argumentem tekstowym i nazwa parametru narzędzia, do którego trafia. */
const TEXT_PARAMETER: Record<string, string> = { compose: "content", revise: "remarks", edit: "content", approve: "target", reject: "reason", answer: "answer", list: "scope" };
const VALUE_OPTIONS: Record<string, string> = { "--session": "session", "--proposal": "proposal_id", "--question": "question_id", "--position": "position", "--version": "version", "--after": "after", "--context": "context", "--queue-command": "queue_command" };
const NUMERIC: readonly string[] = ["position", "version", "after"];
const CLI_LIMIT = 200_000;

/** Wejście i wyjście polecenia; w testach podstawiane w pamięci. */
interface CliIo {
  env: EnvSource;
  interactive: boolean;
  out(text: string): void;
  err(text: string): void;
  /** Wypisuje fragment odpowiedzi asystenta bez końca wiersza. */
  write(text: string): void;
  input(): Promise<string>;
  /** Interfejsy podstawiane w miejsce domyślnych (klient modelu, narzędzia sprawdzające, kolejka). */
  services?: Record<string, unknown>;
  run?(argv: string[], stdin: string): Promise<{ code: number; stdout: string }>;
}

interface Parsed {
  command: string;
  args: string[];
  options: Record<string, string>;
  handoff: boolean;
  help: boolean;
}

class UsageError extends Error {}

function parse(argv: readonly string[]): Parsed {
  const parsed: Parsed = { command: "", args: [], options: {}, handoff: false, help: false };
  for (let index = 0; index < argv.length; index += 1) {
    const word = argv[index] ?? "";
    const option = VALUE_OPTIONS[word];
    if (word === "--help" || word === "-h") parsed.help = true;
    else if (word === "--handoff") parsed.handoff = true;
    else if (option !== undefined) {
      const value = argv[index + 1];
      if (value === undefined) throw new UsageError("Opcja " + word + " wymaga wartości.");
      parsed.options[option] = value;
      index += 1;
    } else if (word.startsWith("--")) throw new UsageError("Nieznana opcja " + word + ".");
    else if (parsed.command === "") parsed.command = word;
    else parsed.args.push(word);
  }
  if (!parsed.help && !COMMANDS.includes(parsed.command)) throw new UsageError(parsed.command === "" ? "Brak polecenia." : "Nieznane polecenie " + parsed.command + ".");
  return parsed;
}

/** Wejście narzędzia z argumentów wiersza poleceń. */
async function toolInput(parsed: Parsed, io: CliIo): Promise<Record<string, unknown>> {
  const input: Record<string, unknown> = { action: parsed.command, max_chars: CLI_LIMIT };
  for (const [name, value] of Object.entries(parsed.options)) {
    if (["session", "context", "queue_command"].includes(name)) continue;
    input[name] = NUMERIC.includes(name) ? Number(value) : value;
  }
  if (parsed.handoff) input["handoff"] = true;
  const parameter = TEXT_PARAMETER[parsed.command];
  const joined = parsed.args.join(" ");
  if (parameter === undefined && joined !== "") throw new UsageError("Polecenie " + parsed.command + " nie przyjmuje argumentu.");
  if (parameter !== undefined && joined !== "") input[parameter] = joined === "-" ? (await io.input()).trim() : joined;
  return input;
}

function words(command: string): string[] {
  return command.split(/\s+/).filter((word) => word !== "");
}

async function runProcess(argv: string[], stdin: string): Promise<{ code: number; stdout: string }> {
  const child = Bun.spawn(argv, { stdin: new TextEncoder().encode(stdin), stdout: "pipe", stderr: "inherit" });
  const stdout = await new Response(child.stdout).text();
  return { code: await child.exited, stdout };
}

/** Kolejka przez polecenie zewnętrzne: `POLECENIE [--position N] add -` z treścią na wejściu. */
function commandQueue(command: string, io: CliIo): PromptQueuePort {
  return {
    async add(content, position): Promise<QueuedPrompt> {
      const argv = [...words(command), ...(position === undefined ? [] : ["--position", String(position)]), "add", "-"];
      const outcome = await (io.run ?? runProcess)(argv, content);
      const match = /(prompt-\d+)(?: nr (\d+))?/.exec(outcome.stdout);
      if (outcome.code !== 0 || match === null) throw new Error("polecenie kolejki zakończyło się kodem " + outcome.code);
      return { id: match[1] ?? "", number: Number(match[2] ?? 0) };
    },
  };
}

function fileContext(path: string): MainContextProvider {
  return { snapshot: () => JSON.parse(readFileSync(resolve(path), "utf8")) as MainSessionContext };
}

function eventLine(event: WindowEvent): string | null {
  const data = event.data;
  if (event.type === "tool_call") return "[sprawdzenie] " + String(data["name"]) + " " + String(data["input"]);
  if (event.type === "tool_result") return "[wynik sprawdzenia] " + String(data["name"]) + (data["is_error"] === true ? " (błąd)" : "") + ", " + String(data["chars"]) + " zn.";
  if (event.type === "question") return "[pytanie " + String(data["question_id"]) + "] " + String(data["text"]);
  if (event.type === "error") return "[błąd] " + String(data["message"]);
  return null;
}

/** Okno boczne w terminalu: odpowiedź strumieniowana fragmentami i wiersze zdarzeń. */
function terminalWindow(io: CliIo): WindowSink {
  let streaming = false;
  return {
    push(event) {
      if (event.type === "assistant_chunk") {
        streaming = true;
        io.write(String(event.data["text"] ?? ""));
        return;
      }
      const line = eventLine(event);
      if (line === null) return;
      io.out((streaming ? "\n" : "") + line);
      streaming = false;
    },
  };
}

function services(parsed: Parsed, io: CliIo, gate: OperatorGate): Record<string, unknown> {
  const main: DeliveryChannel = { deliver: (event) => io.out("[agent główny] tryb konsolowy: treść zapisano w " + (event.type === "result" ? event.resultPath : "")) };
  const connected: Record<string, unknown> = { [OPERATOR_SERVICE]: gate.service, [SERVICES.window]: terminalWindow(io), [SERVICES.mainAgent]: main };
  const queueCommand = parsed.options["queue_command"] ?? (io.env[PREFIX + "CLI_QUEUE_COMMAND"] ?? "").trim();
  if (queueCommand !== "") connected[SERVICES.queue] = commandQueue(queueCommand, io);
  const contextFile = parsed.options["context"];
  if (contextFile !== undefined) connected[SERVICES.mainContext] = fileContext(contextFile);
  return { ...connected, ...(io.services ?? {}) };
}

async function execute(parsed: Parsed, io: CliIo): Promise<number> {
  if (!io.interactive) throw new UsageError("Polecenia asystenta promptów wymagają terminala Operatora.");
  const input = await toolInput(parsed, io);
  const env: EnvSource = { ...io.env };
  if (parsed.options["session"] !== undefined) env["DANACO_SESSION"] = resolve(parsed.options["session"]);
  const registry = new ToolRegistry();
  registry.registerAll(AREA, [promptAssist]);
  const gate = new OperatorGate();
  let settle: (event: ResultEvent) => void = () => undefined;
  const finished = new Promise<ResultEvent>((done) => (settle = done));
  const channel: DeliveryChannel = { deliver: (event: DeliveryEvent) => (event.type === "result" ? settle(event) : undefined) };
  const executor = new Executor({ registry, env, cwd: process.cwd(), channel, services: services(parsed, io, gate) });
  try {
    const receipt = gate.submit((tool, value) => executor.submit(tool, value), input);
    if (!receipt.accepted) {
      io.err(receipt.text);
      return 1;
    }
    const event = await finished;
    (event.isError ? io.err : io.out)(event.text);
    return event.isError ? 1 : 0;
  } finally {
    await executor.shutdown();
  }
}

/** Wykonuje polecenie; kod 0 po sukcesie, 1 po błędzie polecenia, 2 po błędnym użyciu. */
async function main(argv: readonly string[], io: CliIo): Promise<number> {
  try {
    const parsed = parse(argv);
    if (parsed.help) {
      io.out(USAGE);
      return 0;
    }
    return await execute(parsed, io);
  } catch (failure) {
    if (failure instanceof UsageError) {
      io.err(failure.message + "\n" + USAGE);
      return 2;
    }
    io.err(errorText(failure));
    return 1;
  }
}

function processIo(): CliIo {
  return {
    env: process.env,
    interactive: process.stdin.isTTY === true || process.stdout.isTTY === true || process.stderr.isTTY === true,
    out: (text) => void process.stdout.write(text + "\n"),
    err: (text) => void process.stderr.write(text + "\n"),
    write: (text) => void process.stdout.write(text),
    input: () => Bun.stdin.text(),
  };
}

if (import.meta.main) process.exit(await main(process.argv.slice(2), processIo()));

export { USAGE, main, parse };
export type { CliIo };
