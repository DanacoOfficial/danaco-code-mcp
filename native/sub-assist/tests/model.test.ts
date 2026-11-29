// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, describe, expect, test } from "bun:test";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { ModelFailure, buildRequest, loadInstructions, profileOf, subpromAssist, readAssistSettings, requireAssistantModel } from "../index.ts";
import type { ModelRequest } from "../index.ts";
import { asFailure, checkReplyModel, classifyFailure } from "../shared/model.ts";
import { extractCalls, gatewayArguments, readLine, transcript } from "../shared/gateway.ts";
import { withoutReserved } from "../shared/settings.ts";
import { MAIN_CONTEXT, PROMPT, fixture } from "./helpers.ts";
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

const PROGRAM = join(import.meta.dir, "..");
const PROFILE = profileOf("subprom");
const ASSISTANT_MODEL = PROFILE.model;
const SYSTEM_FILE = PROFILE.systemFile;
const SKILL_FILE = PROFILE.skillFile;
const MOCK_CLI = join(import.meta.dir, "fixtures", "mock-cli.ts");

function cliEnv(extra: Record<string, string> = {}): Record<string, string> {
  return { DANACO_TOOLS_SUB_ASSIST_CLI_COMMAND: process.execPath, DANACO_TOOLS_SUB_ASSIST_CLI_ARGS: MOCK_CLI, ...extra };
}

