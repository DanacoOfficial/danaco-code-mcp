// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, expect, test } from "bun:test";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { checkNames, toolProblems } from "../../core/index.ts";
import { promptQuery, tools } from "../index.ts";
import { fixture, order } from "./helpers.ts";
import type { Fixture } from "./helpers.ts";

let active: Fixture | null = null;

function open(options: Parameters<typeof fixture>[0] = {}): Fixture {
  active = fixture(options);
  return active;
}

afterEach(async () => {
  await active?.close();
  active = null;
});

const CHANGING: ReadonlyArray<Record<string, unknown>> = [
  { action: "add", content: "od modelu" },
  { action: "edit", item: "1", content: "podmiana" },
  { action: "move", item: "1", position: 2 },
  { action: "first", item: "2" },
  { action: "last", item: "1" },
  { action: "swap", item: "1", other: "2" },
  { action: "order", items: ["2", "1"] },
  { action: "remove", item: "1" },
  { action: "skip" },
  { action: "requeue", item: "prompt-1" },
  { action: "clear", scope: "all" },
  { action: "pause" },
  { action: "resume" },
  { action: "list" },
  { action: "show", item: "1" },
];

test("definicja spełnia reguły nazw rdzenia", () => {
  expect(tools).toEqual([promptQuery]);
  expect(toolProblems(promptQuery)).toEqual([]);
  expect(checkNames({ "prompt-query": tools })).toEqual([]);
  expect(Object.keys(promptQuery.commands?.entries ?? {})).toEqual(["count", "list", "show", "add", "edit", "move", "first", "last", "swap", "order", "remove", "skip", "requeue", "clear", "pause", "resume"]);
  expect(promptQuery.control).toBe(true);
});

test("wywołanie wraca natychmiast, a skutek i wynik pojawiają się w tle", async () => {
  const opened = open();
  const receipt = opened.gate.submit((tool, input, role) => opened.harness.executor.submit(tool, input, role), { action: "add", content: "pierwsza" });
  expect(receipt.accepted).toBe(true);
  expect(receipt.id).toMatch(/^work-[0-9]+$/);
  expect(["running", "queued"]).toContain(receipt.state);
  expect(order(opened.queue())).toEqual([]);
  expect(opened.harness.channel.events).toHaveLength(0);
  const event = await opened.harness.channel.result(receipt.id);
  expect(event.state).toBe("done");
  expect(event.text).toBe("dodano: prompt-1 nr 1\nKolejka: 1, wydawanie aktywne\n1. prompt-1  pierwsza");
  expect(order(opened.queue())).toEqual(["prompt-1"]);
});

test("wywołanie bez roli Operatora dostaje odmowę i nie zmienia kolejki", async () => {
  const opened = open();
  await opened.operator({ action: "add", contents: ["a", "b"] });
  const before = readFileSync(join(opened.harness.sessionDir, "native", "prompt-query", "queue.json"), "utf8");
  for (const input of CHANGING) {
    const event = await opened.agent(input);
    expect(event.isError).toBe(true);
    expect(event.text).toBe("ERR operator_required: Polecenie " + String(input["action"]) + " wymaga roli Operatora. Bez tej roli dostępne jest wyłącznie polecenie count.");
  }
  expect(readFileSync(join(opened.harness.sessionDir, "native", "prompt-query", "queue.json"), "utf8")).toBe(before);
  const audit = readFileSync(join(opened.harness.sessionDir, "native", "audit.jsonl"), "utf8");
  expect(audit.split("\n").filter((line) => line.includes('"prompt_query_denied"'))).toHaveLength(CHANGING.length);
});

test("bez roli Operatora dostępna jest wyłącznie liczba oczekujących", async () => {
  const opened = open();
  await opened.operator({ action: "add", contents: ["tajna treść Operatora", "druga"] });
  await opened.operator({ action: "pause" });
  const counted = await opened.agent({ action: "count" });
  expect(counted.text).toBe("oczekujące: 2, wydawanie wstrzymane");
  expect(counted.data).toEqual({ pending: 2, paused: true });
  expect((await opened.agent()).text).toBe("oczekujące: 2, wydawanie wstrzymane");
});

