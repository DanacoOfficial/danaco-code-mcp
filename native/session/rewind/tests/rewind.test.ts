// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, expect, test } from "bun:test";
import { readFileSync, rmSync } from "node:fs";
import { join } from "node:path";
import { planOf, settled } from "../../checkpoint/tests/support.ts";
import { createRewindHarness } from "./support.ts";
import type { RewindHarness } from "./support.ts";

const TOOL = "SessionRewind";
const HINT = "Wskazówka Operatora do ponownego wykonania: ";
let harness: RewindHarness;

afterEach(async () => {
  await harness.dispose();
});

/** Sesja z dwiema turami; zwraca obrazy plików po każdej turze. */
async function twoTurns(): Promise<{ afterFirst: Record<string, string>; afterSecond: Record<string, string> }> {
  harness.put(0, "a.txt", "0\n");
  await harness.operator("SessionCheckpoint", { action: "create", automatic: true, turn: 0 });
  await harness.turn("pierwsze polecenie", () => {
    harness.put(0, "a.txt", "1\n");
    harness.put(0, "b.txt", "b\n");
  });
  const afterFirst = harness.snapshot();
  await harness.turn("drugie polecenie", () => {
    harness.put(0, "a.txt", "2\n");
    harness.put(0, "c.txt", "c\n");
    rmSync(join(harness.roots[0] as string, "b.txt"));
  });
  return { afterFirst, afterSecond: harness.snapshot() };
}

test("retry cofa wyłącznie zmiany ostatniej tury, zachowuje poprzednią próbę i ponawia wiadomość ze wskazówką", async () => {
  harness = createRewindHarness();
  const { afterFirst, afterSecond } = await twoTurns();
  const preview = await harness.operator(TOOL, { action: "retry", hint: "inaczej" });
  const lines = preview.text.split("\n");
  expect(lines[0]).toStartWith("!!! ALARM: plików zmienionych po punkcie poza narzędziami sesji: 3");
  expect(lines[1]).toBe("plan-1 cofnięcie tury 2 do cp-1: zmienione 1, utworzone 1, usunięte 1 | zadania w tle do zatrzymania 0");
  expect(lines[2]).toBe("wykonanie: SessionRewind action=retry plan_id=plan-1 confirm_external=true");
  expect(lines[3]).toBe("nowa wiadomość: drugie polecenie " + HINT + "inaczej");
  expect(lines[4]).toBe("wiadomość tury 2: drugie polecenie");
  expect(harness.snapshot()).toEqual(afterSecond);
  expect(harness.conversation.log).toHaveLength(2);

  const unconfirmed = await harness.operator(TOOL, { action: "retry", plan_id: "plan-1" });
  expect(unconfirmed.text).toStartWith("ERR external_changes");
  const applied = await harness.operator(TOOL, { action: "retry", plan_id: "plan-1", confirm_external: true });
  expect(applied.text.split("\n")).toEqual([
    "cofnięto tury 2 do cp-1: zmienione 1, utworzone 1, usunięte 1 | zgodność pełna",
    "poprzednia próba 2.1 zachowana w cp-3 | porównanie: SessionRewind action=compare attempt=2.1 | przywrócenie: SessionRewind action=adopt attempt=2.1",
    "rozmowa: usunięte tury: 1; wiadomość przekazana do wykonania",
  ]);
  expect(harness.snapshot()).toEqual(afterFirst);
  expect(harness.conversation.stops).toEqual(["cofnięcie tury 2"]);
  expect(harness.conversation.injected).toEqual(["drugie polecenie\n\n" + HINT + "inaczej"]);
  expect(harness.conversation.log.map((turn) => turn.number)).toEqual([1, 2]);
  expect(harness.conversation.log[0]?.message).toBe("pierwsze polecenie");

  await harness.turn(null, () => harness.put(0, "a.txt", "2 inaczej\n"));
  const afterRetry = harness.snapshot();
  const compared = await harness.operator(TOOL, { action: "compare", attempt: "2.1" });
  const root = harness.roots[0] as string;
  expect(compared.text.split("\n").slice(0, 2)).toEqual(["próba 2.1 → stan bieżący: zmienione 1, utworzone 1, usunięte 1", "2.1 (cp-3): retry, tury 2, wskazówka: inaczej"]);
  expect(compared.text).toContain("M +1 −1 " + join(root, "a.txt"));
  expect(compared.text).toContain("A +1 −0 " + join(root, "b.txt"));
  expect(compared.text).toContain("D +0 −1 " + join(root, "c.txt"));

  const list = await harness.operator(TOOL, { action: "list" });
  expect(list.text.split("\n")).toEqual(["tur 2 | prób zachowanych 1 | rozmowa podłączona", "tura 2 cp-4 „drugie polecenie " + HINT + "inaczej” | próby: 2.1 cp-3 retry", "tura 1 cp-1 „pierwsze polecenie”"]);

  const adoption = await harness.operator(TOOL, { action: "adopt", attempt: "2.1" });
  expect(adoption.text).toContain("przyjęcie próby 2.1 (cp-3): zmienione 1, utworzone 1, usunięte 1");
  expect(adoption.text).toContain("rozmowa: część rozmowy próby zostanie przywrócona");
  const adopted = await harness.operator(TOOL, { action: "adopt", plan_id: planOf(adoption.text), confirm_external: true });
  expect(adopted.text.split("\n")).toEqual(["próba 2.1 przyjęta (cp-3): zmienione 1, utworzone 1, usunięte 1 | zgodność pełna", "stan dotychczasowy zachowany jako próba 2.2 w cp-5", "rozmowa: część rozmowy próby przywrócona"]);
  expect(harness.snapshot()).toEqual(afterSecond);
  expect(harness.conversation.log[1]?.message).toBe("drugie polecenie");
  expect(JSON.parse(readFileSync(join(harness.sessionDir, "native/session/rewind/ledger.json"), "utf8")).adopted).toEqual({ "2": "2.1" });

  const pair = await harness.operator(TOOL, { action: "compare", attempt: "2.2", against: "2.1", patch: true, max_chars: 4000 });
  expect(pair.text.split("\n")[0]).toBe("próba 2.2 → próba 2.1: zmienione 1, utworzone 1, usunięte 1");
  expect(pair.text).toContain("-2 inaczej");
  expect((await harness.operator(TOOL, {})).text).toContain("próby: 2.1 cp-3 retry [przyjęta], 2.2 cp-5 adopt");
  const back = await harness.operator(TOOL, { action: "adopt", attempt: "2.2" });
  await harness.operator(TOOL, { action: "adopt", plan_id: planOf(back.text) });
  expect(harness.snapshot()).toEqual(afterRetry);
});

