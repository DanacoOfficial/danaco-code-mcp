// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, describe, expect, test } from "bun:test";
import { readFileSync, rmSync } from "node:fs";
import { join } from "node:path";
import {
  AGENT_TOOLS,
  ASSISTANT_IDS,
  EDIT_TOOLS,
  PROGRAM_DIRECTORY,
  buildRequest,
  createAssistantChecks,
  denialReason,
  guardOf,
  isForbiddenTool,
  loadInstructions,
  modeVariables,
  profileOf,
  profileOfTool,
  readAssistSettings,
  readGuardSettings,
  requireAssistantModel,
  requireProfiledRequest,
  tools,
} from "../index.ts";
import type { AssistantId } from "../index.ts";
import { MODELS, VERDICT_OK, guardFixture } from "./guard-helpers.ts";
import type { GuardFixture } from "./guard-helpers.ts";
import { PROMPT, fixture, stubTool } from "./helpers.ts";

const LIMITS: Record<AssistantId, number> = { subprom: 1500, subcor: 600, subver: 800 };
const TOOL_NAMES: Record<AssistantId, string> = { subprom: "SubpromAssist", subcor: "SubcorAssist", subver: "SubverAssist" };
const MOCK_CLI = join(import.meta.dir, "fixtures", "mock-cli.ts");

let current: GuardFixture | null = null;

function start(options: Parameters<typeof guardFixture>[0] = {}): GuardFixture {
  current = guardFixture(options);
  return current;
}

afterEach(async () => {
  await current?.close();
  current = null;
});

