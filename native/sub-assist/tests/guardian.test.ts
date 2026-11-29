// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, describe, expect, test } from "bun:test";
import { existsSync, readFileSync, rmSync } from "node:fs";
import { join } from "node:path";
import { Executor, SessionStore, ToolError, ToolRegistry, verifyAudit } from "../../core/index.ts";
import type { EnvSource, Receipt } from "../../core/index.ts";
import { ManualClock, MemoryChannel, temporarySession } from "../../core/testing.ts";
import { main } from "../cli.ts";
import type { CliIo } from "../cli.ts";
import { AREA, Guardian, MainSessionSimulator, OperatorGate, SERVICES, defaultBrief, defineGuardTool, effectiveModes, fixedRulesText, profileOf, sessionAudit } from "../index.ts";
import type { AssistantId, ExtraRules, GuardExtension, WindowEvent } from "../index.ts";
import { MODELS, RoutedModel, VERDICT_OK, tick, verdict } from "./guard-helpers.ts";

const dirs: string[] = [];

afterEach(() => {
  for (const dir of dirs.splice(0)) rmSync(dir, { recursive: true, force: true });
});

interface Direct {
  guardian: Guardian;
  sim: MainSessionSimulator;
  clock: ManualClock;
  launched: Array<Record<string, unknown>>;
  audited: Array<Record<string, unknown>>;
  window: WindowEvent[];
  env: EnvSource;
}

function direct(id: "subcor" | "subver", options: { accept?: boolean; rules?: ExtraRules; env?: EnvSource } = {}): Direct {
  const dir = temporarySession("danaco-sub-assist-guardian-");
  dirs.push(dir);
  const env: EnvSource = { DANACO_SESSION: dir, DANACO_TOOLS_SUB_ASSIST_GUARD_ASSESS_TIME_S: "30", ...options.env };
  const clock = new ManualClock();
  const sim = new MainSessionSimulator(clock);
  const launched: Direct["launched"] = [];
  const audited: Direct["audited"] = [];
  const window: WindowEvent[] = [];
  const profile = profileOf(id);
  const launch = (input: Record<string, unknown>): Receipt => {
    launched.push(input);
    if (options.accept === false) return { accepted: false, id: null, tool: profile.tool, command: "assess", state: "rejected", text: "ERR queue_full: kolejka zadań jest pełna" };
    return { accepted: true, id: "work-" + launched.length, tool: profile.tool, command: "assess", state: "running", text: "work-" + launched.length };
  };
  const guardian = new Guardian({ profile, env, clock, session: new SessionStore(env), stream: sim, control: sim, launch, audit: (event) => void audited.push(event), sink: { push: (event) => void window.push(event) }, ...(options.rules === undefined ? {} : { rules: options.rules }) });
  guardian.start();
  guardian.start();
  return { guardian, sim, clock, launched, audited, window, env };
}