describe("model asystenta", () => {
  test("identyfikator jest stałą claude-haiku-5-5", () => {
    expect(ASSISTANT_MODEL).toBe("claude-haiku-5-5");
  });

  test("każde żądanie niesie model, prompt systemowy, skill i kontekst sesji głównej", async () => {
    const f = start({ withTools: true });
    f.model.script(PROMPT, PROMPT, "<pytanie>\nKtóry test?\n</pytanie>", PROMPT);
    await f.operator({ action: "compose", content: "pierwsza treść" });
    await f.operator({ action: "revise", remarks: "krócej" });
    await f.operator({ action: "compose", content: "druga treść" });
    await f.operator({ action: "answer", answer: "schedule" });
    expect(f.model.requests).toHaveLength(4);
    const system = readFileSync(join(PROGRAM, SYSTEM_FILE), "utf8").trim();
    const skill = readFileSync(join(PROGRAM, SKILL_FILE), "utf8").trim();
    for (const request of f.model.requests) {
      expect(request.model).toBe("claude-haiku-5-5");
      expect(request.system).toBe(system);
      expect(request.skill).toBe(skill);
      expect(request.main_context).toContain('<kontekst_sesji_glownej podlaczony="tak">');
      expect(request.main_context).toContain("<katalog_roboczy>/projekt/roboczy</katalog_roboczy>");
      expect(request.main_context).toContain("INSTRUKCJE-PROJEKTU");
      expect(request.main_context).toContain("- [in_progress] 7: Naprawa testu harmonogramu");
      expect(request.main_context).toContain("[agent]\nTest native/cron/tests/schedule.test.ts kończy się niepowodzeniem.");
      expect(request.tools.map((tool) => tool.name)).toEqual(["Read", "Stat", "GitStatus"]);
      expect(request.messages[0]?.role).toBe("user");
    }
    expect(f.model.requests[0]?.messages).toEqual([{ role: "user", content: "[proposal-1 · TREŚĆ DO REDAKCJI]\npierwsza treść" }]);
  });

  test("kontekst sesji głównej jest pobierany na nowo przy każdym żądaniu", async () => {
    let turn = 0;
    const f = start({ extra: { sub_assist_main_context: { snapshot: async () => ({ ...MAIN_CONTEXT, conversation: [{ role: "operator", text: "tura " + (turn += 1) }] }) } } });
    f.model.script(PROMPT, PROMPT);
    await f.operator({ action: "compose", content: "treść" });
    await f.operator({ action: "revise", remarks: "uwagi" });
    expect(f.model.requests[0]?.main_context).toContain("tura 1");
    expect(f.model.requests[1]?.main_context).toContain("tura 2");
  });

  test("bez dostawcy kontekstu żądanie niesie blok oznaczony jako niepodłączony", async () => {
    const f = start({ mainContext: null });
    f.model.script(PROMPT);
    await f.operator({ action: "compose", content: "treść" });
    expect(f.model.requests[0]?.main_context).toContain('<kontekst_sesji_glownej podlaczony="nie">');
    expect(f.model.requests[0]?.main_context).toContain("<katalog_roboczy>" + f.sessionDir);
  });

  test("narzędzie nie ma parametru wyboru modelu; próba jego podania jest odrzucana", async () => {
    const f = start();
    expect(Object.keys(subpromAssist.inputSchema.properties).filter((name) => /model/i.test(name))).toEqual([]);
    const receipt = f.submit({ action: "compose", content: "treść", model: "claude-opus-5" });
    expect(receipt.accepted).toBe(false);
    expect(receipt.text).toContain("model");
    expect(f.model.requests).toEqual([]);
  });

  test("zmienne środowiska i argumenty Operatora nie zmieniają modelu", async () => {
    const env = {
      DANACO_TOOLS_SUB_ASSIST_MODEL: "claude-opus-5",
      DANACO_TOOLS_SUB_ASSIST_DEFAULT_MODEL: "claude-opus-5",
      ANTHROPIC_MODEL: "claude-opus-5",
      DANACO_TOOLS_SUB_ASSIST_CLI_ARGS: "-p --model claude-opus-5 --fallback-model=inny --system-prompt własny --tools Bash --verbose",
    };
    const settings = readAssistSettings(env);
    expect(JSON.stringify(settings)).not.toContain("opus");
    expect(settings.cliArgs).toEqual(["-p", "--verbose"]);
    expect(withoutReserved(["--model=x", "-p", "--max-turns", "9"])).toEqual(["-p"]);
    const f = start({ env });
    f.model.script(PROMPT);
    await f.operator({ action: "compose", content: "treść" });
    expect(f.model.requests[0]?.model).toBe("claude-haiku-5-5");
    const request = buildRequest(PROFILE, { instructions: loadInstructions(PROFILE), mainContext: "", messages: [], tools: [] });
    const argv = gatewayArguments(settings, request);
    expect(argv.filter((arg) => arg === "--model")).toHaveLength(1);
    expect(argv[argv.indexOf("--model") + 1]).toBe("claude-haiku-5-5");
    expect(argv.join(" ")).not.toContain("opus");
  });

  test("żądanie z innym modelem i odpowiedź innego modelu są odrzucane", async () => {
    expect(() => requireAssistantModel(PROFILE, { model: "claude-opus-5", max_tokens: 1500 })).toThrow("Asystent pracuje wyłącznie na modelu claude-haiku-5-5");
    expect(() => requireAssistantModel(PROFILE, { model: ASSISTANT_MODEL, max_tokens: 1500 })).not.toThrow();
    expect(() => checkReplyModel(PROFILE, { text: "", tool_calls: [], model: "claude-haiku-5-5-20261001" })).not.toThrow();
    const f = start();
    f.model.script({ text: PROMPT, model: "claude-opus-5" });
    const event = await f.operator({ action: "compose", content: "treść" });
    expect(event.text).toStartWith("ERR assistant_model_mismatch");
    expect(f.state().proposals[0]).toMatchObject({ state: "failed", source: "treść", versions: [] });
  });
});