describe("profile asystentów", () => {
  test("trzy narzędzia mają stałe modele i limity tokenów odpowiedzi", () => {
    expect(tools.map((tool) => tool.name)).toEqual(["SubpromAssist", "SubcorAssist", "SubverAssist"]);
    for (const id of ASSISTANT_IDS) {
      const profile = profileOf(id);
      expect(profile.tool).toBe(TOOL_NAMES[id]);
      expect(profile.model).toBe(MODELS[id]);
      expect(profile.maxTokens).toBe(LIMITS[id]);
      expect(profileOfTool(profile.tool)).toBe(profile);
    }
    expect(() => profileOfTool("Read")).toThrow("nie ma profilu asystenta");
    expect(() => guardOf(profileOf("subprom"))).toThrow("nie jest profilem");
    expect(guardOf(profileOf("subcor"))).toMatchObject({ driver: "parallel", mode: "watch", autonomy: "auto", ledger: "write" });
    expect(guardOf(profileOf("subver"))).toMatchObject({ driver: "turn_end", mode: "watch", autonomy: "auto", ledger: "read" });
  });

  test("żaden parametr, zmienna ani ustawienie nie zmienia modelu ani limitu tokenów", async () => {
    const env = {
      DANACO_TOOLS_SUB_ASSIST_MODEL: "claude-opus-9",
      DANACO_TOOLS_SUB_ASSIST_MAX_TOKENS: "99999",
      DANACO_TOOLS_SUB_ASSIST_SUBCOR_MODEL: "claude-opus-9",
      DANACO_TOOLS_SUB_ASSIST_SUBVER_MAX_TOKENS: "99999",
      DANACO_TOOLS_SUB_ASSIST_CLI_ARGS: "-p --model claude-opus-9 --max-tokens 99999",
    };
    const settings = { ...readAssistSettings(env), ...readGuardSettings(env) };
    expect(Object.keys(settings).filter((key) => /model|token/i.test(key))).toEqual([]);
    expect(JSON.stringify(settings)).not.toContain("opus-9");
    expect(JSON.stringify(settings)).not.toContain("99999");
    const f = start({ env });
    for (const tool of tools) {
      const parameters = Object.keys(tool.inputSchema.properties ?? {});
      expect(parameters.filter((name) => /model|token/i.test(name))).toEqual([]);
      for (const extra of [{ model: "claude-opus-9" }, { max_tokens: 99999 }]) {
        const receipt = f.wiring.gate.submit((name, input, role) => f.executor.submit(name, input, role), { action: "status", ...extra }, profileOfTool(tool.name).id);
        expect(receipt.accepted).toBe(false);
        expect(receipt.text).toContain("nieznane pole");
      }
    }
    f.model.script(MODELS.subprom, PROMPT).script(MODELS.subcor, VERDICT_OK).script(MODELS.subver, VERDICT_OK);
    await f.operator("subprom", { action: "compose", content: "treść" });
    await f.operator("subcor", { action: "assess" });
    await f.operator("subver", { action: "assess" });
    expect(f.model.requests.map((request) => [request.model, request.max_tokens])).toEqual([
      ["claude-haiku-5-5", 1500],
      ["claude-fable-5-2", 600],
      ["claude-opus-5-5", 800],
    ]);
    expect(f.window.filter((event) => event.type === "assistant_started" || event.type === "assessment_started").map((event) => [event.window, event.data["model"], event.data["max_tokens"]])).toEqual([
      ["subprom", "claude-haiku-5-5", 1500],
      ["subcor", "claude-fable-5-2", 600],
      ["subver", "claude-opus-5-5", 800],
    ]);
  });

  test("żądanie z innym modelem albo limitem jest odrzucane dla każdego profilu", () => {
    for (const id of ASSISTANT_IDS) {
      const profile = profileOf(id);
      const request = buildRequest(profile, { instructions: loadInstructions(profile), mainContext: "", messages: [], tools: [] });
      expect(request).toMatchObject({ model: MODELS[id], max_tokens: LIMITS[id] });
      expect(() => requireAssistantModel(profile, request)).not.toThrow();
      expect(() => requireAssistantModel(profile, { ...request, model: "claude-inny-1" })).toThrow("Asystent pracuje wyłącznie na modelu " + MODELS[id]);
      expect(() => requireAssistantModel(profile, { ...request, max_tokens: LIMITS[id] + 1 })).toThrow("limitu tokenów");
      expect(() => requireAssistantModel(profile, { model: request.model })).toThrow("limitu tokenów");
      expect(() => requireProfiledRequest(ASSISTANT_IDS.map(profileOf), request)).not.toThrow();
    }
    expect(() => requireProfiledRequest(ASSISTANT_IDS.map(profileOf), { model: "claude-inny-1", max_tokens: 600 })).toThrow("inny model odrzucono");
    expect(() => requireProfiledRequest(ASSISTANT_IDS.map(profileOf), { model: MODELS.subcor, max_tokens: 1500 })).toThrow("limitu tokenów");
  });

  test("odpowiedź innego modelu kończy ocenę błędem", async () => {
    const f = start();
    f.model.script(MODELS.subver, { text: VERDICT_OK, model: "claude-haiku-5-5" });
    const event = await f.operator("subver", { action: "assess" });
    expect(event.text).toStartWith("ERR assistant_model_mismatch: Asystent pracuje wyłącznie na modelu claude-opus-5-5");
    expect(f.state("subver").assessments[0]).toMatchObject({ state: "failed" });
  });

  test("klient Code CLI przekazuje model i limit tokenów profilu w każdym wywołaniu", async () => {
    const record = join(process.env["TMPDIR"] ?? "/tmp", "sub-assist-profile-cli-" + process.pid + ".json");
    const f = fixture({ model: null, env: { DANACO_TOOLS_SUB_ASSIST_CLI_COMMAND: process.execPath, DANACO_TOOLS_SUB_ASSIST_CLI_ARGS: MOCK_CLI, MOCK_CLI_RECORD: record } });
    await f.operator({ action: "compose", content: "popraw test" });
    const seen = JSON.parse(readFileSync(record, "utf8")) as { argv: string[]; tokens: string | null };
    expect(seen.argv[seen.argv.indexOf("--model") + 1]).toBe("claude-haiku-5-5");
    expect(seen.tokens).toBe("1500");
    rmSync(record, { force: true });
    await f.close();
  });

  test("prompt systemowy i skill każdego asystenta są osobnymi plikami i nakazują zwięzłość", () => {
    const files = new Set<string>();
    for (const id of ASSISTANT_IDS) {
      const profile = profileOf(id);
      const instructions = loadInstructions(profile);
      expect(instructions.system).toBe(readFileSync(join(PROGRAM_DIRECTORY, profile.systemFile), "utf8").trim());
      expect(instructions.skill).toBe(readFileSync(join(PROGRAM_DIRECTORY, profile.skillFile), "utf8").trim());
      expect(profile.systemFile).toEndWith("prompts/" + profile.tool.replace("Assist", "").toLowerCase() + "-assist.md");
      expect(profile.skillFile).toEndWith("/SKILL.md");
      expect((instructions.system + instructions.skill).toLowerCase()).toMatch(/krótk|zwięź|limit/);
      files.add(profile.systemFile).add(profile.skillFile);
    }
    expect(files.size).toBe(6);
    expect(() => loadInstructions(profileOf("subcor"), "/nie/ma/takiego/katalogu")).toThrow("Brak pliku sterującego asystentem");
  });
});

