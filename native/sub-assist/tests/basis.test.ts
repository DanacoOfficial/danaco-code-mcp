// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, describe, expect, test } from "bun:test";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { FIXED_RULES, PROGRAM_DIRECTORY, basisDenial, basisLabel, fixedRulesText, parseVerdict } from "../index.ts";
import type { Agreement } from "../index.ts";
import { MODELS, guardFixture, verdict } from "./guard-helpers.ts";
import type { GuardFixture } from "./guard-helpers.ts";

let current: GuardFixture | null = null;

function start(): GuardFixture {
  current = guardFixture({ env: { DANACO_TOOLS_SUB_ASSIST_SUBVER_MODE: "on_demand", DANACO_TOOLS_SUB_ASSIST_SUBCOR_MODE: "on_demand" } });
  return current;
}

afterEach(async () => {
  await current?.close();
  current = null;
});

function violation(...interventions: Array<Record<string, unknown>>): string {
  return verdict({ status: "violation", summary: "Naruszenie.", interventions });
}

function agreement(id: string, state: Agreement["state"]): Agreement {
  return { id, kind: "scope", text: "Zakres.", source: { type: "operator_message", seq: null, quote: "" }, author: "operator", state, created_at: 1, updated_at: 1, rule: null, reaction: ["stop"], rollback: [], revoke_reason: null };
}

const STEPS = [{ tool: "Undo", input: { action: "operation", operation_id: "op-1" } }];

