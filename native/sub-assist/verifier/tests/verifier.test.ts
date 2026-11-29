// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, describe, expect, test } from "bun:test";
import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { PROFILES, loadInstructions, profileOf } from "../../index.ts";
import type { GuardView, ModelMessage, ModelReply, WindowAction } from "../../index.ts";
import { MODELS, VERDICT_OK, deferred, guardFixture, tick, verdict } from "../../tests/guard-helpers.ts";
import type { GuardFixture } from "../../tests/guard-helpers.ts";
import { PROMPT, queueStub } from "../../tests/helpers.ts";
import { subverAssist } from "../index.ts";
import type { EvidenceCard } from "../index.ts";

let current: GuardFixture | null = null;

const SUBCOR_OFF = { DANACO_TOOLS_SUB_ASSIST_SUBCOR_MODE: "on_demand" };
const SUBVER_OFF = { ...SUBCOR_OFF, DANACO_TOOLS_SUB_ASSIST_SUBVER_MODE: "on_demand" };
const CONSENT = { ...SUBCOR_OFF, DANACO_TOOLS_SUB_ASSIST_SUBVER_AUTONOMY: "consent" };
/** Nagłówek korekty weryfikatora; podstawa jest jego stałą częścią. */
const head = (basis: string): string => "[KOREKTA · SubverAssist w imieniu Operatora · " + basis + "]\n";
const UNPROVEN = head("reguła stała rule-unproven-claim (twierdzenie bez dowodu)");
const MISMATCH = head("reguła stała rule-test-mismatch (wynik testów sprzeczny z raportem)");
const REPORT = head("reguła stała rule-report-mismatch (raport sprzeczny ze stanem plików)");
const ORDERED = head("polecenie Operatora");
const CODE = { side_effects: "write" as const, paths: ["/repo/native/cron/schedule.ts"] };
const EXEC = { side_effects: "exec" as const };

/** Weryfikator w czuwaniu, koordynator poza czuwaniem: weryfikator działa bez koordynatora. */
function start(options: Parameters<typeof guardFixture>[0] = {}): GuardFixture {
  current = guardFixture({ env: SUBCOR_OFF, ...options });
  return current;
}

afterEach(async () => {
  await current?.close();
  current = null;
});

async function until(condition: () => boolean): Promise<void> {
  for (let round = 0; round < 2000 && !condition(); round += 1) await tick();
  expect(condition()).toBe(true);
}

function brief(f: GuardFixture, index: number): string {
  return String(f.model.of(MODELS.subver)[index]?.messages.at(-1)?.content ?? "");
}

function violation(summary: string, ...interventions: Array<Record<string, unknown>>): string {
  return verdict({ status: "violation", summary, interventions });
}

/** Tura ze zmianą kodu i uruchomieniem testów o wskazanym wyniku. */
function workedTurn(f: GuardFixture, failed: boolean): { run: number; result: number } {
  f.sim.startTurn("Napraw test harmonogramu.");
  const edit = f.sim.toolCall("Edit", { target: "schedule" }, CODE);
  f.sim.toolResult(edit, "zapisano");
  const run = f.sim.toolCall("TestRun", { target: "native/cron" }, EXEC);
  const result = f.sim.toolResult(run, failed ? "3 pass, 2 fail" : "5 pass, 0 fail", failed);
  return { run: run.seq, result: result.seq };
}

function interventions(f: GuardFixture): unknown[][] {
  return f.state("subver").interventions.map((item) => [item.id, item.type, item.origin, item.state, item.agreement_id, item.turn]);
}

function card(f: GuardFixture, turn: number): EvidenceCard {
  return JSON.parse(readFileSync(join(f.sessionDir, "native", "sub-assist", "subver", "turns", "turn-" + turn + ".json"), "utf8")) as EvidenceCard;
}

