# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/web/src/danaco_web/search.py
# Responsibility:   Narzędzie `SearchWeb` programu Web.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Narzędzie `SearchWeb` programu Web: wyszukiwanie przez wyszukiwarkę HTML DuckDuckGo bez klucza API.

Żądanie idzie klientem HTTP i z zabezpieczeniami adresów (SSRF) narzędzia `Fetch`; poza zapytaniem i językiem nie są wysyłane
żadne dane. Zmienne: `DANACO_CODE_MCP_WEB_SEARCH_URL`, `DANACO_CODE_MCP_WEB_SEARCH_ENABLED`.
"""
from __future__ import annotations

import re
import urllib.parse
from html.parser import HTMLParser

from danaco_core import cache
from danaco_core import mcp_core as core
from danaco_core import preview
from danaco_web import fetch
from danaco_web import http as web_http
from danaco_web import render as web_render

SEARCH = "SearchWeb"
DEFAULT_URL = "https://html.duckduckgo.com/html/"
DEFAULT_LIMIT = 8
MAX_LIMIT = 10
MAX_QUERY = 500
FIRST_HITS = 3
MAX_SNIPPET = 400
SITE_PATTERN = re.compile(r"^[A-Za-z0-9]([A-Za-z0-9-]*[A-Za-z0-9])?(\.[A-Za-z0-9]([A-Za-z0-9-]*[A-Za-z0-9])?)*$")
FULL_REGIONS = {"pt-br": "br-pt", "en-gb": "uk-en", "en-au": "au-en", "en-ca": "ca-en", "de-at": "at-de", "de-ch": "ch-de",
                "fr-be": "be-fr", "fr-ca": "ca-fr", "fr-ch": "ch-fr", "es-mx": "mx-es", "es-ar": "ar-es"}
LANG_PATTERN = re.compile(r"^[A-Za-z]{2,3}(-[A-Za-z]{2})?$")
#: Region wyszukiwarki (parametr `kl`) dla najczęstszych języków; inne języki trafiają wyłącznie do nagłówka Accept-Language.
REGIONS = {"pl": "pl-pl", "en": "us-en", "de": "de-de", "fr": "fr-fr", "es": "es-es", "it": "it-it", "cs": "cz-cs", "sk": "sk-sk",
           "uk": "ua-uk", "ru": "ru-ru", "nl": "nl-nl", "pt": "pt-pt"}
READ_ONLY = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": True}
TITLE_CLASSES = {"result__a", "result-link"}
VOID_TAGS = {"br", "img", "hr", "input", "meta", "link", "wbr"}


def enabled() -> bool:
    """Czy SearchWeb jest na liście narzędzi (`DANACO_CODE_MCP_WEB_SEARCH_ENABLED=0` je usuwa)."""
    return bool(core.setting(fetch.AREA, "SEARCH_ENABLED", None, True, "bool"))


def provider_url() -> str:
    return str(core.setting(fetch.AREA, "SEARCH_URL", None, DEFAULT_URL)).strip() or DEFAULT_URL


def resolve_target(href: str, base: str) -> str:
    """Adres wyniku: rozwija przekierowanie dostawcy (`uddg`), odrzuca reklamy i adresy spoza http/https."""
    absolute = urllib.parse.urljoin(base, href.strip())
    parts = urllib.parse.urlsplit(absolute)
    host = (parts.hostname or "").lower()
    if host == "duckduckgo.com" or host.endswith(".duckduckgo.com") or host == urllib.parse.urlsplit(base).hostname:
        values = urllib.parse.parse_qs(parts.query).get("uddg")
        if not values or parts.path.startswith("/y.js"):
            return ""
        absolute = values[0]
        parts = urllib.parse.urlsplit(absolute)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return ""
    return absolute


def _squash(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


class ResultParser(HTMLParser):
    """Zbiera pary (tytuł, adres, fragment) z HTML wyników; tryb `loose` uznaje za tytuł każdy odnośnik w nagłówku h2/h3."""

    def __init__(self, base: str, loose: bool = False) -> None:
        super().__init__(convert_charrefs=True)
        self.base = base
        self.loose = loose
        self.results: list[dict] = []
        self.advertisement = False
        self.heading = 0
        self.capture = ""
        self.capture_tag = ""
        self.depth = 0
        self.buffer: list[str] = []
        self.href = ""
        self.added = False

    def _begin(self, kind: str, tag: str) -> None:
        self.capture, self.capture_tag, self.depth, self.buffer = kind, tag, 1, []

    def handle_starttag(self, tag: str, attrs: list) -> None:
        values = dict(attrs)
        classes = set((values.get("class") or "").split())
        if self.capture:
            if tag == self.capture_tag and tag not in VOID_TAGS:
                self.depth += 1
            return
        if "result--ad" in classes:
            self.advertisement = True
        elif classes & {"result", "web-result"}:
            self.advertisement = False
        if tag in ("h2", "h3"):
            self.heading += 1
        if tag == "a" and values.get("href") and (classes & TITLE_CLASSES or (self.loose and self.heading)):
            self.href = values["href"]
            self._begin("title", tag)
        elif tag not in VOID_TAGS and any("snippet" in name for name in classes):
            self._begin("snippet", tag)

    def handle_endtag(self, tag: str) -> None:
        if tag in ("h2", "h3") and self.heading:
            self.heading -= 1
        if not self.capture or tag != self.capture_tag:
            return
        self.depth -= 1
        if self.depth:
            return
        text = _squash("".join(self.buffer))
        kind, self.capture = self.capture, ""
        if kind == "title":
            self._add_result(text)
        elif self.added and self.results and not self.results[-1]["snippet"]:
            self.results[-1]["snippet"] = text[:MAX_SNIPPET]

    def handle_data(self, data: str) -> None:
        if self.capture:
            self.buffer.append(data)

    def _add_result(self, title: str) -> None:
        url = "" if self.advertisement else resolve_target(self.href, self.base)
        self.added = bool(url and title and all(item["url"] != url for item in self.results))
        if self.added:
            self.results.append({"title": title, "url": url, "snippet": ""})


def parse_results(html_text: str, base: str) -> list[dict]:
    """Lista wyników `{title, url, snippet}`; gdy układ ze znanymi klasami nic nie daje, ponawia w trybie `loose`."""
    for loose in (False, True):
        parser = ResultParser(base, loose)
        parser.feed(html_text)
        parser.close()
        if parser.results:
            return parser.results
    return []


def build_query(arg: dict) -> tuple[str, str]:
    """Zwraca parę (zapytanie z operatorem site:, zapytanie bez operatora) i waliduje pola query i site."""
    query = core.text_argument(arg, "query", required=True, high=MAX_QUERY).strip()
    if not query:
        raise core.ArgumentError("Pole query nie może być puste.")
    site = core.text_argument(arg, "site", high=253)
    if not site:
        return query, query
    host = urllib.parse.urlsplit(site if "//" in site else f"//{site}").hostname or ""
    if not SITE_PATTERN.match(host):
        raise core.ArgumentError("Pole site musi być nazwą domeny, np. example.org.")
    return f"site:{host} {query}", query


def request_address(sent_query: str, lang: str) -> str:
    """Zwraca adres żądania do dostawcy: parametr q oraz (dla znanego języka) region kl; nic poza tym."""
    params = {"q": sent_query}
    region = (FULL_REGIONS.get(lang.lower()) or REGIONS.get(lang.lower().split("-")[0])) if lang else None
    if region:
        params["kl"] = region
    base = provider_url()
    return base + ("&" if "?" in base else "?") + urllib.parse.urlencode(params)


def _failure(query: str, error: core.ToolError) -> core.ToolError:
    preview.emit("web", SEARCH, state="error", target=query, summary=error.message)
    return error


def _results_text(rows: list[dict]) -> str:
    if not rows:
        return "Brak wyników."
    blocks = []
    for number, row in enumerate(rows, 1):
        lines = [f"{number}. {row['title']}", f"   {row['url']}"]
        if row["snippet"]:
            lines.append(f"   {row['snippet']}")
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


def search_handler(arg: dict, ctx: core.Context) -> core.ToolResult:
    sent, query = build_query(arg)
    limit = core.integer_argument(arg, "limit", DEFAULT_LIMIT, 1, MAX_LIMIT)
    lang = core.text_argument(arg, "lang", high=10)
    if lang and not LANG_PATTERN.match(lang):
        raise core.ArgumentError("Pole lang musi być kodem języka, np. pl albo en-US.")
    headers = {"Accept-Language": lang} if lang else None
    url = request_address(sent, lang)
    try:
        resp = web_http.fetch(url, headers=headers, cfg=fetch.fetch_config())
    except web_http.WebError as error:
        raise _failure(query, fetch.to_tool_error(error)) from None
    failure = fetch.http_error(resp)
    if failure:
        raise _failure(query, failure)
    if resp.status == 202:
        raise _failure(query, core.ToolError("limit", "Dostawca wyszukiwania odmówił obsługi żądania (HTTP 202).",
                                             "Ponów zapytanie później."))
    html_text = web_render.decode_body(resp.body, resp.headers.get("content-type", ""))[0]
    rows = parse_results(html_text, resp.url or url)[:limit]
    if not rows and "no-results" not in html_text and "No results" not in html_text:
        raise _failure(query, core.ToolError("network", "Nie rozpoznano wyników w odpowiedzi dostawcy.",
                                             "Układ strony mógł się zmienić; użyj Fetch z adresem wyszukiwarki."))
    preview.emit("web", SEARCH, target=query, summary=f"{len(rows)} wyników",
                 hits={"count": len(rows), "first": [row["url"] for row in rows[:FIRST_HITS]]})
    text = _results_text(rows)
    data = {"query": query, "count": len(rows), "results": rows, "provider": urllib.parse.urlsplit(url).hostname or ""}
    return core.ToolResult(data=data, text=text, verbatim=text, etag=cache.etag(text), target=query)


SEARCH_DESCRIPTION = """Wyszukuje w sieci i zwraca listę wyników: tytuł, adres i fragment.

