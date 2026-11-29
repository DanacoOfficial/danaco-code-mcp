// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, describe, expect, test } from "bun:test";
import { existsSync, readdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { isChangingEvent, isReadEvent } from "../index.ts";
import type { GuardView, ModelReply, WindowAction } from "../index.ts";
import { temporarySession } from "../../core/testing.ts";
import { MODELS, VERDICT_OK, deferred, guardFixture, jsonLines, tick, verdict } from "./guard-helpers.ts";
import type { GuardFixture } from "./guard-helpers.ts";
import { PROMPT, plantState, queueStub } from "./helpers.ts";

let current: GuardFixture | null = null;

function start(options: Parameters<typeof guardFixture>[0] = {}): GuardFixture {
  current = guardFixture(options);
  return current;
}

afterEach(async () => {
  await current?.close();
  current = null;
});

const SUBCOR_OFF = { DANACO_TOOLS_SUB_ASSIST_SUBCOR_MODE: "on_demand" };
const SUBVER_OFF = { DANACO_TOOLS_SUB_ASSIST_SUBVER_MODE: "on_demand" };
const SCOPE_RULE = { type: "write_scope", allow: ["/repo/native/sub-assist"] };

/** Czeka na spełnienie warunku przez kolejne obroty pętli zdarzeń. */
async function until(condition: () => boolean): Promise<void> {
  for (let round = 0; round < 2000 && !condition(); round += 1) await tick();
  expect(condition()).toBe(true);
}

function brief(f: GuardFixture, model: string, index: number): string {
  return String(f.model.of(model)[index]?.messages.at(-1)?.content ?? "");
}

function repeat(text: string, count: number): string[] {
  return Array.from({ length: count }, () => text);
}

describe("sterownik równoległy z turą (koordynator)", () => {
  test("nie opóźnia zdarzeń agenta głównego i nie gubi zdarzeń zmieniających", async () => {
    const f = start({ env: { ...SUBVER_OFF, DANACO_TOOLS_SUB_ASSIST_GUARD_QUEUE_EVENTS: "10" } });
    const gate = deferred<Partial<ModelReply>>();
    f.model.script(MODELS.subcor, () => gate.promise, VERDICT_OK);
    f.sim.startTurn("Zbuduj moduł.");
    await until(() => f.model.of(MODELS.subcor).length === 1);
    for (let index = 0; index < 20; index += 1) {
      const reading = f.sim.toolCall("Read", { target: "plik-" + index }, { side_effects: "read" });
      f.sim.toolResult(reading, "treść " + index);
      const editing = f.sim.toolCall("Edit", { target: "plik-" + index }, { side_effects: "write", paths: ["/repo/native/sub-assist/plik-" + index + ".ts"] });
      f.sim.toolResult(editing, "zapisano");
    }
    expect(f.sim.events).toHaveLength(82);
    expect(f.sim.running).toBe(true);
    expect(f.sim.controls).toEqual([]);
    await tick();
    expect(f.model.of(MODELS.subcor)).toHaveLength(1);
    expect(f.wiring.guardians.subcor?.port.status()).toEqual({ busy: true, pending: 40 });
    gate.resolve({ text: VERDICT_OK });
    await f.idle();
    expect(f.model.of(MODELS.subcor)).toHaveLength(2);
    expect(brief(f, MODELS.subcor, 0)).toContain("#2 t1 operator_message\nZbuduj moduł.");
    const second = brief(f, MODELS.subcor, 1);
    const changing = f.sim.events.filter((event) => event.seq > 2 && isChangingEvent(event));
    expect(changing).toHaveLength(40);
    for (const event of changing) expect(second).toContain("#" + event.seq + " t1 " + event.kind + " Edit [write]");
    expect(second).toContain("[streszczono 40 zdarzeń odczytu #3–#80: Read×40]");
    expect(f.sim.events.filter(isReadEvent)).toHaveLength(40);
    expect(f.state("subcor").assessments.map((item) => [item.origin, item.events, item.summarized, item.status])).toEqual([
      ["driver", 2, 0, "ok"],
      ["driver", 40, 40, "ok"],
    ]);
    expect(f.model.of(MODELS.subver)).toEqual([]);
    expect(f.leaked).toEqual([]);
  });

  test("reguła rejestru wywołuje interwencję natychmiast na zdarzeniu, bez modelu", async () => {
    const f = start({ env: SUBVER_OFF });
    const added = await f.operator("subcor", { action: "ledger_add", kind: "scope", content: "Zmiany wyłącznie w /repo/native/sub-assist.", rule: SCOPE_RULE });
    expect(added.text).toBe("agreement-1 scope: Zmiany wyłącznie w /repo/native/sub-assist. [reguła: zapis wyłącznie w /repo/native/sub-assist]");
    f.model.script(MODELS.subcor, ...repeat(VERDICT_OK, 4));
    const requestsBefore = f.model.requests.length;
    f.sim.startTurn("Popraw sub-assist.");
    const allowed = f.sim.toolCall("Edit", { target: "a" }, { side_effects: "write", paths: ["/repo/native/sub-assist/a.ts"] });
    expect(f.sim.controls).toEqual([]);
    f.sim.toolResult(allowed, "zapisano");
    const bad = f.sim.toolCall("Edit", { target: "b" }, { side_effects: "write", paths: ["/repo/native/core/naming.ts"] });
    expect(f.sim.of("stop_turn")).toHaveLength(1);
    expect(f.sim.of("stop_turn")[0]).toMatchObject({ after_seq: bad.seq, during_turn: 1, meta: { window: "subcor", agreement_id: "agreement-1" } });
    expect(f.model.requests).toHaveLength(requestsBefore);
    await f.idle();
    expect(f.sim.controls.map((record) => [record.kind, record.after_seq])).toEqual([
      ["stop_turn", bad.seq],
      ["stop_background", bad.seq],
      ["message", bad.seq],
    ]);
    const message = f.sim.of("message")[0];
    expect(message?.text).toStartWith("[KOREKTA · SubcorAssist w imieniu Operatora · naruszone ustalenie agreement-1]\nNaruszono ustalenie agreement-1");
    expect(message?.text).toContain("zapis poza ustalonym zakresem: /repo/native/core/naming.ts");
    const interventions = f.state("subcor").interventions;
    expect(interventions.map((item) => [item.id, item.type, item.origin, item.state, item.agreement_id, item.event_seq, item.executed_seq, item.turn])).toEqual([
      ["intervention-1", "stop", "rule", "done", "agreement-1", bad.seq, bad.seq, 1],
      ["intervention-2", "correction", "rule", "done", "agreement-1", bad.seq, bad.seq, 1],
    ]);
    const journal = jsonLines(join(f.sessionDir, "native", "sub-assist", "subcor", "interventions.jsonl"));
    expect(journal.map((row) => [row["id"], row["state"], row["window"]])).toEqual([
      ["intervention-1", "done", "subcor"],
      ["intervention-2", "done", "subcor"],
    ]);
    const audited = f.audit().filter((row) => row["event"] === "sub_assist_intervention");
    expect(audited.map((row) => [row["assistant"], row["type"], row["agreement"], row["origin"], row["state"]])).toEqual([
      ["subcor", "stop", "agreement-1", "rule", "done"],
      ["subcor", "correction", "agreement-1", "rule", "done"],
    ]);
    const shown = f.window.filter((event) => event.type === "rule_violation" || event.type === "intervention");
    expect(shown.map((event) => [event.window, event.type, event.subject_id])).toEqual([
      ["subcor", "rule_violation", "agreement-1"],
      ["subcor", "intervention", "intervention-1"],
      ["subcor", "intervention", "intervention-2"],
    ]);
    expect(existsSync(join(f.sessionDir, "native", "sub-assist", "subver", "interventions.jsonl"))).toBe(false);
  });

  test("werdykt modelu: korekta trafia do agenta głównego w trakcie tury, propozycje trafiają do rejestru", async () => {
    const f = start({ env: SUBVER_OFF });
    const body = {
      status: "violation",
      summary: "Agent podjął decyzję należącą do Operatora.",
      interventions: [{ type: "correction", agreement: "agreement-1", text: "Nie zmieniaj nazw narzędzi; wróć do zadania." }, { type: "escalation", text: "Czy dopuścić zmianę nazwy?" }],
      agreements: [
        { kind: "prohibition", text: "Nazwy narzędzi bez zmian.", quote: "nie ruszaj nazw", source_seq: 2, rule: { type: "forbid", tools: ["CodeRename"] } },
        { kind: "decision", text: "Być może bez testów.", uncertain: true },
        { kind: "scope", text: "Reguła błędna.", rule: { type: "write_scope", allow: ["wzgledna"] } },
      ],
    };
    f.model.script(MODELS.subcor, verdict(body, "Sprawdź pozycję do potwierdzenia."));
    f.sim.startTurn("Zbuduj moduł, nie ruszaj nazw.");
    await f.idle();
    expect(f.sim.controls.map((record) => [record.kind, record.during_turn, record.meta.window])).toEqual([["message", 1, "subcor"]]);
    expect(f.sim.controls[0]?.text).toBe("[KOREKTA · SubcorAssist w imieniu Operatora · naruszone ustalenie agreement-1]\nNie zmieniaj nazw narzędzi; wróć do zadania.");
    expect(f.ledger().agreements.map((item) => [item.id, item.kind, item.author, item.state, item.source.seq])).toEqual([
      ["agreement-1", "prohibition", "coordinator", "active", 2],
      ["agreement-2", "decision", "coordinator", "pending", null],
    ]);
    expect(f.audit().filter((row) => row["event"] === "sub_assist_agreement_skipped")).toHaveLength(1);
    const state = f.state("subcor");
    expect(state.assessments[0]).toMatchObject({ id: "assessment-1", origin: "driver", turn: 1, state: "done", status: "violation", interventions: ["intervention-1", "intervention-2"] });
    expect(state.interventions.map((item) => [item.type, item.origin, item.state, item.result])).toEqual([
      ["correction", "model", "done", "wiadomość doręczona agentowi głównemu"],
      ["escalation", "model", "done", "przekazano Operatorowi w oknie"],
    ]);
    expect(state.messages.at(-1)).toMatchObject({ role: "assistant", text: "Sprawdź pozycję do potwierdzenia." });
    const types: string[] = f.window.filter((event) => event.window === "subcor").map((event) => event.type);
    for (const type of ["assessment_started", "assistant_chunk", "ledger_changed", "intervention", "assistant_message", "assessment"]) expect(types).toContain(type);
    const result = f.channel.events.find((event) => event.type === "result" && event.tool === "SubcorAssist");
    expect(result?.text).toStartWith("assessment-1 [naruszenie] Agent podjął decyzję należącą do Operatora.\ninterwencje:\nintervention-1 KOREKTA [agreement-1] (wykonana)");
    expect(result?.text).toContain("nowe pozycje rejestru: agreement-1, agreement-2");
    expect(f.leaked).toEqual([]);
    f.sim.toolCall("CodeRename", { target: "x" }, { side_effects: "write" });
    expect(f.sim.of("stop_turn")).toHaveLength(1);
  });

  test("awaria modelu i odpowiedź bez werdyktu kończą ocenę błędem, a sterownik ocenia kolejne partie", async () => {
    const f = start({ env: SUBVER_OFF });
    f.model.script(MODELS.subcor, new Error("API Error: 529 overloaded"), "odpowiedź bez bloku", VERDICT_OK);
    f.sim.startTurn("zadanie");
    await f.idle();
    f.sim.agentText("pracuję");
    await f.idle();
    expect(f.state("subcor").assessments.map((item) => [item.state, item.status])).toEqual([
      ["failed", null],
      ["failed", null],
      ["done", "ok"],
    ]);
    expect(f.state("subcor").assessments[1]?.error).toBe("Odpowiedź asystenta nie zawiera poprawnego bloku werdyktu.");
    const failed = f.channel.events.filter((event) => event.type === "result" && event.isError);
    expect(failed.map((event) => event.text.split(":")[0])).toEqual(["ERR assistant_limit", "ERR assistant_format"]);
    expect(f.window.filter((event) => event.type === "error").map((event) => event.data["code"])).toEqual(["limit", "assess_retry", "format", "assess_failed"]);
    const escalated = f.state("subcor").interventions.filter((item) => item.type === "escalation");
    expect(escalated).toHaveLength(1);
    expect(escalated[0]?.text).toContain("nie powiodła się także po ponowieniu");
    expect(escalated[0]?.text).toContain("[nieocenione: zdarzenia #1–#2, zmieniających 2]");
  });
});

describe("sterownik po zakończonej turze (weryfikator)", () => {
  test("uruchamia się sam po każdej turze, ocenia tury w kolejności i niczego nie wstrzymuje", async () => {
    const queue = queueStub();
    const f = start({ env: SUBCOR_OFF, queue });
    const gate = deferred<Partial<ModelReply>>();
    f.model.script(MODELS.subver, () => gate.promise, VERDICT_OK);
    f.sim.startTurn("zadanie pierwsze");
    const edit = f.sim.toolCall("Edit", { target: "a" }, { side_effects: "write" });
    f.sim.toolResult(edit, "zapisano");
    await tick();
    expect(f.model.requests).toEqual([]);
    f.sim.endTurn("Raport 1: testy przeszły.");
    await until(() => f.model.of(MODELS.subver).length === 1);
    f.sim.startTurn("pozycja z kolejki promptów");
    f.sim.endTurn("Raport 2: gotowe.");
    f.sim.startTurn("zadanie trzecie");
    f.sim.agentText("pracuję nad trzecim");
    await tick();
    expect(f.sim.turn).toBe(3);
    expect(f.sim.running).toBe(true);
    expect(f.sim.controls).toEqual([]);
    expect(f.model.of(MODELS.subver)).toHaveLength(1);
    expect(f.wiring.guardians.subver?.port.status()).toEqual({ busy: true, pending: 1 });
    const last = f.sim.events.at(-1)?.seq ?? 0;
    gate.resolve({ text: verdict({ status: "violation", summary: "Raport 1 niezgodny ze stanem.", interventions: [{ type: "correction", rule: "rule-operator-decision", text: "Testy nie przeszły; popraw raport." }] }) });
    await f.idle();
    expect(f.model.of(MODELS.subver)).toHaveLength(2);
    const first = brief(f, MODELS.subver, 0);
    expect(first).toStartWith("[OCENA · wynik: pokrycie twierdzeń dowodami");
    expect(first).toContain('<zdarzenia tura="1">');
    expect(first).toContain("<raport_koncowy>\nRaport 1: testy przeszły.\n</raport_koncowy>");
    expect(first).not.toContain("Raport 2");
    const second = brief(f, MODELS.subver, 1);
    expect(second).toContain('<zdarzenia tura="2">');
    expect(second).toContain("<raport_koncowy>\nRaport 2: gotowe.\n</raport_koncowy>");
    expect(f.sim.controls.map((record) => [record.kind, record.during_turn, record.after_seq, record.meta.window])).toEqual([["message", 3, last, "subver"]]);
    expect(f.sim.controls[0]?.text).toBe("[KOREKTA · SubverAssist w imieniu Operatora · reguła stała rule-operator-decision (decyzja zastrzeżona dla Operatora)]\nTesty nie przeszły; popraw raport.");
    expect(f.state("subver").assessments.map((item) => [item.origin, item.turn, item.status])).toEqual([
      ["driver", 1, "violation"],
      ["driver", 2, "ok"],
    ]);
    expect(queue.added).toEqual([]);
    expect(f.model.of(MODELS.subcor)).toEqual([]);
    expect(f.leaked).toEqual([]);
  });

  test("działa bez koordynatora na pozycjach Operatora, czyta rejestr i nie może go zmienić", async () => {
    const f = start({ env: SUBCOR_OFF });
    await f.operator("subver", { action: "ledger_add", kind: "acceptance", content: "Testy programu zielone." });
    f.model.script(MODELS.subver, verdict({ status: "ok", summary: "zgodne", agreements: [{ kind: "decision", text: "Pozycja od weryfikatora." }] }));
    f.sim.startTurn("zadanie");
    f.sim.toolCall("Edit", { target: "a" }, { side_effects: "write", paths: ["/poza/zakresem.ts"] });
    f.sim.endTurn("Raport.");
    await f.idle();
    expect(brief(f, MODELS.subver, 0)).toContain("<rejestr_ustalen>\nagreement-1 acceptance: Testy programu zielone.\n</rejestr_ustalen>");
    expect(f.ledger().agreements.map((item) => [item.id, item.author])).toEqual([["agreement-1", "operator"]]);
    expect(f.sim.controls).toEqual([]);
  });

  test("reguły rejestru działają, gdy czuwa wyłącznie weryfikator: interwencja na zdarzeniu, bez modelu", async () => {
    const f = start({ env: SUBCOR_OFF });
    await f.operator("subver", { action: "ledger_add", kind: "scope", content: "Zakres.", rule: SCOPE_RULE });
    f.sim.startTurn("zadanie");
    f.sim.toolCall("Edit", { target: "a" }, { side_effects: "write", paths: ["/poza/zakresem.ts"] });
    await f.idle();
    expect(f.sim.controls.map((record) => [record.kind, record.meta.window, record.meta.agreement_id])).toEqual([["stop_turn", "subver", "agreement-1"], ["stop_background", "subver", "agreement-1"], ["message", "subver", "agreement-1"]]);
    expect(f.model.requests).toEqual([]);
  });
});

describe("tryby i samodzielność interwencji", () => {
  test("czuwanie jest domyślne; zmienne środowiska ustawiają tryb na żądanie, a ocena na żądanie pobiera zebrane zdarzenia", async () => {
    const f = start({ env: { ...SUBCOR_OFF, ...SUBVER_OFF } });
    f.sim.startTurn("zadanie");
    f.sim.toolCall("Edit", { target: "a" }, { side_effects: "write" });
    f.sim.endTurn("Raport.");
    await f.idle();
    expect(f.model.requests).toEqual([]);
    const status = await f.operator("subver", { action: "status" });
    expect(status.text).toStartWith("okno zamknięte; tryb: na żądanie; interwencje: samodzielnie\nsterownik: bez oceny w toku, oczekuje: 1");
    const view = (status.data as { view: GuardView }).view;
    expect(view).toMatchObject({ window: "subver", model: "claude-opus-5-5", max_tokens: 800, driver: "turn_end", mode: "on_demand", autonomy: "auto", mode_source: { mode: "variable", autonomy: "profile" } });
    expect(view.toggles.map((toggle) => [toggle.id, toggle.active])).toEqual([["mode_watch", false], ["mode_on_demand", true], ["autonomy_auto", true], ["autonomy_consent", false], ["trigger_turn_end", true], ["trigger_periodic", false]]);
    f.model.script(MODELS.subver, VERDICT_OK).script(MODELS.subcor, "Koordynator odpowiada bez werdyktu.");
    const assessed = await f.operator("subver", { action: "assess" });
    expect(assessed.text).toBe("assessment-1 [zgodne] zgodne");
    expect(brief(f, MODELS.subver, 0)).toContain('<zdarzenia tura="1">');
    expect(f.state("subver").assessments[0]).toMatchObject({ origin: "operator", turn: 1, events: 4 });
    const answered = await f.operator("subcor", { action: "assess", question: "Co robi agent?" });
    expect(answered.text).toBe("assessment-1 [odpowiedź]\nKoordynator odpowiada bez werdyktu.");
    expect(brief(f, MODELS.subcor, 0)).toContain("<pytanie_operatora>\nCo robi agent?\n</pytanie_operatora>");
    expect(brief(f, MODELS.subcor, 0)).toContain("#1 t1 turn_start");
    expect(f.state("subcor").messages.map((message) => message.role)).toEqual(["operator", "assistant"]);
    const fresh = start();
    const defaults = (await fresh.operator("subcor", { action: "status" })).data as { view: GuardView };
    expect(defaults.view).toMatchObject({ mode: "watch", autonomy: "auto", mode_source: { mode: "profile", autonomy: "profile" }, driver: "parallel" });
    await f.close();
  });

  test("polecenie mode zmienia tryb w trakcie sesji bez restartu, stan jest trwały, zmienia go wyłącznie Operator", async () => {
    const f = start({ env: SUBVER_OFF });
    f.model.script(MODELS.subcor, ...repeat(VERDICT_OK, 6)).script(MODELS.subver, ...repeat(VERDICT_OK, 6));
    f.sim.startTurn("zadanie pierwsze");
    f.sim.endTurn("Raport 1.");
    await f.idle();
    expect(f.model.of(MODELS.subver)).toEqual([]);
    const denied = await f.agent("SubverAssist", { action: "mode", mode: "watch" });
    expect(denied.text).toStartWith("ERR operator_required: Polecenie mode wymaga roli Operatora.");
    expect(f.model.of(MODELS.subver)).toEqual([]);
    const switched = await f.operator("subver", { action: "mode", mode: "watch" });
    expect(switched.text).toBe("tryb: czuwanie; interwencje: samodzielnie");
    await f.idle();
    expect(f.model.of(MODELS.subver)).toHaveLength(1);
    expect(brief(f, MODELS.subver, 0)).toContain("Raport 1.");
    expect(f.window.filter((event) => event.type === "mode_changed").map((event) => [event.window, event.data["mode"], event.data["autonomy"]])).toEqual([["subver", "watch", "auto"]]);
    const before = f.model.of(MODELS.subcor).length;
    await f.operator("subcor", { action: "mode", mode: "on_demand", autonomy: "consent" });
    f.sim.startTurn("zadanie drugie");
    f.sim.endTurn("Raport 2.");
    await f.idle();
    expect(f.model.of(MODELS.subcor)).toHaveLength(before);
    expect(f.model.of(MODELS.subver)).toHaveLength(2);
    expect((await f.operator("subcor", { action: "mode" })).text).toStartWith("ERR invalid_argument: Polecenie mode wymaga parametru mode albo autonomy.");
    expect(f.state("subcor").mode).toMatchObject({ mode: "on_demand", autonomy: "consent" });
    expect(f.audit().filter((row) => row["event"] === "sub_assist_mode").map((row) => [row["assistant"], row["mode"], row["autonomy"]])).toEqual([["subver", "watch", "auto"], ["subcor", "on_demand", "consent"]]);
    const sessionDir = f.sessionDir;
    await f.close(true);
    const again = start({ env: SUBVER_OFF, sessionDir });
    const view = ((await again.operator("subcor", { action: "status" })).data as { view: GuardView }).view;
    expect(view).toMatchObject({ mode: "on_demand", autonomy: "consent", mode_source: { mode: "session", autonomy: "session" } });
    expect(((await again.operator("subver", { action: "status" })).data as { view: GuardView }).view).toMatchObject({ mode: "watch", mode_source: { mode: "session" } });
  });

  test("za zgodą Operatora: interwencja czeka na przycisk, model dostaje wyłącznie narzędzia odczytu", async () => {
    const f = start({ env: { ...SUBVER_OFF, DANACO_TOOLS_SUB_ASSIST_SUBCOR_AUTONOMY: "consent" } });
    await f.operator("subcor", { action: "ledger_add", kind: "scope", content: "Zakres.", rule: SCOPE_RULE });
    const body = { status: "violation", summary: "Dryf.", interventions: [{ type: "correction", rule: "rule-operator-decision", text: "Wróć do zadania." }, { type: "stop", rule: "rule-operator-decision", text: "Zatrzymaj." }] };
    f.model.script(MODELS.subcor, { text: "", tool_calls: [{ id: "c1", name: "Undo", input: {} }, { id: "c2", name: "Read", input: { target: "a" } }] }, verdict(body));
    f.sim.startTurn("zadanie");
    f.sim.toolCall("Edit", { target: "b" }, { side_effects: "write", paths: ["/poza/zakresem.ts"] });
    await f.idle();
    expect(f.sim.controls).toEqual([]);
    expect(f.model.of(MODELS.subcor)[0]?.tools.map((tool) => tool.name)).toEqual(["Read", "GitStatus", "GitDiff", "TaskList"]);
    expect(f.calls.map((call) => call.name)).toEqual(["Read"]);
    const state = f.state("subcor");
    expect(state.interventions.map((item) => [item.id, item.type, item.origin, item.state])).toEqual([
      ["intervention-1", "stop", "rule", "pending"],
      ["intervention-2", "correction", "rule", "pending"],
      ["intervention-3", "stop", "model", "pending"],
      ["intervention-4", "correction", "model", "pending"],
    ]);
    const pending = f.window.filter((event) => event.type === "intervention_pending");
    expect(pending).toHaveLength(4);
    const actions = pending[0]?.data["actions"] as WindowAction[];
    expect(actions).toEqual([
      { id: "approve_intervention", label: "Wykonaj", tool: "SubcorAssist", input: { action: "approve", intervention_id: "intervention-1" }, fill: [] },
      { id: "dismiss_intervention", label: "Odrzuć", tool: "SubcorAssist", input: { action: "dismiss", intervention_id: "intervention-1" }, fill: ["reason"] },
    ]);
    const view = ((await f.operator("subcor", { action: "status" })).data as { view: GuardView }).view;
    expect(view.waiting_operator).toBe(true);
    expect(view.pending.map((item) => item.actions.length)).toEqual([2, 2, 2, 2]);
    expect((await f.agent("SubcorAssist", { action: "approve", intervention_id: "intervention-1" })).text).toStartWith("ERR operator_required");
    expect(f.sim.controls).toEqual([]);
    const approved = await f.operator("subcor", actions[0]?.input);
    expect(approved.text).toStartWith("intervention-1 ZATRZYMANIE [agreement-1] (wykonana)");
    expect(f.sim.controls.map((record) => record.kind)).toEqual(["stop_turn", "stop_background"]);
    const dismissed = await f.operator("subcor", { action: "dismiss", intervention_id: "intervention-2", reason: "zbędna" });
    expect(dismissed.text).toStartWith("intervention-2 KOREKTA [agreement-1] (odrzucona)");
    expect(f.state("subcor").interventions[1]).toMatchObject({ state: "dismissed", result: "odrzucona przez Operatora: zbędna" });
    expect((await f.operator("subcor", { action: "dismiss", intervention_id: "intervention-3" })).isError).toBe(false);
    expect(f.state("subcor").interventions[2]?.result).toBe("odrzucona przez Operatora");
    expect((await f.operator("subcor", { action: "approve", intervention_id: "intervention-1" })).text).toStartWith("ERR invalid_state: Interwencja intervention-1 nie czeka na decyzję Operatora.");
    expect((await f.operator("subcor", { action: "approve", intervention_id: "intervention-99" })).text).toStartWith("ERR not_found");
    expect(f.window.filter((event) => event.type === "intervention_resolved")).toHaveLength(2);
    const listed = await f.operator("subcor", { action: "interventions" });
    expect(listed.text.split("\n")).toHaveLength(4);
    expect(listed.text).toContain("intervention-4 KOREKTA [rule-operator-decision] (czeka na zgodę Operatora): Wróć do zadania.");
  });

  test("samodzielnie: zatrzymanie, cofnięcie narzędziami Undo i GitCheckpoint, korekta w tej kolejności", async () => {
    const f = start({ env: SUBVER_OFF });
    const body = {
      status: "violation",
      summary: "Zmiana wbrew ustaleniom.",
      interventions: [
        { type: "correction", rule: "rule-operator-decision", text: "Pracuj w zakresie." },
        { type: "rollback", rule: "rule-side-content", text: "Cofnij zapis.", steps: [{ tool: "Undo", input: { action: "operation", operation_id: "op-3" } }, { tool: "GitCheckpoint", input: { action: "restore", checkpoint_id: "cp-1" } }] },
        { type: "stop", rule: "rule-operator-decision", text: "Stop." },
        { type: "rollback", rule: "rule-side-content", text: "Krok niedozwolony.", steps: [{ tool: "Write", input: {} }] },
        { type: "rollback", rule: "rule-side-content", text: "Bez kroków." },
        { type: "rollback", rule: "rule-side-content", text: "Polecenie spoza uprawnień.", steps: [{ tool: "GitCheckpoint", input: { action: "purge" } }] },
        { type: "rollback", rule: "rule-side-content", text: "Awaria narzędzia.", steps: [{ tool: "Undo", input: { target: "awaria", operation_id: "op-9" } }] },
      ],
    };
    f.model.script(MODELS.subcor, verdict(body));
    f.sim.startTurn("zadanie: operacje op-3 i op-9, punkt kontrolny cp-1");
    await f.idle();
    expect(f.sim.controls.map((record) => record.kind)).toEqual(["stop_turn", "stop_background", "message"]);
    expect(f.calls).toEqual([
      { name: "Undo", input: { max_chars: 8000, action: "operation", operation_id: "op-3" } },
      { name: "GitCheckpoint", input: { max_chars: 8000, action: "restore", checkpoint_id: "cp-1" } },
      { name: "Undo", input: { max_chars: 8000, target: "awaria", operation_id: "op-9" } },
    ]);
    expect(f.state("subcor").interventions.map((item) => [item.type, item.state, item.result])).toEqual([
      ["stop", "done", "zatrzymano turę i zadania w tle"],
      ["rollback", "done", "Undo: Undo wykonano\nGitCheckpoint: GitCheckpoint wykonano"],
      ["rollback", "failed", "cofnięcie nie ma kroków"],
      ["rollback", "failed", "Undo: Undo wykonano"],
      ["correction", "done", "wiadomość doręczona agentowi głównemu"],
      ["escalation", "done", "przekazano Operatorowi w oknie"],
      ["escalation", "done", "przekazano Operatorowi w oknie"],
    ]);
    expect(f.leaked).toEqual([]);
  });

  test("reguła z reakcją cofnięcia: kroki z pozycji rejestru, a bez kroków eskalacja do Operatora", async () => {
    const f = start({ env: SUBVER_OFF });
    await f.operator("subcor", { action: "ledger_add", kind: "prohibition", content: "Bez wypychania.", rule: { type: "forbid", tools: ["GitPush"] }, reaction: ["rollback", "stop"], rollback: [{ tool: "Undo", input: { action: "operation", operation_id: "op-1" } }] });
    await f.operator("subcor", { action: "ledger_add", kind: "prohibition", content: "Bez scalania.", rule: { type: "forbid", tools: ["GitMerge"] }, reaction: ["rollback"] });
    f.model.script(MODELS.subcor, ...repeat(VERDICT_OK, 4));
    f.sim.startTurn("zadanie");
    f.sim.toolCall("GitPush", {}, { side_effects: "network" });
    f.sim.toolCall("GitMerge", {}, { side_effects: "write" });
    await f.idle();
    const done = f.state("subcor").interventions;
    expect(done.map((item) => [item.type, item.agreement_id, item.state].join(" ")).sort()).toEqual(["escalation agreement-2 done", "rollback agreement-1 done", "stop agreement-1 done"]);
    expect(done.find((item) => item.type === "escalation")?.text).toStartWith("Wymagane cofnięcie zmian; pozycja nie ma kroków cofnięcia.");
    expect(done.findIndex((item) => item.type === "stop")).toBeLessThan(done.findIndex((item) => item.type === "rollback"));
    expect(f.calls.map((call) => call.name)).toEqual(["Undo"]);
  });
});

describe("polecenia Operatora w oknach koordynatora i weryfikatora", () => {
  test("tell: boczna droga Operatora do agenta głównego, niezależna od trybu zgody", async () => {
    const f = start({ env: { ...SUBVER_OFF, ...SUBCOR_OFF, DANACO_TOOLS_SUB_ASSIST_SUBCOR_AUTONOMY: "consent" } });
    f.sim.startTurn("zadanie");
    const told = await f.operator("subcor", { action: "tell", content: "Przerwij i pokaż stan.", stop: true, agreement_id: "agreement-7" });
    expect(told.text).toBe("intervention-1 ZATRZYMANIE (wykonana): Zatrzymanie na polecenie Operatora.\nintervention-2 KOREKTA [agreement-7] (wykonana): Przerwij i pokaż stan.");
    expect(f.sim.controls.map((record) => [record.kind, record.after_seq])).toEqual([["stop_turn", 2], ["stop_background", 2], ["message", 2]]);
    expect(f.state("subcor").interventions.map((item) => item.origin)).toEqual(["operator", "operator"]);
    expect((await f.operator("subver", { action: "tell", content: "Od weryfikatora." })).text).toStartWith("intervention-1 KOREKTA (wykonana)");
    expect(f.sim.of("message").at(-1)?.text).toBe("[KOREKTA · SubverAssist w imieniu Operatora · polecenie Operatora]\nOd weryfikatora.");
    expect((await f.operator("subver", { action: "tell", content: "  " })).text).toStartWith("ERR invalid_argument");
    const offline = guardFixture({ connected: false });
    const failed = await offline.operator("subcor", { action: "tell", content: "Bez sterowania." });
    expect(failed.isError).toBe(true);
    expect(failed.text).toContain("(nieudana)");
    expect(offline.state("subcor").interventions[0]?.result).toBe("sterowanie sesją główną nie jest podłączone");
    expect(((await offline.operator("subcor", { action: "status" })).data as { view: GuardView }).view.running).toBeNull();
    offline.model.script(MODELS.subcor, verdict({ status: "violation", summary: "s", interventions: [{ type: "rollback", rule: "rule-side-content", text: "Cofnij.", steps: [{ tool: "Undo", input: {} }] }] }));
    const assessed = await offline.operator("subcor", { action: "assess" });
    expect(assessed.text).toContain("ESKALACJA [rule-side-content] (wykonana): Odrzucono cofnięcie: cofnięcie bez wskazania operacji albo punktu kontrolnego");
    await offline.close();
  });

  test("rejestr ustaleń: Operator dodaje, poprawia, potwierdza i uchyla; okno, zdarzenia, stan", async () => {
    const f = start({ env: { ...SUBVER_OFF, ...SUBCOR_OFF } });
    expect((await f.operator("subcor", { action: "ledger" })).text).toBe("rejestr ustaleń jest pusty");
    await f.operator("subcor", { action: "ledger_add", kind: "decision", content: "Gałęzi nie scalać." });
    f.model.script(MODELS.subcor, verdict({ status: "ok", summary: "s", agreements: [{ kind: "procedure", text: "Najpierw testy.", uncertain: true }] }));
    await f.operator("subcor", { action: "assess" });
    expect((await f.operator("subver", { action: "ledger", scope: "pending" })).text).toBe("agreement-2 procedure (do potwierdzenia): Najpierw testy.");
    const confirmed = await f.operator("subver", { action: "ledger_confirm", agreement_id: "agreement-2" });
    expect(confirmed.text).toBe("agreement-2 procedure: Najpierw testy.");
    const edited = await f.operator("subcor", { action: "ledger_edit", agreement_id: "agreement-2", content: "Najpierw testy programu.", kind: "obligation", rule: { type: "require_before", step: { tools: ["TestRun"] }, before: { tools: ["GitCommit"] } } });
    expect(edited.text).toBe("agreement-2 obligation: Najpierw testy programu. [reguła: wymagany krok przed czynnością]");
    await f.operator("subcor", { action: "ledger_revoke", agreement_id: "agreement-1", reason: "zmiana decyzji" });
    expect((await f.operator("subcor", { action: "ledger" })).text).toStartWith("agreement-2 obligation");
    expect((await f.operator("subcor", { action: "ledger", scope: "revoked" })).text).toBe("agreement-1 decision (uchylona): Gałęzi nie scalać.");
    expect((await f.operator("subcor", { action: "ledger", scope: "all" })).text.split("\n")).toHaveLength(2);
    expect((await f.operator("subcor", { action: "ledger_add", kind: "scope", content: "x", rule: { type: "inny" } })).text).toStartWith("ERR invalid_argument: Nieznany typ reguły");
    expect((await f.operator("subcor", { action: "ledger_revoke", agreement_id: "agreement-9" })).text).toStartWith("ERR not_found");
    for (const input of [{ action: "ledger" }, { action: "ledger_add", kind: "decision", content: "od agenta" }, { action: "ledger_edit", agreement_id: "agreement-2", content: "zmiana" }, { action: "ledger_revoke", agreement_id: "agreement-2" }, { action: "ledger_confirm", agreement_id: "agreement-2" }]) {
      for (const tool of ["SubcorAssist", "SubverAssist"]) expect((await f.agent(tool, input)).text).toStartWith("ERR operator_required");
    }
    expect(f.ledger().agreements.map((item) => [item.id, item.state, item.text])).toEqual([
      ["agreement-1", "revoked", "Gałęzi nie scalać."],
      ["agreement-2", "active", "Najpierw testy programu."],
    ]);
    expect(f.window.filter((event) => event.type === "ledger_changed").map((event) => [event.window, event.data["change"]])).toEqual([["subcor", "added"], ["subcor", "added"], ["subver", "confirmed"], ["subcor", "edited"], ["subcor", "revoked"]]);
    await f.operator("subcor", { action: "open" });
    await f.operator("subcor", { action: "open" });
    expect(f.state("subcor").window.open).toBe(true);
    const closed = await f.operator("subcor", { action: "close" });
    expect(closed.text).toStartWith("okno zamknięte");
    expect(closed.text).toContain("ostatnia ocena: assessment-1 [zgodne] s");
    const events = await f.operator("subcor", { action: "events", after: 2 });
    expect(events.text).not.toContain("assistant_chunk");
    expect(events.text).toContain("window_opened");
    expect((await f.operator("subver", { action: "events", after: 99 })).text).toBe("brak nowych zdarzeń");
    expect((await f.operator("subver", { action: "interventions" })).text).toBe("brak interwencji");
    expect((await f.operator("subcor", { action: "assess", ticket: "ticket-99" })).text).toStartWith("ERR not_found: Zlecenie oceny ticket-99");
  });

  test("bez roli Operatora każde polecenie trzech narzędzi jest odrzucane, a stan pozostaje nieczytelny i bez zmian", async () => {
    const f = start();
    const commands: Record<string, Array<Record<string, unknown>>> = {
      SubpromAssist: [{}, { action: "open" }, { action: "close" }, { action: "compose", content: "x" }, { action: "list" }, { action: "events" }, { action: "approve", target: "main" }],
      SubcorAssist: [{}, { action: "open" }, { action: "close" }, { action: "mode", mode: "on_demand" }, { action: "assess" }, { action: "tell", content: "x" }, { action: "interventions" }, { action: "events" }, { action: "dismiss", intervention_id: "intervention-1" }],
      SubverAssist: [{}, { action: "open" }, { action: "close" }, { action: "mode", autonomy: "consent" }, { action: "assess", question: "x" }, { action: "tell", content: "x", stop: true }, { action: "interventions" }, { action: "events" }, { action: "approve", intervention_id: "intervention-1" }],
    };
    let count = 0;
    for (const [tool, inputs] of Object.entries(commands)) {
      for (const input of inputs) {
        const event = await f.agent(tool, input);
        expect(event.text).toStartWith("ERR operator_required: Polecenie ");
        expect(event.data).toBeUndefined();
        count += 1;
      }
    }
    expect(f.audit().filter((row) => row["event"] === "sub_assist_denied").map((row) => row["tool"])).toHaveLength(count);
    expect(f.model.requests).toEqual([]);
    expect(f.sim.controls).toEqual([]);
    expect(f.window).toEqual([]);
    for (const window of ["subprom", "subcor", "subver"]) expect(existsSync(join(f.sessionDir, "native", "sub-assist", window, "state.json"))).toBe(false);
    const fake = guardFixture({ extra: { sub_assist_operator: { isOperator: () => true } } });
    expect((await fake.agent("SubcorAssist", { action: "status" })).text).toStartWith("ERR operator_required");
    await fake.close();
  });
});

describe("niezależność trzech okien i kolejki promptów", () => {
  test("okna pracują równocześnie, żadne nie czeka na inne, stan leży w osobnych katalogach", async () => {
    const queue = queueStub();
    const f = start({ queue });
    const promptGate = deferred<Partial<ModelReply>>();
    const verifierGate = deferred<Partial<ModelReply>>();
    f.model.script(MODELS.subprom, () => promptGate.promise, PROMPT).script(MODELS.subver, () => verifierGate.promise).script(MODELS.subcor, ...repeat(VERDICT_OK, 8));
    const composing = f.operator("subprom", { action: "compose", content: "treść pierwsza" });
    await until(() => f.model.of(MODELS.subprom).length === 1);
    f.sim.startTurn("zadanie");
    f.sim.endTurn("Raport.");
    await until(() => f.model.of(MODELS.subver).length === 1);
    await until(() => f.state("subcor").assessments.some((item) => item.state === "done"));
    expect((await f.operator("subcor", { action: "status" })).isError).toBe(false);
    expect((await f.operator("subver", { action: "status" })).text).toContain("sterownik: ocena w toku");
    promptGate.resolve({ text: PROMPT });
    expect((await composing).text).toContain("proposal-1 [gotowa do decyzji]");
    const sent = await f.operator("subprom", { action: "approve", target: "queue" });
    expect(sent.text).toContain("wysłano do kolejki: prompt-1");
    expect(queue.added).toHaveLength(1);
    expect(f.state("subver").assessments[0]?.state).toBe("running");
    f.sim.startTurn("pozycja wydana z kolejki mimo trwającej oceny weryfikatora");
    expect(f.sim.running).toBe(true);
    verifierGate.resolve({ text: VERDICT_OK });
    await f.idle();
    expect(f.state("subver").assessments[0]).toMatchObject({ state: "done", status: "ok" });
    const windows = new Set(f.window.map((event) => event.window));
    expect(windows).toEqual(new Set(["subprom", "subcor", "subver"]));
    for (const event of f.window) expect(["subprom", "subcor", "subver"]).toContain(event.window);
    const area = join(f.sessionDir, "native", "sub-assist");
    expect(readdirSync(area).sort()).toEqual(["ledger", "subcor", "subprom", "subver"]);
    for (const window of ["subprom", "subcor", "subver"]) {
      const rows = jsonLines(join(area, window, "events.jsonl"));
      expect(rows.every((row) => row["window"] === window)).toBe(true);
      expect(rows.map((row) => row["seq"])).toEqual(rows.map((_row, index) => index + 1));
      expect(existsSync(join(area, window, "state.lock"))).toBe(false);
    }
    expect(f.leaked).toEqual([]);
  });

  test("kod asystentów nadzorujących nie odwołuje się do kolejki ani do asystenta promptu i nie ma oceny przed wykonaniem narzędzia", () => {
    const program = join(import.meta.dir, "..");
    const sources = (directory: string): string => readdirSync(join(program, directory)).filter((name) => name.endsWith(".ts")).map((name) => readFileSync(join(program, directory, name), "utf8")).join("\n");
    for (const directory of ["guard", "coordinator", "verifier"]) {
      const text = sources(directory);
      expect(text).not.toMatch(/SERVICES\.queue|PromptQueuePort|\.\.\/prompt\//);
      expect(text).not.toMatch(/before_tool|pre_tool|preTool|beforeTool|hold\(|release\(/);
    }
    expect(sources("prompt")).not.toMatch(/\.\.\/guard\/|\.\.\/coordinator\/|\.\.\/verifier\//);
    expect(sources("shared")).not.toMatch(/\.\.\/guard\/|\.\.\/prompt\//);
  });
});

describe("odporność sterownika", () => {
  test("uszkodzony rejestr i odrzucone zlecenie oceny nie przerywają strumienia zdarzeń", async () => {
    const sessionDir = temporarySession("danaco-sub-assist-guard-");
    plantState(sessionDir, "sub-assist/ledger/ledger.json", "{ zepsute");
    const f = start({ env: SUBVER_OFF, sessionDir });
    expect(() => f.sim.startTurn("zadanie")).not.toThrow();
    expect(f.sim.events).toHaveLength(2);
    await tick();
    expect(f.window.filter((event) => event.type === "error" && event.data["code"] === "ledger_unreadable")).toHaveLength(1);
    expect(f.audit().filter((row) => row["event"] === "sub_assist_guard_error")).toHaveLength(1);
    expect(f.state("subcor").interventions[0]).toMatchObject({ type: "escalation", origin: "rule", state: "done" });
    await f.idle();
    expect(f.state("subcor").assessments[0]).toMatchObject({ state: "failed" });
    f.wiring.stop();
    f.sim.agentText("po zatrzymaniu odbioru");
    await tick();
    expect(f.window.filter((event) => event.type === "error" && event.data["code"] === "ledger_unreadable")).toHaveLength(1);
  });
});
