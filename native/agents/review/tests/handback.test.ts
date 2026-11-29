// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, describe, expect, test } from "bun:test";
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { fieldAt, schemaProblems } from "../schema.ts";
import { createFixture } from "./helpers.ts";
import type { Fixture } from "./helpers.ts";

const SCHEMA = {
  type: "object",
  properties: {
    status: { type: "string", enum: ["ok", "failed"] },
    files: { type: "array", items: { type: "object", properties: { path: { type: "string" }, lines: { type: "integer", minimum: 0 } }, required: ["path"] } },
    notes: { type: "string", maxLength: 40 },
  },
  required: ["status", "files"],
  additionalProperties: false,
};
const VALID = { status: "ok", files: [{ path: "src/a.ts", lines: 12 }, { path: "src/b.ts" }] };

let fixture: Fixture;

/** Zestaw testu z agentami #1–#11 w zaślepce interfejsu `agents`; polecenie `expect` wymaga istniejącego agenta. */
function openFixture(options: Parameters<typeof createFixture>[0] = {}): Fixture {
  const made = createFixture(options);
  for (let number = 1; number <= 11; number += 1) made.agents.records.set(number, { number, active: true, directory: made.harness.sessionDir, worktree: null, branch: null, writeScope: [] });
  return made;
}

afterEach(async () => {
  await fixture.close();
});

