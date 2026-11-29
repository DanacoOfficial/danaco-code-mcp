// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { afterAll, afterEach, beforeAll, expect, test } from "bun:test";
import { existsSync, mkdirSync, readFileSync, readdirSync, rmSync } from "node:fs";
import { join } from "node:path";
import { temporarySession } from "../../core/testing.ts";
import type { TestHarness } from "../../core/testing.ts";
import { TestServer, call, webHarness } from "./helpers.ts";

const server = new TestServer();
const harnesses: TestHarness[] = [];

/**
 * Limit wyniku wsadu trzech adresów: udział adresu mieści `room` znaków poza dopiskiem ze ścieżką bezwzględną pliku sesji.
 * Stały limit zależał wynik testu od długości `$TMPDIR`: przy ok. 200 znakach sam dopisek przekraczał udział adresu.
 */
function batchLimit(created: TestHarness, room: number): number {
  return 3 * (created.sessionDir.length + room);
}

/** Wykonawca testu sprzątany po teście; każdy test ma własny katalog sesji i własną pamięć podręczną. */
function harness(env: Record<string, string> = {}, options: Parameters<typeof webHarness>[2] = {}): TestHarness {
  const created = webHarness(env, {}, options);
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

test("Fetch zwraca treść główną jako markdown bez nawigacji i stopki", async () => {
  const outcome = await call(harness(), "Fetch", { url: server.base + "/article" });
  expect(outcome.isError).toBe(false);
  expect(outcome.text).toMatch(/^@ etag=[0-9a-f]{12}\n# Główny tytuł/);
  expect(outcome.text).toContain("[odnośnikiem](" + server.base + "/podstrona#czesc)");
  expect(outcome.text).toContain("| Nazwa | Wartość |");
  expect(outcome.text).not.toContain("Stopka firmy");
  expect(outcome.text).not.toContain("O nas");
  expect(outcome.data["http_status"]).toBe(200);
  expect(outcome.data["cache"]).toBe("miss");
});

test("Fetch z main_only=false, links=list i images=drop zmienia zakres i zapis treści", async () => {
  const outcome = await call(harness(), "Fetch", { url: server.base + "/article", main_only: false, links: "list", images: "drop" });
  expect(outcome.text).toContain("Stopka firmy");
  expect(outcome.text).toContain("[1] " + server.base + "/");
  expect(outcome.text).not.toContain("Rysunek");
});

test("Fetch wybiera treść dominującą strony bez znaczników semantycznych", async () => {
  const outcome = await call(harness(), "Fetch", { url: server.base + "/nomain", result_format: "text" });
  expect(outcome.text).toContain("Pierwszy długi akapit artykułu.");
  expect(outcome.text).not.toContain("Menu A");
  expect(outcome.text).not.toContain("Reklama boczna");
});

test("Fetch zwraca zarys z rozmiarami sekcji i plik pełnej treści, gdy strona przekracza limit", async () => {
  const created = harness({ DANACO_TOOLS_CORE_RESULT_LIMIT: "1000" });
  const outcome = await call(created, "Fetch", { url: server.base + "/long-doc" });
  expect(outcome.text.length).toBeLessThanOrEqual(1000);
  expect(outcome.text).toContain("tytuł: Podręcznik");
  expect(outcome.text).toMatch(/ {2}Instalacja \d+\n {2}Konfiguracja \d+\n {4}Zmienne \d+/);
  expect(outcome.data["outlined"]).toBe(true);
  const path = String(outcome.data["full_path"]);
  expect(path.startsWith(join(created.sessionDir, "native", "web", "pages"))).toBe(true);
  expect(outcome.text).toContain("pełna treść: " + path);
  const full = readFileSync(path, "utf-8");
  expect(full).toContain("## Licencja");
  expect(full).not.toContain("Akceptuję ciasteczka");
  expect(full).not.toContain("Powiązane artykuły");
});

test("Fetch czyta kolejną sekcję tej samej strony z pamięci podręcznej sesji bez sieci", async () => {
  const created = harness({ DANACO_TOOLS_CORE_RESULT_LIMIT: "1000" });
  await call(created, "Fetch", { url: server.base + "/long-doc" });
  const section = await call(created, "Fetch", { url: server.base + "/long-doc", section: "zmienne" });
  expect(section.text).toContain("### Zmienne\n\nZmienna FOO_PORT ustawia port nasłuchu, domyślnie 8080.");
  expect(section.data["cache"]).toBe("hit");
  expect(server.hits.filter((hit) => hit[1] === "/long-doc").length).toBe(1);
  expect(existsSync(join(created.sessionDir, "native", "web", "cache"))).toBe(true);
});

test("Fetch z query zwraca najtrafniejsze akapity z nagłówkami sekcji i przypisami", async () => {
  const outcome = await call(harness({ DANACO_TOOLS_CORE_RESULT_LIMIT: "1000" }), "Fetch", { url: server.base + "/long-doc", query: "port nasłuchu", query_limit: 1 });
  expect(outcome.text).toContain("### Zmienne\n\nZmienna FOO_PORT");
  expect(outcome.text).not.toContain("Licencja");
  expect(outcome.data["matches"]).toBe(1);
  const linked = await call(harness(), "Fetch", { url: server.base + "/long-doc", query: "polecenie instalacji skrypt", query_limit: 1 });
  expect(linked.text).toContain("pobierz pakiet[1] i uruchom skrypt z tej samej strony[1].");
  expect(linked.text).toContain("[1] " + server.base + "/pobierz");
  const none = await call(harness(), "Fetch", { url: server.base + "/long-doc", query: "kwantowy teleskop" });
  expect(none.text.split("\n")[1]).toBe("0");
});

test("Fetch z outline_first steruje zarysem, a offset zwraca dalszy ciąg treści", async () => {
  const created = harness({ DANACO_TOOLS_CORE_RESULT_LIMIT: "1000" });
  const forced = await call(created, "Fetch", { url: server.base + "/article", outline_first: true });
  expect(forced.text).toContain("sekcje (zn.):\nGłówny tytuł");
  const full = await call(created, "Fetch", { url: server.base + "/long-doc", outline_first: false });
  expect(full.text).toContain("[pominięto ");
  expect(full.event?.resultPath.startsWith(created.sessionDir)).toBe(true);
  const rest = await call(created, "Fetch", { url: server.base + "/long-doc", offset: 1500, max_chars: 5000 });
  expect(rest.text).toContain("## Licencja");
  expect(rest.text).not.toContain("# Podręcznik");
  const beyond = await call(created, "Fetch", { url: server.base + "/long-doc", offset: 999999 });
  expect(beyond.text).toContain("ERR invalid_argument: Pole offset wykracza poza wynik");
});

test("Fetch pobiera wiele adresów jednym wywołaniem z podziałem limitu i błędem przy adresie", async () => {
  const created = harness({ DANACO_TOOLS_CORE_RESULT_LIMIT: "1000" });
  const outcome = await call(created, "Fetch", { url: server.base + "/article", urls: [server.base + "/long-doc", server.base + "/status/404", server.base + "/article"], outline_first: false, max_chars: batchLimit(created, 150) });
  const parts = outcome.text.split("\n=== ");
  expect(parts.length).toBe(4);
  expect(parts[1]).toStartWith(server.base + "/article\n# Główny tytuł");
  expect(parts[2]).toMatch(/\[\+\d+ zn\.; pełna treść: .*work-\d+-2\.md\]/);
  expect(parts[3]).toContain("ERR not_found: HTTP 404");
  expect(outcome.isError).toBe(false);
  expect(outcome.data["count"]).toBe(3);
  const pages = readdirSync(join(created.sessionDir, "native", "web", "pages"));
  expect(pages.length).toBe(2);
  const failed = await call(created, "Fetch", { urls: [server.base + "/status/404", server.base + "/status/500"] });
  expect(failed.isError).toBe(true);
});

test("Fetch we wsadzie mieści dopisek ze ścieżką pełnej treści w udziale adresu także przy długim katalogu sesji", async () => {
  const parent = temporarySession("danaco-native-web-long-");
  const long = join(parent, "k".repeat(200));
  mkdirSync(long);
  const saved = process.env["TMPDIR"];
  process.env["TMPDIR"] = long;
  let created: TestHarness;
  try {
    created = harness();
  } finally {
    if (saved === undefined) delete process.env["TMPDIR"];
    else process.env["TMPDIR"] = saved;
  }
  try {
    const outcome = await call(created, "Fetch", { urls: [server.base + "/article", server.base + "/long-doc", server.base + "/status/404"], outline_first: false, max_chars: batchLimit(created, 150) });
    const parts = outcome.text.split("\n=== ");
    expect(parts.length).toBe(4);
    expect(parts[2]).toContain("pełna treść: " + created.sessionDir);
    expect(parts[3]).toContain("ERR not_found: HTTP 404");
    expect(outcome.text).not.toContain("pełny wynik:");
  } finally {
    await created.executor.shutdown();
    created.cleanup();
    harnesses.splice(harnesses.indexOf(created), 1);
    rmSync(parent, { recursive: true, force: true });
  }
});

test("Fetch we wsadzie stosuje wspólne query i zgłasza postęp", async () => {
  const outcome = await call(harness(), "Fetch", { urls: [server.base + "/article", server.base + "/long-doc"], query: "zebra licencja", query_limit: 1 });
  expect(outcome.text).toContain("słowo kluczowe zebra");
  expect(outcome.text).toContain("## Licencja");
  expect(outcome.text).not.toContain("Instalacja wymaga");
  expect(harnesses[0]?.executor.work(outcome.event!.id)?.note).toBe("pobrano 2/2 adresów");
  const big = await call(harness({ DANACO_TOOLS_WEB_PROGRESS_MIN_BYTES: "100000" }), "Fetch", { url: server.base + "/big.txt", max_chars: 50 });
  expect(harnesses[1]?.executor.work(big.event!.id)?.note).toMatch(/^pobieranie 127\.0\.0\.1 · \d\.\d MB z 2\.0 MB$/);
});

test("Fetch odrzuca brak adresu, nadmiar adresów i niepoprawne pola", async () => {
  const created = harness({ DANACO_TOOLS_WEB_FETCH_BATCH_MAX: "2" });
  expect((await call(created, "Fetch", {})).text).toContain("ERR invalid_argument: Wymagane jest pole url albo urls.");
  expect((await call(created, "Fetch", { urls: ["a.example", "b.example", "c.example"] })).text).toContain("ERR limit: Zbyt wiele adresów (3); najwyżej 2.");
  expect((await call(created, "Fetch", { url: server.base + "/article", method: "HEAD", result_format: "markdown" })).text).toContain("Metoda HEAD nie zwraca treści.");
  expect((await call(created, "Fetch", { url: server.base + "/article", table: 1 })).text).toContain("Pole table wymaga result_format=tables.");
  expect((await call(created, "Fetch", { url: "ftp://example.org/x" })).text).toContain("Dozwolone są wyłącznie adresy http i https.");
  expect((await call(created, "Fetch", { url: server.base + "/article", headers: { Cookie: "a=b" } })).text).toContain("Nagłówek Cookie jest niedozwolony.");
  expect((await call(created, "Fetch", { url: server.base + "/article", wait_s: 5 })).isError).toBe(true);
});

test("Fetch zwraca nagłówki, metadane, odnośniki, nagłówki treści i treść surową", async () => {
  const created = harness();
  const head = await call(created, "Fetch", { url: server.base + "/cookie", method: "HEAD" });
  expect(head.text).toContain("HTTP/1.1 200 OK");
  expect(head.text).toContain("set-cookie: session=[ZAMASKOWANO: ciasteczko]");
  const meta = await call(created, "Fetch", { url: server.base + "/article", result_format: "meta" });
  expect(meta.text).toContain("title: Tytuł strony");
  expect(meta.text).toContain("canonical: " + server.base + "/kanon");
  expect(meta.text).toContain("alternate_1: Kanał " + server.base + "/rss.xml");
  const links = await call(created, "Fetch", { url: server.base + "/article", result_format: "links", links_filter: "podstrona", same_host: true });
  expect(links.text.split("\n")[1]).toBe("odnośnikiem\t" + server.base + "/podstrona#czesc");
  const headings = await call(created, "Fetch", { url: server.base + "/article", result_format: "headings" });
  expect(headings.text).toContain("1\tGłówny tytuł\n2\tSekcja A");
  const raw = await call(created, "Fetch", { url: server.base + "/article", result_format: "raw" });
  expect(raw.text).toContain("<main><h1>Główny tytuł</h1>");
  const binaryMeta = await call(created, "Fetch", { url: server.base + "/png", result_format: "meta" });
  expect(binaryMeta.text).toContain("content_type: image/png");
  const binary = await call(created, "Fetch", { url: server.base + "/png" });
  expect(binary.text).toContain("ERR binary: Typ treści image/png nie jest tekstem.");
});

test("Fetch zwraca tabele jako markdown i wybiera jedną numerem", async () => {
  const created = harness();
  const all = await call(created, "Fetch", { url: server.base + "/tables.html", result_format: "tables" });
  expect(all.text).toContain("## Tabela 1 — Cennik");
  expect(all.text).toContain("| Plan | Cena | Okres |");
  expect(all.text).toContain("a\\|b");
  expect(all.text).toContain("| Połączone | Połączone |");
  const second = await call(created, "Fetch", { url: server.base + "/tables.html", result_format: "tables", table: 2 });
  expect(second.text).toContain("## Tabela 2");
  expect(second.text).toContain("| kol. 1 | kol. 2 |");
  expect(second.text).not.toContain("Plan");
  const found = await call(created, "Fetch", { url: server.base + "/tables.html", result_format: "tables", find: "Mały" });
  expect(found.data["matches"]).toBe(1);
  const missing = await call(created, "Fetch", { url: server.base + "/tables.html", result_format: "tables", table: 9 });
  expect(missing.text).toContain("ERR not_found: Brak tabeli 9; liczba tabel strony: 2.");
  const none = await call(created, "Fetch", { url: server.base + "/no-tables.html", result_format: "tables" });
  expect(none.text.split("\n")[1]).toBe("0");
});

test("Fetch obsługuje JSON: wycinek json_path, find i błędy ścieżki", async () => {
  const created = harness();
  const names = await call(created, "Fetch", { url: server.base + "/json", json_path: "items[*].name" });
  expect(JSON.parse(names.text.split("\n").slice(1).join("\n"))).toEqual(["a", "b"]);
  expect((await call(created, "Fetch", { url: server.base + "/json", section: "items" })).text).toContain("Pole section działa dla odpowiedzi HTML i markdown; fragment odpowiedzi JSON wybiera pole json_path.");
  const one = await call(created, "Fetch", { url: server.base + "/json", json_path: "$.items[1].id" });
  expect(one.text.split("\n")[1]).toBe("2");
  const found = await call(created, "Fetch", { url: server.base + "/json", find: "total" });
  expect(found.text).toContain('"total": 2');
  expect((await call(created, "Fetch", { url: server.base + "/json", json_path: "brak.pola" })).text).toContain("ERR no_match");
  expect((await call(created, "Fetch", { url: server.base + "/json", json_path: "items[" })).text).toContain("niepoprawne na pozycji");
  expect((await call(created, "Fetch", { url: server.base + "/json", result_format: "links" })).text).toContain("wymaga odpowiedzi HTML");
  expect((await call(created, "Fetch", { url: server.base + "/article", json_path: "a" })).text).toContain("Pole json_path działa tylko dla odpowiedzi JSON.");
  expect((await call(created, "Fetch", { url: server.base + "/json", result_format: "meta" })).text).toContain("content_type: application/json");
  expect((await call(created, "Fetch", { url: server.base + "/json", result_format: "raw" })).text).toContain('{"items":[{"id":1');
});

test("Fetch czyta dokument markdown i tekst: sekcje, find, query i odnośniki", async () => {
  const created = harness();
  const section = await call(created, "Fetch", { url: server.base + "/readme.md", section: "Budowanie" });
  expect(section.text).toContain("## Budowanie\n\nUruchom polecenie make");
  expect(section.text).toContain("# to nie jest nagłówek\n\nmake all");
  expect(section.text).not.toContain("## Testy");
  const outline = await call(created, "Fetch", { url: server.base + "/readme.md", outline_first: true });
  expect(outline.text).toContain("Projekt 166\n  Budowanie 84\n  Testy 36");
  const ranked = await call(created, "Fetch", { url: server.base + "/notes.txt", query: "żyrafy" });
  expect(ranked.text.split("\n").slice(1).join("\n")).toBe("Drugi akapit o żyrafach.");
  const found = await call(created, "Fetch", { url: server.base + "/notes.txt", find: "zebr", find_context: 0 });
  expect(found.text.split("\n")[1]).toBe("Pierwszy akapit o zebrach.");
  const plain = await call(created, "Fetch", { url: server.base + "/notes.txt" });
  expect(plain.text).toContain("# komentarz\n\nPierwszy akapit");
  expect((await call(created, "Fetch", { url: server.base + "/notes.txt", section: "komentarz" })).text).toContain("Pole section działa dla odpowiedzi HTML i markdown.");
  expect((await call(created, "Fetch", { url: server.base + "/notes.txt", result_format: "headings" })).text).toContain("wymaga odpowiedzi HTML");
  expect((await call(created, "Fetch", { url: server.base + "/notes.txt", result_format: "tables" })).text).toContain("wymaga odpowiedzi HTML");
  expect((await call(created, "Fetch", { url: server.base + "/notes.txt", result_format: "links" })).text.split("\n")[1]).toBe("0");
  expect((await call(created, "Fetch", { url: server.base + "/notes.txt", result_format: "meta" })).text).toContain("charset: utf-8");
  expect((await call(created, "Fetch", { url: server.base + "/article", result_format: "links", find: "x" })).text).toContain("Pola section, find i query działają");
});

test("Fetch dekoduje kompresję i kodowania oraz ogranicza rozmiar pobrania", async () => {
  const created = harness({ DANACO_TOOLS_WEB_MAX_RESPONSE_BYTES: "4096" });
  expect((await call(created, "Fetch", { url: server.base + "/gzip" })).text).toContain("zażółć gęślą jaźń");
  expect((await call(created, "Fetch", { url: server.base + "/latin2" })).text).toContain("zażółć gęślą jaźń");
  expect((await call(created, "Fetch", { url: server.base + "/latin2", charset: "iso-8859-2" })).data["charset"]).toBe("iso-8859-2");
  const bomb = await call(created, "Fetch", { url: server.base + "/bomb", max_chars: 300 });
  expect(bomb.text).toContain("uwaga: pobrano tylko pierwsze 4096 B treści (limit Operatora)");
  expect(bomb.data["truncated_download"]).toBe(true);
});

test("Fetch korzysta z pamięci podręcznej: trafienie, rewalidacja, tryb only i bypass", async () => {
  const created = harness();
  const first = await call(created, "Fetch", { url: server.base + "/etag" });
  expect(first.data["cache"]).toBe("miss");
  expect((await call(created, "Fetch", { url: server.base + "/etag" })).data["cache"]).toBe("hit");
  expect((await call(created, "Fetch", { url: server.base + "/etag", cache: "revalidate" })).data["cache"]).toBe("revalidated");
  expect(server.hits.at(-1)?.[2]["if-none-match"]).toBe('"v1"');
  expect((await call(created, "Fetch", { url: server.base + "/etag", cache: "only" })).data["cache"]).toBe("hit");
  expect((await call(created, "Fetch", { url: server.base + "/etag", cache: "bypass" })).data["cache"]).toBe("bypass");
  expect((await call(created, "Fetch", { url: server.base + "/article", cache: "only" })).text).toContain("ERR not_found: Adresu nie ma w pamięci podręcznej.");
  await call(created, "Fetch", { url: server.base + "/nostore" });
  expect((await call(created, "Fetch", { url: server.base + "/nostore" })).data["cache"]).toBe("miss");
  const unchanged = await call(created, "Fetch", { url: server.base + "/etag", unchanged_since: String(first.data["etag"]) });
  expect(unchanged.text).toBe("= " + String(first.data["etag"]));
  expect(unchanged.data["unchanged"]).toBe(true);
});

test("Fetch podąża za przekierowaniami i sprawdza każdy cel", async () => {
  const created = harness({ DANACO_TOOLS_WEB_BLOCKED_HOSTS: "169.254.0.0/16, internal.test" });
  const followed = await call(created, "Fetch", { url: server.base + "/redirect" });
  expect(followed.text).toContain("# Główny tytuł");
  expect(followed.data["final_url"]).toBe(server.base + "/article");
  const kept = await call(created, "Fetch", { url: server.base + "/redirect", follow_redirects: false });
  expect(kept.text.split("\n")[1]).toBe("302 /article");
  expect((await call(created, "Fetch", { url: server.base + "/loop" })).text).toContain("ERR loop: Przekroczono limit przekierowań (5).");
  expect((await call(created, "Fetch", { url: server.base + "/to-metadata" })).text).toContain("ERR ssrf_blocked: Adres hosta jest na liście hostów zablokowanych przez Operatora.");
  expect((await call(created, "Fetch", { url: server.base + "/to-internal" })).text).toContain("ERR ssrf_blocked: Host jest na liście hostów zablokowanych przez Operatora.");
});

test("Fetch blokuje adresy lokalne i prywatne także po rozwiązaniu nazwy", async () => {
  const created = harness({ DANACO_TOOLS_WEB_LOCAL_ALLOWED: "0" });
  expect((await call(created, "Fetch", { url: server.base + "/article" })).text).toContain("ERR ssrf_blocked: Adres docelowy jest zablokowany przez politykę sieci (adres pętli zwrotnej). Nie należy szukać obejścia.");
  expect((await call(created, "Fetch", { url: "http://wewnetrzny.test/x" })).text).toContain("(adres prywatny)");
  expect((await call(created, "Fetch", { url: "http://localhost/x" })).text).toContain("ERR ssrf_blocked");
  expect((await call(created, "Fetch", { url: "http://169.254.169.254/latest/meta-data/" })).text).toContain("(adres metadanych chmury)");
  expect((await call(created, "Fetch", { url: "http://[::1]/" })).text).toContain("ERR ssrf_blocked");
  expect((await call(created, "Fetch", { url: "http://nieznany.test/" })).text).toContain("ERR network: Nie udało się rozwiązać nazwy hosta.");
  expect(server.hits.length).toBe(0);
});

test("Fetch stosuje listę hostów dozwolonych Operatora", async () => {
  const created = harness({ DANACO_TOOLS_WEB_ALLOWED_HOSTS: "strony.test" });
  expect((await call(created, "Fetch", { url: server.pages + "/article" })).text).toContain("# Główny tytuł");
  expect((await call(created, "Fetch", { url: server.base + "/article" })).text).toContain("ERR ssrf_blocked: Host jest poza listą hostów dozwolonych przez Operatora.");
});

test("Fetch mapuje statusy HTTP i błędy sieci na kody błędów", async () => {
  const created = harness();
  expect((await call(created, "Fetch", { url: server.base + "/status/403" })).text).toContain("ERR permission: HTTP 403");
  expect((await call(created, "Fetch", { url: server.base + "/status/429" })).text).toContain("ERR limit: HTTP 429");
  expect((await call(created, "Fetch", { url: server.base + "/status/504" })).text).toContain("ERR timeout: HTTP 504");
  expect((await call(created, "Fetch", { url: server.base + "/status/500" })).text).toContain("ERR network: HTTP 500");
  expect((await call(created, "Fetch", { url: server.base + "/status/418" })).text).toContain("ERR invalid_argument: HTTP 418");
  expect((await call(created, "Fetch", { url: server.base + "/status/500", result_format: "headers" })).text).toContain("HTTP/1.1 500");
  expect((await call(created, "Fetch", { url: "http://127.0.0.1:1/x" })).text).toContain("ERR network: Brak połączenia z hostem (ECONNREFUSED).");
});

test("Fetch ponawia żądanie po statusie przejściowym i zgłasza ponowienie notatką", async () => {
  const created = harness();
  const outcome = await call(created, "Fetch", { url: server.base + "/flaky", retries: 1 });
  expect(outcome.text).toContain("po powtórzeniu");
  expect(server.hits.filter((hit) => hit[1] === "/flaky").length).toBe(2);
  expect(created.executor.work(outcome.event!.id)?.note).toContain("ponowienie 2/2 po: 503");
});

test("Fetch przesyła dozwolone nagłówki i pomija pamięć podręczną dla własnych nagłówków", async () => {
  const outcome = await call(harness(), "Fetch", { url: server.base + "/headers", headers: { "Accept-Language": "pl" } });
  const sent = JSON.parse(outcome.text.split("\n").slice(1).join("\n")) as Record<string, string>;
  expect(sent["accept-language"]).toBe("pl");
  expect(sent["user-agent"]).toBe("Danaco Code CLI");
  expect(outcome.data["cache"]).toBe("bypass");
});

test("Fetch kończy pobranie po limicie czasu i po zatrzymaniu zadania", async () => {
  const created = harness();
  const late = await call(created, "Fetch", { url: server.base + "/slow", timeout_s: 1 });
  expect(late.text).toContain("ERR network: Przekroczono czas");
  const receipt = created.executor.submit("Fetch", { url: server.base + "/slow", cache: "bypass" });
  await new Promise((resolve) => setTimeout(resolve, 150));
  created.executor.stop(String(receipt.id));
  const stopped = await created.channel.result(receipt.id);
  expect(stopped.state).toBe("stopped");
  expect(stopped.durationMs).toBeLessThan(1500);
}, 10_000);

test("Fetch pyta bramkę uprawnień przed żądaniem sieciowym", async () => {
  const denied = harness({}, { overrides: { permission: async () => ({ behavior: "deny", reason: "sieć wyłączona" }) } });
  const outcome = await call(denied, "Fetch", { url: server.base + "/article" });
  expect(outcome.text).toContain("ERR permission: Brak zgody dla Fetch: sieć wyłączona.");
  const asked = harness({}, { overrides: { permission: async () => ({ behavior: "ask" }) } });
  expect((await call(asked, "Fetch", { url: server.base + "/article" })).text).toContain("Operator nie zatwierdził żądania sieciowego");
  expect(server.hits.length).toBe(0);
});

test("Fetch zapisuje pliki wyłącznie w katalogu sesji", async () => {
  const created = harness({ DANACO_TOOLS_CORE_RESULT_LIMIT: "1000" });
  const outcome = await call(created, "Fetch", { url: server.base + "/long-doc", outline_first: false });
  expect(outcome.event?.omitted).toBeGreaterThan(0);
  expect(outcome.event?.resultPath).toBe(join(created.sessionDir, "native", "results", outcome.event!.id + ".txt"));
  expect(readFileSync(outcome.event!.resultPath, "utf-8")).toContain("## Licencja");
  expect(readdirSync(join(created.sessionDir, "native")).sort()).toEqual(expect.arrayContaining(["results", "web", "work"]));
});
