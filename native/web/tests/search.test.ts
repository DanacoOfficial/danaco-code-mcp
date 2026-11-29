// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterAll, afterEach, beforeAll, expect, test } from "bun:test";
import { readdirSync } from "node:fs";
import { join } from "node:path";
import { ManualClock } from "../../core/testing.ts";
import type { TestHarness } from "../../core/testing.ts";
import { readWebSettings } from "../config.ts";
import { mergeRows, parseResults, requestAddress, resolveTarget, resultsText } from "../search.ts";
import { TestServer, call, fixture, webHarness } from "./helpers.ts";

const server = new TestServer();
const harnesses: TestHarness[] = [];
const PROVIDER = "https://html.duckduckgo.com/html/";

function harness(env: Record<string, string> = {}, options: Parameters<typeof webHarness>[2] = {}): TestHarness {
  const created = webHarness({ DANACO_TOOLS_WEB_SEARCH_URL: server.base + "/find", ...env }, {}, options);
  harnesses.push(created);
  return created;
}

/** Zapytania `q` odebrane przez serwer dostawcy w kolejności żądań. */
function providerQueries(): URLSearchParams[] {
  return server.hits.filter((hit) => hit[1].startsWith("/find")).map((hit) => new URL(hit[1], server.base).searchParams);
}

beforeAll(async () => {
  await server.start();
});
afterAll(async () => {
  await server.stop();
});
afterEach(async () => {
  for (const created of harnesses.splice(0)) {
    await created.executor.shutdown();
    created.cleanup();
  }
  server.hits.length = 0;
});

test("parser wyników rozpoznaje układ podstawowy, lite i zmieniony oraz pomija reklamy", () => {
  const main = parseResults(fixture("duckduckgo-html.html"), PROVIDER, 160);
  expect(main[0]).toEqual({ title: "unittest.mock — mock object library", url: "https://docs.python.org/3/library/unittest.mock.html", snippet: "Pozwala zastępować części systemu w testach." });
  expect(main[1]?.url).toBe("https://example.org/artykul?a=1&b=2");
  expect(main[1]?.title).toBe("Artykuł o testach");
  expect(main.some((row) => row.url.includes("reklama"))).toBe(false);
  expect(new Set(main.map((row) => row.url)).size).toBe(main.length);
  expect(parseResults(fixture("lite.html"), PROVIDER, 160)).toEqual([{ title: "Wynik lite", url: "https://example.org/lite", snippet: "Fragment w układzie lite." }]);
  const loose = parseResults(fixture("changed-layout.html"), PROVIDER, 10);
  expect(loose.map((row) => row.url)).toEqual(["https://example.org/pierwszy", "https://example.net/drugi"]);
  expect(loose[0]?.snippet).toBe("Opis pier…");
  expect(parseResults(fixture("unrecognized.html"), PROVIDER, 160)).toEqual([]);
});

test("adres wyniku traci przekierowanie dostawcy, parametry śledzące i fragment", () => {
  expect(resolveTarget("//duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.org%2Fa%3Futm_source%3Dx%26id%3D2%23f&rut=1", PROVIDER)).toBe("https://example.org/a?id=2");
  expect(resolveTarget("//duckduckgo.com/y.js?uddg=https%3A%2F%2Fexample.org%2F", PROVIDER)).toBe("");
  expect(resolveTarget("//duckduckgo.com/l/?uddg=nie-adres", PROVIDER)).toBe("");
  expect(resolveTarget("/relatywny", PROVIDER)).toBe("");
  expect(resolveTarget("mailto:a@example.org", PROVIDER)).toBe("");
  expect(resolveTarget("http://[zly", PROVIDER)).toBe("");
});

