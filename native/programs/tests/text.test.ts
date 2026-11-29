// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { expect, test } from "bun:test";
import { SlotQueue } from "../queue.ts";
import { clip, firstSentence, fold, globPattern, humanSize, plural, queryWords, quote, seconds } from "../text.ts";

test("fold usuwa znaki diakrytyczne i wielkość liter", () => {
  expect(fold("Dźwięk ŁÓDŹ")).toBe("dzwiek lodz");
  expect(queryWords("  Kodowanie  av1 kodowanie ")).toEqual(["kodowanie", "av1"]);
  expect(queryWords("usuń tło ze zdjęcia")).toEqual(["usun", "tlo", "zdjecia"]);
  expect(queryWords("do w")).toEqual(["do", "w"]);
});

test("clip ucina na granicy słowa", () => {
  expect(clip("krótki  tekst", 50)).toBe("krótki tekst");
  expect(clip("pierwsze drugie trzecie czwarte", 20)).toBe("pierwsze drugie…");
  expect(clip("bardzodługiesłowobezodstępów", 10)).toBe("bardzodłu…");
  expect(firstSentence("Pierwsze zdanie. Drugie zdanie.")).toBe("Pierwsze zdanie.");
});

test("rozmiary, czas, odmiana i cytowanie", () => {
  expect([humanSize(300), humanSize(12_400), humanSize(1_200_000), humanSize(3_400_000_000)]).toEqual(["300 B", "12 kB", "1,2 MB", "3,4 GB"]);
  expect(seconds(1234)).toBe("1,2 s");
  expect([plural(1, "plik", "pliki", "plików"), plural(3, "plik", "pliki", "plików"), plural(12, "plik", "pliki", "plików"), plural(5, "plik", "pliki", "plików")]).toEqual(["plik", "pliki", "plików", "plików"]);
  expect(quote("to 'jest'")).toBe("'to '\\''jest'\\'''");
});

test("globPattern dopasowuje ścieżki względne", () => {
  expect(globPattern("*.mkv").test("film.mkv")).toBe(true);
  expect(globPattern("*.mkv").test("a/film.mkv")).toBe(false);
  expect(globPattern("**/*.png").test("a/b/c.png")).toBe(true);
  expect(globPattern("klatka-??.png").test("klatka-01.png")).toBe(true);
  expect(globPattern("a.b").test("axb")).toBe(false);
});

test("kolejka zadań ciężkich przydziela miejsca po kolei i reaguje na zatrzymanie", async () => {
  const queue = new SlotQueue();
  const never = new AbortController();
  expect(await queue.acquire(1, never.signal, () => {})).toBe(true);
  const positions: number[] = [];
  const second = queue.acquire(1, never.signal, (position) => positions.push(position));
  const stopped = new AbortController();
  const third = queue.acquire(1, stopped.signal, (position) => positions.push(position));
  expect(queue.waiting).toBe(2);
  stopped.abort();
  expect(await third).toBe(false);
  queue.release();
  expect(await second).toBe(true);
  queue.release();
  expect(positions).toEqual([1, 2]);
  expect(await queue.acquire(1, stopped.signal, () => {})).toBe(false);
  expect(await queue.acquire(1, never.signal, () => {})).toBe(true);
});
