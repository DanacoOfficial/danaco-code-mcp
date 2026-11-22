// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { describe, expect, test } from "bun:test";
import { ToolError, ToolRegistry, checkNames, defineCommandTool, defineTool, errorText, family, issuesText, nameProblems, requireNames, selectedCommand, toolProblems, validateCall, validateInput, withLimit } from "../index.ts";
import type { JsonSchemaObject, ToolDefinition } from "../index.ts";
import { sampleReader, sampleTool } from "./sample-tool.ts";

function tool(name: string, extra: Partial<ToolDefinition> = {}): ToolDefinition {
  return defineTool({
    name,
    description: "Opis narzędzia testowego.",
    sideEffects: "read",
    inputSchema: { type: "object", properties: {}, additionalProperties: false },
    run: async () => ({ text: "" }),
    ...extra,
  });
}

describe("walidacja wejścia", () => {
  const schema: JsonSchemaObject = {
    type: "object",
    required: ["name"],
    additionalProperties: false,
    properties: {
      name: { type: "string", minLength: 2, maxLength: 4, pattern: "^[a-z]+$" },
      count: { type: "integer", minimum: 1, maximum: 3 },
      ratio: { type: "number" },
      mode: { type: "string", enum: ["a", "b"] },
      flag: { type: "boolean" },
      empty: { type: "null" },
      either: { type: ["string", "integer"] },
      list: { type: "array", minItems: 1, maxItems: 2, items: { type: "string" } },
      nested: { type: "object", required: ["key"], additionalProperties: false, properties: { key: { type: "string" } } },
      loose: { type: "object" },
    },
  };

  test("wejście poprawne nie daje naruszeń", () => {
    const input = { name: "abc", count: 2, ratio: 0.5, mode: "a", flag: true, empty: null, either: 7, list: ["x"], nested: { key: "v" }, loose: { any: 1 } };
    expect(validateInput(schema, input)).toEqual([]);
  });

  test("zwraca wszystkie naruszenia naraz", () => {
    const input = { name: "A", count: 9, ratio: Number.NaN, mode: "c", flag: "tak", empty: 0, either: [], list: [], nested: { other: 1 }, extra: 1 };
    const text = issuesText(validateInput(schema, input));
    for (const part of [
      "extra: nieznane pole",
      "name: co najmniej 2 zn.",
      "name: niezgodne ze wzorcem ^[a-z]+$",
      "count: najwyżej 3",
      "ratio: oczekiwano number, otrzymano number",
      "mode: dozwolone: a, b",
      "flag: oczekiwano boolean, otrzymano string",
      "empty: oczekiwano null, otrzymano number",
      "either: oczekiwano string albo integer, otrzymano array",
      "list: co najmniej 1 elem.",
      "nested.key: wymagane",
      "nested.other: nieznane pole",
    ])
      expect(text).toContain(part);
    expect(issuesText(validateInput(schema, { name: "abcde", count: 0, list: ["a", "b", 3], empty: "x" }))).toBe(
      "name: najwyżej 4 zn.; count: najmniej 1; empty: oczekiwano null, otrzymano string; list: najwyżej 2 elem.; list[2]: oczekiwano string, otrzymano number",
    );
    expect(validateInput(schema, null)).toEqual([{ path: "", message: "wejście musi być obiektem" }]);
    expect(validateInput(schema, {})).toEqual([{ path: "name", message: "wymagane" }]);
  });

  test("błędy mają postać jednowierszową", () => {
    expect(errorText(new ToolError("kod", "Opis."))).toBe("ERR kod: Opis.");
    expect(errorText("napis")).toBe("ERR internal: napis");
  });
});

