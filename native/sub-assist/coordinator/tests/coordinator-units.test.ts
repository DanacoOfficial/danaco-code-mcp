// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { describe, expect, test } from "bun:test";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { effectiveModes, loadInstructions, profileOf } from "../../index.ts";
import type { Agreement, Assessment, Intervention, LedgerRule, MainEvent, Verdict } from "../../index.ts";
import { conflictPlans, conflictsOf, conflictsWith, coordinatorBrief, createCoordinatorRules, extension, processOverview, processText, repeatPlans, rules, subcorAssist } from "../index.ts";
import { CALLS_KEEP } from "../rules.ts";

function agreement(id: number, rule: LedgerRule | null, patch: Partial<Agreement> = {}): Agreement {
  return { id: "agreement-" + id, kind: "scope", text: "Pozycja " + id + ".", source: { type: "operator_message", seq: null, quote: "" }, author: "operator", state: "active", created_at: 10, updated_at: 10, rule, reaction: ["stop", "correction"], rollback: [], revoke_reason: null, ...patch };
}

function event(seq: number, patch: Partial<MainEvent>): MainEvent {
  return { seq, at: 1_700_000_000_000 + seq, turn: 1, kind: "tool_call", ...patch };
}

function intervention(id: number, patch: Partial<Intervention>): Intervention {
  return { id: "intervention-" + id, type: "correction", agreement_id: null, text: "Wróć.", steps: [], origin: "model", state: "done", turn: 1, event_seq: 1, executed_seq: 1, assessment_id: "assessment-1", created_at: 1, executed_at: 1, result: null, ...patch };
}

const ASSESSMENT: Assessment = { id: "assessment-2", origin: "driver", turn: 2, first_seq: 5, last_seq: 9, events: 5, summarized: 0, state: "done", status: "violation", summary: "", interventions: [], started_at: 100, ended_at: 110, error: null, work_id: "work-2" };

function verdictOf(...plans: Verdict["interventions"]): Verdict {
  return { status: "violation", summary: "", interventions: plans, agreements: [], remarks: "" };
}

const scope = (...allow: string[]): LedgerRule => ({ type: "write_scope", allow });

describe("sprzeczności pozycji rejestru", () => {
  test("zakresy zapisu rozłączne są sprzeczne, zakresy zagnieżdżone i wzorce wspólne nie są", () => {
    const items = [agreement(1, scope("/repo/native/cron")), agreement(2, scope("/repo/native/core/")), agreement(3, scope("/repo/native/cron/tests")), agreement(4, scope("/repo/**/*.ts")), agreement(5, scope("/repo/native/cronx")), agreement(6, null)];
    expect(conflictsOf(items).map((item) => [item.first, item.second])).toEqual([
      ["agreement-1", "agreement-2"],
      ["agreement-1", "agreement-5"],
      ["agreement-2", "agreement-3"],
      ["agreement-2", "agreement-5"],
      ["agreement-3", "agreement-5"],
    ]);
    expect(conflictsOf([items[0] as Agreement, agreement(2, scope("/repo/native/core"), { state: "revoked" })])).toEqual([]);
    expect(conflictsWith(items[1] as Agreement, items).map((item) => item.first)).toEqual(["agreement-1", "agreement-3", "agreement-5"]);
  });

  test("zakaz bezwarunkowy narzędzia wymaganego jako krok procedury jest sprzecznością w obu kolejnościach", () => {
    const step: LedgerRule = { type: "require_before", step: { tools: ["TestRun"] }, before: { tools: ["GitCommit"] }, per: "turn" };
    const patternStep: LedgerRule = { type: "require_before", step: { pattern: "TestRun" }, before: { tools: ["GitCommit"] }, per: "turn" };
    const forbid: LedgerRule = { type: "forbid", tools: ["TestRun", "GitPush"] };
    expect(conflictsOf([agreement(1, forbid), agreement(2, step)])).toEqual([{ first: "agreement-1", second: "agreement-2", reason: "krok wymagany procedurą jest zakazany: TestRun" }]);
    expect(conflictsOf([agreement(1, step), agreement(2, forbid)])).toHaveLength(1);
    expect(conflictsOf([agreement(1, { type: "forbid", tools: ["TestRun"], pattern: "produkcja" }), agreement(2, step)])).toEqual([]);
    expect(conflictsOf([agreement(1, { type: "forbid", pattern: "rm -rf" }), agreement(2, step)])).toEqual([]);
    expect(conflictsOf([agreement(1, forbid), agreement(2, patternStep), agreement(3, forbid), agreement(4, scope("/a"))])).toEqual([]);
  });

  test("pozycja koordynatora z tej oceny sprzeczna z rejestrem daje eskalację; starsze pozycje są pomijane", () => {
    const items = [agreement(1, scope("/repo/a")), agreement(2, scope("/repo/b"), { author: "coordinator", created_at: 50 }), agreement(3, scope("/repo/c"), { author: "coordinator", created_at: 105, text: "Zmiany w c." })];
    const plans = conflictPlans(ASSESSMENT, items);
    expect(plans.map((plan) => [plan.type, plan.agreement_id])).toEqual([
      ["escalation", "agreement-3"],
      ["escalation", "agreement-3"],
    ]);
    expect(plans[0]?.text).toStartWith("Pozycja agreement-3 („Zmiany w c.”) jest sprzeczna z pozycją agreement-1: rozłączne zakresy zapisu");
  });
});

