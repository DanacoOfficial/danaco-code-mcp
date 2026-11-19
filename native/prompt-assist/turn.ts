// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { ToolError } from "../core/index.ts";
import type { ToolContext } from "../core/index.ts";
import type { AssistantTools, ToolOutcome } from "./checks.ts";
import { cutTail, readMainContext, renderMainContext } from "./context.ts";
import { cliModel } from "./gateway.ts";
import { sideHistory } from "./history.ts";
import { loadInstructions } from "./instructions.ts";
import { ModelFailure, asFailure, buildRequest, checkReplyModel, requireAssistantModel } from "./model.ts";
import type { AssistantModel, ModelMessage, ModelReply, ModelRequest, ToolCall, ToolMessage, ToolSpec } from "./model.ts";
import { parseReply } from "./reply.ts";
import type { ParsedReply } from "./reply.ts";
import { ASSISTANT_MODEL, SERVICES, readAssistSettings } from "./settings.ts";
import type { AssistSettings } from "./settings.ts";
import { AssistStore, findProposal, openQuestions } from "./store.ts";
import type { AssistState, Author, Proposal, Question, WindowSink } from "./store.ts";
import { actionsOf } from "./view.ts";

type TurnKind = "compose" | "revise" | "answer";

/** Wspólne zależności jednego wywołania narzędzia. */
interface Runtime {
  context: ToolContext;
  store: AssistStore;
  settings: AssistSettings;
}

interface Checks {
  tools: AssistantTools | null;
  specs: ToolSpec[];
}

const INPUT_PREVIEW = 1000;
const RESULT_PREVIEW = 500;

/** Interfejs opcjonalny: brak podłączenia zwraca `null`. */
function optionalService<T>(context: ToolContext, name: string): T | null {
  try {
    return context.service<T>(name);
  } catch {
    return null;
  }
}

function stateEvent(runtime: Runtime, state: AssistState, proposal: Proposal): void {
  const actions = actionsOf(proposal, openQuestions(state, proposal.id));
  runtime.store.event("proposal_state", runtime.context.call.id, proposal.id, { state: proposal.state, error: proposal.error, actions });
}

function runtimeOf(context: ToolContext): Runtime {
  const store = new AssistStore(context.session, context.clock);
  store.sink = optionalService<WindowSink>(context, SERVICES.window);
  const runtime: Runtime = { context, store, settings: readAssistSettings(context.env) };
  const lost = store.recover();
  const state = lost.length === 0 ? null : store.read();
  for (const id of lost) if (state !== null) stateEvent(runtime, state, findProposal(state, id));
  return runtime;
}

/** Dodaje wersję propozycji i zapisuje jej pełną treść w pliku obszaru programu. */
function addVersion(store: AssistStore, proposal: Proposal, content: string, author: Author, confirmations: string[]): void {
  const number = proposal.versions.length + 1;
  const path = store.file("proposals/" + proposal.id + ".v" + number + ".md", content + "\n");
  proposal.versions.push({ number, content, author, confirmations, created_at: store.now(), path });
}

async function ask(runtime: Runtime, model: AssistantModel, request: ModelRequest, proposalId: string): Promise<ModelReply> {
  const { store, context } = runtime;
  requireAssistantModel(request);
  let reply: ModelReply;
  try {
    reply = await model.stream(request, (text) => void store.event("assistant_chunk", context.call.id, proposalId, { text }), context.signal);
  } catch (error) {
    throw asFailure(error, context.signal.aborted);
  }
  checkReplyModel(reply);
  return { text: String(reply.text ?? ""), tool_calls: Array.isArray(reply.tool_calls) ? reply.tool_calls : [], model: reply.model };
}

async function callTool(tools: AssistantTools, call: ToolCall, signal: AbortSignal): Promise<ToolOutcome> {
  try {
    return await tools.call(call.name, call.input, signal);
  } catch (error) {
    return { text: "ERR internal: " + (error instanceof Error ? error.message : String(error)), is_error: true };
  }
}

/** Wykonuje jedno sprawdzenie zgłoszone przez model; narzędzie spoza zestawu dostaje odmowę. */
async function runCheck(runtime: Runtime, checks: Checks, call: ToolCall, proposalId: string): Promise<ToolMessage> {
  const { store, context, settings } = runtime;
  const tools = checks.specs.some((spec) => spec.name === call.name) ? checks.tools : null;
  const allowed = tools !== null;
  store.event("tool_call", context.call.id, proposalId, { call_id: call.id, name: call.name, input: cutTail(JSON.stringify(call.input), INPUT_PREVIEW), allowed });
  context.audit({ event: allowed ? "prompt_assist_tool" : "prompt_assist_tool_denied", name: call.name, call: call.id, proposal: proposalId, input_keys: Object.keys(call.input).sort() });
  const outcome = tools === null ? { text: "ERR tool_denied: narzędzie " + call.name + " jest spoza zestawu narzędzi sprawdzających asystenta.", is_error: true } : await callTool(tools, call, context.signal);
  const content = cutTail(outcome.text, settings.toolResultChars);
  store.event("tool_result", context.call.id, proposalId, { call_id: call.id, name: call.name, is_error: outcome.is_error, denied: !allowed, chars: outcome.text.length, preview: content.slice(0, RESULT_PREVIEW) });
  return { role: "tool", tool_call_id: call.id, name: call.name, content, is_error: outcome.is_error };
}