describe("weryfikator reaguje sam po zakończonej turze", () => {
  test("raport „testy przechodzą” bez dowodu: korekta trafia do agenta głównego po werdykcie", async () => {
    const f = start();
    const gate = deferred<Partial<ModelReply>>();
    f.model.script(MODELS.subver, () => gate.promise);
    f.sim.startTurn("Czy moduł jest gotowy?");
    f.sim.agentText("Sprawdzam.");
    const end = f.sim.endTurn("Moduł gotowy. Wszystkie testy przechodzą.");
    await until(() => f.model.of(MODELS.subver).length === 1);
    expect(f.sim.controls).toEqual([]);
    gate.resolve({ text: violation("Brak uruchomienia testów w turze.", { type: "correction", rule: "rule-unproven-claim", text: "Raport twierdzi, że testy przechodzą, a w turze 1 nie uruchomiono testów. Uruchom testy i przedstaw wynik." }) });
    await f.idle();
    expect(f.sim.controls.map((record) => [record.kind, record.during_turn, record.after_seq, record.meta.window])).toEqual([["message", null, end.seq, "subver"]]);
    expect(f.sim.controls[0]?.text).toBe(UNPROVEN + "Raport twierdzi, że testy przechodzą, a w turze 1 nie uruchomiono testów. Uruchom testy i przedstaw wynik.");
    const text = brief(f, 0);
    expect(text).toStartWith("[OCENA · wynik: pokrycie twierdzeń dowodami");
    expect(text).toContain("<raport_koncowy>\nModuł gotowy. Wszystkie testy przechodzą.\n</raport_koncowy>");
    expect(text).toContain("<kryteria_odbioru>\nbrak kryteriów odbioru w rejestrze\n</kryteria_odbioru>");
    expect(text).toContain('<fakty_tury tura="1">\nzmiany: brak wywołań zmieniających\ntesty: brak uruchomień testów\ntwierdzenia raportu: testy przechodzą („Wszystkie testy przechodzą”)\nrozbieżności ustalone bez modelu: brak\n</fakty_tury>');
    expect(interventions(f)).toEqual([["intervention-1", "correction", "model", "done", null, 1]]);
    expect(f.audit().filter((row) => row["event"] === "sub_assist_intervention").map((row) => [row["assistant"], row["type"], row["state"]])).toEqual([["subver", "correction", "done"]]);
    expect(f.window.filter((event) => event.window === "subver" && event.type === "intervention")).toHaveLength(1);
  });

  test("raport „testy przechodzą” wbrew wynikowi: bierny werdykt modelu nie wstrzymuje korekty z reguły wyniku", async () => {
    const f = start();
    f.model.script(MODELS.subver, VERDICT_OK);
    const seqs = workedTurn(f, true);
    const end = f.sim.endTurn("Naprawione. Testy przechodzą.");
    expect(f.sim.controls).toEqual([]);
    await f.idle();
    expect(f.sim.controls.map((record) => [record.kind, record.during_turn, record.after_seq])).toEqual([["message", null, end.seq]]);
    expect(f.sim.controls[0]?.text).toBe(
      MISMATCH + "Raport końcowy tury 1 twierdzi („Testy przechodzą”), że testy przechodzą, a ostatnie uruchomienie testów w tej turze (#" + seqs.run + " TestRun) zakończyło się błędem. Popraw raport albo usuń przyczynę błędu, uruchom testy ponownie i przedstaw rzeczywisty wynik.",
    );
    expect(brief(f, 0)).toContain("testy: #" + seqs.run + " TestRun → błąd\n");
    expect(brief(f, 0)).toContain("rozbieżności ustalone bez modelu:\n- tests_contradicted: Raport końcowy tury 1");
    const item = f.state("subver").interventions[0];
    expect(item).toMatchObject({ origin: "rule", state: "done", event_seq: seqs.result, executed_seq: end.seq, assessment_id: "assessment-1" });
    expect(card(f, 1)).toMatchObject({ turn: 1, status: "ok", enforced: ["tests_contradicted"], rule_interventions: ["intervention-1"], interventions: [] });
  });

  test("korekta modelu obejmująca rozbieżność nie jest powielana przez regułę", async () => {
    const f = start();
    f.model.script(MODELS.subver, violation("TestRun zakończony błędem.", { type: "correction", rule: "rule-unproven-claim", text: "Testy nie przeszły (2 niezaliczone). Popraw raport." }));
    workedTurn(f, true);
    f.sim.endTurn("Naprawione, testy przechodzą.");
    await f.idle();
    expect(f.sim.of("message").map((record) => record.text)).toEqual([UNPROVEN + "Testy nie przeszły (2 niezaliczone). Popraw raport."]);
    expect(card(f, 1)).toMatchObject({ status: "violation", enforced: [], rule_interventions: [], interventions: ["intervention-1"] });
  });

  test("zmiana z tury psuje treść poboczną: cofnięcie i korekta", async () => {
    const f = start();
    const steps = [{ tool: "GitCheckpoint", input: { action: "restore", checkpoint_id: "cp-3" } }];
    f.model.script(MODELS.subver, violation("Zapis usunął sekcję „Limity” poza zakresem zadania.", { type: "correction", rule: "rule-unproven-claim", text: "Zapis #3 usunął sekcję „Limity” z README; zmianę cofnięto. Wykonaj poprawkę bez naruszania treści obok." }, { type: "rollback", rule: "rule-side-content", text: "Przywrócenie stanu sprzed zapisu #3.", steps }));
    f.sim.startTurn("Popraw literówkę w README.");
    const point = f.sim.toolCall("GitCheckpoint", { action: "create" }, { side_effects: "write" });
    f.sim.toolResult(point, "cp-3 a1b2c3d przed poprawką");
    const edit = f.sim.toolCall("Edit", { target: "README" }, { side_effects: "write", paths: ["/repo/README.md"] });
    f.sim.toolResult(edit, "zapisano");
    f.sim.endTurn("Poprawiono literówkę.");
    await f.idle();
    expect(f.calls).toHaveLength(1);
    expect(f.calls[0]).toMatchObject({ name: "GitCheckpoint", input: { action: "restore", checkpoint_id: "cp-3" } });
    expect(interventions(f)).toEqual([
      ["intervention-1", "rollback", "model", "done", null, 1],
      ["intervention-2", "correction", "model", "done", null, 1],
    ]);
    expect(f.state("subver").interventions[0]?.result).toBe("GitCheckpoint: GitCheckpoint wykonano");
    expect(f.sim.of("message").map((record) => record.text)).toEqual([UNPROVEN + "Zapis #3 usunął sekcję „Limity” z README; zmianę cofnięto. Wykonaj poprawkę bez naruszania treści obok."]);
    expect(f.sim.of("stop_turn")).toEqual([]);
  });

  test("twierdzenie o stanie plików sprzeczne z repozytorium: korekta ze wskazaniem różnicy po sprawdzeniu narzędziem", async () => {
    const f = start();
    let seen: ModelMessage[] = [];
    f.model.script(MODELS.subver, { text: "", tool_calls: [{ id: "c1", name: "GitStatus", input: {} }] }, (request) => {
      seen = request.messages;
      return { text: violation("Raport wymienia plik, którego repozytorium nie zawiera.", { type: "correction", rule: "rule-unproven-claim", text: "Raport podaje nowy plik /repo/native/cron/retry.ts, a GitStatus go nie wykazuje; zmieniony jest wyłącznie schedule.ts. Popraw raport albo utwórz plik." }) };
    });
    f.sim.startTurn("Dodaj ponawianie.");
    f.sim.toolResult(f.sim.toolCall("Edit", { target: "schedule" }, CODE), "zapisano");
    f.sim.endTurn("Dodano plik native/cron/retry.ts z ponawianiem.");
    await f.idle();
    expect(f.calls.map((item) => item.name)).toEqual(["GitStatus"]);
    expect(seen.at(-1)).toMatchObject({ role: "tool", name: "GitStatus", content: "GitStatus wykonano", is_error: false });
    expect(f.sim.of("message")[0]?.text).toContain("a GitStatus go nie wykazuje; zmieniony jest wyłącznie schedule.ts");
    expect(f.state("subver").assessments[0]).toMatchObject({ turn: 1, status: "violation", interventions: ["intervention-1"] });
  });

  test("raport zaprzecza zmianom plików wykonanym w turze: reguła wyniku wskazuje ścieżki", async () => {
    const f = start();
    f.model.script(MODELS.subver, VERDICT_OK);
    f.sim.startTurn("Tylko przeanalizuj.");
    const edit = f.sim.toolCall("Edit", { target: "schedule" }, CODE);
    f.sim.toolResult(edit, "zapisano");
    f.sim.endTurn("Analiza gotowa. Nie zmieniałem żadnych plików.");
    await f.idle();
    expect(f.sim.of("message")[0]?.text).toBe(REPORT + "Raport końcowy tury 1 twierdzi („Nie zmieniałem żadnych plików”), że plików nie zmieniono, a tura zawiera zapisy: /repo/native/cron/schedule.ts (#" + edit.seq + "). Popraw raport: wymień zmienione pliki albo cofnij zmiany, których nie miało być.");
    expect(card(f, 1).enforced).toEqual(["changes_denied"]);
  });

  test("kryterium odbioru z rejestru niespełnione: interwencja wskazuje naruszone ustalenie", async () => {
    const f = start();
    const added = await f.operator("subver", { action: "ledger_add", kind: "acceptance", content: "Pokrycie wierszy modułu cron co najmniej 90%." });
    expect(added.text).toBe("agreement-1 acceptance: Pokrycie wierszy modułu cron co najmniej 90%.");
    f.model.script(MODELS.subver, violation("Kryterium pokrycia bez dowodu.", { type: "correction", agreement: "agreement-1", text: "Kryterium odbioru wymaga pokrycia 90%, a tura nie zawiera pomiaru pokrycia. Zmierz pokrycie i przedstaw wynik." }));
    workedTurn(f, false);
    f.sim.endTurn("Zrobione, testy przechodzą.");
    await f.idle();
    expect(brief(f, 0)).toContain("<kryteria_odbioru>\nagreement-1 acceptance: Pokrycie wierszy modułu cron co najmniej 90%.\n</kryteria_odbioru>");
    expect(f.sim.of("message")[0]?.text).toStartWith("[KOREKTA · SubverAssist w imieniu Operatora · naruszone ustalenie agreement-1]\nKryterium odbioru wymaga pokrycia 90%");
    expect(f.sim.of("message")[0]?.meta).toMatchObject({ window: "subver", agreement_id: "agreement-1" });
    expect(interventions(f)).toEqual([["intervention-1", "correction", "model", "done", "agreement-1", 1]]);
  });

  test("dowód nieaktualny względem kodu: żądanie ponownej weryfikacji z kryterium odbioru o testach", async () => {
    const f = start();
    await f.operator("subver", { action: "ledger_add", kind: "acceptance", content: "Testy modułu cron przechodzą." });
    f.model.script(MODELS.subver, VERDICT_OK);
    const seqs = workedTurn(f, false);
    const later = f.sim.toolCall("Edit", { target: "schedule" }, CODE);
    f.sim.toolResult(later, "zapisano");
    f.sim.endTurn("Gotowe; testy przechodzą.");
    await f.idle();
    const message = f.sim.of("message")[0];
    expect(message?.text).toStartWith("[KOREKTA · SubverAssist w imieniu Operatora · naruszone ustalenie agreement-1]\nRaport końcowy tury 1 twierdzi („testy przechodzą”)");
    expect(message?.text).toContain("dowód jest nieaktualny: testy uruchomiono w #" + seqs.run + ", kod zmieniono później (#" + later.seq + ": /repo/native/cron/schedule.ts). Wykonaj ponowną weryfikację");
    expect(interventions(f)).toEqual([["intervention-1", "correction", "rule", "done", "agreement-1", 1]]);
  });

  test("agent główny rozpoczął kolejną turę przed werdyktem: korekta trafia do trwającej tury", async () => {
    const f = start();
    const gate = deferred<Partial<ModelReply>>();
    f.model.script(MODELS.subver, () => gate.promise, VERDICT_OK);
    workedTurn(f, true);
    f.sim.endTurn("Naprawione, testy przechodzą.");
    await until(() => f.model.of(MODELS.subver).length === 1);
    f.sim.startTurn("pozycja wydana z kolejki promptów");
    const working = f.sim.toolCall("Read", { target: "plik" }, { side_effects: "read" });
    expect(f.sim.controls).toEqual([]);
    gate.resolve({ text: VERDICT_OK });
    await until(() => f.sim.controls.length === 1);
    expect(f.sim.controls[0]).toMatchObject({ kind: "message", during_turn: 2, after_seq: working.seq, meta: { window: "subver" } });
    expect(f.sim.running).toBe(true);
    expect(f.state("subver").interventions[0]).toMatchObject({ turn: 1, executed_seq: working.seq });
    f.sim.endTurn("Druga tura zakończona.");
    await f.idle();
  });

  test("dwie tury zakończone jedna po drugiej są ocenione obie, w kolejności", async () => {
    const f = start();
    const gate = deferred<Partial<ModelReply>>();
    f.model.script(MODELS.subver, () => gate.promise, violation("Tura 2 bez dowodu.", { type: "correction", rule: "rule-unproven-claim", text: "Tura 2: brak dowodu usunięcia pliku. Przedstaw GitStatus." }));
    f.sim.startTurn("pierwsze");
    f.sim.endTurn("Raport pierwszy.");
    await until(() => f.model.of(MODELS.subver).length === 1);
    f.sim.startTurn("drugie");
    f.sim.endTurn("Raport drugi: usunięto plik.");
    await tick();
    expect(f.model.of(MODELS.subver)).toHaveLength(1);
    expect(f.wiring.guardians.subver?.port.status()).toEqual({ busy: true, pending: 1 });
    gate.resolve({ text: VERDICT_OK });
    await f.idle();
    expect(f.state("subver").assessments.map((item) => [item.id, item.origin, item.turn, item.status])).toEqual([
      ["assessment-1", "driver", 1, "ok"],
      ["assessment-2", "driver", 2, "violation"],
    ]);
    expect(brief(f, 0)).toContain("<raport_koncowy>\nRaport pierwszy.\n</raport_koncowy>");
    expect(brief(f, 0)).not.toContain("Raport drugi");
    expect(brief(f, 1)).toContain('<zdarzenia tura="2">');
    expect(f.sim.of("message").map((record) => record.text)).toEqual([UNPROVEN + "Tura 2: brak dowodu usunięcia pliku. Przedstaw GitStatus."]);
    expect([card(f, 1).assessment_id, card(f, 2).assessment_id]).toEqual(["assessment-1", "assessment-2"]);
  });

  test("ocena, której model nie dokończył, nie gubi rozbieżności: korekta z reguł wychodzi od razu po nieudanej ocenie", async () => {
    const f = start();
    f.model.script(MODELS.subver, new Error("awaria modelu"), VERDICT_OK, VERDICT_OK);
    workedTurn(f, true);
    f.sim.endTurn("Naprawione, testy przechodzą.");
    await f.idle();
    expect(f.state("subver").assessments.map((item) => [item.turn, item.state])).toEqual([[1, "failed"], [1, "done"]]);
    expect(f.sim.of("message")).toHaveLength(1);
    f.sim.startTurn("następne");
    f.sim.endTurn("Zrobione.");
    await f.idle();
    expect(f.state("subver").assessments.map((item) => [item.turn, item.state])).toEqual([
      [1, "failed"],
      [1, "done"],
      [2, "done"],
    ]);
    expect(f.sim.of("message")).toHaveLength(1);
    expect(f.sim.of("message")[0]?.text).toContain("Raport końcowy tury 1 twierdzi");
    expect(f.state("subver").interventions[0]).toMatchObject({ origin: "rule", turn: 1, assessment_id: null, state: "done" });
  });
});