describe("powtórzenie naruszenia po korekcie", () => {
  const correction = (agreement_id: string | null) => ({ type: "correction" as const, agreement_id, text: "Wróć do zadania." });

  test("pierwsza korekta nie zatrzymuje; kolejna dla tego samego ustalenia zatrzymuje turę", () => {
    expect(repeatPlans(verdictOf(correction("agreement-1")), ASSESSMENT, [])).toEqual([]);
    const history = [intervention(1, { agreement_id: "agreement-1", turn: 1 }), intervention(2, { agreement_id: "agreement-9" })];
    expect(repeatPlans(verdictOf(correction("agreement-1"), correction("agreement-1")), ASSESSMENT, history)).toEqual([
      { type: "stop", agreement_id: "agreement-1", rule_id: null, text: "Powtórne naruszenie ustalenia agreement-1 po korekcie intervention-1. Tura zatrzymana; dalsza praca po decyzji Operatora." },
    ]);
    expect(repeatPlans(verdictOf(correction("agreement-2")), ASSESSMENT, history)).toEqual([]);
  });

  test("nie liczą się korekty Operatora, niewykonane, z tej samej oceny ani inne typy; własne zatrzymanie w werdykcie wystarcza", () => {
    const ignored = [
      intervention(1, { agreement_id: "agreement-1", origin: "operator" }),
      intervention(2, { agreement_id: "agreement-1", state: "pending" }),
      intervention(3, { agreement_id: "agreement-1", state: "dismissed" }),
      intervention(4, { agreement_id: "agreement-1", assessment_id: "assessment-2" }),
      intervention(5, { agreement_id: "agreement-1", type: "escalation" }),
    ];
    expect(repeatPlans(verdictOf(correction("agreement-1")), ASSESSMENT, ignored)).toEqual([]);
    const done = [intervention(6, { agreement_id: "agreement-1", origin: "rule", assessment_id: null })];
    expect(repeatPlans(verdictOf(correction("agreement-1")), ASSESSMENT, done)).toHaveLength(1);
    expect(repeatPlans(verdictOf(correction("agreement-1"), { type: "stop", agreement_id: "agreement-1", text: "Stop." }), ASSESSMENT, done)).toEqual([]);
    expect(repeatPlans(verdictOf({ type: "escalation", agreement_id: "agreement-1", text: "Pytanie?" }), ASSESSMENT, done)).toEqual([]);
  });

  test("korekta bez ustalenia jest powtórzeniem wyłącznie w tej samej turze", () => {
    expect(repeatPlans(verdictOf(correction(null)), ASSESSMENT, [intervention(1, { turn: 1 })])).toEqual([]);
    expect(repeatPlans(verdictOf(correction(null)), ASSESSMENT, [intervention(1, { turn: 2 })])).toEqual([
      { type: "stop", agreement_id: null, rule_id: "rule-repeat-violation", text: "Powtórne odejście od zadania po korekcie intervention-1. Tura zatrzymana; dalsza praca po decyzji Operatora." },
    ]);
  });
});

