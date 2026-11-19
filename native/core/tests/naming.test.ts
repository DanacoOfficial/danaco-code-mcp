// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { expect, test } from "bun:test";
import { ANNOUNCED_PROGRAMS, BARE, ToolRegistry, checkNames, defineTool, family, nameProblems, programProblems } from "../index.ts";
import type { ToolDefinition } from "../index.ts";

function tool(name: string): ToolDefinition {
  return defineTool({ name, description: "Narzędzie próbne.", sideEffects: "read", inputSchema: { type: "object", properties: {} }, run: async () => ({ text: "" }) });
}

test("nazwy nadane przez Operatora są na liście nazw bez rodziny", () => {
  for (const name of ["PromptQuery", "PromptAssist"]) {
    expect(BARE).toContain(name);
    expect(nameProblems(name)).toEqual([]);
    expect(family(name)).toBe("");
  }
  expect(nameProblems("PromptOther")[0]).toContain("pierwszy człon spoza słownika rodzin");
  expect(nameProblems("Prompt")[0]).toContain("pierwszy człon spoza słownika rodzin");
});

test("programy prompt-query i prompt-assist przechodzą kontrolę nazw i rejestrację", () => {
  expect(ANNOUNCED_PROGRAMS).toEqual(["prompt-query", "prompt-assist"]);
  for (const program of ANNOUNCED_PROGRAMS) expect(programProblems(program)).toEqual([]);
  expect(checkNames({ "prompt-query": [tool("PromptQuery")], "prompt-assist": [tool("PromptAssist")] })).toEqual([]);
  expect(programProblems("prompt-other")[0]).toContain("nazwa spoza listy programów");
  const registry = new ToolRegistry();
  registry.register("prompt-query", tool("PromptQuery"));
  registry.register("prompt-assist", tool("PromptAssist"));
  expect(registry.program("PromptQuery")).toBe("prompt-query");
  expect(Object.keys(registry.byProgram()).sort()).toEqual(["prompt-assist", "prompt-query"]);
});
