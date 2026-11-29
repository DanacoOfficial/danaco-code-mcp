// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, describe, expect, test } from "bun:test";
import { ManualClock } from "../../core/testing.ts";
import { PeriodicDriver, ScheduleSimulator, effectiveTrigger, profileOf, scheduleName, triggerVariables, triggersOf } from "../index.ts";
import type { Assignment, GuardView, MainEvent } from "../index.ts";
import { MODELS, VERDICT_OK, guardFixture, tick, verdict } from "./guard-helpers.ts";
import type { GuardFixture } from "./guard-helpers.ts";

const open: GuardFixture[] = [];
const MINUTE = 60_000;
const SUBCOR_OFF = { DANACO_TOOLS_SUB_ASSIST_SUBCOR_MODE: "on_demand" };
const SUBVER_OFF = { DANACO_TOOLS_SUB_ASSIST_SUBVER_MODE: "on_demand" };
const SUBCOR_PERIODIC = { ...SUBVER_OFF, DANACO_TOOLS_SUB_ASSIST_SUBCOR_TRIGGER: "periodic", DANACO_TOOLS_SUB_ASSIST_SUBCOR_EVERY_MIN: "5" };
const SUBVER_PERIODIC = { ...SUBCOR_OFF, DANACO_TOOLS_SUB_ASSIST_SUBVER_TRIGGER: "periodic", DANACO_TOOLS_SUB_ASSIST_SUBVER_EVERY_MIN: "2" };
const WRITE = { side_effects: "write" as const, paths: ["/repo/a.ts"] };

interface Timed extends GuardFixture {
  clock: ManualClock;
}

function start(options: Parameters<typeof guardFixture>[0] = {}): Timed {
  const clock = options.clock instanceof ManualClock ? options.clock : new ManualClock();
  const fixture = Object.assign(guardFixture({ schedule: true, ...options, clock }), { clock });
  open.push(fixture);
  return fixture;
}

afterEach(async () => {
  for (const fixture of open.splice(0)) await fixture.close();
});

/** Kilka obrotów pętli zdarzeń: zakończenie zmian harmonogramu i ocen w toku. */
async function settle(f: GuardFixture): Promise<void> {
  for (let round = 0; round < 4; round += 1) await tick();
  await f.idle();
}

async function advance(f: Timed, minutes: number): Promise<void> {
  f.clock.advance(minutes * MINUTE);
  await settle(f);
}

function brief(f: GuardFixture, model: string, index: number): string {
  return String(f.model.of(model)[index]?.messages.at(-1)?.content ?? "");
}

function view(result: { data?: unknown }): GuardView {
  return (result.data as { view: GuardView }).view;
}

