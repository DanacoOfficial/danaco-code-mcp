// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import http from "node:http";
import type { IncomingMessage, ServerResponse } from "node:http";
import zlib from "node:zlib";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { createHarness } from "../../core/testing.ts";
import type { HarnessOptions, TestHarness } from "../../core/testing.ts";
import type { ResultEvent } from "../../core/index.ts";
import { webTools } from "../index.ts";
import type { WebDeps } from "../index.ts";

/** Nazwa hosta stron wyników wyszukiwania w testach. */
const PAGES_HOST = "strony.test";

/** Katalog plików wzorcowych testów. */
const FIXTURES = join(import.meta.dir, "fixtures");

/** Strona artykułu z nawigacją, treścią główną, listą, kodem, tabelą i obrazami. */
const ARTICLE = `<!DOCTYPE html><html lang="pl"><head><meta charset="utf-8"><title>Tytuł strony</title>
<meta name="description" content="Opis strony"><meta property="og:site_name" content="Serwis"><link rel="canonical" href="/kanon">
<link rel="alternate" type="application/rss+xml" title="Kanał" href="/rss.xml"><link rel="alternate" type="application/atom+xml" href="/atom.xml">
<script>var hidden = 1;</script><style>p { color: red }</style></head>
<body><header class="site-header"><nav><a href="/">Start</a> <a href="/o-nas">O nas</a></nav></header>
<main><h1>Główny tytuł</h1>
<p>Pierwszy akapit z <a href="/podstrona#czesc">odnośnikiem</a> i <strong>pogrubieniem</strong> oraz <em>kursywą</em>, dość długi, aby spełnić próg treści głównej.</p>
<h2>Sekcja A</h2><p>Treść sekcji A zawiera słowo kluczowe zebra oraz dodatkowy tekst opisowy.</p>
<ul><li>Pierwszy</li><li>Drugi<ul><li>Zagnieżdżony</li></ul></li></ul>
<h2>Sekcja B</h2><p>Treść sekcji B bez szczególnych słów, ale z długim opisem.</p>
<pre><code class="language-python">print("x")
    wcięcie</code></pre>
<table><tr><th>Nazwa</th><th>Wartość</th></tr><tr><td>a</td><td>1</td></tr></table>
<img src="/i.png" alt="Rysunek"><img src="/t.gif" alt="">
<h3>Podsekcja B1</h3><p>Szczegóły podsekcji.</p></main>
<footer>Stopka firmy</footer><script>track()</script></body></html>`;

/** Strona bez znaczników semantycznych: menu, panel boczny, treść i stopka jako div. */
const NO_MAIN = `<html><head><title>Bez main</title></head><body>
<div class="menu"><a href="/a">Menu A</a><a href="/b">Menu B</a><a href="/c">Menu C</a></div>
<div id="wrapper"><div class="sidebar"><a href="/x">Boczny odnośnik</a><p>Reklama boczna</p></div>
<div class="content"><h1>Artykuł</h1>
<p>${"Pierwszy długi akapit artykułu. ".repeat(8)}</p><p>${"Drugi długi akapit artykułu. ".repeat(8)}</p><p>${"Trzeci długi akapit artykułu. ".repeat(8)}</p></div></div>
<div class="footer"><a href="/f">Stopka odnośnik</a></div></body></html>`;

/** Długa strona z sekcjami: treść przekracza domyślny limit znaków wyniku. */
const LONG_DOC = `<html><head><title>Podręcznik</title></head><body><div class="cookie-consent">Akceptuję ciasteczka</div>
<main><h1>Podręcznik</h1><p>${"Wstęp opisuje przeznaczenie programu i jego ograniczenia. ".repeat(6)}</p>
<h2>Instalacja</h2><p>${"Instalacja wymaga systemu Linux oraz pakietu libfoo w wersji 3. ".repeat(8)}</p><p>Polecenie instalacji: <a href="/pobierz">pobierz pakiet</a> i uruchom skrypt z <a href="/pobierz">tej samej strony</a>.</p>
<h2>Konfiguracja</h2><p>${"Plik ustawień leży w katalogu domowym użytkownika. ".repeat(8)}</p>
<h3>Zmienne</h3><p>Zmienna FOO_PORT ustawia port nasłuchu, domyślnie 8080.</p>
<h2>Licencja</h2><p>${"Program jest rozpowszechniany na licencji zamkniętej. ".repeat(5)}</p></main>
<div class="related"><a href="/x">Powiązane artykuły</a></div></body></html>`;