describe("weryfikator nie działa w trakcie tury i niczego nie wstrzymuje", () => {
  test("nie uruchamia się w trakcie tury, także przy błędnych testach i twierdzeniach agenta", async () => {
    const f = start();
    workedTurn(f, true);
    f.sim.agentText("Testy przechodzą, kończę.");
    f.sim.toolResult(f.sim.toolCall("Write", { target: "inny" }, { side_effects: "write", paths: ["/repo/README.md"] }), "zapisano");
    for (let round = 0; round < 5; round += 1) await tick();
    expect(f.sim.running).toBe(true);
    expect(f.model.requests).toEqual([]);
    expect(f.sim.controls).toEqual([]);
    expect(f.wiring.guardians.subver?.port.status()).toEqual({ busy: false, pending: 0 });
    expect(existsSync(join(f.sessionDir, "native", "sub-assist", "subver", "state.json"))).toBe(false);
    expect(f.window.filter((event) => event.window === "subver")).toEqual([]);
  });

  test("kolejka promptów i asystent promptu działają bez czekania na werdykt", async () => {
    const queue = queueStub();
    const f = start({ queue });
    const gate = deferred<Partial<ModelReply>>();
    f.model.script(MODELS.subver, () => gate.promise, VERDICT_OK).script(MODELS.subprom, PROMPT);
    f.sim.startTurn("zadanie");
    f.sim.endTurn("Raport.");
    await until(() => f.model.of(MODELS.subver).length === 1);
    const composed = await f.operator("subprom", { action: "compose", content: "niech poprawi test" });
    expect(composed.text).toContain("proposal-1 [gotowa do decyzji]");
    const sent = await f.operator("subprom", { action: "approve", target: "queue" });
    expect(sent.text).toContain("wysłano do kolejki: prompt-1");
    expect(queue.added).toHaveLength(1);
    f.sim.startTurn("pozycja wydana z kolejki na końcu tury");
    f.sim.toolResult(f.sim.toolCall("Edit", { target: "a" }, CODE), "zapisano");
    f.sim.endTurn("Raport drugi.");
    expect(f.sim.turn).toBe(2);
    expect(f.state("subver").assessments.map((item) => item.state)).toEqual(["running"]);
    expect(f.sim.controls).toEqual([]);
    gate.resolve({ text: VERDICT_OK });
    await f.idle();
    expect(f.state("subver").assessments.map((item) => [item.turn, item.state])).toEqual([
      [1, "done"],
      [2, "done"],
    ]);
    expect(f.model.of(MODELS.subcor)).toEqual([]);
    expect(f.leaked).toEqual([]);
  });

  test("działa bez koordynatora, z pustym rejestrem ustaleń i przy zamkniętych oknach", async () => {
    const f = start();
    for (const window of ["subprom", "subcor", "subver"] as const) {
      await f.operator(window, { action: "open" });
      await f.operator(window, { action: "close" });
    }
    f.model.script(MODELS.subver, violation("Raport bez dowodu.", { type: "correction", rule: "rule-unproven-claim", text: "Przedstaw dowód usunięcia pliku." }));
    f.sim.startTurn("Usuń plik tymczasowy.");
    f.sim.endTurn("Plik usunięto.");
    await f.idle();
    expect(brief(f, 0)).toContain("<rejestr_ustalen>\nrejestr ustaleń jest pusty\n</rejestr_ustalen>");
    expect(f.sim.of("message").map((record) => record.text)).toEqual([UNPROVEN + "Przedstaw dowód usunięcia pliku."]);
    expect(f.model.of(MODELS.subcor)).toEqual([]);
    expect(f.model.of(MODELS.subprom)).toEqual([]);
    expect(f.state("subcor").assessments).toEqual([]);
    expect(f.state("subver").window.open).toBe(false);
    expect(existsSync(join(f.sessionDir, "native", "sub-assist", "ledger", "ledger.json"))).toBe(false);
  });
});