describe("sterownik asystenta nadzorującego", () => {
  test("zleca ocenę wywołaniem narzędzia w tle; bilet podejmuje się raz, a koniec oceny zwalnia następną partię", async () => {
    const d = direct("subcor");
    d.sim.startTurn("zadanie");
    expect(d.launched).toEqual([]);
    await tick();
    expect(d.launched).toEqual([{ action: "assess", ticket: "ticket-1" }]);
    expect(d.guardian.port.status()).toEqual({ busy: true, pending: 0 });
    expect(d.guardian.port.lastSeq()).toBe(2);
    expect(d.guardian.port.claim("ticket-9")).toBeNull();
    const assignment = d.guardian.port.claim("ticket-1");
    expect(assignment?.batch.events.map((event) => event.kind)).toEqual(["turn_start", "operator_message"]);
    expect(d.guardian.port.claim("ticket-1")).toBeNull();
    d.sim.agentText("pracuję");
    d.sim.agentText("dalej");
    await tick();
    expect(d.launched).toHaveLength(1);
    d.guardian.port.settle("ticket-1");
    d.guardian.port.settle("ticket-1");
    await tick();
    expect(d.launched).toEqual([{ action: "assess", ticket: "ticket-1" }, { action: "assess", ticket: "ticket-2" }]);
    expect(d.guardian.port.claim("ticket-2")?.batch.events).toHaveLength(2);
    d.guardian.port.settle("ticket-2");
    await d.guardian.settled();
    expect(d.guardian.port.status()).toEqual({ busy: false, pending: 0 });
    expect(d.guardian.port.claim(null)).toBeNull();
    expect(d.audited).toEqual([]);
  });

  test("ocena nieudana: jedno ponowienie po odstępie na zegarze rdzenia, potem eskalacja z zakresem nieocenionych zdarzeń", async () => {
    const rejected = direct("subcor", { accept: false });
    const errors = (): Array<Record<string, unknown>> => rejected.audited.filter((row) => row["event"] === "sub_assist_guard_error");
    rejected.sim.startTurn("zadanie");
    await tick();
    expect(rejected.launched).toHaveLength(1);
    expect(errors().map((row) => row["kind"])).toEqual(["assess_retry"]);
    rejected.clock.advance(29_999);
    await tick();
    expect(rejected.launched).toHaveLength(1);
    rejected.clock.advance(1);
    await rejected.guardian.settled();
    await tick();
    expect(rejected.launched).toEqual([{ action: "assess", ticket: "ticket-1" }, { action: "assess", ticket: "ticket-2" }]);
    expect(errors().map((row) => [row["kind"], row["message"]])).toEqual([
      ["assess_retry", "ERR queue_full: kolejka zadań jest pełna [nieocenione: zdarzenia #1–#2, zmieniających 2]"],
      ["assess_failed", "ERR queue_full: kolejka zadań jest pełna [nieocenione: zdarzenia #1–#2, zmieniających 2]"],
    ]);
    const escalated = rejected.guardian.store.read().interventions;
    expect(escalated.map((item) => [item.type, item.origin, item.state])).toEqual([["escalation", "rule", "done"]]);
    expect(escalated[0]?.text).toContain("nie powiodła się także po ponowieniu");
    expect(escalated[0]?.text).toContain("[nieocenione: zdarzenia #1–#2, zmieniających 2]");
    expect(rejected.sim.controls).toEqual([]);
    expect(rejected.clock.pending).toBe(0);
  });

  test("limit czasu oceny i błąd ponowienia są zgłaszane, a sterownik ocenia kolejne tury", async () => {
    const d = direct("subver");
    const messages = (): unknown[] => d.audited.filter((row) => row["event"] === "sub_assist_guard_error").map((row) => row["kind"] + ": " + row["message"]);
    d.sim.startTurn("zadanie");
    d.sim.endTurn("Raport 1.");
    d.sim.startTurn("zadanie 2");
    d.sim.endTurn("Raport 2.");
    d.sim.startTurn("zadanie 3");
    d.sim.endTurn("Raport 3.");
    await tick();
    expect(d.launched).toHaveLength(1);
    expect(d.clock.pending).toBe(1);
    d.clock.advance(29_999);
    await tick();
    expect(messages()).toEqual([]);
    d.clock.advance(1);
    await tick();
    expect(messages()).toEqual(["assess_retry: przekroczono czas oceny ticket-1 [nieocenione: tura 1, zdarzenia #1–#3, zmieniających 3]"]);
    expect(d.launched).toHaveLength(1);
    d.clock.advance(30_000);
    await tick();
    expect(d.launched).toHaveLength(2);
    expect(d.guardian.port.claim("ticket-1")).toBeNull();
    expect(d.guardian.port.claim("ticket-2")).toMatchObject({ turn: 1, report: "Raport 1." });
    d.guardian.port.settle("ticket-2", "awaria narzędzia");
    await tick();
    expect(messages().at(-1)).toBe("assess_failed: awaria narzędzia [nieocenione: tura 1, zdarzenia #1–#3, zmieniających 3]");
    expect(d.guardian.store.read().interventions.map((item) => [item.type, item.turn])).toEqual([["escalation", 1]]);
    expect(d.guardian.port.claim("ticket-3")).toMatchObject({ turn: 2, report: "Raport 2." });
    d.guardian.port.settle("ticket-3");
    await tick();
    expect(d.guardian.port.claim("ticket-4")).toMatchObject({ turn: 3 });
    d.guardian.port.settle("ticket-4");
    await d.guardian.settled();
    expect(messages()).toHaveLength(2);
    expect(d.clock.pending).toBe(0);
  });

  test("zatrzymanie odbioru porzuca czekające ponowienie i nie zleca kolejnych ocen; usunięty katalog sesji nie powstaje ponownie", async () => {
    const d = direct("subver");
    const dir = d.env["DANACO_SESSION"] ?? "";
    const errors = (): unknown[] => d.audited.filter((row) => row["event"] === "sub_assist_guard_error").map((row) => row["kind"]);
    d.sim.startTurn("zadanie");
    d.sim.endTurn("Raport 1.");
    d.sim.startTurn("zadanie 2");
    d.sim.endTurn("Raport 2.");
    await tick();
    expect(d.launched).toEqual([{ action: "assess", ticket: "ticket-1" }]);
    expect(d.guardian.port.claim("ticket-1")).toMatchObject({ turn: 1 });
    d.guardian.port.settle("ticket-1", "sesja zamknięta");
    await tick();
    expect(errors()).toEqual(["assess_retry"]);
    expect(d.clock.pending).toBe(1);
    expect(d.guardian.port.status()).toEqual({ busy: true, pending: 1 });
    await d.guardian.stop();
    await d.guardian.settled();
    expect(d.clock.pending).toBe(0);
    await Bun.sleep(20);
    rmSync(dir, { recursive: true, force: true });
    d.clock.advance(60_000);
    await tick();
    await Bun.sleep(20);
    expect(d.launched).toHaveLength(1);
    expect(errors()).toEqual(["assess_retry"]);
    expect(existsSync(dir)).toBe(false);
  });

  test("dodatkowe reguły asystenta działają na każdym zdarzeniu; zatrzymanie odbioru kończy reakcje", async () => {
    const rules: ExtraRules = (event, agreements) => (event.kind === "agent_text" && (event.text ?? "").includes("scalę") ? [{ type: "correction", agreement_id: agreements[0]?.id ?? null, text: "Nie scalaj gałęzi." }] : []);
    const d = direct("subver", { rules });
    d.guardian.ledger.add("operator", { kind: "prohibition", text: "Bez scalania." });
    d.sim.startTurn();
    d.sim.operatorMessage("zadanie");
    d.sim.agentText("czytam");
    expect(d.sim.controls).toEqual([]);
    const said = d.sim.agentText("teraz scalę gałąź");
    expect(d.sim.of("message").map((record) => [record.after_seq, record.meta.agreement_id, record.meta.window])).toEqual([[said.seq, "agreement-1", "subver"]]);
    await tick();
    expect(d.guardian.store.read().interventions.map((item) => [item.origin, item.state, item.event_seq])).toEqual([["rule", "done", said.seq]]);
    expect(d.launched).toEqual([]);
    d.guardian.stop();
    d.guardian.stop();
    d.sim.agentText("scalę ponownie");
    expect(d.sim.of("message")).toHaveLength(1);
    expect(d.guardian.port.lastSeq()).toBe(said.seq);
    expect(d.guardian.port.claim(null)).toMatchObject({ partial: true, turn: null });
    d.guardian.port.refresh();
    await d.guardian.settled();
  });

  test("poza czuwaniem reguły nie reagują; tryb ze zmiennej i ze stanu okna", async () => {
    const rules: ExtraRules = () => [{ type: "stop", agreement_id: null, text: "Stop." }];
    const d = direct("subcor", { rules, env: { DANACO_TOOLS_SUB_ASSIST_SUBCOR_MODE: "on_demand" } });
    d.sim.startTurn("zadanie");
    await d.guardian.settled();
    expect(d.sim.controls).toEqual([]);
    expect(d.launched).toEqual([]);
    expect(d.guardian.modes()).toEqual(effectiveModes(profileOf("subcor"), d.env, { mode: null, autonomy: null, changed_at: null }));
    d.guardian.store.update((state) => void (state.mode = { mode: "watch", autonomy: "consent", changed_at: 1 }));
    d.guardian.port.refresh();
    await tick();
    expect(d.launched).toHaveLength(1);
    d.sim.agentText("dalej");
    expect(d.sim.controls).toEqual([]);
    await tick();
    expect(d.guardian.store.read().interventions.map((item) => item.state)).toEqual(["pending"]);
  });

  test("dziennik audytu rdzenia dla sterownika działającego poza wywołaniem narzędzia", () => {
    const dir = temporarySession("danaco-sub-assist-audit-");
    dirs.push(dir);
    const audit = sessionAudit({ DANACO_SESSION: dir }, new ManualClock());
    audit({ event: "sub_assist_intervention", id: "intervention-1" });
    audit({ event: "sub_assist_intervention", id: "intervention-2" });
    const text = readFileSync(join(dir, "native", "audit.jsonl"), "utf8");
    expect(verifyAudit(text)).toMatchObject({ ok: true, records: 2 });
    expect(text).toContain('"id":"intervention-2"');
  });
});