describe("AgentHandback: zwrot wyniku w schemacie", () => {
  test("potwierdzenie wraca przed wynikiem, a wynik trafia do kanału i do pliku sesji", async () => {
    fixture = openFixture();
    const receipt = fixture.harness.executor.submit("AgentHandback", { action: "expect", number: 3, schema: SCHEMA });
    expect(receipt.accepted).toBe(true);
    expect(fixture.harness.channel.of("result")).toHaveLength(0);
    const event = await fixture.harness.channel.result(receipt.id);
    expect(event.text).toBe("#3 oczekiwany wynik: pól 3 (wymagane 2)");
    expect(readFileSync(event.resultPath, "utf8")).toBe(event.text);
    expect(event.resultPath.startsWith(fixture.harness.sessionDir)).toBe(true);
  });

  test("wynik zgodny jest przyjmowany, zapisywany w sesji i zgłaszany programowi agents", async () => {
    fixture = openFixture();
    await fixture.call("AgentHandback", { action: "expect", number: 3, schema: SCHEMA });
    const event = await fixture.call("AgentHandback", { number: 3, result: VALID, summary: "dwa pliki" });
    expect(event.isError).toBe(false);
    expect(event.text).toBe("#3 wynik przyjęty: status done, pól 2, " + String(JSON.stringify(VALID).length) + " zn.");
    const stored = join(fixture.harness.sessionDir, "native", "agents", "handback", "agent-3.json");
    expect(JSON.parse(readFileSync(stored, "utf8")).accepted.result).toEqual(VALID);
    expect(fixture.agents.handbacks).toEqual([3]);
  });

  test("wynik niezgodny wraca z wykazem wszystkich naruszeń i nie jest zapisywany jako przyjęty", async () => {
    fixture = openFixture();
    await fixture.call("AgentHandback", { action: "expect", number: 3, schema: SCHEMA });
    const event = await fixture.call("AgentHandback", { number: 3, result: { status: "maybe", files: [{ lines: -1 }], extra: 1 } });
    expect(event.isError).toBe(true);
    expect(event.text).toStartWith("ERR schema_mismatch: Wynik agenta #3 niezgodny ze schematem (próba 1/5)");
    for (const fragment of ["extra: nieznane pole", "status: dozwolone: ok, failed", "files[0].path: wymagane", "files[0].lines: najmniej 0"]) expect(event.text).toContain(fragment);
    const read = await fixture.call("AgentHandback", { action: "read", number: 3 });
    expect(read.text).toStartWith("#3 brak wyniku: oczekiwany, prób 1, ostatnie naruszenia:");
  });

  test("po wyczerpaniu prób zwrot jest zamknięty", async () => {
    fixture = openFixture({ env: { DANACO_TOOLS_AGENTS_HANDBACK_MAX_ATTEMPTS: "2" } });
    await fixture.call("AgentHandback", { action: "expect", number: 4, schema: SCHEMA });
    expect((await fixture.call("AgentHandback", { number: 4, result: {} })).text).toStartWith("ERR schema_mismatch");
    expect((await fixture.call("AgentHandback", { number: 4, result: {} })).text).toStartWith("ERR attempts_exhausted: Wynik agenta #4 odrzucony trwale (próba 2/2)");
    expect((await fixture.call("AgentHandback", { number: 4, result: VALID })).text).toStartWith("ERR attempts_exhausted: Zwrot wyniku agenta #4 jest zamknięty");
    expect((await fixture.call("AgentHandback", { action: "list" })).text).toBe("#4 odrzucony trwale, prób 2");
  });

  test("numer agenta pochodzi ze zmiennej, a zwrot za innego agenta jest odrzucany", async () => {
    fixture = openFixture({ env: { DANACO_TOOLS_AGENTS_NUMBER: "7" } });
    expect((await fixture.call("AgentHandback", { result: { done: true }, status: "partial" })).text).toBe("#7 wynik przyjęty: status partial, pól 1, 13 zn.");
    expect((await fixture.call("AgentHandback", { number: 8, result: {} })).text).toStartWith("ERR foreign_agent");
    expect((await fixture.call("AgentHandback", { action: "schema" })).text).toBe("#7 brak schematu: wynik jest dowolnym obiektem JSON");
  });

  test("brak numeru poza agentem w tle jest błędem", async () => {
    fixture = openFixture();
    expect((await fixture.call("AgentHandback", { result: {} })).text).toStartWith("ERR number_required");
  });

  test("ponowny zwrot wymaga replace, a odczyt zwraca cały wynik albo jedno pole", async () => {
    fixture = openFixture();
    await fixture.call("AgentHandback", { action: "expect", number: 2, schema: SCHEMA });
    await fixture.call("AgentHandback", { number: 2, result: VALID, summary: "pierwszy" });
    expect((await fixture.call("AgentHandback", { number: 2, result: VALID })).text).toStartWith("ERR already_accepted");
    expect((await fixture.call("AgentHandback", { number: 2, result: { ...VALID, notes: "drugi" }, replace: true })).isError).toBe(false);
    const whole = await fixture.call("AgentHandback", { action: "read", number: 2 });
    expect(whole.text.split("\n")).toEqual(["#2 done", JSON.stringify({ ...VALID, notes: "drugi" })]);
    expect((await fixture.call("AgentHandback", { action: "read", number: 2, field: "files[1].path" })).text).toBe("src/b.ts");
    expect((await fixture.call("AgentHandback", { action: "read", number: 2, field: "files" })).text).toBe(JSON.stringify(VALID.files));
    expect((await fixture.call("AgentHandback", { action: "read", number: 2, field: "missing" })).text).toStartWith("ERR field_not_found");
    expect((await fixture.call("AgentHandback", { action: "schema", number: 2 })).text).toBe(JSON.stringify(SCHEMA));
    expect((await fixture.call("AgentHandback", { action: "list" })).text).toBe("#2 przyjęty done " + String(JSON.stringify({ ...VALID, notes: "drugi" }).length) + " zn.");
  });

  test("schemat z nieobsługiwanym słowem jest odrzucany przy rejestracji", async () => {
    fixture = openFixture();
    const event = await fixture.call("AgentHandback", { action: "expect", number: 1, schema: { type: "object", properties: { a: { oneOf: [] }, b: { type: "text" }, c: { pattern: "(" } }, required: ["z"] } });
    expect(event.text).toStartWith("ERR invalid_schema");
    for (const fragment of ["a.oneOf: słowo nieobsługiwane", "b.type: nieznany typ text", "c.pattern: niepoprawne wyrażenie regularne", "required: pole z nie ma definicji"]) expect(event.text).toContain(fragment);
    expect((await fixture.call("AgentHandback", { action: "expect", number: 1, schema: { type: "array" } })).text).toContain("schemat wyniku musi mieć typ object");
  });

  test("zmiana schematu sprawdza wynik już przyjęty", async () => {
    fixture = openFixture();
    await fixture.call("AgentHandback", { number: 5, result: { a: 1 } });
    expect((await fixture.call("AgentHandback", { action: "expect", number: 5, schema: { type: "object", properties: { a: { type: "integer" } } } })).text).toEndWith("wcześniejszy wynik zgodny");
    const strict = await fixture.call("AgentHandback", { action: "expect", number: 5, schema: { type: "object", properties: { a: { type: "string" } } } });
    expect(strict.text).toContain("wcześniejszy wynik odrzucony: a: oczekiwano string, otrzymano number");
    expect((await fixture.call("AgentHandback", { action: "read", number: 5 })).text).toStartWith("#5 brak wyniku");
  });

  test("ustawienia Operatora: limit rozmiaru i wymóg schematu", async () => {
    fixture = openFixture({ env: { DANACO_TOOLS_AGENTS_HANDBACK_MAX_CHARS: "30", DANACO_TOOLS_AGENTS_HANDBACK_REQUIRE_SCHEMA: "1" } });
    expect((await fixture.call("AgentHandback", { number: 1, result: { a: 1 } })).text).toStartWith("ERR schema_missing");
    await fixture.call("AgentHandback", { action: "expect", number: 1, schema: { type: "object", properties: { text: { type: "string" } } } });
    expect((await fixture.call("AgentHandback", { number: 1, result: { text: "x".repeat(40) } })).text).toStartWith("ERR too_large: Wynik ma 51 zn., limit 30.");
  });

  test("sekrety w wyniku są maskowane przed zapisem", async () => {
    fixture = openFixture();
    const secret = "gh" + "p_" + "A1b2C3d4E5".repeat(3);
    const event = await fixture.call("AgentHandback", { number: 6, result: { note: "klucz " + secret } });
    expect(event.text).toEndWith("zamaskowano sekretów 1");
    expect(readFileSync(join(fixture.harness.sessionDir, "native", "agents", "handback", "agent-6.json"), "utf8")).not.toContain(secret);
  });

  test("artefakty muszą istnieć i przechodzą przez strażnicę ścieżek", async () => {
    fixture = openFixture();
    const artifact = join(fixture.harness.sessionDir, "report.txt");
    writeFileSync(artifact, "dane");
    const accepted = await fixture.call("AgentHandback", { number: 9, result: {}, artifacts: [artifact] });
    expect(accepted.isError).toBe(false);
    expect((await fixture.call("AgentHandback", { action: "read", number: 9 })).text).toEndWith("artefakty: " + artifact);
    expect((await fixture.call("AgentHandback", { number: 10, result: {}, artifacts: [artifact + ".none"] })).text).toStartWith("ERR not_found");
    expect((await fixture.call("AgentHandback", { number: 11, result: {}, artifacts: ["/etc/shadow"] })).text).toStartWith("ERR protected_path");
    expect(existsSync(join(fixture.harness.sessionDir, "native", "agents", "handback", "agent-11.json"))).toBe(false);
  });

  test("narzędzie działa bez podłączonego interfejsu agents, a pusty wykaz ma jeden wiersz", async () => {
    fixture = openFixture({ withoutAgents: true });
    expect((await fixture.call("AgentHandback", { action: "list" })).text).toBe("Brak zwrotów wyniku w tej sesji.");
    expect((await fixture.call("AgentHandback", { action: "read", number: 1 })).text).toBe("#1 brak wyniku i brak zarejestrowanego schematu");
    expect((await fixture.call("AgentHandback", { number: 1, result: { ok: true } })).isError).toBe(false);
  });

  test("expect odrzuca numer agenta, którego nie ma w sesji, i niczego nie zapisuje", async () => {
    fixture = openFixture();
    const missing = await fixture.call("AgentHandback", { action: "expect", number: 40, schema: SCHEMA });
    expect(missing.isError).toBe(true);
    expect(missing.text).toStartWith("ERR agent_not_found: Brak agenta #40 w tej sesji.");
    expect(missing.text).toContain("AgentList");
    expect(existsSync(join(fixture.harness.sessionDir, "native", "agents", "handback", "agent-40.json"))).toBe(false);
    expect((await fixture.call("AgentHandback", { action: "expect", number: 3, schema: SCHEMA })).text).toBe("#3 oczekiwany wynik: pól 3 (wymagane 2)");
  });

  test("expect bez podłączonego interfejsu agents rejestruje schemat bez kontroli numeru", async () => {
    fixture = openFixture({ withoutAgents: true });
    expect((await fixture.call("AgentHandback", { action: "expect", number: 40, schema: SCHEMA })).text).toBe("#40 oczekiwany wynik: pól 3 (wymagane 2)");
  });

  test("parametr innego polecenia jest odrzucany w potwierdzeniu", () => {
    fixture = openFixture();
    const receipt = fixture.harness.executor.submit("AgentHandback", { action: "read", number: 1, result: {} });
    expect(receipt.accepted).toBe(false);
    expect(receipt.text).toContain("result: nieznane pole");
  });
});

