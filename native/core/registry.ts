// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { ToolError, issuesText, selectedCommand, validateInput } from "./contract.ts";
import type { JsonSchemaObject, JsonSchemaProperty, ToolDefinition } from "./contract.ts";
import { programProblems, toolProblems } from "./naming.ts";
import { LIMIT_PARAMETER } from "./result.ts";

interface WireTool {
  name: string;
  description: string;
  input_schema: JsonSchemaObject;
}

interface ValidatedCall {
  command: string | null;
  input: Record<string, unknown>;
}

function limitProperty(fallback: number): JsonSchemaProperty {
  return { type: "integer", minimum: 0, description: "Limit znaków wyniku w kontekście; pełny wynik zawsze w pliku sesji. Domyślnie " + fallback + "." };
}

/** Dodaje do schematu wspólny parametr limitu znaków, o ile narzędzie go nie deklaruje. */
function withLimit(schema: JsonSchemaObject, fallback: number): JsonSchemaObject {
  if (LIMIT_PARAMETER in schema.properties) return schema;
  return { ...schema, properties: { ...schema.properties, [LIMIT_PARAMETER]: limitProperty(fallback) } };
}

function commandSchema(tool: ToolDefinition, command: string | null): JsonSchemaObject {
  if (tool.commands === undefined || command === null) return tool.inputSchema;
  const entry = tool.commands.entries[command];
  if (entry === undefined) throw new ToolError("invalid_argument", tool.commands.parameter + ": dozwolone: " + Object.keys(tool.commands.entries).join(", "));
  return entry.schema;
}

/** Waliduje wejście względem schematu narzędzia albo wybranego polecenia; naruszenie zgłasza `invalid_argument`. */
function validateCall(tool: ToolDefinition, input: unknown, limitFallback: number): ValidatedCall {
  if (typeof input !== "object" || input === null || Array.isArray(input)) throw new ToolError("invalid_argument", "wejście musi być obiektem");
  const record = input as Record<string, unknown>;
  const command = selectedCommand(tool, record);
  if (tool.commands !== undefined && command === null) throw new ToolError("invalid_argument", tool.commands.parameter + ": wymagane");
  const issues = validateInput(withLimit(commandSchema(tool, command), limitFallback), record);
  if (issues.length > 0) throw new ToolError("invalid_argument", issuesText(issues));
  return { command, input: record };
}

/** Rejestr narzędzi: nazwa jest kluczem, a rejestracja przechodzi kontrolę nazw. */
class ToolRegistry {
  readonly #tools = new Map<string, ToolDefinition>();
  readonly #programs = new Map<string, string>();

  register(program: string, tool: ToolDefinition): void {
    const problems = [...programProblems(program), ...toolProblems(tool)];
    if (problems.length > 0) throw new ToolError("naming_violation", problems.join("; "));
    if (this.#tools.has(tool.name)) throw new ToolError("duplicate_tool", "narzędzie " + tool.name + " jest już zarejestrowane w programie " + this.#programs.get(tool.name));
    this.#tools.set(tool.name, tool);
    this.#programs.set(tool.name, program);
  }

  registerAll(program: string, tools: readonly ToolDefinition[]): void {
    for (const tool of tools) this.register(program, tool);
  }

  get(name: string): ToolDefinition | undefined {
    return this.#tools.get(name);
  }

  program(name: string): string | undefined {
    return this.#programs.get(name);
  }

  names(): string[] {
    return [...this.#tools.keys()].sort();
  }

  list(): ToolDefinition[] {
    return this.names().flatMap((name) => this.#tools.get(name) ?? []);
  }

  byProgram(): Record<string, ToolDefinition[]> {
    const groups: Record<string, ToolDefinition[]> = {};
    for (const tool of this.list()) (groups[this.#programs.get(tool.name) ?? ""] ??= []).push(tool);
    return groups;
  }

  /** Definicje do pola `tools` żądania API, ze wspólnym parametrem limitu znaków. */
  wire(limitFallback: number): WireTool[] {
    return this.list().map((tool) => ({ name: tool.name, description: tool.description, input_schema: withLimit(tool.inputSchema, limitFallback) }));
  }
}

export { ToolRegistry, validateCall, withLimit };
export type { WireTool, ValidatedCall };
