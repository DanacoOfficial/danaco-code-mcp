// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import type { JsonSchemaObject } from "../core/index.ts";
import type { Instructions } from "./instructions.ts";
import { ASSISTANT_MODEL } from "./settings.ts";

/** Definicja narzędzia sprawdzającego w żądaniu do modelu. */
interface ToolSpec {
  name: string;
  description: string;
  input_schema: JsonSchemaObject;
}

/** Wywołanie narzędzia zgłoszone przez model. */
interface ToolCall {
  id: string;
  name: string;
  input: Record<string, unknown>;
}

interface UserMessage {
  role: "user";
  content: string;
}

interface AssistantMessage {
  role: "assistant";
  content: string;
  tool_calls: ToolCall[];
}

interface ToolMessage {
  role: "tool";
  tool_call_id: string;
  name: string;
  content: string;
  is_error: boolean;
}

type ModelMessage = UserMessage | AssistantMessage | ToolMessage;

/** Żądanie do modelu; pole `model` ma jedną dopuszczalną wartość. */
interface ModelRequest {
  model: typeof ASSISTANT_MODEL;
  system: string;
  skill: string;
  /** Aktualny kontekst sesji głównej po przycięciu do budżetu. */
  main_context: string;
  /** Rozmowa boczna i wymiany narzędziowe bieżącej tury, od najstarszej. */
  messages: ModelMessage[];
  tools: ToolSpec[];
}

interface ModelReply {
  text: string;
  tool_calls: ToolCall[];
  /** Identyfikator modelu podany przez bramę; pusty, gdy brama go nie podaje. */
  model: string;
}

/** Wąski interfejs klienta modelu: odpowiedź strumieniowana fragmentami, wywołania narzędzi w wyniku. */
interface AssistantModel {
  stream(request: ModelRequest, onChunk: (text: string) => void, signal: AbortSignal): Promise<ModelReply>;
}

type FailureKind = "limit" | "model_missing" | "model_mismatch" | "unavailable" | "format" | "stopped" | "tool_rounds";

const FAILURE_TEXT: Record<FailureKind, string> = {
  limit: "Brama modelu odrzuciła żądanie z powodu limitu.",
  model_missing: "Model " + ASSISTANT_MODEL + " jest niedostępny w bramie.",
  model_mismatch: "Asystent pracuje wyłącznie na modelu " + ASSISTANT_MODEL + "; inny model odrzucono.",
  unavailable: "Brama modelu nie udzieliła odpowiedzi.",
  format: "Odpowiedź asystenta nie zawiera propozycji promptu ani pytania.",
  stopped: "Redakcję zatrzymano przed otrzymaniem odpowiedzi.",
  tool_rounds: "Asystent przekroczył limit rund sprawdzeń i nie przedstawił propozycji.",
};

class ModelFailure extends Error {
  readonly kind: FailureKind;
  readonly detail: string;

  constructor(kind: FailureKind, detail = "") {
    super(FAILURE_TEXT[kind] + (detail === "" ? "" : " Szczegóły: " + detail));
    this.name = "ModelFailure";
    this.kind = kind;
    this.detail = detail;
  }
}

const LIMIT_PATTERN = /\b(?:429|529)\b|rate.?limit|overloaded|too many requests|quota|limit/i;
const MISSING_PATTERN = /\b404\b|not_found_error|model.{0,40}(?:not.?found|nie istnieje|unknown|invalid|niedost)|unknown model|invalid model/i;

function classifyFailure(detail: string): FailureKind {
  if (MISSING_PATTERN.test(detail)) return "model_missing";
  if (LIMIT_PATTERN.test(detail)) return "limit";
  return "unavailable";
}

/** Sprowadza dowolny błąd klienta modelu do `ModelFailure`. */
function asFailure(error: unknown, stopped: boolean): ModelFailure {
  if (error instanceof ModelFailure) return error;
  if (stopped) return new ModelFailure("stopped");
  const detail = (error instanceof Error ? error.message : String(error)).replace(/\s+/g, " ").trim().slice(0, 300);
  return new ModelFailure(classifyFailure(detail), detail);
}

/** Łączy sąsiednie wiadomości Operatora; brama wymaga naprzemiennych ról. */
function alternate(messages: readonly ModelMessage[]): ModelMessage[] {
  const merged: ModelMessage[] = [];
  for (const message of messages) {
    const last = merged[merged.length - 1];
    if (last !== undefined && last.role === "user" && message.role === "user") last.content += "\n\n" + message.content;
    else merged.push({ ...message });
  }
  return merged;
}

interface RequestParts {
  instructions: Instructions;
  mainContext: string;
  messages: readonly ModelMessage[];
  tools: readonly ToolSpec[];
}

/** Jedyne miejsce budowy żądania: model ze stałej, treści sterujące z plików. */
function buildRequest(parts: RequestParts): ModelRequest {
  return { model: ASSISTANT_MODEL, system: parts.instructions.system, skill: parts.instructions.skill, main_context: parts.mainContext, messages: alternate(parts.messages), tools: [...parts.tools] };
}

/** Odrzuca żądanie z innym modelem; klient modelu wywołuje ją przed wysłaniem. */
function requireAssistantModel(request: { model: string }): void {
  if (request.model !== ASSISTANT_MODEL) throw new ModelFailure("model_mismatch", "żądany model: " + request.model);
}

function checkReplyModel(reply: ModelReply): void {
  if (reply.model !== "" && !reply.model.startsWith(ASSISTANT_MODEL)) throw new ModelFailure("model_mismatch", "odpowiedział model: " + reply.model);
}

export { ModelFailure, classifyFailure, asFailure, alternate, buildRequest, requireAssistantModel, checkReplyModel };
export type { ToolSpec, ToolCall, UserMessage, AssistantMessage, ToolMessage, ModelMessage, ModelRequest, ModelReply, AssistantModel, FailureKind, RequestParts };
