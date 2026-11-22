// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, describe, expect, test } from "bun:test";
import { createAssistantChecks, profileOf } from "../index.ts";
import type { ProposalView, ToolCall } from "../index.ts";
import { PROMPT, fixture, stubTool } from "./helpers.ts";
import type { Fixture } from "./helpers.ts";

let current: Fixture | null = null;

function start(options: Parameters<typeof fixture>[0] = {}): Fixture {
  current = fixture(options);
  return current;
}

afterEach(async () => {
  await current?.close();
  current = null;
});

function call(name: string, input: Record<string, unknown> = {}, id = "c1"): ToolCall {
  return { id, name, input };
}

const QUESTIONS = "Potrzebuję doprecyzowania.\n<pytanie>\nKtóry test poprawić („ten test”)?\n- `schedule.test.ts`\n- `create.test.ts`\n</pytanie>\n<pytanie>\nNa której gałęzi?\n</pytanie>";

describe("pytania push", () => {
  test("asystent pyta z własnej inicjatywy; odpowiedzi wznawiają redakcję bez blokowania", async () => {
    const f = start();
    f.model.script(QUESTIONS, PROMPT);
    const asked = await f.operator({ action: "compose", content: "popraw ten test" });
    expect(asked.isError).toBe(false);
    expect(asked.text).toContain("proposal-1 [czeka na Operatora]");
    expect(asked.text).toContain("question-1: Który test poprawić („ten test”)?\n  1) `schedule.test.ts`\n  2) `create.test.ts`");
    expect(asked.text).toContain("question-2: Na której gałęzi?");
    expect(f.state().proposals[0]?.versions).toEqual([]);
    const pushed = f.window.filter((item) => item.type === "question");
    expect(pushed.map((item) => item.data)).toEqual([
      { question_id: "question-1", text: "Który test poprawić („ten test”)?", options: ["`schedule.test.ts`", "`create.test.ts`"] },
      { question_id: "question-2", text: "Na której gałęzi?", options: [] },
    ]);
    expect(pushed.every((item) => item.subject_id === "proposal-1")).toBe(true);
    expect(f.window.find((item) => item.type === "assistant_message")?.data["text"]).toBe("Potrzebuję doprecyzowania.");
    expect(f.executor.works().filter((work) => work.state === "running" || work.state === "queued")).toEqual([]);
    const status = await f.operator({ action: "status" });
    expect(status.text).toContain("czeka na Operatora 1");
    expect(status.text).toContain("pytania bez odpowiedzi:");
    expect((status.data as { view: { waiting_operator: boolean } }).view.waiting_operator).toBe(true);
    const view = (asked.data as { proposal: ProposalView }).proposal;
    expect(view.actions.map((action) => action.id)).toEqual(["answer", "answer", "edit", "reject"]);

    expect((await f.operator({ action: "approve", target: "main" })).text).toStartWith("ERR not_ready");
    expect((await f.operator({ action: "revise", remarks: "x" })).text).toStartWith("ERR invalid_state");
    expect((await f.operator({ action: "answer", answer: "schedule" })).text).toStartWith("ERR invalid_argument: Pytań bez odpowiedzi jest 2");

    const first = await f.operator({ action: "answer", question_id: "question-1", answer: "`schedule.test.ts`" });
    expect(first.text).toContain("proposal-1 [czeka na Operatora]");
    expect(first.text).not.toContain("question-1");
    expect(f.model.requests).toHaveLength(1);
    const second = await f.operator({ action: "answer", answer: "main" });
    expect(second.text).toContain("proposal-1 [gotowa do decyzji] wersja 1 z 1");
    expect(f.model.requests).toHaveLength(2);
    const resumed = f.model.requests[1]?.messages.at(-1)?.content ?? "";
    expect(resumed).toContain("[proposal-1 · ODPOWIEDŹ NA PYTANIE]\n<pytanie>\nKtóry test poprawić („ten test”)?\n</pytanie>\n<odpowiedz>\n`schedule.test.ts`\n</odpowiedz>");
    expect(resumed).toContain("<odpowiedz>\nmain\n</odpowiedz>");
    expect(f.window.filter((item) => item.type === "question_answered").map((item) => item.data["remaining"])).toEqual([1, 0]);
    expect((await f.operator({ action: "answer", question_id: "question-1", answer: "x" })).text).toStartWith("ERR invalid_state");
    expect((await f.operator({ action: "answer", question_id: "question-9", answer: "x" })).text).toStartWith("ERR not_found");
    expect((await f.operator({ action: "answer", question_id: "question-1", answer: "  " })).text).toStartWith("ERR invalid_argument");
  });

  test("pytanie ma pierwszeństwo przed propozycją w tej samej odpowiedzi", async () => {
    const f = start();
    f.model.script(PROMPT + "\n<pytanie>\nCzy na pewno?\n</pytanie>");
    const event = await f.operator({ action: "compose", content: "treść" });
    expect(event.text).toContain("[czeka na Operatora]");
    expect(f.state().proposals[0]?.versions).toEqual([]);
  });

  test("Zmień i Odrzuć zamykają pytania bez odpowiedzi", async () => {
    const f = start();
    f.model.script(QUESTIONS, QUESTIONS);
    await f.operator({ action: "compose", content: "pierwsza" });
    const edited = await f.operator({ action: "edit", content: "Popraw test `schedule.test.ts`." });
    expect(edited.text).toContain("proposal-1 [gotowa do decyzji] wersja 1 z 1 (Operator)");
    expect(f.state().questions.every((question) => question.answer !== null)).toBe(true);
    await f.operator({ action: "compose", content: "druga" });
    const rejected = await f.operator({ action: "reject", proposal_id: "proposal-2" });
    expect(rejected.text).toContain("proposal-2 [odrzucona]");
    expect(f.state().questions.filter((question) => question.answer === null)).toEqual([]);
  });
});

