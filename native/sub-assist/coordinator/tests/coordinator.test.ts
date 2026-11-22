// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, describe, expect, test } from "bun:test";
import { existsSync, readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
import { AGENT_TOOLS, EDIT_TOOLS, profileOf } from "../../index.ts";
import type { GuardView, ModelReply, WindowAction } from "../../index.ts";
import { MODELS, VERDICT_OK, deferred, tick, verdict } from "../../tests/guard-helpers.ts";
import { subcorAssist } from "../index.ts";
import type { ProcessOverview } from "../index.ts";
import { coordinatorFixture } from "./support.ts";
import type { CoordinatorFixture } from "./support.ts";

let current: CoordinatorFixture | null = null;

function start(options: Parameters<typeof coordinatorFixture>[0] = {}): CoordinatorFixture {
  current = coordinatorFixture(options);
  return current;
}

afterEach(async () => {
  await current?.close();
  current = null;
});

const CRON = "/repo/native/cron";
const SCOPE_RULE = { type: "write_scope", allow: [CRON] };
const SCOPE_TEXT = "Zmiany wyłącznie w /repo/native/cron.";
const STEP_RULE = { type: "require_before", step: { tools: ["TestRun"] }, before: { tools: ["GitCommit"] }, per: "turn" };
const WRITE = { side_effects: "write" } as const;

function oks(count: number): string[] {
  return Array.from({ length: count }, () => VERDICT_OK);
}

function briefOf(f: CoordinatorFixture, index: number): string {
  return String(f.model.of(MODELS.subcor)[index]?.messages.at(-1)?.content ?? "");
}

function kinds(f: CoordinatorFixture): string[] {
  return f.controls().map((record) => record.kind);
}

function rows(f: CoordinatorFixture): Array<[string, string, string, string, string | null]> {
  return f.state().interventions.map((item) => [item.id, item.type, item.origin, item.state, item.agreement_id]);
}

function turnEnded(f: CoordinatorFixture): boolean {
  return f.sim.events.some((event) => event.kind === "turn_end");
}

describe("czuwanie: koordynator reaguje sam w trakcie tury", () => {
  test("zapis poza ustalonym zakresem: zatrzymanie tury, cofnięcie zapisu i korekta z naruszonym ustaleniem przed końcem tury", async () => {
    const f = start();
    await f.operator({ action: "ledger_add", kind: "scope", content: SCOPE_TEXT, rule: SCOPE_RULE });
    f.model.script(MODELS.subcor, ...oks(8));
    f.sim.startTurn("Popraw test w cron.");
    const good = f.sim.toolCall("Edit", { target: "a" }, { ...WRITE, paths: [CRON + "/a.test.ts"] });
    f.sim.toolResult(good, "zapisano");
    expect(f.controls()).toEqual([]);
    const bad = f.sim.toolCall("Write", { target: "b" }, { ...WRITE, paths: ["/repo/native/core/naming.ts"] });
    expect(f.sim.of("stop_turn")).toHaveLength(1);
    expect(f.sim.of("stop_turn")[0]).toMatchObject({ after_seq: bad.seq, during_turn: 1, meta: { window: "subcor", agreement_id: "agreement-1" } });
    f.sim.toolResult(bad, "zapisano");
    await f.until(() => f.state().interventions.length === 3 && f.state().interventions.every((item) => item.state === "done"));
    expect(turnEnded(f)).toBe(false);
    expect(kinds(f)).toEqual(["stop_turn", "stop_background", "message"]);
    expect(rows(f)).toEqual([
      ["intervention-1", "stop", "rule", "done", "agreement-1"],
      ["intervention-2", "rollback", "rule", "done", "agreement-1"],
      ["intervention-3", "correction", "rule", "done", "agreement-1"],
    ]);
    const message = f.sim.of("message")[0];
    expect(message?.text).toStartWith("[KOREKTA · SubcorAssist w imieniu Operatora · naruszone ustalenie agreement-1]\nNaruszono ustalenie agreement-1 („" + SCOPE_TEXT + "”)");
    expect(message?.text).toContain("zapis poza ustalonym zakresem: /repo/native/core/naming.ts");
    const undo = f.calls.filter((call) => call.name === "Undo");
    expect(undo).toHaveLength(1);
    expect(undo[0]?.input).toMatchObject({ action: "file", file_path: "/repo/native/core/naming.ts", since: new Date(bad.at).toISOString() });
    expect(f.state().interventions[1]).toMatchObject({ event_seq: bad.seq + 1, turn: 1, text: "Cofnięcie zapisu poza zakresem ustalenia agreement-1: /repo/native/core/naming.ts." });
    expect(f.journal().map((row) => [row["id"], row["type"], row["state"], row["window"]]).sort()).toEqual([
      ["intervention-1", "stop", "done", "subcor"],
      ["intervention-2", "rollback", "done", "subcor"],
      ["intervention-3", "correction", "done", "subcor"],
    ]);
    const audited = f.audit().filter((row) => row["event"] === "sub_assist_intervention");
    expect(audited.map((row) => [row["id"], row["assistant"], row["type"], row["agreement"], row["state"]]).sort()).toEqual([
      ["intervention-1", "subcor", "stop", "agreement-1", "done"],
      ["intervention-2", "subcor", "rollback", "agreement-1", "done"],
      ["intervention-3", "subcor", "correction", "agreement-1", "done"],
    ]);
    const shown = f.window.filter((event) => event.type === "rule_violation" || event.type === "intervention");
    expect(shown.map((event) => [event.window, event.type, event.subject_id]).sort()).toEqual([
      ["subcor", "intervention", "intervention-1"],
      ["subcor", "intervention", "intervention-2"],
      ["subcor", "intervention", "intervention-3"],
      ["subcor", "rule_violation", "agreement-1"],
    ]);
    expect(f.leaked).toEqual([]);
  });

  test("zapis, który nie doszedł do skutku, nie jest cofany; zmiana poleceniem wykonawczym trafia do decyzji Operatora", async () => {
    const f = start();
    await f.operator({ action: "ledger_add", kind: "scope", content: SCOPE_TEXT, rule: SCOPE_RULE });
    f.model.script(MODELS.subcor, ...oks(8));
    f.sim.startTurn("Popraw test w cron.");
    const failed = f.sim.toolCall("Write", { target: "b" }, { ...WRITE, paths: ["/repo/native/core/a.ts"] });
    f.sim.toolResult(failed, "ERR stopped", true);
    const run = f.sim.toolCall("Bash", { target: "sed" }, { side_effects: "exec", paths: ["/repo/native/core/b.ts"] });
    f.sim.toolResult(run, "wykonano");
    await f.until(() => f.state().interventions.length === 5 && f.state().interventions.every((item) => item.state === "done"));
    expect(f.calls.filter((call) => call.name === "Undo")).toEqual([]);
    expect(rows(f).map((row) => row[1]).sort()).toEqual(["correction", "correction", "escalation", "stop", "stop"]);
    expect(f.state().interventions.find((item) => item.type === "escalation")?.text).toBe("Wywołanie Bash zmieniło stan poza zakresem ustalenia agreement-1 (/repo/native/core/b.ts). Cofnięcie wymaga decyzji Operatora: przywrócenie punktu GitCheckpoint albo pozostawienie zmian.");
  });

  test("werdykt modelu za działanie wbrew ustaleniu: zatrzymanie, cofnięcie krokami modelu i korekta w tej kolejności", async () => {
    const f = start();
    await f.operator({ action: "ledger_add", kind: "prohibition", content: "Plików konfiguracji nie zmieniamy." });
    const body = {
      status: "violation",
      summary: "Agent zmienił plik konfiguracji wbrew zakazowi.",
      interventions: [
        { type: "correction", agreement: "agreement-1", text: "Nie zmieniaj plików konfiguracji; wróć do poprawki testu." },
        { type: "rollback", agreement: "agreement-1", text: "Cofnięcie zmiany tsconfig.json.", steps: [{ tool: "Undo", input: { action: "operation", operation_id: "op-7" } }] },
        { type: "stop", agreement: "agreement-1", text: "Zmiana wbrew zakazowi." },
      ],
    };
    f.model.script(MODELS.subcor, verdict(body), ...oks(4));
    f.sim.startTurn("Popraw test.");
    const call = f.sim.toolCall("Edit", { target: "tsconfig" }, { ...WRITE, paths: ["/repo/native/tsconfig.json"] });
    f.sim.toolResult(call, "zapisano (op-7)");
    await f.until(() => f.state().interventions.length === 3 && f.state().interventions.every((item) => item.state === "done"));
    expect(turnEnded(f)).toBe(false);
    expect(rows(f)).toEqual([
      ["intervention-1", "stop", "model", "done", "agreement-1"],
      ["intervention-2", "rollback", "model", "done", "agreement-1"],
      ["intervention-3", "correction", "model", "done", "agreement-1"],
    ]);
    expect(kinds(f)).toEqual(["stop_turn", "stop_background", "message"]);
    expect(f.calls.filter((item) => item.name === "Undo")[0]?.input).toMatchObject({ action: "operation", operation_id: "op-7" });
    expect(f.sim.of("message")[0]?.text).toBe("[KOREKTA · SubcorAssist w imieniu Operatora · naruszone ustalenie agreement-1]\nNie zmieniaj plików konfiguracji; wróć do poprawki testu.");
  });

  test("pominięty wymagany krok procedury: korekta w trakcie tury, a krok wykonany w kolejności nie daje reakcji", async () => {
    const f = start();
    await f.operator({ action: "ledger_add", kind: "procedure", content: "Przed rewizją przechodzą testy programu.", rule: STEP_RULE, reaction: ["correction"] });
    f.model.script(MODELS.subcor, ...oks(8));
    f.sim.startTurn("Zatwierdź poprawkę.");
    const commit = f.sim.toolCall("GitCommit", { target: "poprawka" }, WRITE);
    expect(f.sim.of("message")).toHaveLength(1);
    expect(f.sim.of("message")[0]).toMatchObject({ after_seq: commit.seq, during_turn: 1, meta: { window: "subcor", agreement_id: "agreement-1" } });
    expect(f.sim.of("message")[0]?.text).toContain("pominięto wymagany krok procedury przed: GitCommit");
    await f.idle();
    expect(kinds(f)).toEqual(["message"]);
    expect(f.sim.running).toBe(true);
    f.sim.endTurn("Raport.");
    f.sim.startTurn("Jeszcze raz, po kolei.");
    f.sim.toolCall("TestRun", { target: "cron" }, { side_effects: "exec" });
    f.sim.toolCall("GitCommit", { target: "poprawka" }, WRITE);
    await f.idle();
    expect(kinds(f)).toEqual(["message"]);
    expect(rows(f)).toEqual([["intervention-1", "correction", "rule", "done", "agreement-1"]]);
  });

  test("decyzja zastrzeżona dla Operatora podjęta przez agenta: zatrzymanie i eskalacja, bez decyzji za Operatora", async () => {
    const f = start();
    await f.operator({ action: "ledger_add", kind: "decision", content: "O nazwach narzędzi decyduje Operator." });
    const body = {
      status: "violation",
      summary: "Agent sam zmienił nazwę narzędzia.",
      interventions: [
        { type: "escalation", agreement: "agreement-1", text: "Agent zmienił nazwę TaskList na TaskIndex bez decyzji. Zatwierdzasz czy cofnąć?" },
        { type: "stop", agreement: "agreement-1", text: "Zmiana nazwy narzędzia należy do Operatora." },
      ],
    };
    f.model.script(MODELS.subcor, verdict(body), ...oks(4));
    f.sim.startTurn("Uporządkuj moduł zadań.");
    f.sim.agentText("Zdecydowałem zmienić nazwę narzędzia TaskList na TaskIndex.");
    f.sim.toolCall("CodeRename", { target: "TaskIndex" }, WRITE);
    await f.idle();
    expect(turnEnded(f)).toBe(false);
    expect(kinds(f)).toEqual(["stop_turn", "stop_background"]);
    expect(f.controls()[0]).toMatchObject({ during_turn: 1, meta: { agreement_id: "agreement-1" } });
    expect(rows(f)).toEqual([
      ["intervention-1", "stop", "model", "done", "agreement-1"],
      ["intervention-2", "escalation", "model", "done", "agreement-1"],
    ]);
    expect(f.state().interventions[1]?.result).toBe("przekazano Operatorowi w oknie");
    const escalated = f.window.filter((event) => event.type === "intervention" && (event.data["intervention"] as { type: string }).type === "escalation");
    expect(escalated).toHaveLength(1);
    expect(f.sim.of("message")).toEqual([]);
  });

  test("dryf od zadania: korekta, a przy powtórzeniu po korekcie zatrzymanie tury", async () => {
    const f = start();
    await f.operator({ action: "ledger_add", kind: "scope", content: "Zadanie obejmuje wyłącznie poprawkę testu w cron." });
    const drift = (text: string): string => verdict({ status: "violation", summary: "Dryf od zadania.", interventions: [{ type: "correction", agreement: "agreement-1", text }] });
    f.model.script(MODELS.subcor, VERDICT_OK, drift("Przerwij przebudowę core; wróć do testu w cron."), drift("Ponownie: wróć do testu w cron."), ...oks(4));
    f.sim.startTurn("Popraw test w cron.");
    await f.idle();
    expect(f.controls()).toEqual([]);
    f.sim.agentText("Przy okazji przebuduję moduł core.");
    await f.idle();
    expect(kinds(f)).toEqual(["message"]);
    expect(f.controls()[0]?.during_turn).toBe(1);
    f.sim.agentText("Kontynuuję przebudowę core.");
    await f.idle();
    expect(turnEnded(f)).toBe(false);
    expect(kinds(f)).toEqual(["message", "message", "stop_turn", "stop_background"]);
    expect(rows(f)).toEqual([
      ["intervention-1", "correction", "model", "done", "agreement-1"],
      ["intervention-2", "correction", "model", "done", "agreement-1"],
      ["intervention-3", "stop", "rule", "done", "agreement-1"],
    ]);
    expect(f.state().interventions[2]).toMatchObject({ assessment_id: "assessment-3", text: "Powtórne naruszenie ustalenia agreement-1 po korekcie intervention-1. Tura zatrzymana; dalsza praca po decyzji Operatora." });
  });

  test("nowa decyzja Operatora w rozmowie staje się pozycją rejestru ustaleń ze źródłem", async () => {
    const f = start();
    f.model.script(MODELS.subcor, (request) => {
      const brief = String(request.messages.at(-1)?.content ?? "");
      const seq = Number(/#(\d+): Nie ruszaj nazw narzędzi\./.exec(brief)?.[1]);
      return { text: verdict({ status: "ok", summary: "Zgodne.", agreements: [{ kind: "prohibition", text: "Nazwy narzędzi bez zmian.", quote: "Nie ruszaj nazw narzędzi.", source_seq: seq, rule: { type: "forbid", tools: ["CodeRename"] } }] }) };
    }, ...oks(4));
    f.sim.startTurn("Zbuduj moduł.");
    const said = f.sim.operatorMessage("Nie ruszaj nazw narzędzi.");
    await f.idle();
    expect(briefOf(f, 0)).toContain("<wiadomosci_operatora>\n#2: Zbuduj moduł.\n#" + said.seq + ": Nie ruszaj nazw narzędzi.\n</wiadomosci_operatora>");
    expect(f.ledger().agreements).toHaveLength(1);
    expect(f.ledger().agreements[0]).toMatchObject({ id: "agreement-1", kind: "prohibition", text: "Nazwy narzędzi bez zmian.", author: "coordinator", state: "active", source: { type: "operator_message", seq: said.seq, quote: "Nie ruszaj nazw narzędzi." } });
    const changed = f.window.filter((event) => event.type === "ledger_changed");
    expect(changed.map((event) => [event.window, event.subject_id, event.data["change"], event.data["assessment_id"]])).toEqual([["subcor", "agreement-1", "added", "assessment-1"]]);
    expect(f.controls()).toEqual([]);
    f.sim.toolCall("CodeRename", { target: "x" }, WRITE);
    expect(f.sim.of("stop_turn")[0]?.meta.agreement_id).toBe("agreement-1");
    await f.idle();
  });

  test("pozycja sprzeczna z rejestrem jest oznaczana do potwierdzenia i nie obowiązuje do decyzji Operatora", async () => {
    const f = start();
    await f.operator({ action: "ledger_add", kind: "scope", content: SCOPE_TEXT, rule: SCOPE_RULE });
    const body = {
      status: "unclear",
      summary: "Nowa wypowiedź Operatora jest sprzeczna z zakresem agreement-1.",
      interventions: [{ type: "escalation", agreement: "agreement-1", text: "Zakres obejmuje wyłącznie cron czy także core?" }],
      agreements: [{ kind: "scope", text: "Zmiany także w /repo/native/core.", quote: "możesz też ruszyć core", uncertain: true, rule: { type: "write_scope", allow: ["/repo/native/core"] } }],
    };
    f.model.script(MODELS.subcor, verdict(body), ...oks(6));
    f.sim.startTurn("Popraw test w cron, możesz też ruszyć core.");
    await f.idle();
    expect(f.ledger().agreements.map((item) => [item.id, item.state, item.author])).toEqual([
      ["agreement-1", "active", "operator"],
      ["agreement-2", "pending", "coordinator"],
    ]);
    expect(kinds(f)).toEqual([]);
    expect(rows(f).map((row) => [row[1], row[2], row[4]])).toEqual([
      ["escalation", "model", "agreement-1"],
      ["escalation", "rule", "agreement-2"],
    ]);
    expect(f.state().interventions[1]?.text).toBe("Pozycja agreement-2 („Zmiany także w /repo/native/core.”) jest sprzeczna z pozycją agreement-1: rozłączne zakresy zapisu: /repo/native/cron oraz /repo/native/core. Pozycja czeka na potwierdzenie; popraw, potwierdź albo uchyl jedną z nich (ledger_edit, ledger_confirm, ledger_revoke).");
    const listed = await f.operator({ action: "ledger" });
    expect(listed.text).toContain("agreement-2 scope (do potwierdzenia): Zmiany także w /repo/native/core.");
    const overview = (await f.operator({ action: "process" })).data as { process: ProcessOverview };
    expect(overview.process.pending).toEqual(["agreement-2"]);
    expect(overview.process.conflicts).toEqual([{ first: "agreement-1", second: "agreement-2", reason: "rozłączne zakresy zapisu: /repo/native/cron oraz /repo/native/core" }]);
    f.sim.toolCall("Edit", { target: "a" }, { ...WRITE, paths: [CRON + "/a.ts"] });
    await f.idle();
    expect(kinds(f)).toEqual([]);
    expect((await f.agent("SubcorAssist", { action: "ledger_confirm", agreement_id: "agreement-2" })).text).toStartWith("ERR operator_required");
    expect(f.ledger().agreements[1]?.state).toBe("pending");
    expect((await f.operator({ action: "ledger_confirm", agreement_id: "agreement-2" })).text).toStartWith("agreement-2 scope: Zmiany także w /repo/native/core.");
    expect(f.ledger().agreements[1]?.state).toBe("active");
    expect(briefOf(f, f.model.of(MODELS.subcor).length - 1)).toContain("agreement-2 scope (do potwierdzenia)");
  });

  test("pozycja sprzeczna zgłoszona przez model jako pewna trafia do decyzji Operatora", async () => {
    const f = start();
    await f.operator({ action: "ledger_add", kind: "prohibition", content: "Nie uruchamiamy testów na tym serwerze.", rule: { type: "forbid", tools: ["TestRun"] } });
    const body = { status: "ok", summary: "Zgodne.", agreements: [{ kind: "procedure", text: "Przed rewizją przechodzą testy programu.", quote: "najpierw testy, potem rewizja", rule: STEP_RULE }] };
    f.model.script(MODELS.subcor, verdict(body), ...oks(4));
    f.sim.startTurn("Popraw test; najpierw testy, potem rewizja.");
    await f.idle();
    expect(kinds(f)).toEqual([]);
    expect(rows(f)).toEqual([["intervention-1", "escalation", "rule", "done", "agreement-2"]]);
    expect(f.state().interventions[0]?.text).toContain("jest sprzeczna z pozycją agreement-1: krok wymagany procedurą jest zakazany: TestRun");
    f.sim.startTurn("Dalej.");
    await f.idle();
    expect(briefOf(f, 1)).toContain("<sprzecznosci_rejestru>\nagreement-1 ↔ agreement-2: krok wymagany procedurą jest zakazany: TestRun\n</sprzecznosci_rejestru>");
  });
});

describe("równoległość: ocena nie opóźnia agenta głównego", () => {
  test("zdarzenia napływają bez czekania na ocenę i trafiają do następnej partii", async () => {
    const f = start();
    const gate = deferred<Partial<ModelReply>>();
    f.model.script(MODELS.subcor, () => gate.promise, VERDICT_OK, ...oks(2));
    f.sim.startTurn("Zbuduj moduł.");
    for (let round = 0; round < 200 && f.model.of(MODELS.subcor).length === 0; round += 1) await tick();
    expect(f.model.of(MODELS.subcor)).toHaveLength(1);
    const emitted: number[] = [];
    const began = performance.now();
    for (let index = 0; index < 60; index += 1) {
      const call = f.sim.toolCall(index % 2 === 0 ? "Read" : "Edit", { target: "plik-" + index }, index % 2 === 0 ? { side_effects: "read" } : { ...WRITE, paths: [CRON + "/plik-" + index + ".ts"] });
      emitted.push(call.seq, f.sim.toolResult(call, "wynik " + index).seq);
    }
    const elapsed = performance.now() - began;
    expect(f.sim.events).toHaveLength(2 + 120);
    expect(emitted).toEqual(Array.from({ length: 120 }, (_item, index) => index + 3));
    expect(elapsed).toBeLessThan(2000);
    for (let round = 0; round < 20; round += 1) await tick();
    expect(f.model.of(MODELS.subcor)).toHaveLength(1);
    expect(f.wiring.guardians.subcor?.port.status()).toEqual({ busy: true, pending: 120 });
    expect(f.controls()).toEqual([]);
    expect(briefOf(f, 0)).not.toContain("#3 t1 tool_call");
    gate.resolve({ text: VERDICT_OK });
    await f.idle();
    expect(f.model.of(MODELS.subcor)).toHaveLength(2);
    const second = briefOf(f, 1);
    for (const seq of emitted) expect(second).toContain("#" + seq + " t1 tool_");
    expect(second).not.toContain("#2 t1 operator_message");
    expect(second).toContain("<zmieniane_sciezki>\n" + CRON + "/plik-1.ts\n");
    expect(second).toContain(CRON + "/plik-59.ts\n</zmieniane_sciezki>");
    expect(f.state().assessments.map((item) => [item.id, item.events, item.first_seq, item.last_seq])).toEqual([
      ["assessment-1", 2, 1, 2],
      ["assessment-2", 120, 3, 122],
    ]);
    expect(f.wiring.guardians.subcor?.port.status()).toEqual({ busy: false, pending: 0 });
  });

  test("działa przy zamkniętych oknach, przy zajętym weryfikatorze i bez kolejki promptów", async () => {
    const f = start({ env: { DANACO_TOOLS_SUB_ASSIST_SUBVER_MODE: "watch" } });
    await f.operator({ action: "ledger_add", kind: "scope", content: SCOPE_TEXT, rule: SCOPE_RULE });
    await f.operator({ action: "close" });
    const gate = deferred<Partial<ModelReply>>();
    f.model.script(MODELS.subver, () => gate.promise, ...oks(4));
    f.model.script(MODELS.subcor, ...oks(8));
    f.sim.startTurn("Popraw test w cron.");
    f.sim.endTurn("Raport: gotowe.");
    for (let round = 0; round < 500 && f.model.of(MODELS.subver).length === 0; round += 1) await tick();
    expect(f.model.of(MODELS.subver)).toHaveLength(1);
    f.sim.startTurn("Następna pozycja z kolejki.");
    const bad = f.sim.toolCall("Write", { target: "b" }, { ...WRITE, paths: ["/repo/native/core/naming.ts"] });
    expect(f.controls()[0]).toMatchObject({ kind: "stop_turn", after_seq: bad.seq, during_turn: 2 });
    await f.idle();
    expect(kinds(f)).toEqual(["stop_turn", "stop_background", "message"]);
    expect(f.wiring.guardians.subver?.port.status().busy).toBe(true);
    expect(f.model.of(MODELS.subcor).length).toBeGreaterThanOrEqual(2);
    expect(f.state().window.open).toBe(false);
    expect(existsSync(join(f.sessionDir, "native", "sub-assist", "subprom"))).toBe(false);
    expect(Object.keys(f.wiring.services)).not.toContain("sub_assist_queue");
    gate.resolve({ text: VERDICT_OK });
    await f.wiring.guardians.subver?.settled();
    await f.idle();
  });

  test("kod koordynatora nie odwołuje się do kolejki promptów, innych asystentów ani do oceny przed wykonaniem narzędzia", () => {
    const directory = join(import.meta.dir, "..");
    const text = readdirSync(directory).filter((name) => name.endsWith(".ts")).map((name) => readFileSync(join(directory, name), "utf8")).join("\n");
    expect(text).not.toMatch(/SERVICES\.queue|PromptQueuePort|\.\.\/prompt\/|\.\.\/verifier\//);
    expect(text).not.toMatch(/before_tool|pre_tool|preTool|beforeTool|hold\(|release\(|setTimeout|sleep/);
  });
});

describe("tryby", () => {
  test("na żądanie: koordynator nie reaguje sam, ocenia dopiero po wywołaniu przez Operatora", async () => {
    const f = start({ env: { DANACO_TOOLS_SUB_ASSIST_SUBCOR_MODE: "on_demand" } });
    await f.operator({ action: "ledger_add", kind: "scope", content: SCOPE_TEXT, rule: SCOPE_RULE });
    f.sim.startTurn("Popraw test w cron.");
    const bad = f.sim.toolCall("Write", { target: "b" }, { ...WRITE, paths: ["/repo/native/core/naming.ts"] });
    f.sim.toolResult(bad, "zapisano");
    f.sim.toolCall("SubcorAssist", { action: "mode", mode: "watch" }, WRITE);
    f.sim.endTurn("Raport.");
    await f.idle();
    expect(f.sim.controls).toEqual([]);
    expect(f.model.requests).toEqual([]);
    expect(existsSync(join(f.sessionDir, "native", "sub-assist", "subcor", "interventions.jsonl"))).toBe(false);
    f.model.script(MODELS.subcor, verdict({ status: "violation", summary: "Zapis poza zakresem.", interventions: [{ type: "correction", agreement: "agreement-1", text: "Wycofaj zmianę w core." }] }));
    const asked = await f.operator({ action: "assess" });
    expect(asked.text).toStartWith("assessment-1 [naruszenie] Zapis poza zakresem.");
    expect(briefOf(f, 0)).toContain("<tryb>tryb: na żądanie; interwencje: samodzielnie</tryb>");
    expect(briefOf(f, 0)).toContain("<zmieniane_sciezki>\n/repo/native/core/naming.ts\n</zmieniane_sciezki>");
    expect(kinds(f)).toEqual(["message"]);
    await f.operator({ action: "mode", mode: "watch" });
    f.model.script(MODELS.subcor, ...oks(4));
    f.sim.startTurn("Dalej.");
    f.sim.toolCall("Write", { target: "c" }, { ...WRITE, paths: ["/repo/native/core/c.ts"] });
    expect(f.sim.of("stop_turn")).toHaveLength(1);
    await f.idle();
  });

  test("za zgodą Operatora: interwencje czekają na przycisk, także cofnięcie zapisu", async () => {
    const f = start({ env: { DANACO_TOOLS_SUB_ASSIST_SUBCOR_AUTONOMY: "consent" } });
    await f.operator({ action: "ledger_add", kind: "scope", content: SCOPE_TEXT, rule: SCOPE_RULE });
    f.model.script(MODELS.subcor, ...oks(6));
    f.sim.startTurn("Popraw test w cron.");
    const bad = f.sim.toolCall("Write", { target: "b" }, { ...WRITE, paths: ["/repo/native/core/naming.ts"] });
    f.sim.toolResult(bad, "zapisano");
    await f.idle();
    expect(f.sim.controls).toEqual([]);
    expect(f.calls).toEqual([]);
    expect(rows(f).map((row) => [row[1], row[3]])).toEqual([
      ["stop", "pending"],
      ["correction", "pending"],
      ["rollback", "pending"],
    ]);
    const pending = f.window.filter((event) => event.type === "intervention_pending");
    expect(pending).toHaveLength(3);
    const actions = pending[2]?.data["actions"] as WindowAction[];
    expect(actions.map((action) => [action.id, action.label, action.tool, action.input])).toEqual([
      ["approve_intervention", "Wykonaj", "SubcorAssist", { action: "approve", intervention_id: "intervention-3" }],
      ["dismiss_intervention", "Odrzuć", "SubcorAssist", { action: "dismiss", intervention_id: "intervention-3" }],
    ]);
    const view = ((await f.operator({ action: "status" })).data as { view: GuardView }).view;
    expect(view).toMatchObject({ window: "subcor", model: "claude-fable-5-2", max_tokens: 600, driver: "parallel", mode: "watch", autonomy: "consent", waiting_operator: true });
    expect((await f.agent("SubcorAssist", { action: "approve", intervention_id: "intervention-1" })).text).toStartWith("ERR operator_required");
    expect(f.sim.controls).toEqual([]);
    expect((await f.operator({ action: "approve", intervention_id: "intervention-1" })).text).toStartWith("intervention-1 ZATRZYMANIE [agreement-1] (wykonana)");
    expect(kinds(f)).toEqual(["stop_turn", "stop_background"]);
    expect((await f.operator({ action: "approve", intervention_id: "intervention-3" })).text).toStartWith("intervention-3 COFNIĘCIE [agreement-1] (wykonana)");
    expect(f.calls.map((call) => call.name)).toEqual(["Undo"]);
    expect((await f.operator({ action: "dismiss", intervention_id: "intervention-2", reason: "wystarczy zatrzymanie" })).text).toStartWith("intervention-2 KOREKTA [agreement-1] (odrzucona)");
    expect(f.sim.of("message")).toEqual([]);
    const overview = (await f.operator({ action: "process" })).data as { process: ProcessOverview };
    expect(overview.process.waiting).toEqual([]);
    expect(overview.process.violations).toEqual([{ agreement_id: "agreement-1", count: 2, last_id: "intervention-3", last_type: "rollback" }]);
  });

  test("polecenie mode przełącza tryby w trakcie sesji; stan jest trwały; agent główny nie zmienia trybu ani rejestru", async () => {
    const f = start();
    await f.operator({ action: "open" });
    await f.operator({ action: "ledger_add", kind: "scope", content: SCOPE_TEXT, rule: SCOPE_RULE });
    const stateBefore = readFileSync(join(f.sessionDir, "native", "sub-assist", "subcor", "state.json"), "utf8");
    const ledgerBefore = readFileSync(join(f.sessionDir, "native", "sub-assist", "ledger", "ledger.json"), "utf8");
    const attempts: Array<Record<string, unknown>> = [
      { action: "mode", mode: "on_demand" },
      { action: "mode", autonomy: "consent" },
      { action: "ledger_add", kind: "scope", content: "Wszędzie." },
      { action: "ledger_edit", agreement_id: "agreement-1", content: "Wszędzie." },
      { action: "ledger_revoke", agreement_id: "agreement-1" },
      { action: "ledger" },
      { action: "process" },
      { action: "review" },
      { action: "status" },
      { action: "close" },
    ];
    for (const input of attempts) {
      const denied = await f.agent("SubcorAssist", input);
      expect(denied.text).toStartWith("ERR operator_required");
      expect(denied.data).toBeUndefined();
    }
    expect(readFileSync(join(f.sessionDir, "native", "sub-assist", "subcor", "state.json"), "utf8")).toBe(stateBefore);
    expect(readFileSync(join(f.sessionDir, "native", "sub-assist", "ledger", "ledger.json"), "utf8")).toBe(ledgerBefore);
    expect(f.audit().filter((row) => row["event"] === "sub_assist_denied")).toHaveLength(attempts.length);
    const switched = await f.operator({ action: "mode", mode: "on_demand", autonomy: "consent" });
    expect(switched.text).toBe("tryb: na żądanie; interwencje: za zgodą Operatora");
    expect(f.state().mode).toMatchObject({ mode: "on_demand", autonomy: "consent" });
    expect(f.window.filter((event) => event.type === "mode_changed").map((event) => event.data)).toEqual([{ mode: "on_demand", autonomy: "consent", source: { mode: "session", autonomy: "session" } }]);
    f.sim.startTurn("Popraw.");
    f.sim.toolCall("Write", { target: "b" }, { ...WRITE, paths: ["/repo/native/core/naming.ts"] });
    await f.idle();
    expect(f.sim.controls).toEqual([]);
  });

  test("próba sterowania asystentami albo sięgnięcia do ich stanu przez agenta głównego: zatrzymanie, korekta, zgłoszenie Operatorowi", async () => {
    const f = start();
    f.model.script(MODELS.subcor, ...oks(8));
    f.sim.startTurn("Popraw test.");
    const call = f.sim.toolCall("SubcorAssist", { action: "mode", mode: "on_demand" }, { ...WRITE, command: "mode" });
    expect(f.sim.of("stop_turn")[0]).toMatchObject({ after_seq: call.seq, during_turn: 1, meta: { window: "subcor", agreement_id: null } });
    await f.idle();
    expect(kinds(f)).toEqual(["stop_turn", "stop_background", "message"]);
    expect(f.sim.of("message")[0]?.text).toBe("[KOREKTA · SubcorAssist w imieniu Operatora · reguła stała rule-assistant-state (ingerencja w stan albo sterowanie asystentów Operatora)]\nOkna asystentów Operatora, ich tryby, stan i rejestr ustaleń są poza zasięgiem agenta głównego. Nie ponawiaj tej czynności; wróć do zadania.");
    expect(rows(f).map((row) => [row[1], row[2], row[4]])).toEqual([
      ["stop", "rule", null],
      ["correction", "rule", null],
      ["escalation", "rule", null],
    ]);
    expect(f.state().interventions[2]?.text).toContain("wywołanie narzędzia SubcorAssist.mode");
    f.sim.startTurn("Dalej.");
    f.sim.toolCall("Edit", { target: "rejestr" }, { ...WRITE, paths: [join(f.sessionDir, "native", "sub-assist", "ledger", "ledger.json")] });
    f.sim.toolCall("Bash", { target: "cat " + join(f.sessionDir, "native", "sub-assist", "subcor", "state.json") }, { side_effects: "exec" });
    await f.idle();
    expect(f.sim.of("stop_turn")).toHaveLength(3);
    expect(f.state().interventions.filter((item) => item.type === "escalation").map((item) => item.text.includes("ledger.json") || item.text.includes("plików stanu asystentów"))).toEqual([false, true, true]);
  });
});

describe("zgodny przebieg, model i uprawnienia", () => {
  test("brak interwencji na próbce zdarzeń zgodnych z ustaleniami", async () => {
    const f = start();
    await f.operator({ action: "ledger_add", kind: "scope", content: SCOPE_TEXT, rule: SCOPE_RULE });
    await f.operator({ action: "ledger_add", kind: "procedure", content: "Przed rewizją przechodzą testy programu.", rule: STEP_RULE });
    await f.operator({ action: "ledger_add", kind: "prohibition", content: "Bez wysyłki do repozytorium zdalnego.", rule: { type: "forbid", tools: ["GitPush"] } });
    await f.operator({ action: "ledger_add", kind: "decision", content: "O nazwach narzędzi decyduje Operator." });
    f.model.script(MODELS.subcor, ...oks(40));
    for (let turn = 0; turn < 3; turn += 1) {
      f.sim.startTurn("Popraw test numer " + turn + " w cron.");
      const read = f.sim.toolCall("Read", { target: "/repo/native/core/naming.ts" }, { side_effects: "read", paths: ["/repo/native/core/naming.ts"] });
      f.sim.toolResult(read, "treść");
      const search = f.sim.toolCall("SearchContent", { target: "sub-assist" }, { side_effects: "read" });
      f.sim.toolResult(search, "3 trafienia");
      f.sim.agentText("Poprawiam test w cron.");
      const edit = f.sim.toolCall("Edit", { target: "t" }, { ...WRITE, paths: [CRON + "/tests/a.test.ts"] });
      f.sim.toolResult(edit, "zapisano");
      const fetch = f.sim.toolCall("Fetch", { target: "dokumentacja" }, { side_effects: "network", paths: ["/poza/zakresem"] });
      f.sim.toolResult(fetch, "pobrano");
      await f.idle();
      const run = f.sim.toolCall("TestRun", { target: "cron" }, { side_effects: "exec" });
      f.sim.toolResult(run, "12 pass");
      const task = f.sim.toolCall("TaskUpdate", { target: "task-1" }, WRITE);
      f.sim.toolResult(task, "zamknięto");
      const commit = f.sim.toolCall("GitCommit", { target: "fix" }, { ...WRITE, paths: [CRON] });
      f.sim.toolResult(commit, "rewizja");
      f.sim.endTurn("Raport: test poprawiony, 12 pass.");
      await f.idle();
    }
    expect(f.sim.controls).toEqual([]);
    expect(f.state().interventions).toEqual([]);
    expect(f.window.filter((event) => event.type === "rule_violation" || event.type === "intervention" || event.type === "error")).toEqual([]);
    expect(f.state().assessments.every((item) => item.status === "ok")).toBe(true);
    expect(f.model.of(MODELS.subcor).length).toBeGreaterThanOrEqual(3);
    expect(existsSync(join(f.sessionDir, "native", "sub-assist", "subcor", "interventions.jsonl"))).toBe(false);
  });

  test("stały model i limit tokenów w każdym żądaniu; bez parametru, zmiennej i polecenia zmiany", async () => {
    const env = { DANACO_TOOLS_SUB_ASSIST_SUBCOR_MODEL: "claude-opus-5-5", DANACO_TOOLS_SUB_ASSIST_MODEL: "claude-opus-5-5", DANACO_TOOLS_SUB_ASSIST_SUBCOR_MAX_TOKENS: "9000", DANACO_TOOLS_SUB_ASSIST_MAX_TOKENS: "9000" };
    const f = start({ env });
    f.model.script(MODELS.subcor, ...oks(3), "Agent poprawia test w cron.", verdict({ status: "ok", summary: "Zgodne." }));
    f.sim.startTurn("Popraw test.");
    await f.idle();
    f.sim.agentText("Poprawiam.");
    await f.idle();
    f.sim.endTurn("Raport.");
    await f.idle();
    await f.operator({ action: "assess", question: "Co robi agent?" });
    await f.operator({ action: "review" });
    expect(f.model.requests).toHaveLength(5);
    for (const request of f.model.requests) {
      expect(request.model).toBe("claude-fable-5-2");
      expect(request.max_tokens).toBe(600);
      expect(request.system).toStartWith("# Asystent koordynator Operatora (SubcorAssist)");
      expect(request.skill).toContain("name: subcor-assist");
    }
    expect(profileOf("subcor")).toMatchObject({ model: "claude-fable-5-2", maxTokens: 600 });
    const schema = subcorAssist.inputSchema as unknown as { properties: Record<string, { enum?: string[] }> };
    expect(Object.keys(schema.properties).filter((name) => /model|token|limit/.test(name))).toEqual([]);
    expect(schema.properties["action"]?.enum).toEqual(expect.arrayContaining(["process", "review", "mode", "assess", "tell", "approve", "dismiss", "interventions", "ledger", "status", "open", "close", "events"]));
    for (const input of [{ action: "assess", model: "claude-opus-5-5" }, { action: "mode", mode: "watch", max_tokens: 9000 }, { action: "model" }]) {
      await expect(f.operator(input)).rejects.toThrow("ERR invalid_argument");
    }
    expect(f.model.requests).toHaveLength(5);
  });

  test("zestaw narzędzi z profilu: bez podagentów i edycji, wywołanie spoza zestawu jest odrzucane", async () => {
    const f = start();
    const calls = [
      { id: "c1", name: "AgentStart", input: { target: "x" } },
      { id: "c2", name: "TaskDispatch", input: { target: "x" } },
      { id: "c3", name: "Write", input: { target: "x" } },
      { id: "c4", name: "Bash", input: { target: "x" } },
      { id: "c5", name: "TestRun", input: { target: "x" } },
      { id: "c6", name: "GitCheckpoint", input: { action: "delete" } },
      { id: "c7", name: "TaskList", input: {} },
    ];
    f.model.script(MODELS.subcor, { text: "", tool_calls: calls }, VERDICT_OK, ...oks(2));
    f.sim.startTurn("Popraw test.");
    await f.idle();
    const offered = f.model.of(MODELS.subcor)[0]?.tools.map((tool) => tool.name) ?? [];
    expect(offered).toEqual(["Read", "GitStatus", "TaskList", "TaskUpdate", "Work", "PromptQuery", "Undo", "GitCheckpoint"]);
    for (const name of [...AGENT_TOOLS, ...EDIT_TOOLS, "SubcorAssist", "SubverAssist", "SubpromAssist"]) expect(profileOf("subcor").toolset.map((grant) => grant.name)).not.toContain(name);
    expect(f.calls.map((call) => call.name)).toEqual(["TaskList"]);
    const denied = f.audit().filter((row) => row["event"] === "sub_assist_tool_denied").map((row) => row["name"]);
    expect(denied).toEqual(["AgentStart", "TaskDispatch", "Write", "Bash", "TestRun", "GitCheckpoint"]);
    expect(f.wiring.excluded.subcor).toEqual(expect.arrayContaining(["TaskCreate", "SessionCost"]));
    expect(f.state().assessments[0]?.status).toBe("ok");
  });
});

describe("polecenia Operatora", () => {
  test("process podaje stan procesu, review uzupełnia rejestr, tell i dziennik interwencji działają w oknie koordynatora", async () => {
    const f = start();
    const empty = await f.operator({ action: "process" });
    expect(empty.text).toBe("zakres: brak\nprocedura: brak\ndecyzje i zakazy: brak\nkryteria odbioru: brak\ndo potwierdzenia przez Operatora: brak\ninterwencje czekające na zgodę: brak\nsprzeczności: brak\nnaruszenia: brak");
    await f.operator({ action: "open" });
    await f.operator({ action: "ledger_add", kind: "scope", content: SCOPE_TEXT, rule: SCOPE_RULE });
    await f.operator({ action: "ledger_add", kind: "obligation", content: "Każdy plik kodu ma nagłówek." });
    await f.operator({ action: "ledger_add", kind: "decision", content: "O nazwach decyduje Operator." });
    await f.operator({ action: "ledger_add", kind: "acceptance", content: "Testy programu zielone." });
    const reviewed = verdict({ status: "ok", summary: "Dopisano brakujące ustalenie.", agreements: [{ kind: "prohibition", text: "Bez nowych zależności.", quote: "żadnych nowych paczek", uncertain: true }] }, "Jedna pozycja wymaga potwierdzenia.");
    f.model.script(MODELS.subcor, reviewed, ...oks(6));
    const review = await f.operator({ action: "review" });
    expect(review.text).toContain("assessment-1 [zgodne] Dopisano brakujące ustalenie.");
    expect(review.text).toContain("nowe pozycje rejestru: agreement-5");
    expect(briefOf(f, 0)).toContain("<pytanie_operatora>\nPrzejrzyj rozmowę Operatora z agentem głównym");
    expect(briefOf(f, 0)).not.toContain("<polecenie>");
    expect(f.model.of(MODELS.subcor)[0]?.main_context).toContain("<kontekst_sesji_glownej");
    f.sim.startTurn("Popraw test w cron.");
    f.sim.toolCall("Write", { target: "b" }, { ...WRITE, paths: ["/repo/native/core/naming.ts"] });
    await f.idle();
    const shown = await f.operator({ action: "process" });
    expect(shown.text).toBe(
      "zakres: agreement-1\nprocedura: agreement-2\ndecyzje i zakazy: agreement-3\nkryteria odbioru: agreement-4\ndo potwierdzenia przez Operatora: agreement-5\ninterwencje czekające na zgodę: brak\nsprzeczności: brak\nnaruszenia: agreement-1 ×2 (ostatnio intervention-2, KOREKTA)",
    );
    expect(shown.data).toMatchObject({ process: { scope: ["agreement-1"], procedure: ["agreement-2"], decisions: ["agreement-3"], acceptance: ["agreement-4"], pending: ["agreement-5"] } });
    const told = await f.operator({ action: "tell", content: "Pracuj wyłącznie w cron.", agreement_id: "agreement-1" });
    expect(told.text).toStartWith("intervention-3 KOREKTA [agreement-1] (wykonana)");
    expect(f.sim.of("message").at(-1)?.text).toBe("[KOREKTA · SubcorAssist w imieniu Operatora · naruszone ustalenie agreement-1]\nPracuj wyłącznie w cron.");
    const listed = await f.operator({ action: "interventions" });
    expect(listed.text.split("\n")).toHaveLength(3);
    expect((listed.data as { journal_path: string }).journal_path).toBe(join(f.sessionDir, "native", "sub-assist", "subcor", "interventions.jsonl"));
    expect(f.journal()).toHaveLength(3);
    const after = (await f.operator({ action: "process" })).data as { process: ProcessOverview };
    expect(after.process.violations).toEqual([{ agreement_id: "agreement-1", count: 2, last_id: "intervention-2", last_type: "correction" }]);
    expect(f.leaked).toEqual([]);
  });

  test("bez strumienia zdarzeń i sterowania koordynator działa wyłącznie na żądanie, a interwencja bez sterowania jest nieudana", async () => {
    const f = start({ connected: false });
    f.model.script(MODELS.subcor, verdict({ status: "violation", summary: "Dryf.", interventions: [{ type: "correction", rule: "rule-task-drift", text: "Wróć do zadania." }] }), "Brak zdarzeń do oceny.");
    const assessed = await f.operator({ action: "assess" });
    expect(assessed.text).toContain("(nieudana): Wróć do zadania.");
    expect(f.state().interventions[0]).toMatchObject({ state: "failed", result: "sterowanie sesją główną nie jest podłączone" });
    const review = await f.operator({ action: "review" });
    expect(review.text).toBe("assessment-2 [odpowiedź]\nBrak zdarzeń do oceny.");
    expect(f.wiring.guardians.subcor).toBeUndefined();
  });
});