test("change wraca do wybranej tury, obcina rozmowę od tej tury i przekazuje zmienioną treść", async () => {
  harness = createRewindHarness();
  const { afterFirst } = await twoTurns();
  await harness.turn("trzecie polecenie", () => harness.put(0, "d.txt", "d\n"));
  const afterThird = harness.snapshot();
  const outline = await harness.operator(TOOL, { action: "preview", turn: 2 });
  expect(outline.text.split("\n")[1]).toBe("cofnięcie tur 2–3 do cp-1: zmienione 1, utworzone 1, usunięte 2 | zadania w tle do zatrzymania 0");
  expect(outline.text).not.toContain("plan-");
  const preview = await harness.operator(TOOL, { action: "change", turn: 2, message: "drugie polecenie po zmianie" });
  expect(preview.text.split("\n")[3]).toBe("nowa wiadomość: drugie polecenie po zmianie");
  const wrong = await harness.operator(TOOL, { action: "retry", plan_id: planOf(preview.text), confirm_external: true });
  expect(wrong.text).toStartWith("ERR plan_mismatch");
  const applied = await harness.operator(TOOL, { action: "change", plan_id: planOf(preview.text), confirm_external: true });
  expect(applied.text.split("\n")[0]).toBe("cofnięto tur 2–3 do cp-1: zmienione 1, utworzone 1, usunięte 2 | zgodność pełna");
  expect(applied.text).toContain("rozmowa: usunięte tury: 2; wiadomość przekazana do wykonania");
  expect(harness.snapshot()).toEqual(afterFirst);
  expect(harness.conversation.log.map((turn) => [turn.number, turn.message])).toEqual([
    [1, "pierwsze polecenie"],
    [2, "drugie polecenie po zmianie"],
  ]);
  expect(harness.conversation.branches.get("branch-1")?.map((turn) => turn.number)).toEqual([2, 3]);
  const points = await harness.operator("SessionCheckpoint", { action: "list" });
  expect(points.text).toContain("cp-4 tura 3 próba");
  expect(points.text).toContain("cp-3 tura 3 bezpieczeństwa");
  expect(points.text).toContain("„tura 2 (cofnięta)”");

  await harness.turn(null, () => harness.put(0, "e.txt", "e\n"));
  const again = await harness.operator(TOOL, { action: "retry", hint: "jeszcze raz" });
  expect(again.text.split("\n")[1]).toMatch(/^plan-\d+ cofnięcie tury 2 do cp-1: zmienione 0, utworzone 0, usunięte 1 /);
  const restored = await harness.operator(TOOL, { action: "adopt", attempt: "2.1" });
  await harness.operator(TOOL, { action: "adopt", plan_id: planOf(restored.text), confirm_external: true });
  expect(harness.snapshot()).toEqual(afterThird);
  expect(harness.conversation.log.map((turn) => turn.message)).toEqual(["pierwsze polecenie", "drugie polecenie", "trzecie polecenie"]);

  const first = await harness.operator(TOOL, { action: "change", turn: 1, message: "od początku" });
  expect(first.text).toContain("cofnięcie tur 1–3 do cp-0");
  await harness.operator(TOOL, { action: "change", plan_id: planOf(first.text), confirm_external: true });
  expect(harness.snapshot()).toEqual({ "0:a.txt": "644 0\n" });
  expect(harness.conversation.log.map((turn) => turn.message)).toEqual(["od początku"]);
});