test("adres żądania zawiera zapytanie, region języka i okres", () => {
  const settings = readWebSettings({});
  expect(requestAddress("site:example.org test", "", "", settings)).toBe(PROVIDER + "?q=site%3Aexample.org+test");
  expect(new URL(requestAddress("x", "pl", "week", settings)).searchParams.get("kl")).toBe("pl-pl");
  expect(new URL(requestAddress("x", "en-GB", "week", settings)).searchParams.get("kl")).toBe("uk-en");
  expect(new URL(requestAddress("x", "xx", "week", settings)).searchParams.get("df")).toBe("w");
  expect(requestAddress("x", "", "", readWebSettings({ DANACO_TOOLS_WEB_SEARCH_URL: "https://szukaj.example/?a=1" }))).toBe("https://szukaj.example/?a=1&q=x");
});

test("scalanie wyników przeplata zapytania, usuwa powtórzone adresy i pilnuje limitu", () => {
  const row = (url: string) => ({ title: url, url, snippet: "" });
  expect(mergeRows([[row("a"), row("b"), row("c")], [row("b"), row("d")]], 3).map((item) => item.url)).toEqual(["a", "b", "d"]);
  expect(mergeRows([], 5)).toEqual([]);
  expect(resultsText([], [])).toBe("Brak wyników.");
});

test("SearchWeb zwraca dwa wiersze na wynik z adresem bez parametrów śledzących", async () => {
  const outcome = await call(harness(), "SearchWeb", { query: "testy jednostkowe" });
  const lines = outcome.text.split("\n");
  expect(lines[0]).toMatch(/^@ etag=[0-9a-f]{12}$/);
  expect(lines[1]).toBe("1. Wynik testy jednostkowe — " + server.pages + "/article?id=jednostkowe");
  expect(lines[2]?.length).toBeLessThanOrEqual(163);
  expect(lines[2]?.endsWith("…")).toBe(true);
  expect(lines[3]).toBe("2. Podręcznik programu — " + server.pages + "/long-doc");
  expect(lines.length).toBe(7);
  expect(outcome.data["count"]).toBe(3);
  expect(providerQueries()[0]?.get("q")).toBe("testy jednostkowe");
});

test("SearchWeb przekazuje dostawcy operatory domen, język i okres", async () => {
  const created = harness();
  await call(created, "SearchWeb", { query: "dokumentacja", site: "https://Example.org/sciezka", exclude_sites: ["spam.example"], lang: "pl", since: "month", limit: 1 });
  const sent = providerQueries()[0];
  expect(sent?.get("q")).toBe("site:example.org -site:spam.example dokumentacja");
  expect(sent?.get("kl")).toBe("pl-pl");
  expect(sent?.get("df")).toBe("m");
  expect(server.hits[0]?.[2]["accept-language"]).toBe("pl");
  expect((await call(created, "SearchWeb", { query: "x", site: "nie domena" })).text).toContain("Pole site musi zawierać nazwę domeny");
  expect((await call(created, "SearchWeb", { query: "x", exclude_sites: ["zła domena"] })).text).toContain("Pole exclude_sites musi zawierać nazwę domeny");
  expect((await call(created, "SearchWeb", { query: "x", lang: "polski" })).text).toContain("Pole lang musi być kodem języka");
  expect((await call(created, "SearchWeb", {})).text).toContain("Wymagane jest pole query albo queries.");
  expect((await call(created, "SearchWeb", { query: "x", limit: 99 })).isError).toBe(true);
});

test("SearchWeb scala kilka zapytań i pobiera treść pierwszych wyników", async () => {
  const created = harness({ DANACO_TOOLS_CORE_RESULT_LIMIT: "1500" });
  const outcome = await call(created, "SearchWeb", { queries: ["zebra", "instalacja pakietu"], fetch_top: 4, limit: 4 });
  const text = outcome.text;
  expect(text).toContain("1. Wynik zebra — " + server.pages + "/article?id=zebra\n## Sekcja A\n\nTreść sekcji A zawiera słowo kluczowe zebra");
  expect(text).toContain("2. Wynik instalacja pakietu — " + server.pages + "/article?id=pakietu");
  expect(text).toMatch(/3\. Podręcznik programu — .*\/long-doc\n## Instalacja/);
  expect(text).toMatch(/pełna treść: .*native\/web\/pages\/work-\d+-3\.md\]/);
  expect(text).toContain("4. Strona z błędem — " + server.pages + "/status/500\n   Ten adres zwraca błąd.\n   (ERR network: HTTP 500");
  expect(outcome.data["count"]).toBe(4);
  expect(providerQueries().map((params) => params.get("q"))).toEqual(expect.arrayContaining(["zebra", "instalacja pakietu"]));
  expect((await call(created, "SearchWeb", { queries: ["a", "b", "c", "d", "e", "f"] })).isError).toBe(true);
  expect((await call(harness({ DANACO_TOOLS_WEB_SEARCH_QUERIES_MAX: "1" }), "SearchWeb", { query: "a", queries: ["b"] })).text).toContain("ERR limit: Zbyt wiele zapytań (2); najwyżej 1.");
});