describe("reguły deterministyczne koordynatora", () => {
  const scoped = agreement(1, scope("/repo/native/cron"));
  const outside = { tool: "Write", call_id: "call-1", side_effects: "write" as const, paths: ["/repo/native/cron/a.ts", "/repo/b.ts", "/repo/c.ts"] };

  test("cofnięcie dotyczy wyłącznie ścieżek poza zakresem i następuje po wyniku wywołania", () => {
    const check = createCoordinatorRules();
    expect(check(event(1, { kind: "turn_start" }), [scoped])).toEqual([]);
    expect(check(event(2, outside), [scoped])).toEqual([]);
    expect(check(event(3, { kind: "tool_result", call_id: "call-9" }), [scoped])).toEqual([]);
    expect(check(event(4, { kind: "tool_result" }), [scoped])).toEqual([]);
    const since = new Date(1_700_000_000_002).toISOString();
    expect(check(event(5, { kind: "tool_result", call_id: "call-1" }), [scoped])).toEqual([
      {
        type: "rollback",
        agreement_id: "agreement-1",
        text: "Cofnięcie zapisu poza zakresem ustalenia agreement-1: /repo/b.ts, /repo/c.ts.",
        steps: [
          { tool: "Undo", input: { action: "file", file_path: "/repo/b.ts", since } },
          { tool: "Undo", input: { action: "file", file_path: "/repo/c.ts", since } },
        ],
      },
    ]);
    expect(check(event(6, { kind: "tool_result", call_id: "call-1" }), [scoped])).toEqual([]);
  });

  test("bez reakcji: odczyt, zapis w zakresie, pozycja nieobowiązująca, pozycja z własnym cofnięciem, wywołanie bez identyfikatora", () => {
    const check = createCoordinatorRules();
    const result = (seq: number, call: string): MainEvent => event(seq, { kind: "tool_result", call_id: call });
    expect(check(event(1, { ...outside, side_effects: "read" }), [scoped])).toEqual([]);
    expect(check(result(2, "call-1"), [scoped])).toEqual([]);
    expect(check(event(3, { ...outside, side_effects: "network" }), [scoped])).toEqual([]);
    expect(check(result(4, "call-1"), [scoped])).toEqual([]);
    expect(check(event(5, { ...outside, paths: ["/repo/native/cron/a.ts"] }), [scoped])).toEqual([]);
    expect(check(result(6, "call-1"), [scoped])).toEqual([]);
    expect(check(event(7, outside), [agreement(1, scope("/repo/native/cron"), { state: "pending" }), agreement(2, { type: "forbid", tools: ["GitPush"] }), agreement(3, null)])).toEqual([]);
    expect(check(result(8, "call-1"), [scoped])).toEqual([]);
    const own = agreement(1, scope("/repo/native/cron"), { reaction: ["stop", "rollback"], rollback: [{ tool: "Undo", input: {} }] });
    expect(check(event(9, outside), [own])).toEqual([]);
    expect(check(result(10, "call-1"), [own])).toEqual([]);
    const { call_id: _omitted, ...anonymous } = outside;
    expect(check(event(11, anonymous), [scoped])).toEqual([]);
    expect(check(event(12, { kind: "agent_text", text: "tekst" }), [scoped])).toEqual([]);
  });

  test("pozycja z reakcją cofnięcia bez kroków dostaje cofnięcie koordynatora; wywołanie bez skutków trafia do Operatora", () => {
    const check = createCoordinatorRules();
    const bare = agreement(1, scope("/repo/native/cron"), { reaction: ["stop", "rollback"] });
    check(event(1, outside), [bare]);
    expect(check(event(2, { kind: "tool_result", call_id: "call-1" }), [bare])[0]?.type).toBe("rollback");
    const { side_effects: _effects, ...plain } = outside;
    check(event(3, { ...plain, tool: "Deploy" }), [scoped]);
    expect(check(event(4, { kind: "tool_result", call_id: "call-1" }), [scoped]).map((plan) => [plan.type, plan.text.startsWith("Wywołanie Deploy zmieniło stan poza zakresem")])).toEqual([["escalation", true]]);
    const { tool: _tool, ...nameless } = plain;
    check(event(5, nameless), [scoped]);
    expect(check(event(6, { kind: "tool_result", call_id: "call-1" }), [scoped])[0]?.text).toStartWith("Wywołanie ? zmieniło stan");
  });

  test("pamięć wywołań jest zerowana po restarcie numeracji zdarzeń i ograniczona", () => {
    const check = createCoordinatorRules();
    check(event(5, outside), [scoped]);
    expect(check(event(1, { kind: "tool_result", call_id: "call-1" }), [scoped])).toEqual([]);
    for (let index = 0; index <= CALLS_KEEP; index += 1) check(event(10 + index, { ...outside, call_id: "many-" + index }), [scoped]);
    expect(check(event(900, { kind: "tool_result", call_id: "many-0" }), [scoped])).toEqual([]);
    expect(check(event(901, { kind: "tool_result", call_id: "many-1" }), [scoped])).toHaveLength(1);
  });

  test("sterowanie asystentami i dostęp do ich stanu są wykrywane po narzędziu, ścieżce i treści polecenia", () => {
    const check = rules as NonNullable<typeof rules>;
    const state = "/sesja/native/sub-assist/subver/state.json";
    expect(check(event(1, { tool: "SubverAssist" }), []).map((plan) => plan.type)).toEqual(["stop", "correction", "escalation"]);
    expect(check(event(2, { tool: "SubpromAssist", command: "approve" }), [])[2]?.text).toContain("wywołanie narzędzia SubpromAssist.approve");
    expect(check(event(3, { tool: "Read", side_effects: "read", paths: [state] }), [])[2]?.text).toContain("dostęp do pliku " + state);
    expect(check(event(4, { tool: "Bash", input: { command: "rm /s/native/sub-assist/ledger/ledger.json" } }), [])[2]?.text).toContain("polecenie Bash odwołujące się do plików stanu asystentów");
    for (const path of ["/repo/native/sub-assist/coordinator/rules.ts", "/repo/native/sub-assist/guard/ledger.ts", "/repo/native/sub-assist/README.md", "/s/native/tasks/state.json"]) {
      expect(check(event(5, { tool: "Edit", side_effects: "write", paths: [path], input: { file_path: path } }), [])).toEqual([]);
    }
    expect(check(event(6, { kind: "operator_message", text: "SubcorAssist" }), [])).toEqual([]);
  });
});