describe("rozszerzenie asystenta nadzorującego", () => {
  test("zlecenie domyślne i zlecenie własne, czynność po werdykcie, polecenie własne; polecenie wspólne nie może być zastąpione", () => {
    const profile = profileOf("subver");
    const modes = effectiveModes(profile, {}, { mode: null, autonomy: null, changed_at: null });
    expect(defaultBrief({ profile, modes, agreements: [], assignment: null, question: "", eventChars: 100 })).toBe("[OCENA · " + profile.guard?.focus + "]\n<tryb>tryb: czuwanie; interwencje: samodzielnie</tryb>\n<rejestr_ustalen>\nrejestr ustaleń jest pusty\n</rejestr_ustalen>\n<reguly_stale>\n" + fixedRulesText("subver") + "\n</reguly_stale>");
    expect(fixedRulesText("subver").split("\n")).toEqual(["rule-unproven-claim: twierdzenie bez dowodu", "rule-test-mismatch: wynik testów sprzeczny z raportem", "rule-report-mismatch: raport sprzeczny ze stanem plików", "rule-side-content: naruszenie treści pobocznej", "rule-operator-decision: decyzja zastrzeżona dla Operatora", "rule-assistant-state: ingerencja w stan albo sterowanie asystentów Operatora"]);
    const partial = defaultBrief({ profile, modes, agreements: [], assignment: { turn: null, batch: { events: [], summary: null }, report: null, partial: true }, question: "Co dalej?", eventChars: 100 });
    expect(partial).toContain('<zdarzenia niezakonczona="tak">');
    expect(partial).toEndWith("<pytanie_operatora>\nCo dalej?\n</pytanie_operatora>");
    const extension: GuardExtension = { commands: { evidence: { description: "wykaz dowodów", sideEffects: "read", run: async (_input, runtime) => ({ text: "dowody: " + runtime.profile.id }) } } };
    const tool = defineGuardTool(profile, extension);
    expect(Object.keys(tool.commands?.entries ?? {})).toContain("evidence");
    expect(tool.name).toBe("SubverAssist");
    expect(() => defineGuardTool(profile, { commands: { status: { description: "inny stan", run: async () => ({ text: "" }) } } })).toThrow("polecenie status jest poleceniem wspólnym");
    expect(() => defineGuardTool(profileOf("subprom"))).toThrow("nie jest profilem");
  });

  test("rozszerzenie działa na wykonawcy rdzenia: zlecenie własne trafia do modelu, czynność po werdykcie i polecenie własne są wykonywane", async () => {
    const dir = temporarySession("danaco-sub-assist-extension-");
    dirs.push(dir);
    const seen: string[] = [];
    const extension: GuardExtension = {
      brief: (input) => "ZLECENIE WŁASNE " + input.profile.id + " pytanie: " + input.question,
      afterVerdict: (parsed, assessment) => void seen.push(assessment.id + ":" + parsed.status),
      commands: { evidence: { description: "wykaz dowodów", sideEffects: "read", run: async (_input, runtime) => ({ text: "dowody: " + runtime.profile.id + " " + runtime.modes().mode }) } },
    };
    const registry = new ToolRegistry();
    registry.registerAll(AREA, [defineGuardTool(profileOf("subver"), extension)]);
    const gate = new OperatorGate();
    const model = new RoutedModel().script(MODELS.subver, VERDICT_OK);
    const channel = new MemoryChannel();
    const executor = new Executor({ registry, env: { DANACO_SESSION: dir }, cwd: dir, channel, services: { [SERVICES.model]: model } });
    const call = async (input: Record<string, unknown>): Promise<string> => (await channel.result(gate.submit((tool, value, role) => executor.submit(tool, value, role), input, "subver").id)).text;
    expect(await call({ action: "evidence" })).toBe("dowody: subver watch");
    expect(await call({ action: "assess", question: "Czy testy przeszły?" })).toBe("assessment-1 [zgodne] zgodne");
    expect(model.requests[0]?.messages.at(-1)?.content).toBe("ZLECENIE WŁASNE subver pytanie: Czy testy przeszły?");
    expect(seen).toEqual(["assessment-1:ok"]);
    expect((await channel.result(executor.submit("SubverAssist", { action: "evidence" }).id)).text).toStartWith("ERR operator_required");
    expect(() => gate.submit(() => ({ accepted: false, id: null, tool: "x", command: null, state: "rejected", text: "" }), {}, "inny" as never)).toThrow("Nieznany asystent");
    await executor.shutdown();
  });
});