test("zgłoszenie bez przekazania roli rdzenia oznacza odmowę; rola nie przechodzi na kolejne wywołanie", async () => {
  const closed = open({ connected: false });
  const denied = await closed.operator({ action: "add", content: "a" });
  expect(denied.text).toStartWith("ERR operator_required: Polecenie add wymaga roli Operatora.");
  expect((await closed.agent({ action: "count" })).text).toBe("oczekujące: 0, wydawanie aktywne");
  await closed.close();
  const opened = open();
  expect((await opened.operator({ action: "add", content: "a" })).isError).toBe(false);
  expect((await opened.agent({ action: "add", content: "b" })).isError).toBe(true);
  const rejected = opened.gate.submit((tool, input, role) => opened.harness.executor.submit(tool, input, role), { action: "add", nieznane: 1 });
  expect(rejected.accepted).toBe(false);
  expect(order(opened.queue())).toEqual(["prompt-1"]);
});

test("polecenia Operatora: kolejność, treść, wstrzymanie, pominięcie, ponowne wstawienie, wykaz", async () => {
  const opened = open();
  await opened.operator({ action: "add", contents: ["a", "b", "c", "d"] });
  expect((await opened.operator({ action: "add", content: "e", position: 1 })).text).toStartWith("dodano: prompt-5 nr 1\nKolejka: 5, wydawanie aktywne\n1. prompt-5  e\n2. prompt-1  a");
  expect((await opened.operator({ action: "move", item: "prompt-4", position: 2 })).text).toStartWith("przeniesiono: prompt-4 nr 2");
  expect((await opened.operator({ action: "first", item: "3" })).text).toStartWith("przeniesiono: prompt-1 nr 1");
  expect((await opened.operator({ action: "last", item: "prompt-5" })).text).toStartWith("przeniesiono: prompt-5 nr 5");
  expect(order(opened.queue())).toEqual(["prompt-1", "prompt-4", "prompt-2", "prompt-3", "prompt-5"]);
  expect((await opened.operator({ action: "swap", item: "1", other: "prompt-5" })).text).toStartWith("zamieniono: prompt-1 nr 5, prompt-5 nr 1");
  const ordered = await opened.operator({ action: "order", items: ["prompt-1", "prompt-2", "prompt-3", "prompt-4", "prompt-5"] });
  expect(ordered.text).toBe("ustawiono kolejność\nKolejka: 5, wydawanie aktywne\n1. prompt-1  a\n2. prompt-2  b\n3. prompt-3  c\n4. prompt-4  d\n5. prompt-5  e");
  expect(ordered.data).toEqual({ items: [], pending: 5, history: 0, paused: false, order: ["prompt-1", "prompt-2", "prompt-3", "prompt-4", "prompt-5"] });
  expect((await opened.operator({ action: "edit", item: "2", content: "B" })).text).toStartWith("zmieniono: prompt-2 nr 2");
  expect((await opened.operator({ action: "pause" })).text).toStartWith("wydawanie wstrzymane\nKolejka: 5, wydawanie wstrzymane");
  expect((await opened.release().turnEnded({ turn_id: "t1" })).reason).toBe("paused");
  expect((await opened.operator({ action: "resume" })).text).toStartWith("wydawanie wznowione\nKolejka: 5, wydawanie aktywne");
  expect((await opened.release().turnEnded({ turn_id: "t1" })).released?.id).toBe("prompt-1");
  expect((await opened.operator({ action: "skip" })).text).toStartWith("pominięto: prompt-2\nKolejka: 3");
  expect((await opened.operator({ action: "remove", items: ["prompt-3", "prompt-4"] })).text).toBe("usunięto: prompt-3, prompt-4\nKolejka: 1, wydawanie aktywne\n1. prompt-5  e");
  expect((await opened.operator({ action: "requeue", item: "prompt-1", position: 1 })).text).toStartWith("wstawiono ponownie: prompt-6 nr 1");
  const shown = await opened.operator({ action: "show", item: "prompt-6" });
  expect(shown.text).toMatch(/^prompt-6 nr 1: oczekuje; dodano \d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ; wstawiono ponownie z prompt-1\na$/);
  const history = await opened.operator({ action: "show", item: "prompt-1" });
  expect(history.text).toMatch(/^prompt-1: wydana \S+ po turze t1; dodano \S+\na$/);
  expect((await opened.operator({ action: "show", item: "prompt-2" })).text).toMatch(/^prompt-2: pominięta \S+; dodano \S+; zmieniono \S+\nB$/);
  const listed = await opened.operator({ action: "list" });
  expect(listed.text.split("\n").slice(0, 4)).toEqual(["Kolejka: 2, wydawanie aktywne", "1. prompt-6  a", "2. prompt-5  e", "Historia: 4"]);
  expect(listed.text.split("\n")[4]).toMatch(/^prompt-4 {2}usunięta \S+ {2}d$/);
  expect(listed.text.split("\n")[7]).toMatch(/^prompt-1 {2}wydana \S+ po turze t1 {2}a$/);
  expect((await opened.operator({ action: "list", scope: "queue" })).text).not.toContain("Historia");
  expect((await opened.operator({ action: "list", scope: "history" })).text).toStartWith("Historia: 4");
  expect((await opened.operator({ action: "clear", scope: "all" })).text).toBe("wyczyszczono: kolejka 2, historia 4");
  expect((await opened.operator({ action: "list" })).text).toBe("Kolejka: pusta, wydawanie aktywne\nHistoria: pusta");
});

