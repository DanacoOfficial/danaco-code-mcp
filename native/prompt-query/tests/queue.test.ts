// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterEach, expect, test } from "bun:test";
import { order, session } from "./helpers.ts";
import type { Session } from "./helpers.ts";

let active: Session | null = null;

function open(extra: Record<string, string> = {}): Session {
  active = session(extra);
  return active;
}

afterEach(() => {
  active?.close();
  active = null;
});

test("dodawanie jednej i wielu pozycji, także od wskazanego miejsca", async () => {
  const queue = open().queue();
  expect((await queue.add(["a"])).items.map((item) => item.id)).toEqual(["prompt-1"]);
  await queue.add(["b", "c"]);
  await queue.add(["d", "e"], 2);
  await queue.add(["f"], 99);
  expect(queue.snapshot().pending.map((item) => item.content)).toEqual(["a", "d", "e", "b", "c", "f"]);
  expect(order(queue)).toEqual(["prompt-1", "prompt-4", "prompt-5", "prompt-2", "prompt-3", "prompt-6"]);
  await expect(queue.add([])).rejects.toThrow("Brak treści do dodania.");
  await expect(queue.add(["  \n"])).rejects.toThrow("Treść pozycji jest pusta.");
  await expect(queue.add(["x"], 0)).rejects.toThrow("Miejsce docelowe musi być liczbą całkowitą od 1.");
  await expect(queue.add(["x"], 1.5)).rejects.toThrow("Miejsce docelowe");
  expect(queue.count().pending).toBe(6);
});

test("numer kolejny jest ciągły od 1 i nie zależy od kolejności zapisu", async () => {
  const queue = open().queue();
  await queue.add(["a", "b", "c", "d"]);
  await queue.remove(["2"]);
  expect(queue.show("2")).toMatchObject({ number: 2, item: { id: "prompt-3" } });
  await queue.move("prompt-4", 1);
  expect([1, 2, 3].map((number) => queue.show(String(number)).item.id)).toEqual(["prompt-4", "prompt-1", "prompt-3"]);
  expect(queue.show("prompt-3").number).toBe(3);
  expect(queue.show("prompt-2")).toMatchObject({ number: null, item: { state: "removed" } });
  expect(() => queue.show("4")).toThrow("Brak pozycji nr 4 w kolejce.");
  expect(() => queue.show("prompt-77")).toThrow("Brak pozycji prompt-77 w historii.");
});

test("przeniesienia, zamiana i nowa kolejność odrzucają błędne wskazania", async () => {
  const queue = open().queue();
  await queue.add(["a", "b", "c"]);
  await queue.move("1", 3);
  expect(order(queue)).toEqual(["prompt-2", "prompt-3", "prompt-1"]);
  await queue.move("prompt-1", 2);
  expect(order(queue)).toEqual(["prompt-2", "prompt-1", "prompt-3"]);
  await queue.move("prompt-2", 50);
  expect(order(queue)).toEqual(["prompt-1", "prompt-3", "prompt-2"]);
  await expect(queue.swap("1", "prompt-1")).rejects.toThrow("Zamiana wymaga dwóch różnych pozycji.");
  await expect(queue.swap("1", "abc")).rejects.toThrow("Niepoprawne wskazanie pozycji: abc.");
  await expect(queue.order(["1", "2"])).rejects.toThrow("Nowa kolejność wymienia 2 z 3 pozycji.");
  await expect(queue.order(["1", "2", "prompt-1"])).rejects.toThrow("Ta sama pozycja została wskazana więcej niż raz.");
  await expect(queue.order(["1", "2", "prompt-9"])).rejects.toThrow("Brak pozycji prompt-9 w kolejce.");
  await expect(queue.first("9")).rejects.toThrow("Brak pozycji nr 9 w kolejce.");
  expect(order(queue)).toEqual(["prompt-1", "prompt-3", "prompt-2"]);
});

test("zmiana treści, usunięcie, pominięcie i wyczyszczenie", async () => {
  const queue = open().queue();
  await queue.add(["a", "b", "c", "d", "e"]);
  expect((await queue.edit("prompt-2", "B")).items[0]?.content).toBe("B");
  await expect(queue.edit("prompt-2", " ")).rejects.toThrow("Treść pozycji jest pusta.");
  expect((await queue.skip()).items[0]?.id).toBe("prompt-1");
  expect((await queue.skip("prompt-3")).items[0]?.state).toBe("skipped");
  expect((await queue.remove(["prompt-5", "1"])).items.map((item) => item.id)).toEqual(["prompt-5", "prompt-2"]);
  expect(order(queue)).toEqual(["prompt-4"]);
  expect(queue.snapshot().history.map((item) => item.id + ":" + item.state)).toEqual(["prompt-1:skipped", "prompt-3:skipped", "prompt-5:removed", "prompt-2:removed"]);
  const cleared = await queue.clear("queue");
  expect([cleared.queue, cleared.history]).toEqual([1, 0]);
  expect(queue.snapshot().history).toHaveLength(5);
  await expect(queue.skip()).rejects.toThrow("Kolejka jest pusta.");
  await queue.add(["f"]);
  expect(await queue.clear("history")).toMatchObject({ queue: 0, history: 5 });
  expect(queue.count().pending).toBe(1);
  expect(await queue.clear("all")).toMatchObject({ queue: 1, history: 0 });
  expect(queue.snapshot()).toMatchObject({ pending: [], history: [], counter: 6 });
});

test("ponowne wstawienie tworzy nową pozycję i zostawia wpis historii", async () => {
  const opened = open();
  const queue = opened.queue();
  await queue.add(["a", "b"]);
  await opened.release().turnEnded({ turn_id: "t1" });
  const again = await queue.requeue("prompt-1", 1);
  expect(again.items[0]).toMatchObject({ id: "prompt-3", content: "a", origin: "operator", source: "prompt-1", state: "pending" });
  expect(order(queue)).toEqual(["prompt-3", "prompt-2"]);
  expect(queue.snapshot().history.map((item) => item.id)).toEqual(["prompt-1"]);
  await expect(queue.requeue("prompt-2")).rejects.toThrow("Brak pozycji prompt-2 w historii.");
});

test("limity Operatora: długość kolejki, długość treści i długość historii", async () => {
  const queue = open({ DANACO_TOOLS_PROMPT_QUERY_QUEUE_MAX: "3", DANACO_TOOLS_PROMPT_QUERY_CONTENT_MAX: "5", DANACO_TOOLS_PROMPT_QUERY_HISTORY_MAX: "2" }).queue();
  await queue.add(["a", "b", "c"]);
  await expect(queue.add(["d"])).rejects.toThrow("Kolejka pomieści najwyżej 3 pozycji.");
  await expect(queue.edit("1", "za długa")).rejects.toThrow("Treść pozycji ma 8 zn., limit 5.");
  await queue.remove(["1", "2", "3"]);
  expect(queue.snapshot().history.map((item) => item.id)).toEqual(["prompt-2", "prompt-3"]);
  await queue.add(["d", "e", "f"]);
  await expect(queue.requeue("prompt-3")).rejects.toThrow("Kolejka pomieści najwyżej 3 pozycji.");
});