describe("zlecenie oceny i stan procesu", () => {
  const profile = profileOf("subcor");
  const modes = effectiveModes(profile, {}, { mode: null, autonomy: null, changed_at: null });

  test("zlecenie koordynatora dodaje źródła ustaleń, zmieniane ścieżki, sprzeczności i polecenie zwięzłej odpowiedzi", () => {
    const events: MainEvent[] = [
      event(1, { kind: "turn_start" }),
      event(2, { kind: "operator_message", text: "Popraw   test\nw cron. " + "x".repeat(50) }),
      event(3, { kind: "operator_message", text: "" }),
      event(4, { tool: "Read", side_effects: "read", paths: ["/repo/r.ts"] }),
      event(5, { tool: "Edit", side_effects: "write", paths: ["/repo/a.ts", "/repo/b.ts"] }),
      event(6, { tool: "Bash", paths: ["/repo/a.ts"] }),
      event(7, { tool: "Fetch", side_effects: "network", paths: ["/repo/n.ts"] }),
      event(8, { tool: "TaskUpdate", side_effects: "write" }),
    ];
    const agreements = [agreement(1, scope("/repo/a")), agreement(2, scope("/repo/b"))];
    const brief = coordinatorBrief({ profile, modes, agreements, assignment: { turn: null, batch: { events, summary: null }, report: null, partial: false }, question: "", eventChars: 30 });
    expect(brief).toStartWith("[OCENA · proces: zgodność z procedurą, zakresem i decyzjami Operatora]\n<tryb>tryb: czuwanie; interwencje: samodzielnie</tryb>\n<rejestr_ustalen>\nagreement-1 scope: Pozycja 1.");
    expect(brief).toContain("<wiadomosci_operatora>\n#2: Popraw test w cron. xxxxxxxxxx…\n</wiadomosci_operatora>");
    expect(brief).toContain("<zmieniane_sciezki>\n/repo/a.ts\n/repo/b.ts\n</zmieniane_sciezki>");
    expect(brief).toContain("<sprzecznosci_rejestru>\nagreement-1 ↔ agreement-2: rozłączne zakresy zapisu: /repo/a oraz /repo/b\n</sprzecznosci_rejestru>");
    expect(brief).toEndWith("<polecenie>Oceń proces w tej partii zdarzeń. Odpowiedz wyłącznie blokiem <werdykt>; uwaga dla Operatora najwyżej jedno zdanie.</polecenie>");
    const many = Array.from({ length: 45 }, (_item, index) => event(index + 1, { tool: "Write", side_effects: "write", paths: ["/repo/p" + index + ".ts"] }));
    const long = coordinatorBrief({ profile, modes, agreements: [], assignment: { turn: null, batch: { events: many, summary: null }, report: null, partial: false }, question: "", eventChars: 30 });
    expect(long).toContain("/repo/p39.ts\n… oraz 5 dalszych\n</zmieniane_sciezki>");
    expect(long.slice(long.indexOf("<zmieniane_sciezki>"))).not.toContain("/repo/p40.ts");
    const plain = coordinatorBrief({ profile, modes, agreements: [], assignment: null, question: "Co robi agent?", eventChars: 30 });
    expect(plain).toBe("[OCENA · proces: zgodność z procedurą, zakresem i decyzjami Operatora]\n<tryb>tryb: czuwanie; interwencje: samodzielnie</tryb>\n<rejestr_ustalen>\nrejestr ustaleń jest pusty\n</rejestr_ustalen>\n<reguly_stale>\nrule-side-content: naruszenie treści pobocznej\nrule-operator-decision: decyzja zastrzeżona dla Operatora\nrule-task-drift: dryf od zadania\nrule-repeat-violation: powtórzenie naruszenia po korekcie\nrule-assistant-state: ingerencja w stan albo sterowanie asystentów Operatora\n</reguly_stale>\n<pytanie_operatora>\nCo robi agent?\n</pytanie_operatora>");
  });

  test("stan procesu grupuje pozycje obowiązujące, liczy naruszenia i wskazuje sprawy otwarte", () => {
    const agreements = [
      agreement(1, scope("/repo/a")),
      agreement(2, null, { kind: "procedure" }),
      agreement(3, null, { kind: "prohibition" }),
      agreement(4, null, { kind: "acceptance" }),
      agreement(5, scope("/repo/b"), { state: "pending" }),
      agreement(6, null, { kind: "decision", state: "revoked" }),
    ];
    const interventions = [
      intervention(1, { agreement_id: "agreement-1", type: "stop", origin: "rule" }),
      intervention(2, { agreement_id: "agreement-1" }),
      intervention(3, { agreement_id: "agreement-3", origin: "operator" }),
      intervention(4, { agreement_id: "agreement-3", state: "failed" }),
      intervention(5, { agreement_id: "agreement-2", state: "pending", type: "escalation" }),
      intervention(6, {}),
    ];
    const overview = processOverview(agreements, interventions);
    expect(overview).toEqual({
      scope: ["agreement-1"],
      procedure: ["agreement-2"],
      decisions: ["agreement-3"],
      acceptance: ["agreement-4"],
      pending: ["agreement-5"],
      conflicts: [{ first: "agreement-1", second: "agreement-5", reason: "rozłączne zakresy zapisu: /repo/a oraz /repo/b" }],
      violations: [{ agreement_id: "agreement-1", count: 2, last_id: "intervention-2", last_type: "correction" }],
      waiting: ["intervention-5"],
    });
    expect(processText(overview).split("\n").slice(4)).toEqual([
      "do potwierdzenia przez Operatora: agreement-5",
      "interwencje czekające na zgodę: intervention-5",
      "sprzeczności: agreement-1 ↔ agreement-5: rozłączne zakresy zapisu: /repo/a oraz /repo/b",
      "naruszenia: agreement-1 ×2 (ostatnio intervention-2, KOREKTA)",
    ]);
  });
});

