// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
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
  for (const name of ["PromptQuery", "SubpromAssist", "SubcorAssist", "SubverAssist"]) {
    expect(BARE).toContain(name);
    expect(nameProblems(name)).toEqual([]);
    expect(family(name)).toBe("");
  }
  expect(nameProblems("PromptOther")[0]).toContain("pierwszy człon spoza słownika rodzin");
  expect(nameProblems("Prompt")[0]).toContain("pierwszy człon spoza słownika rodzin");
});

test("programy prompt-query i sub-assist przechodzą kontrolę nazw i rejestrację", () => {
  expect(ANNOUNCED_PROGRAMS).toEqual([]);
  for (const program of ["prompt-query", "sub-assist"]) expect(programProblems(program)).toEqual([]);
  expect(checkNames({ "prompt-query": [tool("PromptQuery")], "sub-assist": [tool("SubpromAssist"), tool("SubcorAssist"), tool("SubverAssist")] })).toEqual([]);
  expect(programProblems("prompt-assist")[0]).toContain("nazwa spoza listy programów");
  expect(nameProblems("PromptAssist")[0]).toContain("pierwszy człon spoza słownika rodzin");
  expect(programProblems("prompt-other")[0]).toContain("nazwa spoza listy programów");
  const registry = new ToolRegistry();
  registry.register("prompt-query", tool("PromptQuery"));
  registry.register("sub-assist", tool("SubpromAssist"));
  expect(registry.program("PromptQuery")).toBe("prompt-query");
  expect(Object.keys(registry.byProgram()).sort()).toEqual(["prompt-query", "sub-assist"]);
});

test("rodzina Media i program media przechodzą kontrolę nazw i rejestrację", () => {
  expect(family("MediaRead")).toBe("Media");
  expect(family("MediaVoice")).toBe("Media");
  expect(programProblems("media")).toEqual([]);
  expect(nameProblems("MediaRead")).toEqual([]);
  expect(checkNames({ media: [tool("MediaRead"), tool("MediaVoice")] })).toEqual([]);
  const registry = new ToolRegistry();
  registry.registerAll("media", [tool("MediaRead"), tool("MediaVoice")]);
  expect(Object.keys(registry.byProgram())).toEqual(["media"]);
});