describe("pętla narzędzi asystenta", () => {
  test("model zgłasza sprawdzenie, wykonawca rdzenia je wykonuje, wynik wraca do modelu", async () => {
    const f = start({ withTools: true });
    f.model.script({ text: "Sprawdzam ścieżkę.", tool_calls: [call("Stat", { file_path: "/a/b.ts" }), call("Read", { file_path: "/długi" }, "c2")] }, PROMPT);
    const event = await f.operator({ action: "compose", content: "popraw plik b" });
    expect(event.text).toContain("proposal-1 [gotowa do decyzji]");
    expect(f.model.requests).toHaveLength(2);
    const second = f.model.requests[1]?.messages ?? [];
    expect(second[1]).toEqual({ role: "assistant", content: "Sprawdzam ścieżkę.", tool_calls: [call("Stat", { file_path: "/a/b.ts" }), call("Read", { file_path: "/długi" }, "c2")] });
    expect(second[2]).toEqual({ role: "tool", tool_call_id: "c1", name: "Stat", content: "Stat: /a/b.ts", is_error: false });
    expect(second[3]).toMatchObject({ role: "tool", tool_call_id: "c2", name: "Read", is_error: false });
    expect(f.tools?.executor.works().map((work) => work.tool)).toEqual(["Stat", "Read"]);
    expect(f.tools?.leaked).toEqual([]);
    const calls = f.window.filter((item) => item.type === "tool_call");
    expect(calls.map((item) => item.data)).toMatchObject([
      { call_id: "c1", name: "Stat", input: '{"file_path":"/a/b.ts"}', allowed: true },
      { call_id: "c2", name: "Read", allowed: true },
    ]);
    const results = f.window.filter((item) => item.type === "tool_result");
    expect(results[0]?.data).toMatchObject({ call_id: "c1", name: "Stat", is_error: false, denied: false, preview: "Stat: /a/b.ts" });
    const audited = f.audit().filter((row) => row["event"] === "sub_assist_tool");
    expect(audited).toHaveLength(2);
    expect(audited[0]).toMatchObject({ tool: "SubpromAssist", name: "Stat", call: "c1", assistant: "subprom", subject: "proposal-1", input_keys: ["file_path"] });
    expect(JSON.stringify(audited)).not.toContain("/a/b.ts");
  });

  test("wynik sprawdzenia jest przycinany do limitu przed przekazaniem modelowi", async () => {
    const f = start({ withTools: true, env: { DANACO_TOOLS_SUB_ASSIST_TOOL_RESULT_CHARS: "50" } });
    f.model.script({ text: "", tool_calls: [call("Read", { file_path: "/długi" })] }, PROMPT);
    await f.operator({ action: "compose", content: "treść" });
    const result = f.model.requests[1]?.messages.at(-1);
    expect(result?.content).toContain("[…pominięto");
    expect(result?.content.length).toBeLessThan(120);
  });

  test("narzędzie spoza zestawu dostaje odmowę i nie jest wykonywane", async () => {
    const f = start({ withTools: true });
    f.model.script({ text: "", tool_calls: [call("Write", { file_path: "/a" }), call("Bash", { command: "rm -rf /" }, "c2")] }, PROMPT);
    const event = await f.operator({ action: "compose", content: "usuń katalog i zapisz plik" });
    expect(event.text).toContain("proposal-1 [gotowa do decyzji]");
    expect(f.tools?.executor.works()).toEqual([]);
    const tool = f.model.requests[1]?.messages[2];
    expect(tool).toMatchObject({ role: "tool", name: "Write", is_error: true });
    expect(tool?.content).toStartWith("ERR tool_denied: narzędzie Write jest wykluczone dla asystentów");
    expect(f.window.filter((item) => item.type === "tool_result").map((item) => item.data["denied"])).toEqual([true, true]);
    expect(f.audit().filter((row) => row["event"] === "sub_assist_tool_denied").map((row) => row["name"])).toEqual(["Write", "Bash"]);
    expect(f.audit().filter((row) => row["event"] === "sub_assist_tool")).toEqual([]);
  });

  test("bez podłączonych narzędzi każde wywołanie jest odmową, a żądanie nie niesie definicji", async () => {
    const f = start();
    f.model.script({ text: "", tool_calls: [call("Read", { file_path: "/a" })] }, PROMPT);
    await f.operator({ action: "compose", content: "treść" });
    expect(f.model.requests[0]?.tools).toEqual([]);
    expect(f.model.requests[1]?.messages.at(-1)).toMatchObject({ role: "tool", is_error: true });
  });

  test("wyjątek narzędzia sprawdzającego wraca do modelu jako błąd", async () => {
    const f = start({
      extra: {
        sub_assist_tools_subprom: {
          definitions: () => [{ name: "Stat", description: "metadane", input_schema: { type: "object", properties: {} } }],
          call: () => Promise.reject(new Error("awaria narzędzia")),
        },
      },
    });
    f.model.script({ text: "", tool_calls: [call("Stat")] }, PROMPT);
    await f.operator({ action: "compose", content: "treść" });
    expect(f.model.requests[1]?.messages.at(-1)).toMatchObject({ role: "tool", content: "ERR internal: awaria narzędzia", is_error: true });
  });

  test("limit rund sprawdzeń kończy turę błędem, treść zostaje", async () => {
    const f = start({ withTools: true, env: { DANACO_TOOLS_SUB_ASSIST_TOOL_ROUNDS: "1" } });
    const looping = { text: "", tool_calls: [call("Stat", { file_path: "/a" })] };
    f.model.script(looping, looping, looping, { text: PROMPT, tool_calls: [call("Stat")] });
    const event = await f.operator({ action: "compose", content: "treść" });
    expect(event.text).toStartWith("ERR assistant_tool_rounds");
    expect(f.model.requests).toHaveLength(2);
    expect(f.state().proposals[0]).toMatchObject({ state: "failed", source: "treść" });
    const retried = await f.operator({ action: "revise" });
    expect(retried.text).toContain("[gotowa do decyzji]");
  });

  test("zestaw domyślny jest jedną listą; integrator przekazuje ją z rejestru bez narzędzi zmieniających", async () => {
    expect(profileOf("subprom").toolset.map((grant) => grant.name)).toEqual(["Read", "SearchFile", "SearchContent", "Stat", "SearchCode", "Lsp", "GitStatus", "GitDiff", "GitLog", "GitShow", "Status", "TaskList", "TaskGet", "Fetch", "SearchWeb"]);
    const f = start({ withTools: true });
    expect(f.tools?.checks.service.definitions().map((tool) => tool.name)).toEqual(["Read", "Stat", "GitStatus"]);
    expect(f.tools?.checks.excluded).toContain("SearchWeb");
    const forced = createAssistantChecks({ profile: profileOf("subprom"), submit: () => ({ accepted: false, id: null, tool: "Write", command: null, state: "rejected", text: "ERR invalid_argument: odrzucono" }), definitions: [stubTool("Write", "write"), stubTool("Read", "read")], names: ["Write", "Read"] });
    expect(forced.excluded).toEqual(["Write"]);
    const signal = new AbortController().signal;
    expect(await forced.service.call("Write", {}, signal)).toMatchObject({ is_error: true });
    expect(await forced.service.call("Read", {}, signal)).toEqual({ text: "ERR invalid_argument: odrzucono", is_error: true });
    expect(forced.deliver({ type: "timer", id: "work-1", tool: "Read", command: null, at: 0, text: "", elapsedMs: 0, intervalMs: 0 })).toBe(false);
  });

  test("zatrzymanie w trakcie sprawdzenia zwraca wynik zatrzymania", async () => {
    const checks = createAssistantChecks({ profile: profileOf("subprom"), submit: (tool) => ({ accepted: true, id: "work-5", tool, command: null, state: "running", text: "work-5" }), definitions: [stubTool("Read", "read")], names: ["Read"] });
    const controller = new AbortController();
    const outcome = checks.service.call("Read", {}, controller.signal);
    expect(checks.deliver({ type: "status", id: "work-5", tool: "Read", command: null, at: 0, text: "", state: "running", elapsedMs: 0, note: "" })).toBe(true);
    controller.abort();
    expect(await outcome).toEqual({ text: "ERR stopped: sprawdzenie zatrzymano.", is_error: true });
    expect(await checks.service.call("Read", {}, controller.signal)).toMatchObject({ is_error: true });
  });
});