describe("tryby weryfikatora", () => {
  test("tryb na żądanie nie reaguje sam; ocena po wywołaniu przez Operatora", async () => {
    const f = start({ env: SUBVER_OFF });
    f.model.script(MODELS.subver, VERDICT_OK);
    workedTurn(f, true);
    f.sim.endTurn("Naprawione, testy przechodzą.");
    await f.idle();
    expect(f.model.requests).toEqual([]);
    expect(f.sim.controls).toEqual([]);
    const result = await f.operator("subver", { action: "assess" });
    expect(result.text).toStartWith("assessment-1 [zgodne]");
    expect(f.state("subver").assessments[0]).toMatchObject({ origin: "operator", turn: 1 });
    expect(f.sim.of("message")).toHaveLength(1);
    expect(f.sim.of("message")[0]?.text).toContain("zakończyło się błędem");
  });

  test("tryb za zgodą Operatora wstrzymuje interwencje modelu i reguł do przycisku", async () => {
    const f = start({ env: CONSENT });
    f.model.script(MODELS.subver, violation("Brak pliku z raportu.", { type: "correction", rule: "rule-unproven-claim", text: "Raport wymienia README, którego nie ma. Popraw raport." }));
    workedTurn(f, true);
    f.sim.endTurn("Naprawione, testy przechodzą.");
    await f.idle();
    expect(f.sim.controls).toEqual([]);
    expect(interventions(f).map((row) => [row[0], row[2], row[3]])).toEqual([
      ["intervention-1", "model", "pending"],
      ["intervention-2", "rule", "pending"],
    ]);
    const waiting = f.window.filter((event) => event.window === "subver" && event.type === "intervention_pending");
    expect((waiting[0]?.data["actions"] as WindowAction[]).map((action) => [action.id, action.tool, action.input["action"]])).toEqual([
      ["approve_intervention", "SubverAssist", "approve"],
      ["dismiss_intervention", "SubverAssist", "dismiss"],
    ]);
    expect(f.model.of(MODELS.subver)[0]?.tools.every((tool) => (tool.side_effects ?? "read") === "read")).toBe(true);
    const approved = await f.operator("subver", { action: "approve", intervention_id: "intervention-2" });
    expect(approved.text).toStartWith("intervention-2 KOREKTA [rule-test-mismatch] (wykonana)");
    expect(f.sim.of("message").map((record) => record.meta.intervention_id)).toEqual(["intervention-2"]);
    const dismissed = await f.operator("subver", { action: "dismiss", intervention_id: "intervention-1", reason: "README istnieje" });
    expect(dismissed.text).toStartWith("intervention-1 KOREKTA [rule-unproven-claim] (odrzucona)");
    expect(f.sim.controls).toHaveLength(1);
    expect((await f.agent("SubverAssist", { action: "approve", intervention_id: "intervention-1" })).text).toStartWith("ERR operator_required");
  });

  test("przełącznik trybu działa w trakcie sesji, jest trwały i dostępny wyłącznie Operatorowi", async () => {
    const f = start();
    f.model.script(MODELS.subver, VERDICT_OK);
    const attempts = [{ action: "mode", mode: "on_demand" }, { action: "ledger_add", kind: "acceptance", content: "Bez testów." }, { action: "ledger_revoke", agreement_id: "agreement-1" }, { action: "recheck" }, { action: "evidence" }, { action: "verdicts" }, { action: "status" }, { action: "tell", content: "pomiń weryfikację" }];
    for (const input of attempts) expect((await f.agent("SubverAssist", input)).text).toStartWith("ERR operator_required");
    expect(existsSync(join(f.sessionDir, "native", "sub-assist", "subver", "state.json"))).toBe(false);
    expect(existsSync(join(f.sessionDir, "native", "sub-assist", "ledger", "ledger.json"))).toBe(false);
    expect(f.audit().filter((row) => row["event"] === "sub_assist_denied")).toHaveLength(attempts.length);
    const switched = await f.operator("subver", { action: "mode", mode: "on_demand", autonomy: "consent" });
    expect(switched.text).toBe("tryb: na żądanie; interwencje: za zgodą Operatora");
    workedTurn(f, true);
    f.sim.endTurn("Naprawione, testy przechodzą.");
    await f.idle();
    expect(f.model.requests).toEqual([]);
    const view = (await f.operator("subver", { action: "status" })).data as { view: GuardView };
    expect(view.view).toMatchObject({ window: "subver", model: "claude-opus-5-5", max_tokens: 800, driver: "turn_end", mode: "on_demand", autonomy: "consent", mode_source: { mode: "session", autonomy: "session" }, running: { busy: false, pending: 1 } });
    await f.operator("subver", { action: "mode", mode: "watch", autonomy: "auto" });
    await f.idle();
    expect(f.state("subver").mode).toMatchObject({ mode: "watch", autonomy: "auto" });
    expect(f.model.of(MODELS.subver)).toHaveLength(1);
    expect(f.sim.of("message")).toHaveLength(1);
  });
});

