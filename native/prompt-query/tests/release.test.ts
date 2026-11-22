// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, expect, test } from "bun:test";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import type { ResultEvent } from "../../core/index.ts";
import { OPERATOR_MESSAGE, createPromptRelease } from "../index.ts";
import type { ReleaseOutcome } from "../index.ts";
import { order, session } from "./helpers.ts";
import type { Session } from "./helpers.ts";

let active: Session | null = null;

function open(): Session {
  active = session();
  return active;
}

afterEach(() => {
  active?.close();
  active = null;
});

const FIVE = ["pierwszy", "drugi", "trzeci", "czwarty", "piąty"];

test("pięć pozycji i pięć zakończeń tur daje pięć pojedynczych wydań w ustawionej kolejności", async () => {
  const opened = open();
  await opened.queue().add(FIVE);
  const release = opened.release();
  const contents: string[] = [];
  for (let turn = 1; turn <= 5; turn += 1) {
    const outcome = await release.turnEnded({ turn_id: "tura-" + turn });
    expect(outcome.reason).toBe("released");
    expect(outcome.remaining).toBe(5 - turn);
    expect(opened.channel.events).toHaveLength(turn);
    contents.push(outcome.released?.content ?? "");
  }
  expect(contents).toEqual(FIVE);
  const sixth = await release.turnEnded({ turn_id: "tura-6" });
  expect(sixth).toEqual({ released: null, reason: "empty", turn_id: "tura-6", remaining: 0 });
  expect(opened.channel.events).toHaveLength(5);
  expect(opened.queue().snapshot().history.map((item) => item.released_turn)).toEqual(["tura-1", "tura-2", "tura-3", "tura-4", "tura-5"]);
});

test("zmiana kolejności po zapisie zmienia kolejność wydawania", async () => {
  const opened = open();
  const queue = opened.queue();
  await queue.add(FIVE);
  await queue.move("prompt-5", 1);
  await queue.swap("prompt-1", "4");
  await queue.last("prompt-5");
  await queue.first("3");
  expect(order(queue)).toEqual(["prompt-1", "prompt-3", "prompt-2", "prompt-4", "prompt-5"]);
  await queue.order(["prompt-3", "5", "3", "prompt-1", "prompt-4"]);
  expect(order(queue)).toEqual(["prompt-3", "prompt-5", "prompt-2", "prompt-1", "prompt-4"]);
  const release = opened.release();
  const released: string[] = [];
  for (let turn = 0; turn < 5; turn += 1) released.push((await release.turnEnded()).released?.id ?? "");
  expect(released).toEqual(["prompt-3", "prompt-5", "prompt-2", "prompt-1", "prompt-4"]);
});

test("wstrzymanie blokuje wydawanie, wznowienie je przywraca", async () => {
  const opened = open();
  const queue = opened.queue();
  await queue.add(["a", "b"]);
  await queue.pause(true);
  const release = opened.release();
  expect(await release.turnEnded({ turn_id: "t1" })).toEqual({ released: null, reason: "paused", turn_id: "t1", remaining: 2 });
  expect(opened.channel.events).toHaveLength(0);
  await queue.add(["c"], 1);
  await queue.pause(false);
  expect((await release.turnEnded({ turn_id: "t2" })).released?.content).toBe("c");
  expect(queue.count()).toEqual({ pending: 2, paused: false });
});

test("tura bez raportu końcowego niczego nie wydaje", async () => {
  const opened = open();
  await opened.queue().add(["a"]);
  const outcome = await opened.release().turnEnded({ turn_id: "t1", final_report: false });
  expect(outcome).toEqual({ released: null, reason: "not_final", turn_id: "t1", remaining: 1 });
  expect((await opened.release().turnEnded({ final_report: false })).turn_id).toBeNull();
  expect(opened.queue().snapshot().turn_counter).toBe(0);
});

