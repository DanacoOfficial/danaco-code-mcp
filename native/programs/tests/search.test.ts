// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterAll, beforeAll, expect, test } from "bun:test";
import { writeFileSync } from "node:fs";
import { join } from "node:path";
import { programsHarness } from "./helpers.ts";
import type { ProgramsHarness } from "./helpers.ts";

let harness: ProgramsHarness;

beforeAll(() => {
  harness = programsHarness();
});

afterAll(() => harness.close());

test("SearchPrograms zwraca wiersz na pozycję ze znacznikiem karty", async () => {
  const event = await harness.call("SearchPrograms", { query: "kodowanie av1" });
  expect(event.isError).toBe(false);
  expect(event.text.split("\n")[0]).toBe("ffx [video][karta] — Kodowanie wideo AV1 i HEVC, montaż, napisy oraz zrzut klatki.");
});

test("SearchPrograms łączy kilka zapytań i pokazuje zamiennik", async () => {
  const event = await harness.call("SearchPrograms", { queries: ["zrzut ekranu", "raportów", "nic-takiego-nie-ma"], limit: 3 });
  const lines = event.text.split("\n");
  expect(lines[0]).toBe("# zrzut ekranu");
  expect(lines[1]).toStartWith("shot [video][karta] — ");
  expect(event.text).toContain("ffx [video][karta] — Kodowanie wideo AV1 i HEVC, montaż, napisy oraz zrzut klatki. (nie do tego; zamiast: shot)");
  expect(event.text).toContain("# raportów\nporadnik [skill] — Poradnik pisania raportów po polsku.");
  expect(event.text).toContain("Brak wyników: „nic-takiego-nie-ma”.");
});

test("SearchPrograms zawęża do kategorii i rodzaju", async () => {
  const programs = await harness.call("SearchPrograms", { query: "program", category: "code", kind: "programs" });
  expect(programs.text.split("\n").map((line) => line.split(" ")[0])).toEqual(["gitx", "kompilator"]);
  const skills = await harness.call("SearchPrograms", { query: "poradnik program", kind: "skills" });
  expect(skills.text).toBe("poradnik [skill] — Poradnik pisania raportów po polsku.");
  const optional = await harness.call("SearchPrograms", { query: "cat" });
  expect(optional.text.split("\n")[0]).toBe("cat [video] — Wypisuje pliki.");
});

test("SearchPrograms odrzuca brak zapytania i nieznaną kategorię", async () => {
  const empty = await harness.call("SearchPrograms", {});
  expect(empty.text).toBe("ERR invalid_argument: Brak zapytania. Podaj query albo queries.");
  const unknown = await harness.call("SearchPrograms", { query: "ffx", category: "kosmos" });
  expect(unknown.text).toBe("ERR not_found: Kategoria „kosmos” nie istnieje. Dostępne: code, security, video.");
});

test("ProgramsCatalog: wykaz kategorii, podkategorie, programy", async () => {
  const categories = await harness.call("ProgramsCatalog", {});
  expect(categories.text).toBe("video (3) — Kodowanie, montaż i animacja wideo.\ncode (2) — Programowanie i budowa aplikacji.\nsecurity (1) — Bezpieczeństwo.");
  const video = await harness.call("ProgramsCatalog", { category: "video" });
  expect(video.text).toBe("video-kodowanie (1) — Kodowanie i transkodowanie.\npoza podkategoriami (2):\ncat — Krótki opis programu cat.\nshot [karta] — Krótki opis programu shot.");
  const sub = await harness.call("ProgramsCatalog", { category: "video", subcategory: "DanacoVideoEncoding" });
  expect(sub.text).toBe("ffx [karta] — Krótki opis programu ffx.");
  const code = await harness.call("ProgramsCatalog", { category: "code" });
  expect(code.text).toBe("gitx [karta] — Krótki opis programu gitx.\nkompilator [karta] — Krótki opis programu kompilator.");
});

test("ProgramsCatalog zgłasza nieznaną kategorię i podkategorię", async () => {
  expect((await harness.call("ProgramsCatalog", { category: "kosmos" })).text).toStartWith("ERR not_found: Kategoria „kosmos” nie istnieje.");
  expect((await harness.call("ProgramsCatalog", { category: "video", subcategory: "brak" })).text).toBe("ERR not_found: Podkategoria „brak” nie istnieje w kategorii video. Dostępne: video-kodowanie.");
});

test("narzędzie kategorii: podkategorie, podkategoria, zapytanie", async () => {
  const listing = await harness.call("ProgramsVideo", {});
  expect(listing.text).toStartWith("video-kodowanie (1) — ");
  const sub = await harness.call("ProgramsVideo", { subcategory: "VideoEncoding" });
  expect(sub.text).toBe("ffx [karta] — Krótki opis programu ffx.");
  const query = await harness.call("ProgramsVideo", { query: "zrzut ekranu strony" });
  expect(query.text.split("\n")[0]).toStartWith("shot [video][karta] — ");
  const none = await harness.call("ProgramsCode", { query: "zupełnie-nic" });
  expect(none.text).toBe("Brak wyników: „zupełnie-nic” w kategorii code.");
  const missing = await harness.call("ProgramsAudio", {});
  expect(missing.text).toStartWith("ERR not_found: Kategoria „audio” nie istnieje.");
});

test("zmiana rejestru jest widoczna w następnym wywołaniu", async () => {
  writeFileSync(join(harness.catalog, "registry", "data.json"), JSON.stringify({ category: "data", tools: [{ command: "nowy", purpose: "Nowy program danych." }] }));
  const event = await harness.call("SearchPrograms", { query: "nowy" });
  expect(event.text).toBe("nowy [data][karta] — Nowy program danych.");
});
