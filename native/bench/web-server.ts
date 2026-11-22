#!/usr/bin/env bun
// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

const PARAGRAPHS = 12;
const RESULTS = 8;

function paragraph(index: number): string {
  return "<p>Akapit " + String(index + 1) + ": treść strony próbnej pomiaru o stałej długości, z <a href=\"/page?n=" + String(index) + "\">odnośnikiem</a> i <strong>wyróżnieniem</strong>.</p>";
}

/** Strona artykułu z nawigacją, treścią główną i stopką: materiał do wyodrębniania treści po obu stronach pomiaru. */
function page(): string {
  const body = Array.from({ length: PARAGRAPHS }, (_unused, index) => paragraph(index)).join("\n");
  return [
    "<!doctype html>",
    "<html lang=\"pl\"><head><meta charset=\"utf-8\"><title>Strona próbna pomiaru</title>",
    "<meta name=\"description\" content=\"Strona lokalnego serwera pomiaru narzędzi\"></head>",
    "<body><nav><a href=\"/\">Start</a> <a href=\"/page\">Strona</a></nav>",
    "<main><article><h1>Strona próbna pomiaru</h1>",
    "<h2>Sekcja pierwsza</h2>",
    body,
    "<h2>Tabela</h2><table><tr><th>Nazwa</th><th>Wartość</th></tr><tr><td>alfa</td><td>1</td></tr><tr><td>beta</td><td>2</td></tr></table>",
    "</article></main><footer>Stopka strony próbnej</footer></body></html>",
  ].join("\n");
}

function searchResult(origin: string, index: number, query: string): string {
  const target = origin + "/page?n=" + String(index);
  return [
    "<div class=\"result results_links results_links_deep web-result\"><div class=\"links_main links_deep result__body\">",
    "<h2 class=\"result__title\"><a rel=\"nofollow\" class=\"result__a\" href=\"/l/?uddg=" + encodeURIComponent(target) + "\">Wynik " + String(index + 1) + " dla " + query + "</a></h2>",
    "<a class=\"result__snippet\" href=\"/l/?uddg=" + encodeURIComponent(target) + "\">Opis wyniku " + String(index + 1) + ": strona próbna lokalnego serwera pomiaru z frazą " + query + ".</a>",
    "</div></div>",
  ].join("\n");
}

/** Strona wyników w układzie dostawcy wyszukiwania (klasy `result`, `result__a`, `result__snippet`, przekierowanie `uddg`). */
function searchPage(origin: string, query: string): string {
  const safe = query.replace(/[<>&"]/g, " ");
  const results = Array.from({ length: RESULTS }, (_unused, index) => searchResult(origin, index, safe)).join("\n");
  return "<!doctype html>\n<html><head><meta charset=\"utf-8\"><title>" + safe + "</title></head><body><div id=\"links\" class=\"results\">\n" + results + "\n</div></body></html>";
}

const server = Bun.serve({
  port: 0,
  hostname: "127.0.0.1",
  fetch(request) {
    const url = new URL(request.url);
    const headers = { "content-type": "text/html; charset=utf-8" };
    if (url.pathname === "/search") return new Response(searchPage(url.origin, url.searchParams.get("q") ?? ""), { headers });
    if (url.pathname === "/page" || url.pathname === "/") return new Response(page(), { headers });
    return new Response("brak strony", { status: 404, headers: { "content-type": "text/plain; charset=utf-8" } });
  },
});

process.stdout.write("port " + String(server.port) + "\n");
process.on("SIGTERM", () => {
  void server.stop(true);
  process.exit(0);
});