test("błędy poleceń Operatora: brak wskazania, sprzeczne parametry, nieznana pozycja", async () => {
  const opened = open();
  await opened.operator({ action: "add", content: "a" });
  expect((await opened.operator({ action: "add" })).text).toBe("ERR invalid_argument: Podaj content albo contents.");
  expect((await opened.operator({ action: "add", content: "a", contents: ["b"] })).text).toBe("ERR invalid_argument: Podaj content albo contents.");
  expect((await opened.operator({ action: "remove" })).text).toBe("ERR invalid_argument: Podaj item albo items.");
  expect((await opened.operator({ action: "remove", item: "1", items: ["1"] })).text).toBe("ERR invalid_argument: Podaj item albo items.");
  expect((await opened.operator({ action: "show", item: "prompt-9" })).text).toBe("ERR not_found: Brak pozycji prompt-9 w historii. Sprawdź wykaz poleceniem list.");
  const receipt = opened.harness.executor.submit("PromptQuery", { action: "move", item: "x y", position: 1 });
  expect(receipt.accepted).toBe(false);
  expect(opened.harness.executor.submit("PromptQuery", { action: "show" }).accepted).toBe(false);
  expect(order(opened.queue())).toEqual(["prompt-1"]);
});

test("limit wyniku: domyślnie 1000 znaków, pełny wynik w katalogu sesji, zmiana parametrem max_chars", async () => {
  const opened = open();
  const long = Array.from({ length: 40 }, (_, index) => "pozycja numer " + index + " " + "x".repeat(70));
  await opened.operator({ action: "add", contents: long });
  const listed = await opened.operator({ action: "list", scope: "queue" });
  const kept = listed.text.slice(0, listed.text.indexOf("\n[pominięto"));
  expect(kept.length).toBeLessThanOrEqual(1000);
  expect(listed.omitted).toBeGreaterThan(0);
  expect(listed.resultPath).toStartWith(join(opened.harness.sessionDir, "native", "operator-results"));
  expect(listed.text).toContain("pełny wynik: " + listed.resultPath);
  const full = readFileSync(listed.resultPath, "utf8");
  expect(full.split("\n")).toHaveLength(41);
  expect(full.length).toBe(listed.chars);
  const short = await opened.operator({ action: "list", scope: "queue", max_chars: 100 });
  expect(short.text.slice(0, short.text.indexOf("\n[pominięto")).length).toBeLessThanOrEqual(100);
  const whole = await opened.operator({ action: "list", scope: "queue", max_chars: 100000 });
  expect(whole.omitted).toBe(0);
  expect(whole.text).toBe(full);
});

test("dziennik audytu zapisuje zmiany bez treści pozycji", async () => {
  const opened = open();
  await opened.operator({ action: "add", content: "poufna treść polecenia" });
  await opened.operator({ action: "clear" });
  const audit = readFileSync(join(opened.harness.sessionDir, "native", "audit.jsonl"), "utf8");
  expect(audit).toContain('"event":"prompt_query_change"');
  expect(audit).toContain('"items":["prompt-1"]');
  expect(audit).not.toContain("poufna");
});