# Instrukcje
- Wyszukiwarką jest HTML DuckDuckGo bez klucza API; żądanie przechodzi przez klient HTTP i zabezpieczenia adresów (SSRF) narzędzia Fetch.
- Do dostawcy trafia wyłącznie zapytanie (z operatorem site:, gdy podano site) oraz, gdy podano lang, region i język.
- Treść znalezionej strony pobiera Fetch z adresem wyniku; SearchWeb zwraca tylko tytuły, adresy i fragmenty.
- limit ogranicza liczbę wyników (1–10; dostawca zwraca jedną stronę); site zawęża wyszukiwanie do domeny.

NIE należy używać do pobierania znanego adresu; służy do tego Fetch. NIE należy umieszczać w zapytaniu haseł, tokenów ani danych poufnych.

Przykład: query „unittest mock patch”, site „docs.python.org”, limit 5."""


def tool_spec() -> core.ToolSpec:
    props = {
        "query": {"type": "string", "description": "Zapytanie wyszukiwarki (do 500 znaków). Domyślnie brak (wymagane)."},
        "limit": {"type": "integer", "minimum": 1, "maximum": MAX_LIMIT,
                  "description": f"Największa liczba wyników (1–{MAX_LIMIT}). Domyślnie {DEFAULT_LIMIT}."},
        "site": {"type": "string", "description": "Domena, do której zawęża się wyszukiwanie (example.org). Domyślnie cała sieć."},
        "lang": {"type": "string", "description": "Język wyników jako kod (pl, en, en-US). Domyślnie ustawienie dostawcy."},
    }
    return core.ToolSpec(
        SEARCH, search_handler, "Wyszukiwanie w sieci", SEARCH_DESCRIPTION, props, ["query"], dict(READ_ONLY),
        {"query": {"type": "string"}, "count": {"type": "integer"}, "results": {"type": "array"}, "provider": {"type": "string"}},
        "net", levels={"limit": "B", "site": "S", "lang": "S"}, target=lambda a: str(a.get("query") or "-"), etag_line=True,
        mask_output=True)

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