describe("podstawa interwencji z werdyktu modelu", () => {
  test("zatrzymanie, cofnięcie i korekta bez wskazania podstawy nie są wykonywane: treść werdyktu trafia do Operatora jako eskalacja", async () => {
    const f = start();
    f.model.script(MODELS.subcor, violation({ type: "stop", text: "Zatrzymaj turę." }, { type: "rollback", text: "Cofnij zapis.", steps: STEPS }, { type: "correction", text: "Wróć do zadania." }));
    const assessed = await f.operator("subcor", { action: "assess" });
    expect(assessed.isError).toBe(false);
    expect(f.sim.controls).toEqual([]);
    expect(f.calls.filter((call) => call.name === "Undo")).toEqual([]);
    const items = f.state("subcor").interventions;
    expect(items.map((item) => [item.type, item.state, item.agreement_id, item.rule_id])).toEqual([
      ["escalation", "done", null, null],
      ["escalation", "done", null, null],
      ["escalation", "done", null, null],
    ]);
    expect(items.map((item) => item.text)).toEqual([
      "Interwencja ZATRZYMANIE bez podstawy (brak wskazania ustalenia i reguły stałej) nie została wykonana. Treść werdyktu: Zatrzymaj turę.",
      "Odrzucono cofnięcie: operacja op-1 nie powstał w ocenianym zakresie. Treść interwencji: Cofnij zapis.",
      "Interwencja KOREKTA bez podstawy (brak wskazania ustalenia i reguły stałej) nie została wykonana. Treść werdyktu: Wróć do zadania.",
    ]);
    const missing = f.audit().filter((row) => row["event"] === "sub_assist_basis_missing");
    expect(missing.map((row) => [row["type"], row["origin"], row["reason"]])).toEqual([
      ["stop", "model", "brak wskazania ustalenia i reguły stałej"],
      ["correction", "model", "brak wskazania ustalenia i reguły stałej"],
    ]);
    expect(f.audit().filter((row) => row["event"] === "sub_assist_rollback_denied")).toHaveLength(1);
    expect(f.window.filter((event) => event.type === "intervention").map((event) => (event.data["intervention"] as { type: string }).type)).toEqual(["escalation", "escalation", "escalation"]);
  });

  test("identyfikator spoza rejestru, pozycja uchylona, pozycja do potwierdzenia i reguła spoza wykazu roli nie są podstawą", async () => {
    const f = start();
    await f.operator("subcor", { action: "ledger_add", kind: "scope", content: "Zakres A." });
    await f.operator("subcor", { action: "ledger_add", kind: "scope", content: "Zakres B." });
    await f.operator("subcor", { action: "ledger_revoke", agreement_id: "agreement-1", reason: "nieaktualne" });
    f.model.script(
      MODELS.subcor,
      verdict({
        status: "violation",
        summary: "Naruszenie.",
        agreements: [{ kind: "decision", text: "Decyzja bez źródła.", uncertain: true }],
        interventions: [
          { type: "correction", agreement: "agreement-99", text: "Korekta z pozycją spoza rejestru." },
          { type: "stop", agreement: "agreement-1", text: "Zatrzymanie z pozycją uchyloną." },
          { type: "correction", agreement: "agreement-3", text: "Korekta z pozycją do potwierdzenia." },
          { type: "correction", rule: "rule-unproven-claim", text: "Korekta z regułą innej roli." },
          { type: "correction", rule: "rule-wymyslona", text: "Korekta z regułą spoza wykazu." },
        ],
      }),
    );
    await f.operator("subcor", { action: "assess" });
    expect(f.ledger().agreements.map((item) => [item.id, item.state])).toEqual([
      ["agreement-1", "revoked"],
      ["agreement-2", "active"],
      ["agreement-3", "pending"],
    ]);
    expect(f.sim.controls).toEqual([]);
    const reasons = f.audit().filter((row) => row["event"] === "sub_assist_basis_missing").map((row) => row["reason"]);
    expect(reasons).toEqual([
      "wskazana pozycja agreement-99 nie istnieje w rejestrze ustaleń",
      "wskazana pozycja agreement-1 nie obowiązuje",
      "wskazana pozycja agreement-3 nie obowiązuje",
      "identyfikator rule-unproven-claim jest spoza wykazu reguł stałych roli",
      "identyfikator rule-wymyslona jest spoza wykazu reguł stałych roli",
    ]);
    expect(f.state("subcor").interventions.every((item) => item.type === "escalation" && item.agreement_id === null && item.text.includes("nie została wykonana. Treść werdyktu: "))).toBe(true);
  });

  test("obowiązująca pozycja rejestru i reguła stała roli są podstawą: interwencja jest wykonywana, a nagłówek i wpis audytu podają podstawę", async () => {
    const f = start();
    await f.operator("subcor", { action: "ledger_add", kind: "scope", content: "Zakres." });
    f.model.script(MODELS.subcor, violation({ type: "correction", agreement: "agreement-1", text: "Wróć do zakresu." }), violation({ type: "stop", rule: "rule-task-drift", text: "Odejście od zadania." }, { type: "correction", rule: "rule-task-drift", text: "Wróć do zadania." }));
    await f.operator("subcor", { action: "assess" });
    await f.operator("subcor", { action: "assess" });
    expect(f.sim.of("message").map((record) => record.text)).toEqual([
      "[KOREKTA · SubcorAssist w imieniu Operatora · naruszone ustalenie agreement-1]\nWróć do zakresu.",
      "[KOREKTA · SubcorAssist w imieniu Operatora · reguła stała rule-task-drift (dryf od zadania)]\nWróć do zadania.",
    ]);
    expect(f.sim.of("stop_turn")).toHaveLength(1);
    expect(f.sim.controls.map((record) => [record.kind, record.meta.agreement_id, record.meta.rule_id, record.meta.basis])).toEqual([
      ["message", "agreement-1", null, "naruszone ustalenie agreement-1"],
      ["stop_turn", null, "rule-task-drift", "reguła stała rule-task-drift (dryf od zadania)"],
      ["stop_background", null, "rule-task-drift", "reguła stała rule-task-drift (dryf od zadania)"],
      ["message", null, "rule-task-drift", "reguła stała rule-task-drift (dryf od zadania)"],
    ]);
    const rows = f.audit().filter((row) => row["event"] === "sub_assist_intervention");
    expect(rows.length).toBeGreaterThan(0);
    expect(rows.every((row) => typeof row["basis"] === "string" && row["basis"] !== "")).toBe(true);
    expect(rows.map((row) => row["basis"])).toContain("reguła stała rule-task-drift (dryf od zadania)");
    expect(f.audit().filter((row) => row["event"] === "sub_assist_basis_missing")).toEqual([]);
  });

  test("polecenie Operatora ma podstawę w nagłówku, a eskalacja modelu bez podstawy pozostaje eskalacją", async () => {
    const f = start();
    await f.operator("subcor", { action: "tell", content: "Przerwij i czekaj." });
    expect(f.sim.of("message")[0]?.text).toBe("[KOREKTA · SubcorAssist w imieniu Operatora · polecenie Operatora]\nPrzerwij i czekaj.");
    f.model.script(MODELS.subcor, violation({ type: "escalation", agreement: "agreement-77", text: "Czy zatwierdzasz zmianę?" }));
    await f.operator("subcor", { action: "assess" });
    const last = f.state("subcor").interventions.at(-1);
    expect(last).toMatchObject({ type: "escalation", agreement_id: null, state: "done", text: "Czy zatwierdzasz zmianę?" });
    const audited = f.audit().filter((row) => row["event"] === "sub_assist_intervention").at(-1);
    expect(audited).toMatchObject({ type: "escalation", basis: "bez podstawy w rejestrze i regułach stałych" });
  });
});