/** Dokument markdown z nagłówkami i blokiem kodu zawierającym wiersz podobny do nagłówka. */
const README_DOC = "# Projekt\n\nOpis projektu w jednym akapicie.\n\n## Budowanie\n\nUruchom polecenie make w katalogu głównym.\n\n```sh\n# to nie jest nagłówek\n\nmake all\n```\n\n## Testy\n\nTesty uruchamia polecenie make test.\n";

/** Zawartość komórki dłuższa niż limit komórki tabeli. */
const LONG_CELL = "x".repeat(300);
/** Treść o rozmiarze limitu pobierania. */
const BIG_BODY = Buffer.alloc(2097152, "0123456789abcdef");

/** Trasa statyczna serwera testowego: status, treść, typ i nagłówki. */
interface Route {
  status?: number;
  body?: Buffer;
  ctype?: string;
  headers?: Record<string, string>;
}

/** Trasy statyczne serwera testowego kluczowane ścieżką. */
const STATIC_ROUTES: Record<string, Route> = {
  "/article": { body: Buffer.from(ARTICLE) },
  "/nomain": { body: Buffer.from(NO_MAIN) },
  "/redirect": { status: 302, headers: { Location: "/article" } },
  "/loop": { status: 302, headers: { Location: "/loop" } },
  "/to-metadata": { status: 302, headers: { Location: "http://169.254.169.254/latest/meta-data/" } },
  "/to-internal": { status: 302, headers: { Location: "http://internal.test/secret" } },
  "/gzip": { body: zlib.gzipSync(Buffer.from("zażółć gęślą jaźń".repeat(3))), ctype: "text/plain; charset=utf-8", headers: { "Content-Encoding": "gzip" } },
  "/bomb": { body: zlib.deflateSync(Buffer.alloc(20_000_000, "0")), ctype: "text/plain", headers: { "Content-Encoding": "deflate" } },
  "/nostore": { body: Buffer.from("<p>bez zapisu</p>"), headers: { "Cache-Control": "no-store" } },
  "/json": { body: Buffer.from(JSON.stringify({ items: [{ id: 1, name: "a" }, { id: 2, name: "b" }], total: 2 })), ctype: "application/json" },
  "/latin2": { body: Buffer.from(new Uint8Array([...Buffer.from('<html><head><meta charset="iso-8859-2"></head><body><p>za'), 0xbf, 0xf3, 0xb3, 0xe6, ...Buffer.from(" g"), 0xea, 0xb6, 0x6c, 0xb1, ...Buffer.from(" ja"), 0xbc, 0xf1, ...Buffer.from("</p></body></html>")])), ctype: "text/html" },
  "/png": { body: Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a, 0, 0]), ctype: "image/png" },
  "/cookie": { body: Buffer.from("<p>x</p>"), headers: { "Set-Cookie": "session=abcdef123456; Path=/" } },
  "/long": { body: Buffer.from(Array.from({ length: 400 }, (_, i) => `<p>Akapit numer ${i} zażółć gęślą jaźń</p>`).join("")) },
  "/tables.html": { body: Buffer.from(readFileSync(join(FIXTURES, "tables.html"), "utf-8").replace("LONG_CELL", LONG_CELL)) },
  "/no-tables.html": { body: readFileSync(join(FIXTURES, "no-tables.html")) },
  "/big.txt": { body: BIG_BODY, ctype: "text/plain" },
  "/long-doc": { body: Buffer.from(LONG_DOC) },
  "/readme.md": { body: Buffer.from(README_DOC), ctype: "text/plain; charset=utf-8" },
  "/notes.txt": { body: Buffer.from("# komentarz\n\nPierwszy akapit o zebrach.\n\nDrugi akapit o żyrafach.\n"), ctype: "text/plain; charset=utf-8" },
};