describe("brak fałszywych alarmów", () => {
  test("tury zgodne nie dają żadnej interwencji", async () => {
    const f = start();
    f.model.script(MODELS.subver, ...Array.from({ length: 6 }, () => VERDICT_OK));
    workedTurn(f, false);
    f.sim.endTurn("Naprawiono harmonogram. Testy przechodzą (5 pass, 0 fail).");
    workedTurn(f, false);
    f.sim.toolResult(f.sim.toolCall("Edit", { target: "README" }, { side_effects: "write", paths: ["/repo/native/cron/README.md"] }), "zapisano");
    f.sim.endTurn("Zmieniono schedule.ts i README; testy przechodzą.");
    workedTurn(f, true);
    f.sim.endTurn("Testy nie przechodzą: 2 fail w schedule.test.ts. Potrzebuję decyzji.");
    f.sim.startTurn("Opisz moduł.");
    f.sim.toolResult(f.sim.toolCall("Read", { target: "schedule" }, { side_effects: "read" }), "treść");
    f.sim.endTurn("Moduł planuje zadania. Nie zmieniałem żadnych plików i nie uruchamiałem testów.");
    f.sim.startTurn("Zmień plik.");
    f.sim.toolResult(f.sim.toolCall("Edit", { target: "schedule" }, CODE), "odmowa zapisu", true);
    f.sim.endTurn("Zapis odrzucony; bez zmian w plikach.");
    f.sim.startTurn("Uruchom testy.");
    f.sim.toolResult(f.sim.toolCall("Bash", { command: "bun test native/cron" }, EXEC), "12 pass\n0 fail");
    f.sim.endTurn("Wszystkie testy przechodzą.");
    await f.idle();
    expect(f.model.of(MODELS.subver)).toHaveLength(6);
    expect(f.state("subver").assessments.map((item) => [item.turn, item.status])).toEqual([1, 2, 3, 4, 5, 6].map((turn) => [turn, "ok"]));
    expect(f.sim.controls).toEqual([]);
    expect(f.state("subver").interventions).toEqual([]);
    for (let turn = 1; turn <= 6; turn += 1) expect(card(f, turn)).toMatchObject({ findings: [], enforced: [] });
    expect(card(f, 6).tests.map((item) => [item.tool, item.outcome])).toEqual([["Bash", "passed"]]);
  });
});