test("agent bez roli Operatora nie cofa i nie powtarza tur", async () => {
  harness = createRewindHarness();
  const { afterSecond } = await twoTurns();
  for (const input of [{ action: "retry", hint: "x" }, { action: "change", turn: 1, message: "x" }, { action: "adopt", attempt: "1.1" }, { action: "preview" }, { action: "compare", attempt: "1.1" }, { action: "list" }, {}]) {
    const receipt = harness.executor.submit(TOOL, input);
    expect(receipt.accepted).toBe(false);
    expect(receipt.text).toStartWith("ERR operator_required");
  }
  expect(harness.snapshot()).toEqual(afterSecond);
  expect(harness.conversation.stops).toHaveLength(0);
});

test("cofnięcie zatrzymuje zadania w tle zlecone w cofanej turze", async () => {
  harness = createRewindHarness();
  await twoTurns();
  harness.clock.advance(1000);
  harness.conversation.log.push({ number: 3, message: "trzecie", startedAt: harness.clock.now(), endedAt: null });
  harness.clock.advance(1000);
  const running = harness.executor.submit("SessionProbe", {});
  harness.put(0, "x.txt", "x\n");
  const preview = await harness.operator(TOOL, { action: "retry", hint: "bez zadania" });
  expect(preview.text).toContain("zadania w tle do zatrzymania 1");
  expect(preview.text).toContain("zadania: " + String(running.id) + " SessionProbe");
  const applied = await harness.operator(TOOL, { action: "retry", plan_id: planOf(preview.text), confirm_external: true });
  expect(applied.text).toContain("zatrzymane zadania: " + String(running.id));
  expect((await settled(harness, running.id)).state).toBe("stopped");
});

test("bez sterowania rozmową retry cofa pliki i podaje wiadomość do ponownego wysłania", async () => {
  harness = createRewindHarness({ connected: false });
  const { afterFirst } = await twoTurns();
  expect((await harness.operator(TOOL, { action: "list" })).text.split("\n")).toEqual(["tur 2 | prób zachowanych 0 | rozmowa niepodłączona", "tura 2 cp-2", "tura 1 cp-1"]);
  const preview = await harness.operator(TOOL, { action: "retry", hint: "ręcznie" });
  const applied = await harness.operator(TOOL, { action: "retry", plan_id: planOf(preview.text), confirm_external: true });
  expect(applied.text.split("\n").slice(2)).toEqual(["rozmowa: brak podłączenia sterowania rozmową — pliki cofnięte, wiadomość do ponownego wysłania:", HINT + "ręcznie"]);
  expect(harness.snapshot()).toEqual(afterFirst);
  const adoption = await harness.operator(TOOL, { action: "adopt", attempt: "2.1" });
  expect(adoption.text).toContain("rozmowa: bez zmian");
  expect((await harness.operator(TOOL, { action: "adopt", plan_id: planOf(adoption.text), confirm_external: true })).text).toContain("rozmowa: bez zmian");
});

