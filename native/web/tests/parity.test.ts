// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterAll, afterEach, beforeAll, expect, test } from "bun:test";
import type { TestHarness } from "../../core/testing.ts";
import { tokenize } from "../html.ts";
import { related } from "../rank.ts";
import { classify, decodeBody } from "../render.ts";
import { jsonSelect } from "../select.ts";
import { TestServer, call, webHarness } from "./helpers.ts";

const server = new TestServer();
const harnesses: TestHarness[] = [];

function harness(env: Record<string, string> = {}): TestHarness {
  const created = webHarness({ DANACO_TOOLS_WEB_SEARCH_URL: server.base + "/find", ...env });
  harnesses.push(created);
  return created;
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

test("Fetch z verbosity zmienia zakres wyniku: sama treść, wiersz etag albo wiersz danych odpowiedzi", async () => {
  const created = harness();
  const quiet = await call(created, "Fetch", { url: server.base + "/article", verbosity: "quiet" });
  expect(quiet.text.startsWith("# Główny tytuł")).toBe(true);
  expect(quiet.text).not.toContain("@ etag=");
  const normal = await call(created, "Fetch", { url: server.base + "/article" });
  expect(normal.text).toBe("@ etag=" + String(normal.data["etag"]) + "\n" + quiet.text);
  const verbose = await call(created, "Fetch", { url: server.base + "/redirect", verbosity: "verbose" });
  expect(verbose.text.split("\n")[1]).toMatch(new RegExp("^HTTP 200 · text/html · utf-8 · \\d+ B · cache miss · \\d+ ms · → " + server.base + "/article$"));
  expect((await call(created, "Fetch", { url: server.base + "/article", verbosity: "głośno" })).isError).toBe(true);
  const outline = await call(harness({ DANACO_TOOLS_CORE_RESULT_LIMIT: "1000" }), "Fetch", { url: server.base + "/long-doc", verbosity: "quiet" });
  expect(outline.text.split("\n").at(-1)).toMatch(/^pełna treść: \/.*\/native\/web\/pages\/work-\d+\.md$/);
});

test("Fetch z format=json i fields zwraca dane strukturalne, a nieznane pole jest błędem z wykazem pól", async () => {
  const created = harness();
  const whole = JSON.parse((await call(created, "Fetch", { url: server.base + "/article", format: "json" })).text) as Record<string, unknown>;
  expect(whole["http_status"]).toBe(200);
  expect(whole["title"]).toBe("Tytuł strony");
  expect(String(whole["text"])).toContain("# Główny tytuł");
  expect("preview" in whole).toBe(false);
  const picked = await call(created, "Fetch", { url: server.base + "/article", fields: ["http_status", "cache"] });
  expect(picked.text).toBe('{"http_status":200,"cache":"hit"}');
  const wrong = await call(created, "Fetch", { url: server.base + "/article", fields: ["brak"] });
  expect(wrong.text).toContain("ERR invalid_argument: Pole fields zawiera nieznane nazwy: brak. Dostępne: http_status, content_type");
  const batch = JSON.parse((await call(created, "Fetch", { urls: [server.base + "/article", server.base + "/json"], fields: ["count"] })).text) as Record<string, unknown>;
  expect(batch).toEqual({ count: 2 });
});

test("Fetch niesie dane podglądu Operatora i obsługuje unchanged_since oraz verbosity we wsadzie", async () => {
  const created = harness();
  const single = await call(created, "Fetch", { url: server.base + "/article" });
  expect(single.data["preview"]).toMatchObject({ kind: "web", tool: "Fetch", state: "ok", target: server.base + "/article", status: 200 });
  expect(String((single.data["preview"] as Record<string, unknown>)["summary"])).toMatch(/^HTTP 200 · text\/html · \d+ B$/);
  const urls = [server.base + "/article", server.base + "/status/404"];
  const batch = await call(created, "Fetch", { urls });
  expect((batch.data["preview"] as Record<string, unknown>)["summary"]).toBe("pobrano 1 z 2 adresów");
  const unchanged = await call(created, "Fetch", { urls, unchanged_since: String(batch.data["etag"]) });
  expect(unchanged.text).toBe("= " + String(batch.data["etag"]));
  const verbose = await call(created, "Fetch", { urls, verbosity: "verbose" });
  expect(verbose.text.split("\n")[1]).toMatch(/^=== .*\/article · HTTP 200 · text\/html · utf-8 · \d+ B · cache hit · 0 ms$/);
  expect(verbose.data["etag"]).toBe(batch.data["etag"]);
  const quiet = await call(created, "Fetch", { urls, verbosity: "quiet" });
  expect(quiet.text.startsWith("=== ")).toBe(true);
});

test("SearchWeb stronicuje wyniki polem cursor bez ponownego żądania do dostawcy", async () => {
  const created = harness();
  const first = await call(created, "SearchWeb", { query: "strony", limit: 2 });
  const lines = first.text.split("\n");
  expect(lines.at(-1)).toBe("+1: cursor=2");
  expect(first.data["next_cursor"]).toBe("2");
  const second = await call(created, "SearchWeb", { query: "strony", limit: 2, cursor: "2" });
  expect(second.text.split("\n")[1]).toBe("3. Strona z błędem — " + server.pages + "/status/500");
  expect(second.text).not.toContain("cursor=");
  expect(second.data["next_cursor"]).toBeUndefined();
  expect(server.hits.filter((hit) => hit[1].startsWith("/find")).length).toBe(1);
  expect((await call(created, "SearchWeb", { query: "strony", cursor: "9" })).text).toContain("ERR invalid_argument: Pole cursor wykracza poza wyniki (3).");
  expect((await call(created, "SearchWeb", { query: "strony", cursor: "x" })).isError).toBe(true);
});

test("SearchWeb z verbosity, format i fields zmienia postać wyniku i niesie dane podglądu", async () => {
  const created = harness();
  const quiet = await call(created, "SearchWeb", { query: "zebra", verbosity: "quiet" });
  expect(quiet.text.split("\n")).toEqual(["1. Wynik zebra — " + server.pages + "/article?id=zebra", "2. Podręcznik programu — " + server.pages + "/long-doc", "3. Strona z błędem — " + server.pages + "/status/500"]);
  const verbose = await call(created, "SearchWeb", { query: "zebra", verbosity: "verbose" });
  expect(verbose.text.split("\n")[1]).toBe("dostawca: 127.0.0.1 · z pamięci podręcznej: 1/1");
  const picked = await call(created, "SearchWeb", { query: "zebra", fields: ["count", "cached"] });
  expect(picked.text).toBe('{"count":3,"cached":1}');
  expect(picked.data["preview"]).toMatchObject({ kind: "web", tool: "SearchWeb", state: "ok", target: "zebra", summary: "wyniki: 3 · 127.0.0.1" });
  const whole = JSON.parse((await call(created, "SearchWeb", { query: "zebra", format: "json" })).text) as Record<string, unknown>;
  expect((whole["results"] as unknown[]).length).toBe(3);
});

test("SearchWeb z fetch_top wstawia początek strony, gdy żaden akapit nie pasuje do zapytania", async () => {
  const outcome = await call(harness(), "SearchWeb", { query: "kwantowy", fetch_top: 1, limit: 1 });
  expect(outcome.text.split("\n").slice(1, 3)).toEqual(["1. Wynik kwantowy — " + server.pages + "/article?id=kwantowy", "Pierwszy akapit z odnośnikiem i **pogrubieniem** oraz *kursywą*, dość długi, aby spełnić próg treści głównej."]);
});

test("ranking rozpoznaje derywacje o dłuższej końcówce przy długim wspólnym początku", () => {
  expect(related("install", "installation")).toBe(true);
  expect(related("configure", "configuration")).toBe(true);
  expect(related("community", "communication")).toBe(false);
  expect(related("test", "testament")).toBe(false);
});

test("tokenizer znajduje koniec treści surowej bez rozróżniania wielkości liter i bez przesunięcia po znakach o zmiennej długości", () => {
  const events: string[] = [];
  tokenize('<p>İİİ</p><SCRIPT>var a = "<p>nie</p>";</Script><p>po</p><style>p { color: red }</STYLE><b>koniec</b>', {
    start: (tag) => events.push("<" + tag),
    end: (tag) => events.push("/" + tag),
    text: (data) => events.push(data),
  });
  expect(events).toEqual(["<p", "İİİ", "/p", "<script", 'var a = "<p>nie</p>";', "/script", "<p", "po", "/p", "<style", "p { color: red }", "/style", "<b", "koniec", "/b"]);
});

test("rozbite funkcje wyboru treści zachowują wyniki: rodzaj treści, kodowanie i ścieżka JSON", () => {
  const bytes = (text: string): Uint8Array => new TextEncoder().encode(text);
  expect(["text/html; charset=utf-8", "application/problem+json", "application/atom+xml", "image/svg+xml", "application/yaml", "application/pdf"].map((type) => classify(type, bytes(""), 64))).toEqual(["html", "json", "xml", "binary", "text", "binary"]);
  expect([classify("", bytes("  <!DOCTYPE html><p>"), 64), classify("", new Uint8Array([1, 0, 2]), 64), classify("", bytes("zwykły tekst"), 64)]).toEqual(["html", "binary", "text"]);
  expect(decodeBody(new Uint8Array([0xef, 0xbb, 0xbf, 0x61]), "text/plain; charset=iso-8859-2", "", 64)[1]).toBe("utf-8");
  expect(decodeBody(new Uint8Array([0x7a, 0xb3, 0x6f]), "text/plain; charset=iso-8859-2", "", 64)).toEqual(["zło", "iso-8859-2"]);
  expect(decodeBody(new Uint8Array([0x7a, 0xb3, 0x6f]), "text/plain", "", 64)).toEqual(["zło", "windows-1250"]);
  const data = { items: [{ id: 1, tags: ["a", "b"] }, { id: 2, tags: [] }], "klucz.z.kropką": { x: 5 } };
  expect(jsonSelect(data, "items[*].id")).toEqual([1, 2]);
  expect(jsonSelect(data, "items[-1].id")).toBe(2);
  expect(jsonSelect(data, '["klucz.z.kropką"].x')).toBe(5);
  expect(jsonSelect(data, "items[0].tags[*]")).toEqual(["a", "b"]);
  expect(jsonSelect(data, "$.items[*].tags[0]")).toEqual(["a"]);
});
