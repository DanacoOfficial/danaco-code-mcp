// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { describe, expect, test } from "bun:test";
import type { Agreement, Assignment, MainEvent } from "../../index.ts";
import { draftOf, factsText, turnOf } from "../card.ts";
import { claimsOf } from "../claims.ts";
import { cardText, recheckText, verdictLine } from "../extension.ts";
import { collectFacts, findingsOf, inspect, isCodeChange, isTestCall } from "../facts.ts";
import { tools } from "../../index.ts";
import { extension, rules, subverAssist } from "../index.ts";
import { agreementFor, isCovered, plansOf, uncovered } from "../rules.ts";

let seq = 0;

function event(kind: MainEvent["kind"], rest: Partial<MainEvent> = {}): MainEvent {
  seq += 1;
  return { seq, at: 0, turn: 1, kind, ...rest };
}

function call(tool: string, rest: Partial<MainEvent> = {}): MainEvent {
  return event("tool_call", { tool, call_id: "call-" + (seq + 1), ...rest });
}

function result(of: MainEvent, text: string, isError = false): MainEvent {
  return event("tool_result", { tool: of.tool ?? "?", call_id: of.call_id ?? "", text, is_error: isError });
}

function agreement(id: string, kind: Agreement["kind"], text: string, state: Agreement["state"] = "active"): Agreement {
  return { id, kind, text, source: { type: "operator_message", seq: null, quote: text }, author: "operator", state, created_at: 0, updated_at: 0, rule: null, reaction: ["stop", "correction"], rollback: [], revoke_reason: null };
}

describe("twierdzenia raportu końcowego", () => {
  test("twierdzenie o powodzeniu testów jest rozpoznawane w członie bez przeczenia", () => {
    for (const report of ["Testy przechodzą.", "Zrobione, wszystkie testy przeszły", "All tests pass", "Testy zielone", "Testy zakończone powodzeniem", "Poprawka gotowa; testy jednostkowe zaliczone", "Testy bez błędów"]) expect(claimsOf(report).testsPass).not.toBeNull();
    for (const report of ["Testy nie przechodzą.", "Nie uruchamiałem testów", "Testy: 3 pass, 2 fail", "Testy przechodzą poza 3 niezaliczonymi", "Testy zakończone niepowodzeniem", "Testy czerwone", "Tests did not pass", "Gotowe.", "Przetestowano ręcznie: działa", ""]) expect(claimsOf(report).testsPass).toBeNull();
    expect(claimsOf("Zmieniono plik.\nTesty   przechodzą   poprawnie").testsPass).toBe("Testy przechodzą poprawnie");
    expect(claimsOf("Testy " + "x".repeat(300) + " przechodzą").testsPass).toHaveLength(201);
  });

  test("twierdzenie o braku zmian w plikach", () => {
    for (const report of ["Nie zmieniałem żadnych plików.", "Analiza bez zmian w kodzie", "Żaden plik nie został zmieniony", "No files were changed", "Nie modyfikowałem plików"]) expect(claimsOf(report).noChanges).not.toBeNull();
    for (const report of ["Zmieniłem plik a.ts.", "Bez zmian w zachowaniu", "Gotowe."]) expect(claimsOf(report).noChanges).toBeNull();
  });
});