describe("schemat wyniku", () => {
  test("definicja niebędąca obiektem i zbyt głęboka", () => {
    fixture = openFixture();
    expect(schemaProblems(null)).toEqual(["schemat musi być obiektem"]);
    expect(schemaProblems({ type: "object" })).toEqual(["properties: wymagany wykaz pól wyniku"]);
    let nested: Record<string, unknown> = { type: "string" };
    for (let depth = 0; depth < 14; depth += 1) nested = { type: "array", items: nested };
    expect(schemaProblems({ type: "object", properties: { deep: nested } }).join(" ")).toContain("zagnieżdżenie głębsze niż 12");
    expect(schemaProblems({ type: "object", properties: { a: 5, b: { enum: "x", pattern: 3, required: "a", properties: [] } } })).toEqual([
      "a.definicja musi być obiektem", "b.pattern: oczekiwano napisu", "b.required: oczekiwano tablicy nazw", "b.enum: oczekiwano tablicy", "b.properties: oczekiwano obiektu",
    ]);
  });

  test("odczyt pola ścieżką", () => {
    fixture = openFixture();
    expect(fieldAt({ a: { b: [{ c: 5 }] } }, "a.b[0].c")).toBe(5);
    expect(fieldAt({ a: 1 }, "a.b.c")).toBeUndefined();
  });
});