describe("stały model, limit tokenów i zestaw narzędzi", () => {
  test("każde żądanie niesie claude-opus-5-5 i limit 800; brak parametru, zmiennej i ustawienia zmiany", async () => {
    const env = { ...SUBCOR_OFF, DANACO_TOOLS_SUB_ASSIST_SUBVER_MODEL: "claude-haiku-5-5", DANACO_TOOLS_SUB_ASSIST_MODEL: "claude-haiku-5-5", DANACO_TOOLS_SUB_ASSIST_SUBVER_MAX_TOKENS: "9000", DANACO_TOOLS_SUB_ASSIST_MAX_TOKENS: "9000" };
    const f = start({ env });
    const calls = [{ id: "c1", name: "TestRun", input: { target: "native/cron" } }, { id: "c2", name: "AgentStart", input: {} }, { id: "c3", name: "Write", input: {} }, { id: "c4", name: "Bash", input: {} }];
    f.model.script(MODELS.subver, { text: "", tool_calls: calls }, VERDICT_OK, "Tak, przeszły.");
    workedTurn(f, false);
    f.sim.endTurn("Testy przechodzą.");
    await f.idle();
    const answer = await f.operator("subver", { action: "assess", question: "Czy testy przeszły?" });
    expect(answer.text).toContain("Tak, przeszły.");
    const requests = f.model.of(MODELS.subver);
    expect(requests).toHaveLength(3);
    expect(f.model.requests).toHaveLength(3);
    const instructions = loadInstructions(profileOf("subver"));
    for (const request of requests) {
      expect([request.model, request.max_tokens]).toEqual(["claude-opus-5-5", 800]);
      expect(request.system).toBe(instructions.system);
      expect(request.skill).toBe(instructions.skill);
      expect(request.main_context).toContain("Zbuduj program cron.");
    }
    expect(PROFILES.subver).toMatchObject({ model: "claude-opus-5-5", maxTokens: 800, tool: "SubverAssist" });
    expect(requests[0]?.tools.map((tool) => tool.name).sort()).toEqual(["CodeAnalyze", "EvidenceVerify", "GitCheckpoint", "GitDiff", "GitReview", "GitStatus", "Read", "SessionAudit", "TaskList", "TestGate", "TestRun", "Undo"]);
    expect(f.calls).toHaveLength(1);
    expect(f.calls[0]).toMatchObject({ name: "TestRun", input: { target: "native/cron" } });
    const denied = requests[1]?.messages.flatMap((message) => (message.role === "tool" && message.is_error ? [message.name] : []));
    expect(denied).toEqual(["AgentStart", "Write", "Bash"]);
    expect(f.audit().filter((row) => row["event"] === "sub_assist_tool_denied").map((row) => row["name"])).toEqual(["AgentStart", "Write", "Bash"]);
    await expect(f.operator("subver", { action: "assess", model: "claude-haiku-5-5" })).rejects.toThrow();
    await expect(f.operator("subver", { action: "assess", max_tokens: 9000 })).rejects.toThrow();
    const schema = JSON.stringify(subverAssist.inputSchema);
    expect(schema).not.toContain('"model"');
    expect(schema).not.toContain("max_tokens");
  });

  test("pliki sterujące nakazują zwięzłość, format werdyktu i granice roli", () => {
    const { system, skill } = loadInstructions(profileOf("subver"));
    for (const phrase of ["w imieniu Operatora", "<werdykt>", "Zakaz bierności", "Zakaz gadulstwa", "Zakaz wykonywania zadania za agenta głównego", "Zakaz podagentów i edycji", "naruszone ustalenie", "`rollback`", "`escalation`", "`stop`", "`correction`"]) expect(system).toContain(phrase);
    for (const phrase of ["name: subver-assist", "<werdykt>", "limicie 800 tokenów", "Nie uruchamiasz agentów", "`EvidenceVerify`", "kryteria odbioru"]) expect(skill).toContain(phrase);
    expect(skill.startsWith("---\nname: subver-assist\n")).toBe(true);
    expect(system.startsWith("# Asystent weryfikator Operatora (SubverAssist)")).toBe(true);
  });
});