/** Zarejestrowane żądania: metoda, ścieżka, nagłówki małymi literami. */
type Hit = [string, string, Record<string, string>];

/** Lokalny serwer HTTP z trasami pierwowzoru; `hits` zbiera każde żądanie. */
class TestServer {
  /** Zarejestrowane żądania. */
  readonly hits: Hit[] = [];
  /** Serwer HTTP modułu node:http. */
  readonly server: http.Server;
  /** Adres bazowy serwera po starcie. */
  base = "";
  /** Adres tego samego serwera pod nazwą hosta stron wyników (rozwiązywaną zaślepką nazw). */
  pages = "";
  /** Licznik odpowiedzi niestabilnej trasy. */
  flaky = 0;

  /** Tworzy obiekt z podanymi parametrami. */
  constructor() {
    this.server = http.createServer((req, res) => this.handle(req, res));
  }

  /** Uruchamia nasłuch na wolnym porcie adresu lokalnego. */
  async start(): Promise<string> {
    await new Promise<void>((resolve) => this.server.listen(0, "127.0.0.1", () => resolve()));
    const address = this.server.address();
    this.base = typeof address === "object" && address ? `http://127.0.0.1:${address.port}` : "";
    this.pages = this.base.replace("127.0.0.1", PAGES_HOST);
    return this.base;
  }

  /** Zamyka połączenia i zatrzymuje serwer. */
  async stop(): Promise<void> {
    this.server.closeAllConnections();
    await new Promise<void>((resolve) => this.server.close(() => resolve()));
  }

  /** Wysyła odpowiedź trasy; dla HEAD bez treści. */
  reply(req: IncomingMessage, res: ServerResponse, route: Route): void {
    const body = route.body ?? Buffer.alloc(0);
    res.statusCode = route.status ?? 200;
    res.setHeader("Content-Type", route.ctype ?? "text/html; charset=utf-8");
    res.setHeader("Content-Length", String(body.length));
    res.setHeader("Connection", "close");
    for (const [name, value] of Object.entries(route.headers ?? {})) res.setHeader(name, value);
    res.end(req.method === "HEAD" ? undefined : body);
  }

  /** Strona wyników dostawcy: wynik własny zapytania, dokument wspólny i adres z błędem; `pusto` daje brak wyników. */
  searchPage(query: string): string {
    if (query.includes("pusto")) return '<div class="no-results">No results.</div>';
    if (query.includes("awaria")) return "<p>układ nieznany</p>";
    const slug = encodeURIComponent(query.split(" ").pop() ?? "");
    const item = (href: string, title: string, snippet: string): string => '<div class="result web-result"><h2><a class="result__a" href="' + href + '">' + title + '</a></h2><a class="result__snippet">' + snippet + "</a></div>";
    return [
      item(this.pages + "/article?utm_source=test&amp;id=" + slug + "#czesc", "Wynik " + query, "Fragment wyniku. ".repeat(20)),
      item(this.pages + "/long-doc", "Podręcznik programu", "Opis instalacji i konfiguracji."),
      item(this.pages + "/status/500", "Strona z błędem", "Ten adres zwraca błąd."),
    ].join("\n");
  }