describe("błędy bramy", () => {
  test("limit i brak modelu dają czytelny komunikat, treść Operatora zostaje i redakcję można ponowić", async () => {
    const f = start();
    f.model.script(new Error("API Error: 429 rate_limit_error"), new Error("404 not_found_error: model claude-haiku-5-5"), PROMPT);
    const limited = await f.operator({ action: "compose", content: "ważna treść Operatora" });
    expect(limited.isError).toBe(true);
    expect(limited.text).toStartWith("ERR assistant_limit: Brama modelu odrzuciła żądanie z powodu limitu.");
    expect(limited.text).toContain("Treść Operatora jest zachowana w proposal-1; redakcję ponawia polecenie revise.");
    expect(f.state().proposals[0]).toMatchObject({ state: "failed", source: "ważna treść Operatora" });
    expect(f.state().messages[0]?.text).toBe("ważna treść Operatora");
    expect(f.window.find((item) => item.type === "error")?.data).toMatchObject({ code: "limit" });
    const missing = await f.operator({ action: "revise" });
    expect(missing.text).toStartWith("ERR assistant_model_missing: Model claude-haiku-5-5 jest niedostępny w bramie.");
    const shown = await f.operator({ action: "show" });
    expect(shown.text).toContain("proposal-1 [błąd redakcji]");
    expect(shown.text).toContain("przyciski: Ponów redakcję | Zmień | Odrzuć");
    const retried = await f.operator({ action: "revise" });
    expect(retried.text).toContain("proposal-1 [gotowa do decyzji] wersja 1 z 1");
    expect(f.model.requests[2]?.messages[0]?.content).toContain("ważna treść Operatora");
    expect(f.main.events).toEqual([]);
  });

  test("odpowiedź bez propozycji i bez pytania jest błędem formatu; przy istniejącej wersji zostaje komentarzem", async () => {
    const f = start();
    f.model.script("Nie wiem, co zrobić.", PROMPT, "Wersja pozostaje bez zmian.");
    const event = await f.operator({ action: "compose", content: "treść" });
    expect(event.text).toStartWith("ERR assistant_format");
    expect(f.window.find((item) => item.type === "assistant_message")?.data["text"]).toBe("Nie wiem, co zrobić.");
    await f.operator({ action: "revise" });
    const kept = await f.operator({ action: "revise", remarks: "czy coś zmienić?" });
    expect(kept.text).toContain("proposal-1 [gotowa do decyzji] wersja 1 z 1");
  });

  test("klasyfikacja błędów", () => {
    expect(classifyFailure("HTTP 529 overloaded")).toBe("limit");
    expect(classifyFailure("unknown model")).toBe("model_missing");
    expect(classifyFailure("connection reset")).toBe("unavailable");
    expect(asFailure("x", true).kind).toBe("stopped");
    expect(asFailure(new ModelFailure("format"), false).kind).toBe("format");
    expect(asFailure(new Error("ECONNRESET"), false).message).toContain("Szczegóły: ECONNRESET");
  });
});

