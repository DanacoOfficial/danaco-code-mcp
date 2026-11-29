// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, expect, test } from "bun:test";
import type { ResultEvent } from "../../core/index.ts";
import { ASSISTANT_COMMANDS, ASSISTANT_MESSAGE, OPERATOR_MESSAGE } from "../index.ts";
import { fixture } from "./helpers.ts";
import type { Fixture } from "./helpers.ts";

let opened: Fixture | null = null;

function open(): Fixture {
  opened = fixture();
  return opened;
}

afterEach(async () => {
  await opened?.close();
  opened = null;
});

/** Wywołanie z upoważnieniem asystenta nadanym przez kod połączeń asystentów. */
async function coordinator(used: Fixture, input: Record<string, unknown>, actor = "SubcorAssist"): Promise<ResultEvent> {
  const receipt = used.harness.executor.submit("PromptQuery", input, { role: "assistant", actor });
  if (!receipt.accepted) throw new Error(receipt.text);
  return used.harness.channel.result(receipt.id);
}

test("upoważnienie asystenta obejmuje odczyt, dodanie i kolejność; pozycja koordynatora ma trwałe pochodzenie i oznaczenie w wykazie", async () => {
  const used = open();
  await used.operator({ action: "add", contents: ["Polecenie Operatora A", "Polecenie Operatora B"] });
  const added = await coordinator(used, { action: "add", content: "Propozycja koordynatora" });
  expect(added.isError).toBe(false);
  expect(used.queue().snapshot().pending.map((item) => [item.id, item.origin])).toEqual([
    ["prompt-1", "operator"],
    ["prompt-2", "operator"],
    ["prompt-3", "SubcorAssist"],
  ]);
  expect((await coordinator(used, { action: "first", item: "prompt-3" })).isError).toBe(false);
  expect((await coordinator(used, { action: "swap", item: "prompt-1", other: "prompt-2" })).isError).toBe(false);
  expect((await coordinator(used, { action: "order", items: ["prompt-1", "prompt-3", "prompt-2"] })).isError).toBe(false);
  expect((await coordinator(used, { action: "move", item: "prompt-2", position: 1 })).isError).toBe(false);
  expect((await coordinator(used, { action: "last", item: "prompt-2" })).isError).toBe(false);
  const listed = await used.operator({ action: "list", scope: "queue" });
  expect(listed.text.split("\n")).toEqual(["Kolejka: 3, wydawanie aktywne", "1. prompt-1  Polecenie Operatora A", "2. prompt-3  [SubcorAssist] Propozycja koordynatora", "3. prompt-2  Polecenie Operatora B"]);
  const shown = await used.operator({ action: "show", item: "prompt-3" });
  expect(shown.text.split("\n")[0]).toContain("pochodzenie: koordynator SubcorAssist");
  expect((await coordinator(used, { action: "show", item: "prompt-1" })).text).toContain("Polecenie Operatora A");
  expect([...ASSISTANT_COMMANDS].sort()).toEqual(["add", "first", "last", "list", "move", "order", "show", "swap"]);
});

test("upoważnienie asystenta nie obejmuje usuwania, czyszczenia, wstrzymywania, pomijania, ponownego wstawiania ani zmiany treści", async () => {
  const used = open();
  await used.operator({ action: "add", contents: ["Polecenie Operatora", "Drugie polecenie"] });
  await used.operator({ action: "skip", item: "prompt-2" });
  const before = JSON.stringify(used.queue().snapshot());
  const attempts: Array<Record<string, unknown>> = [
    { action: "remove", item: "prompt-1" },
    { action: "clear", scope: "all" },
    { action: "pause" },
    { action: "resume" },
    { action: "skip" },
    { action: "requeue", item: "prompt-2" },
    { action: "edit", item: "prompt-1", content: "Treść podmieniona przez model" },
  ];
  for (const input of attempts) {
    const outcome = await coordinator(used, input);
    expect(outcome.isError).toBe(true);
    expect(outcome.text).toContain("ERR operator_required");
    expect(outcome.text).toContain("Upoważnienie asystenta obejmuje wyłącznie");
  }
  expect(JSON.stringify(used.queue().snapshot())).toBe(before);
  const nameless = used.harness.executor.submit("PromptQuery", { action: "add", content: "bez nazwy asystenta" }, { role: "assistant" });
  expect((await used.harness.channel.result(nameless.id)).text).toContain("ERR operator_required");
  const forged = used.harness.executor.submit("PromptQuery", { action: "add", content: "od agenta", role: "assistant", actor: "SubcorAssist" });
  expect(forged).toMatchObject({ accepted: false, state: "rejected" });
  expect(JSON.stringify(used.queue().snapshot())).toBe(before);
});