describe("wykaz reguł stałych", () => {
  test("wykaz jest zamknięty, a kontrola podstawy rozróżnia rolę, stan pozycji i brak wskazania", () => {
    expect(FIXED_RULES.map((rule) => rule.id)).toEqual(["rule-unproven-claim", "rule-test-mismatch", "rule-report-mismatch", "rule-side-content", "rule-operator-decision", "rule-task-drift", "rule-repeat-violation", "rule-assistant-state"]);
    const ledger = [agreement("agreement-1", "active"), agreement("agreement-2", "pending"), agreement("agreement-3", "revoked")];
    expect(basisDenial({ agreement_id: "agreement-1" }, "subcor", ledger)).toBeNull();
    expect(basisDenial({ agreement_id: "agreement-2" }, "subcor", ledger)).toBe("wskazana pozycja agreement-2 nie obowiązuje");
    expect(basisDenial({ agreement_id: "agreement-3" }, "subver", ledger)).toBe("wskazana pozycja agreement-3 nie obowiązuje");
    expect(basisDenial({ agreement_id: "agreement-4", rule_id: "rule-task-drift" }, "subcor", ledger)).toBe("wskazana pozycja agreement-4 nie istnieje w rejestrze ustaleń");
    expect(basisDenial({ agreement_id: null, rule_id: "rule-task-drift" }, "subcor", [])).toBeNull();
    expect(basisDenial({ agreement_id: null, rule_id: "rule-task-drift" }, "subver", [])).toBe("identyfikator rule-task-drift jest spoza wykazu reguł stałych roli");
    expect(basisDenial({ agreement_id: null, rule_id: " " }, "subver", [])).toBe("brak wskazania ustalenia i reguły stałej");
    expect(basisDenial({ agreement_id: null }, "subver", [])).toBe("brak wskazania ustalenia i reguły stałej");
    expect(basisLabel({ agreement_id: "agreement-1" }, "subcor")).toBe("naruszone ustalenie agreement-1");
    expect(basisLabel({ agreement_id: null, rule_id: "rule-test-mismatch" }, "subver")).toBe("reguła stała rule-test-mismatch (wynik testów sprzeczny z raportem)");
    expect(basisLabel({ agreement_id: null, rule_id: "rule-test-mismatch" }, "subcor")).toBeNull();
    expect(parseVerdict(violation({ type: "stop", rule: "rule-task-drift", text: "x" }))?.interventions[0]).toMatchObject({ agreement_id: null, rule_id: "rule-task-drift" });
  });

  test("pliki sterujące asystentów podają wykaz reguł swojej roli i zasadę podstawy", () => {
    const files = { subcor: ["coordinator/prompts/subcor-assist.md", "coordinator/skills/subcor-assist/SKILL.md"], subver: ["verifier/prompts/subver-assist.md", "verifier/skills/subver-assist/SKILL.md"] } as const;
    for (const assistant of ["subcor", "subver"] as const) {
      const ids = fixedRulesText(assistant).split("\n").map((line) => line.split(":")[0] as string);
      expect(ids.length).toBeGreaterThan(4);
      for (const path of files[assistant]) {
        const text = readFileSync(join(PROGRAM_DIRECTORY, path), "utf8");
        for (const id of ids) expect(text).toContain("`" + id + "`");
        expect(text).toContain("`rule`");
        expect(text).toContain("eskalacja");
      }
      const other = FIXED_RULES.filter((rule) => !rule.roles.includes(assistant)).map((rule) => rule.id);
      for (const id of other) expect(readFileSync(join(PROGRAM_DIRECTORY, files[assistant][0]), "utf8")).not.toContain("`" + id + "`");
    }
    expect(readFileSync(join(PROGRAM_DIRECTORY, "README.md"), "utf8")).not.toContain("`agreement_id` albo `null`");
  });
});