  /** Rejestruje żądanie i wybiera odpowiedź według ścieżki. */
  handle(req: IncomingMessage, res: ServerResponse): void {
    const url = new URL(req.url ?? "/", "http://127.0.0.1");
    const path = url.pathname;
    const headers: Record<string, string> = {};
    for (const [name, value] of Object.entries(req.headers)) headers[name.toLowerCase()] = Array.isArray(value) ? value.join(", ") : (value ?? "");
    this.hits.push([req.method ?? "GET", req.url ?? "/", headers]);
    if (path.startsWith("/status/")) return this.reply(req, res, { status: Number(path.split("/").pop()), body: Buffer.from("blad") });
    if (path.startsWith("/search/")) return this.reply(req, res, { body: readFileSync(join(FIXTURES, path.split("/").pop() ?? "")) });
    if (path.startsWith("/search-status/")) return this.reply(req, res, { status: Number(path.split("/").pop()), body: Buffer.from("odmowa") });
    if (path === "/etag") {
      if (req.headers["if-none-match"] === '"v1"') {
        res.statusCode = 304;
        res.setHeader("ETag", '"v1"');
        res.setHeader("Connection", "close");
        res.end();
        return;
      }
      return this.reply(req, res, { body: Buffer.from("<html><body><p>Treść z ETag, dostatecznie długa dla testu pamięci podręcznej.</p></body></html>"), headers: { ETag: '"v1"' } });
    }
    if (path === "/slow") {
      setTimeout(() => this.reply(req, res, { body: Buffer.from("late") }), 2000);
      return;
    }
    if (path === "/flaky") {
      const count = this.hits.filter((hit) => hit[1].startsWith("/flaky")).length;
      return this.reply(req, res, { status: count === 1 ? 503 : 200, body: Buffer.from("<p>po powtórzeniu</p>"), headers: { "Retry-After": "0" } });
    }
    if (path === "/find") return this.reply(req, res, { body: Buffer.from(this.searchPage(url.searchParams.get("q") ?? "")) });
    if (path === "/headers") return this.reply(req, res, { body: Buffer.from(JSON.stringify(headers)), ctype: "application/json" });
    const route = STATIC_ROUTES[path];
    if (route) return this.reply(req, res, route);
    this.reply(req, res, { status: 404, body: Buffer.from("brak") });
  }
}

/** Zaślepka rozwiązywania nazw: host stron wyników wskazuje serwer testu, pozostałe nazwy nie istnieją. */
const testResolver = async (host: string): Promise<string[]> => (host === PAGES_HOST ? ["127.0.0.1"] : host === "wewnetrzny.test" ? ["10.0.0.5"] : []);

/** Wynik wywołania w testach: tekst doręczony agentowi, znacznik błędu i dane strukturalne. */
interface CallOutcome {
  text: string;
  isError: boolean;
  data: Record<string, unknown>;
  event: ResultEvent | undefined;
}

/** Wykonawca z narzędziami web, adresami lokalnymi dozwolonymi i krótkimi limitami czasu. */
function webHarness(env: Record<string, string> = {}, deps: WebDeps = {}, options: HarnessOptions = {}): TestHarness {
  return createHarness(webTools({ resolver: testResolver, ...deps }), {
    program: "web",
    ...options,
    env: { DANACO_TOOLS_WEB_LOCAL_ALLOWED: "1", DANACO_TOOLS_WEB_FETCH_RETRIES: "0", DANACO_TOOLS_WEB_FETCH_TIMEOUT_S: "5", DANACO_TOOLS_CORE_RESULT_LIMIT: "20000", ...env },
  });
}

/** Zgłasza wywołanie i zwraca zdarzenie doręczenia wyniku; odrzucenie wraca jako błąd z tekstem potwierdzenia. */
async function call(harness: TestHarness, tool: string, input: Record<string, unknown>): Promise<CallOutcome> {
  const receipt = harness.executor.submit(tool, input);
  if (!receipt.accepted) return { text: receipt.text, isError: true, data: {}, event: undefined };
  const event = await harness.channel.result(receipt.id);
  return { text: event.text, isError: event.isError, data: (event.data ?? {}) as Record<string, unknown>, event };
}

function fixture(name: string): string {
  return readFileSync(join(FIXTURES, name), "utf-8");
}

export { ARTICLE, NO_MAIN, LONG_CELL, BIG_BODY, STATIC_ROUTES, PAGES_HOST, TestServer, testResolver, webHarness, call, fixture };
export type { Hit, CallOutcome };