test("ta sama tura wydaje najwyżej jedną pozycję, także przy równoczesnych sygnałach", async () => {
  const opened = open();
  await opened.queue().add(FIVE);
  const release = opened.release();
  const outcomes = await Promise.all([1, 2, 3, 4].map(() => release.turnEnded({ turn_id: "ta-sama" })));
  expect(outcomes.filter((outcome) => outcome.reason === "released")).toHaveLength(1);
  expect(outcomes.filter((outcome) => outcome.reason === "turn_used")).toHaveLength(3);
  expect(opened.channel.events).toHaveLength(1);
  expect(opened.queue().count().pending).toBe(4);
});

test("równoczesne sygnały różnych tur nie wydają tej samej pozycji dwa razy", async () => {
  const opened = open();
  await opened.queue().add(["a", "b", "c"]);
  const releases = [opened.release(), opened.release()];
  const outcomes = await Promise.all([0, 1, 2, 3, 4, 5].map((turn) => (releases[turn % 2] as (typeof releases)[0]).turnEnded({ turn_id: "t" + turn })));
  const ids = outcomes.flatMap((outcome) => (outcome.released === null ? [] : [outcome.released.id]));
  expect([...ids].sort()).toEqual(["prompt-1", "prompt-2", "prompt-3"]);
  expect(outcomes.filter((outcome) => outcome.reason === "empty")).toHaveLength(3);
  expect(opened.channel.events).toHaveLength(3);
});

test("równoczesne sygnały z osobnych procesów: pozycje wydaje wyłącznie proces z pieczęcią sesji, każdą dokładnie raz", async () => {
  const opened = open();
  await opened.queue().add(["a", "b", "c"]);
  const script = join(import.meta.dir, "signal-child.ts");
  const children = [1, 2, 3, 4, 5].map((turn) => Bun.spawn([process.execPath, script, opened.dir, "proces-" + turn], { stdout: "pipe", stderr: "pipe" }));
  for (const child of children) {
    const errors = await new Response(child.stderr).text();
    expect(await new Response(child.stdout).text()).toBe("");
    expect(await child.exited).not.toBe(0);
    expect(errors).toContain("seal_foreign");
  }
  expect(opened.queue().snapshot().pending.map((item) => item.id)).toEqual(["prompt-1", "prompt-2", "prompt-3"]);
  expect(opened.queue().snapshot().history).toHaveLength(0);
  const releases = [opened.release(), opened.release(), opened.release()];
  const outcomes: ReleaseOutcome[] = await Promise.all([1, 2, 3, 4, 5].map((turn) => (releases[turn % 3] as (typeof releases)[0]).turnEnded({ turn_id: "proces-" + turn })));
  const ids = outcomes.flatMap((outcome) => (outcome.released === null ? [] : [outcome.released.id]));
  expect([...ids].sort()).toEqual(["prompt-1", "prompt-2", "prompt-3"]);
  const state = opened.queue().snapshot();
  expect(state.pending).toHaveLength(0);
  expect(state.history.map((item) => item.state)).toEqual(["released", "released", "released"]);
  expect(state.history.every((item) => item.delivered_at !== null)).toBe(true);
});

test("po restarcie kolejka jest zachowana, a pozycja wydana nie wraca", async () => {
  const opened = open();
  await opened.queue().add(["a", "b", "c"]);
  expect((await opened.release().turnEnded({ turn_id: "t1" })).released?.id).toBe("prompt-1");
  const restarted = createPromptRelease({ env: opened.env, channel: opened.channel });
  expect((await restarted.turnEnded({ turn_id: "t1" })).reason).toBe("turn_used");
  expect((await restarted.turnEnded({ turn_id: "t2" })).released?.id).toBe("prompt-2");
  expect(order(opened.queue())).toEqual(["prompt-3"]);
  expect(opened.queue().snapshot().history.map((item) => item.id)).toEqual(["prompt-1", "prompt-2"]);
});