test("SearchWeb zwraca powtórzone zapytanie z pamięci podręcznej sesji do upływu terminu", async () => {
  const clock = new ManualClock();
  const created = harness({ DANACO_TOOLS_WEB_SEARCH_CACHE_TTL_S: "60" }, { clock });
  const first = await call(created, "SearchWeb", { query: "pamięć" });
  const second = await call(created, "SearchWeb", { query: "pamięć" });
  expect(second.text).toBe(first.text);
  expect(second.data["cached"]).toBe(1);
  expect(providerQueries().length).toBe(1);
  expect(readdirSync(join(created.sessionDir, "native", "web", "search")).length).toBe(1);
  await call(created, "SearchWeb", { query: "pamięć", cache: "bypass" });
  expect(providerQueries().length).toBe(2);
  clock.advance(61_000);
  expect((await call(created, "SearchWeb", { query: "pamięć" })).data["cached"]).toBe(0);
  const unchanged = await call(created, "SearchWeb", { query: "pamięć", unchanged_since: String(first.data["etag"]) });
  expect(unchanged.text).toBe("= " + String(first.data["etag"]));
});

test("SearchWeb rozróżnia brak wyników, nieznany układ i odmowę dostawcy", async () => {
  const created = harness();
  expect((await call(created, "SearchWeb", { query: "pusto" })).text.split("\n")[1]).toBe("Brak wyników.");
  expect((await call(created, "SearchWeb", { query: "awaria" })).text).toContain("ERR network: W odpowiedzi dostawcy nie rozpoznano wyników.");
  const partial = await call(created, "SearchWeb", { queries: ["awaria", "zebra"] });
  expect(partial.isError).toBe(false);
  expect(partial.text).toContain("awaria: ERR network");
  expect(partial.text).toContain("1. Wynik zebra");
  const refused = harness({ DANACO_TOOLS_WEB_SEARCH_URL: server.base + "/search-status/202" });
  expect((await call(refused, "SearchWeb", { query: "x" })).text).toContain("ERR limit: Dostawca wyszukiwania odmówił obsługi żądania (HTTP 202).");
  const limited = harness({ DANACO_TOOLS_WEB_SEARCH_URL: server.base + "/search-status/429" });
  expect((await call(limited, "SearchWeb", { query: "x" })).text).toContain("ERR limit: HTTP 429");
  const blocked = harness({ DANACO_TOOLS_WEB_LOCAL_ALLOWED: "0" });
  expect((await call(blocked, "SearchWeb", { query: "x" })).text).toContain("ERR ssrf_blocked");
});

test("SearchWeb respektuje wyłączenie przez Operatora i bramkę uprawnień", async () => {
  expect((await call(harness({ DANACO_TOOLS_WEB_SEARCH_ENABLED: "0" }), "SearchWeb", { query: "x" })).text).toContain("ERR disabled: Wyszukiwanie w sieci jest wyłączone przez Operatora.");
  const denied = harness({}, { overrides: { permission: async () => ({ behavior: "deny" }) } });
  expect((await call(denied, "SearchWeb", { query: "x" })).text).toContain("ERR permission: Brak zgody dla SearchWeb: żądanie sieciowe zostało odrzucone.");
  expect(server.hits.length).toBe(0);
});