describe("narzędzie z poleceniami", () => {
  test("schemat zbiorczy zawiera parametr wyboru, parametry wspólne i parametry poleceń", () => {
    const properties = sampleTool.inputSchema.properties;
    expect(Object.keys(properties)).toEqual(["action", "note", "text", "repeat", "argv", "timeout_s", "plain"]);
    expect(properties["action"]?.enum).toEqual(["echo", "run", "hold", "fail"]);
    expect(properties["action"]?.description).toStartWith("Polecenie: echo (zwraca tekst); run (uruchamia proces potomny);");
    expect(sampleTool.inputSchema.required).toEqual(["action"]);
    expect(sampleTool.commands?.entries["echo"]?.sideEffects).toBe("read");
    expect(sampleTool.commands?.entries["run"]?.sideEffects).toBe("exec");
  });

  test("walidacja dotyczy wybranego polecenia", () => {
    expect(validateCall(sampleTool, { action: "echo", text: "a", max_chars: 5 }, 1000).command).toBe("echo");
    expect(() => validateCall(sampleTool, { action: "run", text: "a" }, 1000)).toThrow("argv: wymagane; text: nieznane pole");
    expect(() => validateCall(sampleTool, { action: "echo", text: "a", max_chars: -1 }, 1000)).toThrow("max_chars: najmniej 0");
    expect(validateCall(sampleReader, { file_path: "/x" }, 1000).command).toBeNull();
  });

  test("polecenie domyślne i własna nazwa parametru wyboru", async () => {
    const defined = defineCommandTool({
      name: "TaskSample",
      title: "Wzorzec",
      description: "Opis.",
      sideEffects: "read",
      parameter: "mode",
      defaultCommand: "list",
      keep: "tail",
      commands: { list: { description: "wykaz", run: async () => ({ text: "lista" }) }, get: { description: "odczyt", run: async () => ({ text: "jeden" }) } },
    });
    expect(defined.inputSchema.required).toEqual([]);
    expect(defined.inputSchema.properties["mode"]?.description).toEndWith("Domyślnie list.");
    expect(selectedCommand(defined, {})).toBe("list");
    expect(selectedCommand(defined, { mode: "get" })).toBe("get");
    expect(defined).toMatchObject({ title: "Wzorzec", keep: "tail" });
    const context = { call: { id: "work-1", tool: "TaskSample", command: "get" } } as never;
    expect((await defined.run({}, context)).text).toBe("jeden");
    expect(defined.run({}, { call: { command: null } } as never)).rejects.toThrow("nieznane polecenie");
  });

  test("definicja niespójna jest odrzucana", () => {
    const run = async (): Promise<{ text: string }> => ({ text: "" });
    const base = { name: "TaskSample", description: "Opis.", sideEffects: "read" as const };
    expect(() => defineCommandTool({ ...base, commands: {} })).toThrow("brak poleceń");
    expect(() => defineCommandTool({ ...base, defaultCommand: "x", commands: { a: { description: "a", run } } })).toThrow("polecenie domyślne x nie istnieje");
    const clash = { a: { description: "a", properties: { id: { type: "string" as const } }, run }, b: { description: "b", properties: { id: { type: "integer" as const } }, run } };
    expect(() => defineCommandTool({ ...base, commands: clash })).toThrow("parametr id ma różne schematy");
  });

  test("parametr limitu jest dodawany tylko wtedy, gdy narzędzie go nie deklaruje", () => {
    const own: JsonSchemaObject = { type: "object", properties: { max_chars: { type: "integer", description: "Własny." } } };
    expect(withLimit(own, 1000)).toBe(own);
    expect(withLimit(sampleReader.inputSchema, 250).properties["max_chars"]?.description).toContain("Domyślnie 250.");
  });
});