test("pozycja koordynatora jest wydawana z nagłówkiem koordynatora i innym rodzajem zdarzenia niż wiadomość Operatora", async () => {
  const used = open();
  await coordinator(used, { action: "add", content: "Sprawdź wynik testów przed raportem" });
  await used.operator({ action: "add", content: "Polecenie Operatora" });
  const first = await used.release().turnEnded({ turn_id: "t1" });
  expect(first.released).toMatchObject({ id: "prompt-1", origin: "SubcorAssist" });
  expect(first.released?.text).toBe("[Wiadomość koordynatora SubcorAssist z kolejki, pozycja prompt-1]\nSprawdź wynik testów przed raportem");
  const second = await used.release().turnEnded({ turn_id: "t2" });
  expect(second.released?.text).toBe("[Wiadomość Operatora z kolejki, pozycja prompt-2]\nPolecenie Operatora");
  const released = used.harness.channel.events.filter((event): event is ResultEvent => event.type === "result" && event.command === "release");
  expect(released.map((event) => event.data)).toEqual([
    { kind: ASSISTANT_MESSAGE, origin: "SubcorAssist", item_id: "prompt-1", turn_id: "t1", remaining: 1, content: "Sprawdź wynik testów przed raportem" },
    { kind: OPERATOR_MESSAGE, origin: "operator", item_id: "prompt-2", turn_id: "t2", remaining: 0, content: "Polecenie Operatora" },
  ]);
  expect(ASSISTANT_MESSAGE).not.toBe(OPERATOR_MESSAGE);
});

test("Operator usuwa i przestawia pozycje koordynatora; zmiana treści przez Operatora czyni go autorem, a ponowne wstawienie zachowuje pochodzenie", async () => {
  const used = open();
  await coordinator(used, { action: "add", contents: ["k1", "k2", "k3"] });
  expect((await used.operator({ action: "move", item: "prompt-3", position: 1 })).isError).toBe(false);
  expect((await used.operator({ action: "remove", item: "prompt-2" })).isError).toBe(false);
  expect((await used.operator({ action: "edit", item: "prompt-1", content: "k1 w brzmieniu Operatora" })).isError).toBe(false);
  const again = await used.operator({ action: "requeue", item: "prompt-2" });
  expect(again.isError).toBe(false);
  expect(used.queue().snapshot().pending.map((item) => [item.id, item.origin, item.source])).toEqual([
    ["prompt-3", "SubcorAssist", null],
    ["prompt-1", "operator", null],
    ["prompt-4", "SubcorAssist", "prompt-2"],
  ]);
  const audit = used.harness.executor.auditPath;
  const rows = (await Bun.file(audit).text()).trim().split("\n").map((line) => JSON.parse(line) as Record<string, unknown>);
  expect(rows.filter((row) => row["event"] === "prompt_query_change" && row["actor"] === "SubcorAssist")).toHaveLength(1);
  expect(rows.filter((row) => row["event"] === "accept" && row["role"] === "assistant")).toHaveLength(1);
});

test("stan sprzed wprowadzenia pochodzenia: pozycje należą do Operatora, a dawne pole origin staje się źródłem ponownego wstawienia", async () => {
  const used = open();
  const legacy = { version: 1, counter: 2, turn_counter: 0, paused: false, turns: [], history: [], pending: [
    { id: "prompt-1", content: "a", state: "pending", added_at: 1, updated_at: null, closed_at: null, released_turn: null, delivered_at: null, origin: null },
    { id: "prompt-2", content: "a", state: "pending", added_at: 2, updated_at: null, closed_at: null, released_turn: null, delivered_at: null, origin: "prompt-1" },
  ] };
  await Bun.write(used.queue().store.statePath, JSON.stringify(legacy));
  expect(used.queue().snapshot().pending.map((item) => [item.origin, item.source])).toEqual([
    ["operator", null],
    ["operator", "prompt-1"],
  ]);
});