test("zdarzenie niesie treść oznaczoną jako wiadomość Operatora, a historia czasy i turę", async () => {
  const opened = open();
  const before = Date.now();
  await opened.queue().add(["Sprawdź testy\ni popraw błędy."]);
  const outcome = await opened.release().turnEnded({ turn_id: "t7" });
  const event = opened.channel.events[0] as ResultEvent;
  expect(event.type).toBe("result");
  expect(event.id).toBe("prompt-1");
  expect(event.tool).toBe("PromptQuery");
  expect(event.command).toBe("release");
  expect(event.text).toBe("[Wiadomość Operatora z kolejki, pozycja prompt-1]\nSprawdź testy\ni popraw błędy.");
  expect(event.omitted).toBe(0);
  expect(event.data).toEqual({ kind: OPERATOR_MESSAGE, origin: "operator", item_id: "prompt-1", turn_id: "t7", remaining: 0, content: "Sprawdź testy\ni popraw błędy." });
  expect(event.resultPath).toBe(join(opened.dir, "native", "prompt-query", "released", "prompt-1.txt"));
  expect(readFileSync(event.resultPath, "utf8")).toBe("Sprawdź testy\ni popraw błędy.");
  expect(outcome.released?.text).toBe(event.text);
  expect(outcome.released?.path).toBe(event.resultPath);
  const entry = opened.queue().snapshot().history[0];
  expect(entry?.state).toBe("released");
  expect(entry?.released_turn).toBe("t7");
  expect(entry?.added_at).toBeGreaterThanOrEqual(before);
  expect(entry?.closed_at).toBeGreaterThanOrEqual(entry?.added_at ?? 0);
  expect(entry?.delivered_at).toBeGreaterThanOrEqual(entry?.closed_at ?? 0);
});

test("tura, która niczego nie wydała, może wydać pozycję dodaną później", async () => {
  const opened = open();
  const release = opened.release();
  expect((await release.turnEnded({ turn_id: "t1" })).reason).toBe("empty");
  await opened.queue().add(["a", "b"]);
  expect((await release.turnEnded({ turn_id: "t1" })).released?.id).toBe("prompt-1");
  expect((await release.turnEnded({ turn_id: "t1" })).reason).toBe("turn_used");
});

test("sygnał bez identyfikatora tury dostaje numer własny", async () => {
  const opened = open();
  await opened.queue().add(["a", "b"]);
  const release = opened.release();
  expect((await release.turnEnded()).turn_id).toBe("auto-1");
  expect((await release.turnEnded({})).turn_id).toBe("auto-2");
  await expect(release.turnEnded({ turn_id: " " })).rejects.toThrow("Identyfikator tury");
  await expect(release.turnEnded({ turn_id: "x".repeat(201) })).rejects.toThrow("Identyfikator tury");
  expect(opened.queue().snapshot().turn_counter).toBe(2);
});

test("przerwane doręczenie nie powoduje ponownego wydania; pozycję można wstawić ponownie", async () => {
  const opened = open();
  await opened.queue().add(["a", "b"]);
  const failing = createPromptRelease({
    env: opened.env,
    channel: {
      deliver() {
        throw new Error("kanał zamknięty");
      },
    },
  });
  await expect(failing.turnEnded({ turn_id: "t1" })).rejects.toThrow("kanał zamknięty");
  const entry = opened.queue().snapshot().history[0];
  expect(entry?.state).toBe("released");
  expect(entry?.delivered_at).toBeNull();
  expect((await opened.release().turnEnded({ turn_id: "t2" })).released?.id).toBe("prompt-2");
  const again = await opened.queue().requeue("prompt-1");
  expect(again.items[0]?.id).toBe("prompt-3");
  expect(again.items[0]?.source).toBe("prompt-1");
  expect(again.items[0]?.origin).toBe("operator");
  expect((await opened.release().turnEnded({ turn_id: "t3" })).released?.content).toBe("a");
});

test("kanał można podłączyć po utworzeniu; bez kanału pozycję niesie wynik sygnału", async () => {
  const opened = open();
  await opened.queue().add(["a", "b"]);
  const release = createPromptRelease({ env: opened.env });
  expect((await release.turnEnded()).released?.content).toBe("a");
  expect(opened.channel.events).toHaveLength(0);
  release.attach(opened.channel);
  expect((await release.turnEnded()).released?.content).toBe("b");
  expect(opened.channel.events).toHaveLength(1);
});