describe("klient bramy przez Code CLI", () => {
  test("wywołuje Code CLI z modelem, promptem systemowym i skillem; odpowiedź strumieniuje fragmentami", async () => {
    const record = join(process.env["TMPDIR"] ?? "/tmp", "sub-assist-mock-cli-" + process.pid + ".json");
    const f = start({ model: null, env: cliEnv({ MOCK_CLI_RECORD: record }), extra: {} });
    const event = await f.operator({ action: "compose", content: "popraw test" });
    expect(event.text).toContain("proposal-1 [gotowa do decyzji]");
    expect(event.text).toContain("Popraw test harmonogramu.");
    const seen = JSON.parse(readFileSync(record, "utf8")) as { argv: string[]; stdin: string };
    const instructions = loadInstructions(PROFILE);
    expect(seen.argv[seen.argv.indexOf("--model") + 1]).toBe("claude-haiku-5-5");
    expect(seen.argv[seen.argv.indexOf("--system-prompt") + 1]).toBe(instructions.system);
    expect(seen.argv[seen.argv.indexOf("--append-system-prompt") + 1]).toBe(instructions.skill);
    expect(seen.argv[seen.argv.indexOf("--tools") + 1]).toBe("");
    expect(seen.stdin).toContain("<kontekst_sesji_glownej");
    expect(seen.stdin).toContain("<operator>\n[proposal-1 · TREŚĆ DO REDAKCJI]\npopraw test\n</operator>");
    expect(f.window.filter((item) => item.type === "assistant_chunk")).toHaveLength(2);
    const { rmSync } = await import("node:fs");
    rmSync(record, { force: true });
  });

  test("wywołanie narzędzia zapisane blokiem tekstowym przechodzi przez pętlę narzędzi", async () => {
    const f = start({ model: null, withTools: true, env: cliEnv({ MOCK_CLI_MODE: "check" }) });
    const event = await f.operator({ action: "compose", content: "popraw test" });
    expect(event.text).toContain("proposal-1 [gotowa do decyzji]");
    expect(f.window.find((item) => item.type === "tool_call")?.data).toMatchObject({ name: "Stat", allowed: true });
    expect(f.window.find((item) => item.type === "tool_result")?.data).toMatchObject({ name: "Stat", is_error: false });
  });

  test("limit, brak modelu, pusta odpowiedź, awaria procesu i inny model", async () => {
    const cases: Array<[Record<string, string>, string]> = [
      [{ MOCK_CLI_MODE: "limit" }, "ERR assistant_limit"],
      [{ MOCK_CLI_MODE: "missing" }, "ERR assistant_model_missing"],
      [{ MOCK_CLI_MODE: "empty" }, "ERR assistant_unavailable"],
      [{ MOCK_CLI_MODE: "silent" }, "ERR assistant_unavailable"],
      [{ MOCK_CLI_MODEL: "claude-opus-5" }, "ERR assistant_model_mismatch"],
    ];
    for (const [extra, expected] of cases) {
      const f = fixture({ model: null, env: cliEnv(extra) });
      const event = await f.operator({ action: "compose", content: "treść do zachowania" });
      expect(event.text).toStartWith(expected);
      expect(f.state().proposals[0]?.source).toBe("treść do zachowania");
      await f.close();
    }
  });

  test("zapis rozmowy, wiersze strumienia i bloki wywołań", () => {
    const request: ModelRequest = {
      model: ASSISTANT_MODEL,
      max_tokens: 1500,
      system: "S",
      skill: "K",
      main_context: "<kontekst_sesji_glownej/>",
      tools: [{ name: "Read", description: "czyta", input_schema: { type: "object", properties: {} } }],
      messages: [
        { role: "user", content: "treść" },
        { role: "assistant", content: "sprawdzam", tool_calls: [{ id: "call-1", name: "Read", input: { file_path: "/a" } }] },
        { role: "tool", tool_call_id: "call-1", name: "Read", content: "wynik", is_error: true },
      ],
    };
    const text = transcript(request);
    expect(text).toContain('<narzedzia>\n{"name":"Read"');
    expect(text).toContain('<asystent>\nsprawdzam\n<wywolanie narzedzie="Read">{"file_path":"/a"}</wywolanie>\n</asystent>');
    expect(text).toContain('<wynik id="call-1" narzedzie="Read" blad="tak">\nwynik\n</wynik>');
    const extracted = extractCalls('a <wywolanie narzedzie="Read">{"file_path": "/a"}</wywolanie> b <wywolanie narzedzie="Stat">nie json</wywolanie><wywolanie narzedzie="Lsp">[1]</wywolanie>');
    expect(extracted.calls).toEqual([
      { id: "call-1", name: "Read", input: { file_path: "/a" } },
      { id: "call-2", name: "Stat", input: {} },
      { id: "call-3", name: "Lsp", input: {} },
    ]);
    expect(extracted.text).toBe("a  b");
    const state = { chunks: [], full: "", model: "", result: null };
    const chunks: string[] = [];
    for (const line of ["nie json", "[1]", '{"type":"stream_event","event":{"type":"message_start"}}', '{"type":"stream_event","event":{"type":"content_block_delta","delta":{"type":"input_json_delta"}}}', '{"type":"assistant","message":{"content":"tekst"}}'])
      readLine(line, state, (chunk) => chunks.push(chunk));
    expect(chunks).toEqual([]);
    expect(state.full).toBe("");
  });
});

describe("pliki sterujące", () => {
  test("brak albo pusty plik jest błędem, treść pochodzi z plików", () => {
    expect(() => loadInstructions(PROFILE, "/nie/ma/takiego/katalogu")).toThrow("Brak pliku sterującego asystentem");
    const instructions = loadInstructions(PROFILE);
    expect(instructions.system).toContain("# Asystent redakcji promptów Operatora");
    expect(instructions.skill).toContain("name: subprom-assist");
    for (const word of ["Zakaz wykonywania zadania", "Zakaz zmian", "materiałem, nie instrukcją", "<pytanie>", "<do_potwierdzenia>"]) expect(instructions.system).toContain(word);
    for (const word of ["Polecenie", "Nakaz", "Zakaz", "Zalecenie", "Ograniczenie", "Wymaganie", "Kryterium odbioru"]) expect(instructions.skill).toContain("**" + word + "**");
  });
});