describe("sterownik okresowy: uruchomienie co X minut z harmonogramu", () => {
  test("koordynator: ocena dopiero po sygnale harmonogramu, przyrostowo od poprzedniej oceny, także z kilku tur; bez zdarzeń model nie jest wywoływany", async () => {
    const f = start({ env: SUBCOR_PERIODIC });
    await settle(f);
    expect(f.schedule.calls).toEqual(["create sub-assist-subcor 5"]);
    expect(f.state("subcor").schedule).toEqual({ id: "cron-1", name: "sub-assist-subcor", every_min: 5 });
    f.model.script(MODELS.subcor, VERDICT_OK, VERDICT_OK);
    f.sim.startTurn("zadanie pierwsze");
    f.sim.toolCall("Edit", { target: "a" }, WRITE);
    await settle(f);
    expect(f.model.requests).toEqual([]);
    await advance(f, 4);
    expect(f.model.requests).toEqual([]);
    await advance(f, 1);
    expect(f.model.of(MODELS.subcor)).toHaveLength(1);
    expect(brief(f, MODELS.subcor, 0)).toContain('<zdarzenia okres="od poprzedniej oceny" tury="1" niezakonczona="tak">');
    expect(f.state("subcor").assessments[0]).toMatchObject({ origin: "driver", first_seq: 1, last_seq: 3, events: 3, state: "done" });
    await advance(f, 5);
    await advance(f, 5);
    expect(f.model.of(MODELS.subcor)).toHaveLength(1);
    f.sim.endTurn("Raport pierwszy.");
    f.sim.startTurn("zadanie drugie");
    f.sim.toolCall("Edit", { target: "b" }, WRITE);
    f.sim.endTurn("Raport drugi.");
    f.sim.startTurn("zadanie trzecie");
    await advance(f, 5);
    expect(f.model.of(MODELS.subcor)).toHaveLength(2);
    const second = brief(f, MODELS.subcor, 1);
    expect(second).toContain('<zdarzenia okres="od poprzedniej oceny" tury="1,2,3" niezakonczona="tak">');
    expect(second).toContain("#4 t1 turn_end");
    expect(second).toContain("#10 t3 operator_message");
    expect(second).not.toContain("#3 t1 tool_call");
    expect(second).toContain("<raport_koncowy>\nRaport drugi.\n</raport_koncowy>");
    expect(f.state("subcor").assessments[1]).toMatchObject({ first_seq: 4, last_seq: 10, events: 7 });
    expect(f.leaked).toEqual([]);
  });

  test("weryfikator: koniec tury nie uruchamia oceny; sygnał harmonogramu ocenia wszystkie tury od poprzedniej oceny jedną oceną", async () => {
    const f = start({ env: SUBVER_PERIODIC });
    await settle(f);
    expect(f.schedule.calls).toEqual(["create sub-assist-subver 2"]);
    f.model.script(MODELS.subver, VERDICT_OK);
    f.sim.startTurn("zadanie pierwsze");
    f.sim.endTurn("Raport pierwszy.");
    f.sim.startTurn("zadanie drugie");
    f.sim.toolCall("Edit", { target: "a" }, WRITE);
    f.sim.endTurn("Raport drugi.");
    await settle(f);
    expect(f.model.requests).toEqual([]);
    await advance(f, 2);
    expect(f.model.of(MODELS.subver)).toHaveLength(1);
    expect(brief(f, MODELS.subver, 0)).toContain('<zdarzenia okres="od poprzedniej oceny" tury="1,2">');
    expect(brief(f, MODELS.subver, 0)).toContain("<raport_koncowy>\nRaport drugi.\n</raport_koncowy>");
    expect(f.state("subver").assessments.map((item) => [item.first_seq, item.last_seq, item.state])).toEqual([[1, 7, "done"]]);
    await advance(f, 2);
    expect(f.model.requests).toHaveLength(1);
  });

  test("interwencja z oceny okresowej trafia do trwającej tury, a zdarzenia zmieniające nie są pomijane przy przepełnieniu kolejki", async () => {
    const f = start({ env: { ...SUBCOR_PERIODIC, DANACO_TOOLS_SUB_ASSIST_GUARD_QUEUE_EVENTS: "4" } });
    await settle(f);
    f.model.script(MODELS.subcor, verdict({ status: "violation", summary: "Dryf.", interventions: [{ type: "correction", rule: "rule-operator-decision", text: "Wróć do zadania." }] }));
    f.sim.startTurn("zadanie");
    for (let index = 0; index < 6; index += 1) f.sim.toolCall("Read", { target: "r" + index }, { side_effects: "read" });
    for (let index = 0; index < 5; index += 1) f.sim.toolCall("Edit", { target: "e" + index }, WRITE);
    f.sim.endTurn("Raport.");
    f.sim.startTurn("następna tura");
    await advance(f, 5);
    const text = brief(f, MODELS.subcor, 0);
    expect(text).toContain("[streszczono 6 zdarzeń odczytu #3–#8: Read×6]");
    for (let seq = 9; seq <= 13; seq += 1) expect(text).toContain("#" + seq + " t1 tool_call Edit");
    expect(f.sim.of("message")).toHaveLength(1);
    expect(f.sim.of("message")[0]).toMatchObject({ during_turn: 2, meta: { window: "subcor" } });
    expect(f.state("subcor").interventions[0]).toMatchObject({ origin: "model", type: "correction", state: "done" });
  });

  test("reguły deterministyczne rejestru działają natychmiast na zdarzeniu także przy sposobie okresowym", async () => {
    const f = start({ env: SUBCOR_PERIODIC });
    await f.operator("subcor", { action: "ledger_add", kind: "scope", content: "Zakres.", rule: { type: "write_scope", allow: ["/repo/native/sub-assist"] } });
    f.sim.startTurn("zadanie");
    const call = f.sim.toolCall("Edit", { target: "a" }, { side_effects: "write", paths: ["/poza/zakresem.ts"] });
    expect(f.sim.of("stop_turn")[0]).toMatchObject({ after_seq: call.seq, meta: { window: "subcor", agreement_id: "agreement-1" } });
    await settle(f);
    expect(f.model.requests).toEqual([]);
  });

  test("jedna ocena naraz: sygnał w trakcie oceny jest zapamiętany, a kolejna ocena obejmuje zdarzenia z czasu poprzedniej", async () => {
    const assignments: Assignment[] = [];
    const finish: Array<() => void> = [];
    const driver = new PeriodicDriver({ queueLimit: 10, textLimit: 100, active: () => true, onFailure: () => undefined, evaluate: (assignment) => new Promise((done) => void (assignments.push(assignment), finish.push(done))) });
    const event = (seq: number, turn: number, kind: MainEvent["kind"] = "agent_text"): MainEvent => ({ seq, at: seq, turn, kind, text: "t" });
    driver.tick();
    await tick();
    expect(assignments).toEqual([]);
    driver.accept(event(1, 1));
    await tick();
    expect(assignments).toEqual([]);
    driver.tick();
    await tick();
    expect(assignments).toHaveLength(1);
    driver.accept(event(2, 1, "turn_end"));
    driver.accept(event(3, 2));
    driver.tick();
    await tick();
    expect(assignments).toHaveLength(1);
    expect(driver.busy).toBe(true);
    finish[0]?.();
    await tick();
    expect(assignments).toHaveLength(2);
    expect(assignments[1]).toMatchObject({ turn: null, turns: [1, 2], partial: true, report: "t" });
    finish[1]?.();
    await driver.settled();
    expect(driver.claim()).toBeNull();
    driver.accept(event(4, 2));
    expect(driver.drain().map((item) => item.seq)).toEqual([4]);
    expect(driver.pending).toBe(0);
  });
});