function hasBlocks(text: string): boolean {
  const parsed = parseReply(text);
  return parsed.prompt !== null || parsed.questions.length > 0;
}

/** Pętla narzędzi: żądanie, sprawdzenia zgłoszone przez model, kolejne żądanie z wynikami. */
async function converse(runtime: Runtime, proposalId: string): Promise<string> {
  const { context, settings, store } = runtime;
  const instructions = loadInstructions();
  const model = optionalService<AssistantModel>(context, SERVICES.model) ?? cliModel(context, settings);
  const tools = optionalService<AssistantTools>(context, SERVICES.tools);
  const checks: Checks = { tools, specs: tools?.definitions() ?? [] };
  const messages: ModelMessage[] = sideHistory(store.read(), proposalId, settings.sideChars);
  for (let round = 0; ; round += 1) {
    const main = await readMainContext(context);
    const mainContext = renderMainContext(main.snapshot, main.connected, settings).text;
    const reply = await ask(runtime, model, buildRequest({ instructions, mainContext, messages, tools: checks.specs }), proposalId);
    if (reply.tool_calls.length === 0 || (round >= settings.toolRounds && hasBlocks(reply.text))) return reply.text;
    if (round >= settings.toolRounds) throw new ModelFailure("tool_rounds");
    messages.push({ role: "assistant", content: reply.text, tool_calls: reply.tool_calls });
    for (const call of reply.tool_calls) messages.push(await runCheck(runtime, checks, call, proposalId));
  }
}

function addQuestions(runtime: Runtime, state: AssistState, proposal: Proposal, parsed: ParsedReply): Question[] {
  const added = parsed.questions.map((asked): Question => {
    state.counters.question += 1;
    return { id: "question-" + state.counters.question, proposal_id: proposal.id, text: asked.text, options: asked.options, answer: null, asked_at: runtime.store.now(), answered_at: null };
  });
  state.questions.push(...added);
  proposal.state = "waiting_operator";
  return added;
}

/** Zapisuje odpowiedź asystenta: pytania mają pierwszeństwo przed propozycją. */
function applyReply(runtime: Runtime, proposalId: string, text: string): AssistState {
  const { store, context } = runtime;
  const parsed = parseReply(text);
  let asked: Question[] = [];
  const state = store.update((current) => {
    const proposal = findProposal(current, proposalId);
    current.messages.push({ role: "assistant", kind: "reply", proposal_id: proposalId, text, at: store.now() });
    if (parsed.questions.length > 0) asked = addQuestions(runtime, current, proposal, parsed);
    else if (parsed.prompt !== null) addVersion(store, proposal, parsed.prompt, "assistant", parsed.confirmations);
    if (parsed.questions.length === 0 && proposal.versions.length > 0) proposal.state = "ready";
    proposal.error = null;
    proposal.updated_at = store.now();
    return current;
  });
  if (parsed.remarks !== "") store.event("assistant_message", context.call.id, proposalId, { text: parsed.remarks });
  const proposal = findProposal(state, proposalId);
  if (proposal.state === "drafting") throw new ModelFailure("format");
  for (const question of asked) store.event("question", context.call.id, proposalId, { question_id: question.id, text: question.text, options: question.options });
  const version = proposal.versions[proposal.versions.length - 1];
  if (asked.length === 0 && parsed.prompt !== null && version !== undefined)
    store.event("proposal", context.call.id, proposalId, { version: version.number, author: version.author, content: version.content, confirmations: version.confirmations, path: version.path });
  stateEvent(runtime, state, proposal);
  return state;
}

/** Zapisuje niepowodzenie tury; treść Operatora i dotychczasowe wersje pozostają w stanie. */
function failTurn(runtime: Runtime, proposalId: string, error: unknown): ToolError {
  const { store, context } = runtime;
  const failure = asFailure(error, context.signal.aborted);
  const state = store.update((current) => {
    const proposal = findProposal(current, proposalId);
    proposal.state = "failed";
    proposal.error = failure.message;
    proposal.updated_at = store.now();
    return current;
  });
  store.event("error", context.call.id, proposalId, { code: failure.kind, message: failure.message });
  stateEvent(runtime, state, findProposal(state, proposalId));
  context.audit({ event: "prompt_assist_failed", proposal: proposalId, kind: failure.kind });
  return new ToolError("assistant_" + failure.kind, failure.message, "Treść Operatora jest zachowana w " + proposalId + "; redakcję ponawia polecenie revise.");
}

/** Jedna tura redakcji w tle zadania; wynik zapisuje w stanie i ogłasza zdarzeniami okna. */
async function runTurn(runtime: Runtime, proposalId: string, kind: TurnKind): Promise<AssistState> {
  const { store, context } = runtime;
  store.beginTurn(proposalId);
  store.update((state) => void (findProposal(state, proposalId).host = process.pid));
  store.event("assistant_started", context.call.id, proposalId, { turn: kind, model: ASSISTANT_MODEL });
  context.emit("asystent redaguje " + proposalId);
  try {
    return applyReply(runtime, proposalId, await converse(runtime, proposalId));
  } catch (error) {
    throw failTurn(runtime, proposalId, error);
  } finally {
    store.endTurn(proposalId);
  }
}

export { optionalService, runtimeOf, addVersion, stateEvent, runTurn };
export type { TurnKind, Runtime };