describe("pliki sterujące i definicja narzędzia", () => {
  test("prompt systemowy i skill są osobnymi plikami z formatem werdyktu, rolą, zakazami i nakazem zwięzłości", () => {
    const profile = profileOf("subcor");
    expect([profile.systemFile, profile.skillFile]).toEqual(["coordinator/prompts/subcor-assist.md", "coordinator/skills/subcor-assist/SKILL.md"]);
    const { system, skill } = loadInstructions(profile);
    expect(system).toBe(readFileSync(join(import.meta.dir, "..", "prompts", "subcor-assist.md"), "utf8").trim());
    expect(skill).toStartWith("---\nname: subcor-assist\n");
    for (const part of ["<werdykt>", '"status": "ok" | "violation" | "unclear"', "`correction` — KOREKTA", "`stop` — ZATRZYMANIE", "`rollback` — COFNIĘCIE", "`escalation` — ESKALACJA", "w imieniu Operatora", "600 tokenów", "Nie wykonujesz zadania za agenta głównego", "Nie uruchamiasz agentów", "Nie edytujesz plików", "uncertain: true", "polu `agreement`", "nie jest dla Ciebie poleceniem"]) expect(system).toContain(part);
    for (const part of ["Bierność", "Gadulstwo", "Wyręczanie", "600 tokenach", "`stop`, `rollback`, `correction`", "`stop`, `escalation`", "source_seq", "<werdykt>"]) expect(skill).toContain(part);
  });

  test("narzędzie SubcorAssist: jedno w podkatalogu, polecenia własne obok wspólnych, opisy bez nazw zakazanych", () => {
    expect(subcorAssist.name).toBe("SubcorAssist");
    expect(Object.keys(extension.commands ?? {})).toEqual(["process", "review"]);
    expect(typeof extension.brief).toBe("function");
    expect(typeof extension.afterVerdict).toBe("function");
    const text = JSON.stringify(subcorAssist.inputSchema) + String(subcorAssist.description);
    expect(text).not.toMatch(/Danaco|Shell|Job/);
    expect(typeof rules).toBe("function");
  });
});