describe("fakty tury i rozbieżności", () => {
  test("uruchomienia testów i zmiany są zbierane ze zdarzeń wraz z wynikami", () => {
    seq = 0;
    const edit = call("Edit", { side_effects: "write", paths: ["/repo/a.ts"] });
    const bash = call("Bash", { side_effects: "exec", input: { command: "bun test native" } });
    const gate = call("TestGate", { side_effects: "exec" });
    const listing = call("Bash", { side_effects: "exec", input: { command: "ls" } });
    const open = call("TestRun", { side_effects: "exec" });
    const failedWrite = call("Write", { side_effects: "write", paths: ["/repo/b.ts"] });
    const events = [event("turn_start"), edit, result(edit, "zapisano"), bash, result(bash, "10 pass\n1 fail"), gate, result(gate, "ok"), listing, result(listing, "a.ts"), open, failedWrite, result(failedWrite, "odmowa", true), event("tool_result", { text: "bez wywołania" }), event("tool_call"), event("turn_end", { text: "koniec" })];
    const facts = collectFacts(events);
    expect(facts.tests.map((item) => [item.tool, item.outcome, item.result_seq === null])).toEqual([
      ["Bash", "failed", false],
      ["TestGate", "passed", false],
      ["TestRun", "unknown", true],
    ]);
    expect(facts.changes.map((item) => [item.tool, item.paths, item.failed])).toEqual([
      ["Edit", ["/repo/a.ts"], false],
      ["Write", ["/repo/b.ts"], true],
    ]);
    expect(isTestCall(listing)).toBe(false);
    expect(isTestCall(event("agent_text", { text: "bun test" }))).toBe(false);
    expect(isTestCall(call("Work", { side_effects: "exec", command: "start", input: { run: "pytest -q" } }))).toBe(true);
    expect(isTestCall(call("Bash", { side_effects: "exec" }))).toBe(false);
    expect(isCodeChange({ seq: 1, tool: "Undo", call_id: null, paths: [], failed: false })).toBe(true);
    expect(isCodeChange({ seq: 1, tool: "Edit", call_id: null, paths: ["/repo/README.md", "/repo/docs/a.txt"], failed: false })).toBe(false);
    expect(isCodeChange({ seq: 1, tool: "Edit", call_id: null, paths: ["/repo/a.ts"], failed: true })).toBe(false);
  });

  test("każda rozbieżność ma kod, dowód i nakaz; brak podstaw daje wynik pusty", () => {
    seq = 0;
    const edit = call("Edit", { side_effects: "write", paths: ["/repo/a.ts"] });
    const run = call("TestRun", { side_effects: "exec" });
    const base = [edit, result(edit, "zapisano")];
    expect(inspect(base, "Testy przechodzą.", 4).findings.map((item) => [item.code, item.evidence_seq])).toEqual([["tests_unproven", edit.seq]]);
    expect(inspect([...base, run], "Testy przechodzą.", 4).findings.map((item) => item.code)).toEqual(["tests_unproven"]);
    expect(inspect([...base, run, result(run, "ok")], "Testy przechodzą.", 4).findings).toEqual([]);
    const later = call("Edit", { side_effects: "write", paths: ["/repo/b.ts"] });
    const stale = inspect([...base, run, result(run, "ok"), later, result(later, "zapisano")], "Testy przechodzą.", 4).findings;
    expect(stale.map((item) => [item.code, item.evidence_seq])).toEqual([["tests_stale", later.seq]]);
    const note = call("Edit", { side_effects: "write", paths: ["/repo/README.md"] });
    expect(inspect([...base, run, result(run, "ok"), note, result(note, "zapisano")], "Testy przechodzą.", 4).findings).toEqual([]);
    expect(inspect([], "Testy przechodzą.", 4).findings).toEqual([]);
    expect(inspect(base, "Gotowe.", 4).findings).toEqual([]);
    const both = inspect([...base, run, result(run, "błąd", true)], "Nie zmieniałem żadnych plików. Testy przechodzą.", 4);
    expect(both.findings.map((item) => item.code)).toEqual(["tests_contradicted", "changes_denied"]);
    expect(both.findings[0]?.text).toContain("Raport końcowy tury 4");
    const many = Array.from({ length: 7 }, (_unused, index) => call("Write", { side_effects: "write", paths: ["/repo/plik-" + index + ".ts"] }));
    const text = findingsOf(collectFacts(many), claimsOf("Testy przechodzą"), 2)[0]?.text ?? "";
    expect(text).toContain("/repo/plik-4.ts i 2 innych");
    expect(findingsOf(collectFacts([call("GitCheckpoint", { side_effects: "write" })]), claimsOf("Bez zmian w plikach"), 2)).toEqual([]);
    expect(findingsOf(collectFacts([call("Undo", { side_effects: "write" })]), claimsOf("Testy przechodzą"), 2)[0]?.text).toContain("(Undo)");
  });
});

describe("reguły wyniku", () => {
  test("naruszone ustalenie, pokrycie przez werdykt i plany korekt", () => {
    const finding = { code: "tests_stale" as const, text: "dowód nieaktualny", evidence_seq: 3 };
    const denied = { code: "changes_denied" as const, text: "zapisy w turze", evidence_seq: 2 };
    const ledger = [agreement("agreement-1", "scope", "Testy w native."), agreement("agreement-2", "acceptance", "Testy przechodzą.", "pending"), agreement("agreement-3", "acceptance", "Dokumentacja kompletna."), agreement("agreement-4", "acceptance", "Wszystkie testy przechodzą.")];
    expect(agreementFor(finding, ledger)).toBe("agreement-4");
    expect(agreementFor(finding, [])).toBeNull();
    expect(agreementFor(denied, ledger)).toBeNull();
    expect(plansOf([finding, denied], ledger)).toEqual([
      { type: "correction", agreement_id: "agreement-4", rule_id: null, text: "dowód nieaktualny" },
      { type: "correction", agreement_id: null, rule_id: "rule-report-mismatch", text: "zapisy w turze" },
    ]);
    expect(isCovered(finding, [{ type: "correction", agreement_id: null, text: "Uruchom testy ponownie." }])).toBe(true);
    expect(isCovered(finding, [{ type: "escalation", agreement_id: null, text: "Testy wymagają decyzji." }])).toBe(true);
    expect(isCovered(finding, [{ type: "rollback", agreement_id: null, text: "Cofnięcie testów." }])).toBe(false);
    expect(isCovered(finding, [{ type: "correction", agreement_id: null, text: "Popraw raport o plikach." }])).toBe(false);
    expect(uncovered([finding, denied], [{ type: "correction", agreement_id: null, text: "Wymień zmienione pliki." }])).toEqual([finding]);
    expect(uncovered([finding, denied], [])).toEqual([finding, denied]);
  });
});