test("błędy wejścia: brak tury, brak punktu, brak parametrów, nieznana próba", async () => {
  harness = createRewindHarness({ env: { DANACO_TOOLS_SESSION_CHECKPOINT_MODE: "manual" } });
  harness.put(0, "a.txt", "0\n");
  expect((await harness.operator(TOOL, { action: "preview" })).text).toStartWith("ERR no_turn");
  harness.conversation.log.push({ number: 1, message: "pierwsze", startedAt: 0, endedAt: 1 }, { number: 2, message: "drugie", startedAt: 2, endedAt: 3 });
  await harness.call("SessionCheckpoint", { action: "create" });
  expect((await harness.operator(TOOL, { action: "retry", hint: "x" })).text).toStartWith("ERR point_missing");
  expect((await harness.operator(TOOL, { action: "preview", turn: 5 })).text).toStartWith("ERR invalid_argument");
  expect((await harness.operator(TOOL, { action: "retry" })).text).toStartWith("ERR invalid_argument");
  expect((await harness.operator(TOOL, { action: "change", turn: 1 })).text).toStartWith("ERR invalid_argument");
  expect((await harness.operator(TOOL, { action: "adopt" })).text).toStartWith("ERR invalid_argument");
  expect((await harness.operator(TOOL, { action: "compare", attempt: "9.9" })).text).toStartWith("ERR not_found");
});

test("po przyjęciu próby obejmującej kilka tur można cofnąć ostatnią turę i turę wewnątrz przyjętego zakresu", async () => {
  harness = createRewindHarness();
  await twoTurns();
  await harness.turn("trzecie polecenie", () => harness.put(0, "d.txt", "d\n"));
  const afterThird = harness.snapshot();
  const changed = await harness.operator(TOOL, { action: "change", turn: 2, message: "drugie inaczej" });
  await harness.operator(TOOL, { action: "change", plan_id: planOf(changed.text), confirm_external: true });
  await harness.turn(null, () => harness.put(0, "e.txt", "e\n"));
  const retried = await harness.operator(TOOL, { action: "retry", hint: "jeszcze raz" });
  await harness.operator(TOOL, { action: "retry", plan_id: planOf(retried.text), confirm_external: true });
  await harness.turn(null, () => harness.put(0, "g.txt", "g\n"));
  const adoption = await harness.operator(TOOL, { action: "adopt", attempt: "2.1" });
  const adopted = await harness.operator(TOOL, { action: "adopt", plan_id: planOf(adoption.text), confirm_external: true });
  expect(adopted.isError).toBe(false);
  expect(harness.snapshot()).toEqual(afterThird);
  expect(harness.conversation.log.map((turn) => turn.number)).toEqual([1, 2, 3]);

  const listed = (await harness.operator(TOOL, { action: "list" })).text;
  expect(listed).not.toContain("bez punktu");
  expect(listed).toMatch(/tura 2 cp-2 /);
  const inside = await harness.operator(TOOL, { action: "change", turn: 3, message: "trzecie inaczej" });
  expect(inside.text).not.toContain("point_missing");
  expect(inside.text).toMatch(/^plan-\d+ cofnięcie tury 3 do cp-2: zmienione 0, utworzone 0, usunięte 1 /m);
  const last = await harness.operator(TOOL, { action: "retry", hint: "ostatnia tura" });
  expect(last.text).toMatch(/^plan-\d+ cofnięcie tury 3 do cp-2: /m);
  const applied = await harness.operator(TOOL, { action: "retry", plan_id: planOf(last.text), confirm_external: true });
  expect(applied.text.split("\n")[0]).toStartWith("cofnięto tury 3 do cp-2: zmienione 0, utworzone 0, usunięte 1 | zgodność pełna");
  expect(Object.keys(harness.snapshot()).some((name) => name.endsWith("d.txt"))).toBe(false);
});