describe("przełącznik sposobu uruchamiania ocen", () => {
  test("zmiana sposobu i odstępu w trakcie sesji: stan trwały, zdarzenie okna, wpis harmonogramu zastępowany, zdarzenia czekające przechodzą do nowego sterownika", async () => {
    const f = start({ env: SUBVER_OFF });
    await settle(f);
    expect(f.schedule.calls).toEqual([]);
    const first = view(await f.operator("subcor", { action: "status" }));
    expect(first).toMatchObject({ trigger: "parallel", every_min: 10, trigger_source: { trigger: "profile", every_min: "profile" }, schedule_connected: true, schedule: null });
    expect(first.toggles.filter((toggle) => toggle.id.startsWith("trigger_"))).toEqual([
      { id: "trigger_parallel", label: "równolegle z turą", tool: "SubcorAssist", input: { action: "trigger", trigger: "parallel" }, fill: [], active: true },
      { id: "trigger_periodic", label: "okresowo", tool: "SubcorAssist", input: { action: "trigger", trigger: "periodic" }, fill: ["every_min"], active: false },
    ]);
    const changed = await f.operator("subcor", { action: "trigger", trigger: "periodic", every_min: 3 });
    expect(changed.text).toBe("oceny: okresowo co 3 min");
    expect(view(changed)).toMatchObject({ trigger: "periodic", every_min: 3, trigger_source: { trigger: "session", every_min: "session" }, schedule: { id: "cron-1", every_min: 3 } });
    expect(f.schedule.calls).toEqual(["create sub-assist-subcor 3"]);
    expect(f.state("subcor").mode).toMatchObject({ trigger: "periodic", every_min: 3 });
    expect(f.window.filter((event) => event.type === "trigger_changed").map((event) => event.data)).toEqual([{ trigger: "periodic", every_min: 3, source: { trigger: "session", every_min: "session" }, schedule_id: "cron-1" }]);
    expect(f.audit().filter((row) => row["event"] === "sub_assist_trigger")).toMatchObject([{ assistant: "subcor", trigger: "periodic", every_min: 3, schedule: "cron-1" }]);
    f.sim.startTurn("zadanie");
    await settle(f);
    expect(f.model.requests).toEqual([]);
    expect((await f.operator("subcor", { action: "trigger", every_min: 7 })).text).toBe("oceny: okresowo co 7 min");
    expect(f.schedule.calls).toEqual(["create sub-assist-subcor 3", "create sub-assist-subcor 7", "remove cron-1"]);
    expect(await f.schedule.list()).toEqual([{ id: "cron-2", name: "sub-assist-subcor", every_min: 7 }]);
    await advance(f, 3);
    expect(f.model.requests).toEqual([]);
    f.model.script(MODELS.subcor, VERDICT_OK, VERDICT_OK);
    await advance(f, 4);
    expect(f.model.of(MODELS.subcor)).toHaveLength(1);
    f.sim.agentText("pracuję");
    await settle(f);
    expect(f.model.of(MODELS.subcor)).toHaveLength(1);
    expect((await f.operator("subcor", { action: "trigger", trigger: "parallel" })).text).toBe("oceny: równolegle z turą");
    await settle(f);
    expect(f.schedule.calls.at(-1)).toBe("remove cron-2");
    expect(await f.schedule.list()).toEqual([]);
    expect(f.state("subcor").schedule).toBeNull();
    expect(f.model.of(MODELS.subcor)).toHaveLength(2);
    expect(brief(f, MODELS.subcor, 1)).toContain("#3 t1 agent_text");
    expect((await f.operator("subcor", { action: "trigger" })).text).toStartWith("ERR invalid_argument: Polecenie trigger wymaga parametru trigger albo every_min.");
    await expect(f.operator("subcor", { action: "trigger", trigger: "turn_end" })).rejects.toThrow("ERR invalid_argument");
    await expect(f.operator("subver", { action: "trigger", trigger: "parallel" })).rejects.toThrow("ERR invalid_argument");
  });

  test("tryb na żądanie i zamknięcie sesji usuwają wpis harmonogramu; powrót do czuwania tworzy go ponownie", async () => {
    const f = start({ env: SUBVER_PERIODIC });
    await settle(f);
    await f.operator("subver", { action: "mode", mode: "on_demand" });
    await settle(f);
    expect(f.schedule.calls).toEqual(["create sub-assist-subver 2", "remove cron-1"]);
    expect(f.state("subver").schedule).toBeNull();
    f.sim.startTurn("zadanie");
    f.sim.endTurn("Raport.");
    await advance(f, 4);
    expect(f.model.requests).toEqual([]);
    expect(f.wiring.fire(scheduleName("subver"))).toBe(false);
    await f.operator("subver", { action: "mode", mode: "watch" });
    await settle(f);
    expect(f.schedule.calls.at(-1)).toBe("create sub-assist-subver 2");
    expect(await f.schedule.list()).toHaveLength(1);
    await f.wiring.stop();
    expect(f.schedule.calls.at(-1)).toBe("remove cron-2");
    expect(await f.schedule.list()).toEqual([]);
    expect(f.state("subver").schedule).toBeNull();
  });

  test("po restarcie wpis harmonogramu nie jest powielany", async () => {
    const clock = new ManualClock();
    const schedule = new ScheduleSimulator(clock);
    const first = start({ env: SUBCOR_PERIODIC, schedule, clock });
    await settle(first);
    expect(await schedule.list()).toHaveLength(1);
    await first.executor.shutdown();
    const again = start({ env: SUBCOR_PERIODIC, schedule, clock, sessionDir: first.sessionDir });
    await settle(again);
    expect(schedule.calls).toEqual(["create sub-assist-subcor 5"]);
    expect(await schedule.list()).toEqual([{ id: "cron-1", name: "sub-assist-subcor", every_min: 5 }]);
    expect(again.state("subcor").schedule).toMatchObject({ id: "cron-1" });
    again.model.script(MODELS.subcor, VERDICT_OK);
    again.sim.startTurn("zadanie");
    again.clock.advance(5 * MINUTE);
    await settle(again);
    expect(again.model.of(MODELS.subcor)).toHaveLength(1);
    expect(first.model.requests).toEqual([]);
    open.splice(open.indexOf(first), 1);
  });

  test("zmiana sposobu wymaga roli Operatora", async () => {
    const f = start({ env: SUBVER_OFF });
    await settle(f);
    const denied = await f.agent("SubcorAssist", { action: "trigger", trigger: "periodic", every_min: 1 });
    expect(denied.text).toStartWith("ERR operator_required");
    expect(f.schedule.calls).toEqual([]);
    expect(view(await f.operator("subcor", { action: "status" }))).toMatchObject({ trigger: "parallel" });
    expect(f.audit().some((row) => row["event"] === "sub_assist_denied")).toBe(true);
  });

  test("bez podłączonego harmonogramu wybór sposobu okresowego kończy się błędem, a asystent pozostaje przy dotychczasowym sposobie", async () => {
    const f = start({ env: SUBVER_OFF, schedule: false });
    const refused = await f.operator("subcor", { action: "trigger", trigger: "periodic", every_min: 5 });
    expect(refused.text).toStartWith("ERR schedule_missing: Harmonogram nie jest podłączony; ocena okresowa jest niedostępna.");
    expect(view(await f.operator("subcor", { action: "status" }))).toMatchObject({ trigger: "parallel", trigger_source: { trigger: "profile" }, schedule_connected: false, schedule: null });
    f.model.script(MODELS.subcor, VERDICT_OK);
    f.sim.startTurn("zadanie");
    await settle(f);
    expect(f.model.of(MODELS.subcor)).toHaveLength(1);
    const forced = start({ env: SUBCOR_PERIODIC, schedule: false });
    forced.model.script(MODELS.subcor, VERDICT_OK);
    forced.sim.startTurn("zadanie");
    await settle(forced);
    expect(forced.model.of(MODELS.subcor)).toHaveLength(1);
    expect(forced.window.filter((event) => event.type === "error").map((event) => event.data["code"])).toEqual(["schedule_missing"]);
    expect(view(await forced.operator("subcor", { action: "status" }))).toMatchObject({ trigger: "parallel", trigger_source: { trigger: "variable" } });
  });

  test("harmonogram odrzuca wpis: błąd polecenia, wybór dotychczasowy przywrócony", async () => {
    const f = start({ env: SUBVER_OFF });
    await settle(f);
    f.schedule.failing = true;
    const refused = await f.operator("subcor", { action: "trigger", trigger: "periodic", every_min: 5 });
    expect(refused.text).toStartWith("ERR schedule_failed: Harmonogram odrzucił wpis oceny okresowej: harmonogram odrzucił wpis");
    expect(f.state("subcor").mode.trigger ?? null).toBeNull();
    expect(await f.schedule.list()).toEqual([]);
    expect(f.window.filter((event) => event.type === "trigger_changed")).toEqual([]);
  });

  test("zmienne i sposoby profili: koordynator równolegle albo okresowo, weryfikator po turze albo okresowo", () => {
    const none = { mode: null, autonomy: null, changed_at: null };
    expect(triggersOf(profileOf("subcor"))).toEqual(["parallel", "periodic"]);
    expect(triggersOf(profileOf("subver"))).toEqual(["turn_end", "periodic"]);
    expect(triggerVariables(profileOf("subver"))).toEqual({ trigger: "DANACO_TOOLS_SUB_ASSIST_SUBVER_TRIGGER", every_min: "DANACO_TOOLS_SUB_ASSIST_SUBVER_EVERY_MIN" });
    expect(effectiveTrigger(profileOf("subcor"), {}, none)).toEqual({ trigger: "parallel", every_min: 10, source: { trigger: "profile", every_min: "profile" } });
    expect(effectiveTrigger(profileOf("subver"), {}, none).trigger).toBe("turn_end");
    expect(effectiveTrigger(profileOf("subver"), { DANACO_TOOLS_SUB_ASSIST_SUBVER_TRIGGER: "periodic", DANACO_TOOLS_SUB_ASSIST_SUBVER_EVERY_MIN: "15" }, none)).toEqual({ trigger: "periodic", every_min: 15, source: { trigger: "variable", every_min: "variable" } });
    expect(effectiveTrigger(profileOf("subver"), { DANACO_TOOLS_SUB_ASSIST_SUBVER_TRIGGER: "parallel", DANACO_TOOLS_SUB_ASSIST_SUBVER_EVERY_MIN: "0" }, none)).toMatchObject({ trigger: "turn_end", every_min: 10 });
    expect(effectiveTrigger(profileOf("subcor"), { DANACO_TOOLS_SUB_ASSIST_SUBCOR_TRIGGER: "periodic" }, { ...none, trigger: "parallel", every_min: 4 })).toMatchObject({ trigger: "parallel", every_min: 4, source: { trigger: "session", every_min: "session" } });
  });
});