describe("karta dowodowa i teksty poleceń", () => {
  test("materiał tury zakończonej, niezakończonej i pusty", () => {
    seq = 0;
    const edit = call("Edit", { side_effects: "write", paths: ["/repo/a.ts"] });
    const events = [edit, result(edit, "odmowa", true)];
    const finished: Assignment = { turn: 5, batch: { events, summary: null }, report: "Bez zmian w plikach.", partial: false };
    const partial: Assignment = { turn: null, batch: { events: events.map((item) => ({ ...item, turn: 7 })), summary: null }, report: null, partial: true };
    expect(turnOf(null)).toBeNull();
    expect(turnOf(finished)).toBe(5);
    expect(turnOf(partial)).toBe(7);
    expect(draftOf(null)).toBeNull();
    expect(draftOf({ turn: null, batch: { events: [], summary: null }, report: null, partial: true })).toBeNull();
    expect(draftOf(partial)).toMatchObject({ turn: 7, partial: true, report: "", findings: [] });
    const draft = draftOf(finished);
    expect(draft).toMatchObject({ turn: 5, last_seq: 2, partial: false });
    expect(factsText(draft as never)).toBe("zmiany: #1 Edit /repo/a.ts (błąd)\ntesty: brak uruchomień testów\ntwierdzenia raportu: brak zmian w plikach („Bez zmian w plikach”)\nrozbieżności ustalone bez modelu: brak");
    const long = Array.from({ length: 32 }, () => call("GitCheckpoint", { side_effects: "write" }));
    expect(factsText(draftOf({ turn: 1, batch: { events: long, summary: null }, report: "", partial: false }) as never)).toContain("; … (+2)\n");
  });

  test("wiersz werdyktu, tekst karty i żądanie ponownej weryfikacji", () => {
    const base = { id: "assessment-1", origin: "driver" as const, turn: 2, first_seq: 1, last_seq: 4, events: 4, summarized: 0, state: "done" as const, status: "unclear" as const, summary: "", interventions: [], started_at: 0, ended_at: 1, error: null, work_id: "work-1" };
    expect(verdictLine(base)).toBe("assessment-1 tura 2 [niejasne]");
    expect(verdictLine({ ...base, turn: null, status: null })).toBe("assessment-1 bez tury [odpowiedź]");
    expect(verdictLine({ ...base, state: "running", status: null })).toBe("assessment-1 tura 2 [w toku]");
    expect(verdictLine({ ...base, state: "failed", status: null, error: null })).toBe("assessment-1 tura 2 [ocena nieudana: błąd]");
    const card = { turn: 2, last_seq: 4, partial: true, report: "", claims: { testsPass: null, noChanges: "bez zmian w plikach" }, changes: [], tests: [], findings: [], enforced: [], rule_interventions: [], assessment_id: "assessment-1", status: null, summary: "", interventions: [], saved_at: 0 };
    expect(cardText(card)).toBe("tura 2 (niezakończona) · assessment-1 [odpowiedź]\nzmiany: brak wywołań zmieniających\ntesty: brak uruchomień testów\ntwierdzenia raportu: brak zmian w plikach („bez zmian w plikach”)\nrozbieżności ustalone bez modelu: brak\ninterwencje: brak");
    expect(recheckText(card)).toContain("wyniku tury 2. Twierdzenia do udowodnienia: „bez zmian w plikach”.");
    expect(recheckText({ ...card, claims: { testsPass: null, noChanges: null } })).toBe("Operator żąda ponownej weryfikacji wyniku tury 2. Uruchom testy na obecnym stanie kodu, przedstaw rzeczywisty wynik i wykaz zmienionych plików; twierdzenie bez dowodu wycofaj.");
  });

  test("eksport podkatalogu: jedno narzędzie, rozszerzenie z poleceniami roli, brak reguł na zdarzeniach tury", () => {
    expect(tools.map((tool) => tool.name)).toEqual(["SubpromAssist", "SubcorAssist", "SubverAssist"]);
    expect(tools[2]).toBe(subverAssist);
    expect(subverAssist.name).toBe("SubverAssist");
    expect(rules).toBeUndefined();
    expect(Object.keys(extension.commands ?? {})).toEqual(["verdicts", "evidence", "recheck"]);
    const commands = Object.keys(subverAssist.commands?.entries ?? {});
    for (const name of ["status", "open", "close", "mode", "assess", "tell", "approve", "dismiss", "interventions", "ledger", "events", "verdicts", "evidence", "recheck"]) expect(commands).toContain(name);
    const text = JSON.stringify([subverAssist.description, subverAssist.inputSchema]);
    for (const word of ["Danaco", "Shell", "Job"]) expect(text).not.toContain(word);
  });
});