describe("kontrola nazw", () => {
  test("nazwy poprawne przechodzą", () => {
    const names = ["Read", "Work", "Delete", "Undo", "PromptQuery", "PowerShell", "SearchContent", "TaskCreate", "VmCatalog", "Programs3d", "TestRun", "EvidenceList", "CodeRename", "SessionCost", "GitStatus"];
    for (const name of names) expect(nameProblems(name)).toEqual([]);
    expect(family("SearchWeb")).toBe("Search");
    expect(family("Programs3d")).toBe("Programs");
    expect(family("Read")).toBe("");
    expect(family("Searching")).toBe("");
    for (const name of ["SubpromAssist", "SubcorAssist", "SubverAssist"]) expect(nameProblems(name)).toEqual([]);
    expect(checkNames({ "sub-assist": [], "prompt-query": [] })).toEqual([]);
  });

  test("naruszenia nazw są odrzucane", () => {
    const cases: Array<[string, string]> = [
      ["read_file", "nazwa musi pasować"],
      ["task-create", "nazwa musi pasować"],
      ["taskCreate", "nazwa musi pasować"],
      ["Task_Create", "nazwa musi pasować"],
      ["TaskDanacoList", "słowa Danaco"],
      ["TaskShellRun", "słowa Shell"],
      ["Jobs", "słowa Job"],
      ["AgentJobList", "słowa Job"],
      ["Shell", "słowa Shell"],
      ["WebSearch", "pierwszy człon spoza słownika rodzin"],
      ["Glob", "pierwszy człon spoza słownika rodzin"],
      ["Search", "sama nazwa rodziny"],
      ["Task" + "A".repeat(61), "dłuższa niż 64"],
    ];
    for (const [name, expected] of cases) expect(nameProblems(name).join("\n")).toContain(expected);
  });

  test("parametry, opisy i polecenia podlegają kontroli", () => {
    const properties = {
      filePath: { type: "string" as const, description: "Ścieżka." },
      taskId: { type: "string" as const, description: "Wyjątek zgodny z narzędziami wbudowanymi." },
      "-A": { type: "integer" as const, description: "Wyjątek." },
      job_id: { type: "string" as const, description: "Identyfikator." },
      plain: { type: "string" as const },
      mode: { type: "string" as const, description: "Tryb jak w Shell." },
    };
    const problems = toolProblems(tool("TaskSample", { inputSchema: { type: "object", properties } })).join("\n");
    expect(problems).toContain("TaskSample.filePath: nazwa parametru musi być w snake_case");
    expect(problems).toContain("TaskSample.job_id: nazwa parametru zawiera zakazane słowo");
    expect(problems).toContain("TaskSample.plain: brak opisu");
    expect(problems).toContain("TaskSample.mode: opis zawiera zakazane słowo");
    expect(problems).not.toContain("taskId");
    expect(problems).not.toContain("-A");
    expect(toolProblems(tool("TaskSample", { description: "Uruchamia job w tle." }))).toEqual(["TaskSample: opis zawiera zakazane słowo (Shell albo Job)"]);
    expect(toolProblems(tool("TaskSample", { description: "Uruchamia PowerShell." }))).toEqual([]);
    expect(toolProblems(tool("TaskSample", { description: " " }))).toEqual(["TaskSample: brak opisu"]);
    const run = async (): Promise<{ text: string }> => ({ text: "" });
    const commands = defineCommandTool({ name: "TaskSample", description: "Opis.", sideEffects: "read", commands: { List: { description: "wykaz jobs", run } } });
    expect(toolProblems(commands).join("\n")).toContain("polecenie List musi być zapisane małymi literami");
    expect(toolProblems(commands).join("\n")).toContain("TaskSample polecenie List: opis zawiera zakazane słowo");
    expect(toolProblems(sampleTool)).toEqual([]);
  });

  test("kolizje między programami i nazwy programów", () => {
    const problems = checkNames({ files: [tool("Read")], terminal: [tool("Read"), tool("Bash")], shell: [tool("Work")] });
    expect(problems).toEqual(["program shell: nazwa spoza listy programów (core, safety, files, terminal, web, tasks, session, agents, programs, vm, cron, lsp, git, verify, prompt-query, sub-assist, media)", "Read: kolizja nazw w programach files, terminal"]);
    expect(() => requireNames({ files: [tool("Glob")] })).toThrow("Naruszenia reguł nazw narzędzi:\n- Glob: pierwszy człon");
    expect(() => requireNames({ files: [tool("Read")] })).not.toThrow();
  });

  test("rejestr odrzuca naruszenia i powtórzenia", () => {
    const registry = new ToolRegistry();
    registry.registerAll("files", [tool("Read"), tool("Write")]);
    registry.register("terminal", tool("Bash"));
    expect(() => registry.register("files", tool("Read"))).toThrow("narzędzie Read jest już zarejestrowane w programie files");
    expect(() => registry.register("files", tool("Jobs"))).toThrow("słowa Job");
    expect(() => registry.register("shell", tool("Work"))).toThrow("program shell");
    expect(registry.names()).toEqual(["Bash", "Read", "Write"]);
    expect(registry.program("Bash")).toBe("terminal");
    expect(registry.get("Brak")).toBeUndefined();
    expect(Object.keys(registry.byProgram())).toEqual(["terminal", "files"]);
    expect(registry.wire(1000)[0]).toMatchObject({ name: "Bash", description: "Opis narzędzia testowego." });
  });
});