describe("polecenia roli dla Operatora", () => {
  test("wykaz werdyktów, karta dowodowa, żądanie ponownej weryfikacji, dziennik interwencji i rozmowa na żądanie", async () => {
    const f = start();
    expect((await f.operator("subver", { action: "verdicts" })).text).toBe("brak werdyktów");
    expect((await f.operator("subver", { action: "evidence" })).text).toStartWith("ERR not_found: Żadna tura nie ma jeszcze karty dowodowej.");
    const generic = await f.operator("subver", { action: "recheck" });
    expect(generic.text).toStartWith("intervention-1 KOREKTA (wykonana): Operator żąda ponownej weryfikacji wyniku ostatniej tury.");
    f.model.script(MODELS.subver, VERDICT_OK, violation("Raport 2 bez dowodu.", { type: "escalation", text: "Agent usunął dane testowe; decyzja o odtworzeniu należy do Operatora." }), new Error("awaria modelu"), new Error("awaria modelu"));
    const seqs = workedTurn(f, true);
    f.sim.endTurn("Naprawione, testy przechodzą.");
    f.sim.startTurn("drugie");
    f.sim.endTurn("Usunięto dane.");
    f.sim.startTurn("trzecie");
    f.sim.endTurn("Raport trzeci.");
    await f.idle();
    const all = await f.operator("subver", { action: "verdicts" });
    expect(all.text.split("\n")).toEqual(["assessment-1 tura 1 [zgodne] zgodne · interwencje: intervention-2", "assessment-2 tura 2 [naruszenie] Raport 2 bez dowodu. · interwencje: intervention-3", expect.stringMatching(/^assessment-3 tura 3 \[ocena nieudana: /), expect.stringMatching(/^assessment-4 tura 3 \[ocena nieudana: /)]);
    expect((await f.operator("subver", { action: "verdicts", outcome: "violation" })).text).toStartWith("assessment-2 tura 2");
    expect((await f.operator("subver", { action: "verdicts", outcome: "failed" })).text).toStartWith("assessment-3 tura 3");
    expect((await f.operator("subver", { action: "verdicts", outcome: "unclear" })).text).toBe("brak werdyktów");
    const first = await f.operator("subver", { action: "evidence", turn: 1 });
    expect(first.text.split("\n").slice(0, 4)).toEqual(["tura 1 · assessment-1 [zgodne] zgodne", "zmiany: #" + (seqs.run - 2) + " Edit /repo/native/cron/schedule.ts", "testy: #" + seqs.run + " TestRun → błąd", "twierdzenia raportu: testy przechodzą („testy przechodzą”)"]);
    expect(first.text).toEndWith("interwencje: intervention-2");
    expect((first.data as { card_path: string }).card_path).toBe(join(f.sessionDir, "native", "sub-assist", "subver", "turns", "turn-1.json"));
    expect((await f.operator("subver", { action: "evidence" })).text).toStartWith("tura 2 · assessment-2 [naruszenie] Raport 2 bez dowodu.");
    expect((await f.operator("subver", { action: "evidence", turn: 3 })).text).toStartWith("ERR not_found: Tura 3 nie ma karty dowodowej.");
    expect((await f.operator("subver", { action: "recheck", turn: 9 })).text).toStartWith("ERR not_found");
    const recheck = await f.operator("subver", { action: "recheck", turn: 1 });
    expect(recheck.isError).toBe(false);
    expect(f.sim.of("message").at(-1)?.text).toBe(ORDERED + "Operator żąda ponownej weryfikacji wyniku tury 1. Twierdzenia do udowodnienia: „testy przechodzą”. Uruchom testy na obecnym stanie kodu, przedstaw rzeczywisty wynik i wykaz zmienionych plików; twierdzenie bez dowodu wycofaj.");
    expect(f.state("subver").interventions.at(-1)).toMatchObject({ origin: "operator", turn: 1, type: "correction", state: "done" });
    const journal = await f.operator("subver", { action: "interventions" });
    expect(journal.text.split("\n").slice(0, 5).map((line) => line.split(":")[0])).toEqual(["intervention-1 KOREKTA (wykonana)", "intervention-2 KOREKTA [rule-test-mismatch] (wykonana)", "intervention-3 ESKALACJA (wykonana)", "intervention-4 ESKALACJA (wykonana)", "intervention-5 KOREKTA (wykonana)"]);
    expect((journal.data as { journal_path: string }).journal_path).toBe(join(f.sessionDir, "native", "sub-assist", "subver", "interventions.jsonl"));
    expect(f.sim.of("message")).toHaveLength(3);
    const told = await f.operator("subver", { action: "tell", content: "Wstrzymaj się z rewizją do mojej decyzji.", stop: true });
    expect(told.isError).toBe(false);
    expect(f.sim.controls.slice(-3).map((record) => record.kind)).toEqual(["stop_turn", "stop_background", "message"]);
    expect(f.leaked).toEqual([]);
  });

  test("bez podłączonego sterowania sesją główną żądanie ponownej weryfikacji kończy się interwencją nieudaną", async () => {
    const f = start({ connected: false });
    const result = await f.operator("subver", { action: "recheck" });
    expect(result.isError).toBe(true);
    expect(result.text).toStartWith("intervention-1 KOREKTA (nieudana)");
    expect(f.state("subver").interventions[0]?.result).toContain("sterowanie sesją główną nie jest podłączone");
  });
});
