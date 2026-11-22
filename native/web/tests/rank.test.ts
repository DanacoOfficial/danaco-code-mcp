// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { expect, test } from "bun:test";
import { footnoteLinks, markdownBlocks, rankBlocks, related, sectionSizes, terms } from "../rank.ts";
import { cleanAddress, cutText, etagOf, shortAddress, withScheme } from "../runtime.ts";
import { parseHosts, readWebSettings } from "../config.ts";

const DOCUMENT = [
  { level: 1, text: "Podręcznik" },
  { level: 0, text: "Wstęp bez słów kluczowych." },
  { level: 2, text: "Instalacja" },
  { level: 0, text: "Pobierz pakiet i uruchom skrypt." },
  { level: 0, text: "Wymagany jest system Linux." },
  { level: 2, text: "Żyrafy" },
  { level: 0, text: "Żyrafa ma długą szyję; żyrafy żyją w Afryce." },
  { level: 0, text: "Zebry także żyją w Afryce." },
];

test("słowa zapytania tracą wielkość liter i znaki diakrytyczne, a odmiany są rozpoznawane", () => {
  expect(terms("Żyrafy, ŁÓDŹ i port-8080")).toEqual(["zyrafy", "lodz", "i", "port", "8080"]);
  expect(related("zyrafy", "zyrafach")).toBe(true);
  expect(related("instalacja", "instalacji")).toBe(true);
  expect(related("port", "port")).toBe(true);
  expect(related("kot", "koty")).toBe(false);
  expect(related("test", "testament")).toBe(false);
});

test("ranking zwraca najtrafniejsze akapity w kolejności dokumentu z nagłówkami sekcji", () => {
  const [blocks, count] = rankBlocks(DOCUMENT, "żyrafa w afryce", 2);
  expect(count).toBe(2);
  expect(blocks.map((block) => block.text)).toEqual(["Żyrafy", "Żyrafa ma długą szyję; żyrafy żyją w Afryce.", "Zebry także żyją w Afryce."]);
  const [byHeading] = rankBlocks(DOCUMENT, "instalacji", 5);
  expect(byHeading.map((block) => block.text)).toEqual(["Instalacja", "Pobierz pakiet i uruchom skrypt.", "Wymagany jest system Linux."]);
  const [split] = rankBlocks([{ level: 0, text: "alfa jeden" }, { level: 0, text: "nic" }, { level: 0, text: "alfa dwa" }], "alfa", 5);
  expect(split.map((block) => block.text)).toEqual(["alfa jeden", "…", "alfa dwa"]);
  expect(rankBlocks(DOCUMENT, "teleskop", 3)).toEqual([[], 0]);
  expect(rankBlocks(DOCUMENT, "?!", 3)).toEqual([[], 0]);
  expect(rankBlocks([], "alfa", 3)).toEqual([[], 0]);
});

test("odnośniki markdown stają się przypisami bez powtórzonych adresów, obrazy zostają", () => {
  const text = "Zobacz [opis](https://a.example/x) oraz [drugi opis](https://a.example/x) i [inne](https://b.example/). ![logo](https://c.example/l.png)";
  expect(footnoteLinks(text)).toBe("Zobacz opis[1] oraz drugi opis[1] i inne[2]. ![logo](https://c.example/l.png)\n\n[1] https://a.example/x\n[2] https://b.example/");
  expect(footnoteLinks("bez odnośników")).toBe("bez odnośników");
});

test("bloki markdown rozpoznają nagłówki poza blokami kodu i liczą rozmiary sekcji", () => {
  const blocks = markdownBlocks("# A\n\ntekst a\n\n## B ##\n\n~~~\n# kod\n\nwiersz\n~~~\n\n# C\nostatni");
  expect(blocks).toEqual([
    { level: 1, text: "A" },
    { level: 0, text: "tekst a" },
    { level: 2, text: "B" },
    { level: 0, text: "~~~\n# kod\n\nwiersz\n~~~" },
    { level: 1, text: "C" },
    { level: 0, text: "ostatni" },
  ]);
  expect(sectionSizes(blocks).map(([block, chars]) => block.text + ":" + chars)).toEqual(["A:29", "B:21", "C:7"]);
});

test("pomoce adresów i tekstu: schemat, parametry śledzące, zapis skrócony, cięcie i etag", () => {
  expect(withScheme("example.org/a")).toBe("https://example.org/a");
  expect(withScheme(" http://example.org ")).toBe("http://example.org");
  expect(withScheme("")).toBe("");
  expect(cleanAddress("https://example.org/a?utm_source=x&id=1&fbclid=z#f")).toBe("https://example.org/a?id=1");
  expect(cleanAddress("nie adres")).toBe("nie adres");
  expect(shortAddress("https://example.org/")).toBe("example.org");
  expect(shortAddress("http://example.org/a")).toBe("http://example.org/a");
  expect(cutText("krótki", 100)).toBe("krótki");
  expect(cutText("pierwszy wiersz\ndrugi wiersz jest długi", 20)).toBe("pierwszy wiersz");
  expect(cutText("jedenbardzodługiwierszbezpodziału", 10)).toBe("jedenbardz");
  expect(etagOf("x", 2).length).toBe(4);
  expect(etagOf("x", 12)).toBe(etagOf("x", 12));
});

test("ustawienia Operatora: wartości domyślne, nazwy zastępcze i wartości błędne", () => {
  const defaults = readWebSettings({});
  expect(defaults.FETCH_MAX_BYTES).toBe(2097152);
  expect(defaults.SEARCH_MAX_SNIPPET).toBe(160);
  const custom = readWebSettings({ DANACO_TOOLS_WEB_MAX_RESPONSE_BYTES: "1000", DANACO_TOOLS_WEB_FETCH_MAX_BYTES: "5", DANACO_TOOLS_WEB_TIMEOUT_S: "7", DANACO_TOOLS_WEB_LOCAL_ALLOWED: "tak", DANACO_TOOLS_WEB_FETCH_MAIN_ONLY: "off", DANACO_TOOLS_WEB_FETCH_RETRIES: "-3", DANACO_TOOLS_WEB_SEARCH_ENABLED: "może", DANACO_TOOLS_WEB_FETCH_LINKS: " none " });
  expect(custom.FETCH_MAX_BYTES).toBe(1000);
  expect(custom.FETCH_TIMEOUT_S).toBe(7);
  expect(custom.LOCAL_ALLOWED).toBe(true);
  expect(custom.FETCH_MAIN_ONLY).toBe(false);
  expect(custom.FETCH_RETRIES).toBe(1);
  expect(custom.SEARCH_ENABLED).toBe(true);
  expect(custom.FETCH_LINKS).toBe("none");
  expect(parseHosts("A.example, b.example\n")).toEqual(["a.example", "b.example"]);
  expect(parseHosts(["X"])).toEqual(["x"]);
});