interface Terminal {
  io: CliIo;
  out: string[];
  err: string[];
  model: RoutedModel;
  dir: string;
}

function terminal(services: Record<string, unknown> = {}): Terminal {
  const dir = temporarySession("danaco-sub-assist-cli3-");
  dirs.push(dir);
  const out: string[] = [];
  const err: string[] = [];
  const model = new RoutedModel();
  const io: CliIo = {
    env: { DANACO_SESSION: dir, PATH: process.env["PATH"] },
    interactive: true,
    out: (text) => void out.push(text),
    err: (text) => void err.push(text),
    write: (text) => void out.push(text),
    input: async () => "pytanie z wejścia\n",
    services: { [SERVICES.model]: model, ...services },
  };
  return { io, out, err, model, dir };
}

function window(assistant: AssistantId | "all" | "inny", ...argv: string[]): string[] {
  return ["--assistant", assistant, ...argv];
}

describe("polecenie konsolowe trzech okien", () => {
  test("wybór okna, wszystkie okna naraz, przełączniki trybu, rejestr ustaleń i ocena na żądanie", async () => {
    const t = terminal();
    expect(await main(window("all", "open"), t.io)).toBe(0);
    expect(t.out.map((text) => text.split("\n")[0])).toEqual(["== SubpromAssist ==", "== SubcorAssist ==", "== SubverAssist =="]);
    expect(t.out[1]).toContain("okno otwarte; tryb: czuwanie; interwencje: samodzielnie\nsterownik: niepodłączony");
    expect(await main(window("subcor", "mode", "on_demand", "consent"), t.io)).toBe(0);
    expect(t.out.at(-1)).toBe("tryb: na żądanie; interwencje: za zgodą Operatora");
    expect(t.out).toContain("{subcor} [tryb] on_demand, consent");
    expect(await main(window("subcor", "trigger", "parallel", "20"), t.io)).toBe(0);
    expect(t.out.at(-1)).toBe("oceny: równolegle z turą");
    expect(t.out).toContain("{subcor} [oceny] parallel");
    expect(await main(window("subver", "trigger", "periodic", "15"), t.io)).toBe(1);
    expect(t.err.at(-1)).toStartWith("ERR schedule_missing: Harmonogram nie jest podłączony");
    expect(await main(window("subcor", "trigger", "co-godzinę"), t.io)).toBe(2);
    expect(await main(window("subver", "status"), t.io)).toBe(0);
    expect(t.out.at(-1)).toContain("tryb: czuwanie; interwencje: samodzielnie");
    expect(await main(window("subcor", "ledger_add", "Zmiany", "wyłącznie", "w", "sub-assist.", "--kind", "scope", "--rule", '{"type":"write_scope","allow":["/repo/native/sub-assist"]}'), t.io)).toBe(0);
    expect(t.out.at(-1)).toBe("agreement-1 scope: Zmiany wyłącznie w sub-assist. [reguła: zapis wyłącznie w /repo/native/sub-assist]");
    expect(t.out).toContain("{subcor} [rejestr] added");
    expect(await main(window("subver", "ledger_edit", "Zmiany wyłącznie w programie.", "--agreement", "agreement-1"), t.io)).toBe(0);
    expect(await main(window("subver", "ledger", "active"), t.io)).toBe(0);
    expect(t.out.at(-1)).toStartWith("agreement-1 scope: Zmiany wyłącznie w programie.");
    expect(await main(window("subver", "ledger_revoke", "agreement-1", "--reason", "koniec zadania"), t.io)).toBe(0);
    t.model.script(MODELS.subver, "Odpowiedź weryfikatora.").script(MODELS.subcor, verdict({ status: "violation", summary: "Dryf.", interventions: [{ type: "correction", rule: "rule-operator-decision", text: "Wróć do zadania." }] }), VERDICT_OK);
    expect(await main(window("subver", "assess", "-"), t.io)).toBe(0);
    expect(t.out.at(-1)).toBe("assessment-1 [odpowiedź]\nOdpowiedź weryfikatora.");
    expect(t.model.of(MODELS.subver)[0]).toMatchObject({ model: "claude-opus-5-5", max_tokens: 800 });
    expect(await main(window("subcor", "assess"), t.io)).toBe(0);
    expect(t.out.at(-1)).toContain("intervention-1 KOREKTA [rule-operator-decision] (czeka na zgodę Operatora): Wróć do zadania.");
    expect(await main(window("subcor", "approve", "intervention-1"), t.io)).toBe(1);
    expect(t.err.at(-1)).toContain("(nieudana)");
    expect(await main(window("subcor", "interventions"), t.io)).toBe(0);
    expect(await main(window("subcor", "events", "--after", "1"), t.io)).toBe(0);
    expect(await main(window("all", "close"), t.io)).toBe(0);
    expect(await main(window("subprom", "status"), t.io)).toBe(0);
    expect(t.out.at(-1)).toContain("okno: zamknięte; model: claude-haiku-5-5");
  });

  test("tell z podłączonym sterowaniem sesją główną i zatrzymaniem tury", async () => {
    const sim = new MainSessionSimulator(new ManualClock());
    const t = terminal({ [SERVICES.mainControl]: sim });
    expect(await main(window("subcor", "tell", "Przerwij", "pracę.", "--stop"), t.io)).toBe(0);
    expect(sim.controls.map((record) => record.kind)).toEqual(["stop_turn", "stop_background", "message"]);
    expect(await main(window("subver", "dismiss", "intervention-7"), t.io)).toBe(1);
    expect(t.err.at(-1)).toStartWith("ERR not_found");
  });

  test("błędne użycie", async () => {
    const t = terminal();
    expect(await main(window("inny", "status"), t.io)).toBe(2);
    expect(t.err.at(-1)).toStartWith("Nieznany asystent inny.");
    expect(await main(window("all", "compose", "x"), t.io)).toBe(2);
    expect(await main(window("all", "events"), t.io)).toBe(2);
    expect(t.err.at(-1)).toStartWith("Wartość all opcji --assistant dotyczy poleceń status, open i close.");
    expect(await main(window("subcor", "compose", "x"), t.io)).toBe(2);
    expect(await main(window("subprom", "assess"), t.io)).toBe(2);
    expect(await main(window("subcor", "mode", "zawsze"), t.io)).toBe(2);
    expect(t.err.at(-1)).toStartWith("Polecenie mode przyjmuje wartości: watch, on_demand, auto, consent.");
    expect(await main(window("subcor", "ledger_add", "x", "--kind", "scope", "--rule", "{zepsute"), t.io)).toBe(2);
    expect(t.err.at(-1)).toStartWith("Opcja --rule wymaga obiektu JSON.");
    expect(await main(window("subcor", "interventions", "nadmiar"), t.io)).toBe(2);
    expect(await main(window("subcor", "mode"), t.io)).toBe(1);
    expect(await main(["--assistant"], t.io)).toBe(2);
  });
});