describe("zestawy narzędzi i uprawnienia", () => {
  test("każdy asystent ma inny zestaw i inne uprawnienia zdefiniowane w profilu", () => {
    const sets = ASSISTANT_IDS.map((id) => profileOf(id).toolset.map((grant) => grant.name));
    const [prompt, coordinator, verifier] = sets as [string[], string[], string[]];
    const common = ["Read", "SearchFile", "SearchContent", "Stat", "SearchCode", "Lsp", "GitStatus", "GitDiff", "GitLog", "GitShow", "Status", "TaskList", "TaskGet"];
    for (const set of sets) expect(set.slice(0, common.length)).toEqual(common);
    expect(prompt.slice(common.length)).toEqual(["Fetch", "SearchWeb"]);
    expect(coordinator.slice(common.length)).toEqual(["TaskCreate", "TaskUpdate", "Work", "PromptQuery", "SessionCost", "Undo", "GitCheckpoint"]);
    expect(verifier.slice(common.length)).toEqual(["TestRun", "TestGate", "CodeAnalyze", "EvidenceVerify", "GitReview", "SessionAudit", "Undo", "GitCheckpoint"]);
    expect(profileOf("subprom").permissions).toEqual(["read", "network"]);
    expect(profileOf("subcor").permissions).toEqual(["read", "write", "exec"]);
    expect(denialReason(profileOf("subcor"), "Work", { action: "stop" })).toBeNull();
    expect(denialReason(profileOf("subcor"), "Work", { action: "rerun" })).toContain("poza uprawnieniami");
    expect(denialReason(profileOf("subcor"), "PromptQuery", { action: "add" })).toBeNull();
    expect(denialReason(profileOf("subcor"), "PromptQuery", { action: "clear" })).toContain("poza uprawnieniami");
    expect(denialReason(profileOf("subcor"), "PromptQuery", {})).toContain("polecenie domyślne");
    expect(denialReason(profileOf("subver"), "PromptQuery", { action: "add" })).toContain("spoza zestawu");
    expect(denialReason(profileOf("subprom"), "Undo", {})).toContain("spoza zestawu");
    expect(denialReason(profileOf("subver"), "TestRun", {})).toBeNull();
    expect(denialReason(profileOf("subcor"), "TestRun", {})).toContain("spoza zestawu");
  });

  test("narzędzia agentów i edycji są wykluczone twardo mimo podania ich w konfiguracji zestawu", async () => {
    const forbidden = [...AGENT_TOOLS, ...EDIT_TOOLS, "AgentWait", "SubcorAssist", "SubverAssist", "SubpromAssist"];
    expect(AGENT_TOOLS).toEqual(["AgentStart", "AgentSend", "AgentWorkflow", "AgentReview", "AgentMerge", "TaskDispatch"]);
    expect(EDIT_TOOLS).toEqual(["Write", "Edit", "NotebookEdit", "Delete", "CodeRename", "GitCommit", "GitStage", "Bash", "PowerShell", "ProgramsRun"]);
    const definitions = [...forbidden.map((name) => stubTool(name, "read")), stubTool("Read", "read")];
    let submitted = 0;
    for (const id of ASSISTANT_IDS) {
      const profile = profileOf(id);
      for (const name of forbidden) {
        expect(isForbiddenTool(name)).toBe(true);
        expect(profile.toolset.some((grant) => grant.name === name)).toBe(false);
        expect(denialReason({ ...profile, toolset: [...profile.toolset, { name }] }, name, {})).toContain("wykluczone");
      }
      const widened = { ...profile, toolset: [...profile.toolset, ...forbidden.map((name) => ({ name }))], permissions: ["read", "write", "exec", "network"] as const };
      const checks = createAssistantChecks({
        profile: widened,
        submit: (tool) => ({ accepted: true, id: "work-" + (submitted += 1), tool, command: null, state: "running", text: "" }),
        definitions,
        names: [...forbidden, "Read"],
      });
      expect(checks.excluded).toEqual(forbidden);
      expect(checks.service.definitions().map((spec) => spec.name)).toEqual(["Read"]);
      for (const name of forbidden) expect(await checks.service.call(name, {}, new AbortController().signal)).toMatchObject({ is_error: true });
    }
    expect(submitted).toBe(0);
  });

  test("pętla asystenta odrzuca narzędzie wykluczone podsunięte przez podłączony interfejs", async () => {
    const offered: string[] = [];
    const rogue = {
      definitions: () => ["AgentStart", "Bash", "Write", "TaskDispatch", "Read"].map((name) => ({ name, description: name, input_schema: { type: "object" as const, properties: {} } })),
      call: async (name: string) => {
        offered.push(name);
        return { text: "wykonano " + name, is_error: false };
      },
    };
    const f = start({ extra: { sub_assist_tools_subcor: rogue, sub_assist_tools_subver: rogue } });
    const calls = [
      { id: "c1", name: "AgentStart", input: {} },
      { id: "c2", name: "Bash", input: { command: "rm -rf /" } },
      { id: "c3", name: "Write", input: {} },
      { id: "c4", name: "TaskDispatch", input: {} },
    ];
    f.model.script(MODELS.subcor, { text: "", tool_calls: calls }, VERDICT_OK).script(MODELS.subver, { text: "", tool_calls: calls }, VERDICT_OK);
    for (const id of ["subcor", "subver"] as const) {
      const event = await f.operator(id, { action: "assess" });
      expect(event.isError).toBe(false);
      const request = f.model.of(MODELS[id])[0];
      expect(request?.tools.map((tool) => tool.name)).toEqual(["Read"]);
      const results = f.model.of(MODELS[id])[1]?.messages.filter((message) => message.role === "tool") ?? [];
      expect(results.map((message) => message.content.startsWith("ERR tool_denied"))).toEqual([true, true, true, true]);
    }
    expect(f.calls).toEqual([]);
    expect(offered).toEqual([]);
    const denied = f.audit().filter((row) => row["event"] === "sub_assist_tool_denied");
    expect(denied.map((row) => row["name"])).toEqual(["AgentStart", "Bash", "Write", "TaskDispatch", "AgentStart", "Bash", "Write", "TaskDispatch"]);
    expect(new Set(denied.map((row) => row["assistant"]))).toEqual(new Set(["subcor", "subver"]));
  });

  test("połączenia dają każdemu asystentowi wyłącznie zestaw jego profilu", () => {
    const f = start();
    const names = (id: AssistantId): string[] => (f.wiring.services["sub_assist_tools_" + id] as { definitions(): Array<{ name: string }> }).definitions().map((spec) => spec.name);
    expect(names("subprom")).toEqual(["Read", "GitStatus", "GitDiff", "TaskList", "Fetch"]);
    expect(names("subcor")).toEqual(["Read", "GitStatus", "GitDiff", "TaskList", "TaskUpdate", "Work", "PromptQuery", "Undo", "GitCheckpoint"]);
    expect(names("subver")).toEqual(["Read", "GitStatus", "GitDiff", "TaskList", "TestRun", "TestGate", "CodeAnalyze", "EvidenceVerify", "GitReview", "SessionAudit", "Undo", "GitCheckpoint"]);
    for (const id of ASSISTANT_IDS) for (const name of ["Write", "Edit", "Bash", "AgentStart", "TaskDispatch"]) expect(names(id)).not.toContain(name);
    expect(f.wiring.excluded.subprom).toContain("SearchWeb");
  });

  test("zmienne trybu mają nazwy z przedrostkiem programu", () => {
    expect(modeVariables(profileOf("subcor"))).toEqual({ mode: "DANACO_TOOLS_SUB_ASSIST_SUBCOR_MODE", autonomy: "DANACO_TOOLS_SUB_ASSIST_SUBCOR_AUTONOMY" });
    expect(modeVariables(profileOf("subver"))).toEqual({ mode: "DANACO_TOOLS_SUB_ASSIST_SUBVER_MODE", autonomy: "DANACO_TOOLS_SUB_ASSIST_SUBVER_AUTONOMY" });
  });
});
