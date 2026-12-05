#!/usr/bin/env python3
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/web/src/danaco_web/fetch.py
# Responsibility:   Narzędzie `Fetch` programu Web.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Narzędzie `Fetch` programu Web: schemat i obsługa wywołań na rdzeniu `danaco_core`.

Transport HTTP i ochrona SSRF są w `http.py`, zamiana odpowiedzi na tekst w `render.py`. Po pobraniu narzędzie zgłasza zdarzenie
podglądu `web`. Zmienne `DANACO_CODE_MCP_WEB_*` wymienia web/program.md.
"""
from __future__ import annotations

import dataclasses
import os
import urllib.parse
from concurrent.futures import ThreadPoolExecutor

from danaco_core import cache
from danaco_core import mcp_core as core
from danaco_core import mcp_guard
from danaco_core import mcp_notify
from danaco_core import preview
from danaco_web import http as web_http
from danaco_web import render as web_render

VERSION = "1.1.0"
AREA = "WEB"
FETCH = "Fetch"
DEFAULT_PAGE_BYTES = 9500
MAX_PAGE_BYTES = 9700
PAGE_MARGIN = 300  # Stała rezerwuje miejsce na linię sterującą w limicie wyniku rdzenia.
READ_ONLY = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": True}


@dataclasses.dataclass
class FetchRequest:
    """Klasa przechowuje parametry jednego pobrania, wspólne dla adresu głównego i adresów dodatkowych."""

    method: str
    options: web_render.RenderOptions
    headers: dict | None
    timeout: float | None
    follow: bool
    cache_mode: str
    retries: int | None


def _setting(param: str, default, kind: str = "str"):
    return core.setting(AREA, param, None, default, kind)


def batch_enabled() -> bool:
    return bool(_setting("FETCH_BATCH", False, "bool"))


def fetch_config() -> web_http.FetchConfig:
    return web_http.FetchConfig(
        max_bytes=int(_setting("FETCH_MAX_BYTES", 2097152, "int")),
        timeout_s=float(_setting("FETCH_TIMEOUT_S", 30, "float")),
        cache_ttl_s=int(_setting("FETCH_CACHE_TTL_S", 900, "int")),
        allow_local=bool(_setting("LOCAL_ALLOWED", False, "bool")),
        hosts_denied=web_http.parse_denied(str(_setting("HOSTS_DENIED", ""))),
        revalidate=bool(_setting("FETCH_REVALIDATE", True, "bool")),
        retries=int(_setting("FETCH_RETRIES", 1, "int")),
        compression=bool(_setting("FETCH_COMPRESSION", True, "bool")),
        user_agent=str(_setting("FETCH_USER_AGENT", web_http.DEFAULT_USER_AGENT)),
        cache_dir=os.path.join(cache.cache_dir(), "web"))


def to_tool_error(error: web_http.WebError) -> core.ToolError:
    return core.ToolError(error.code, error.message, error.hint)


def http_error(resp: web_http.Response) -> core.ToolError | None:
    """Zwraca błąd narzędzia dla odpowiedzi HTTP od 400 wzwyż (kody listy rdzenia); dla pozostałych zwraca None."""
    status = resp.status
    if status < 400:
        return None
    reason = f"HTTP {status} {resp.reason}".strip() + "."
    if status in (404, 410):
        return core.ToolError("not_found", reason, "Sprawdź adres.")
    if status in (408, 504, 524):
        return core.ToolError("timeout", reason, "Spróbuj ponownie później.")
    if status in (429, 503):
        return core.ToolError("limit", reason, "Serwer ogranicza żądania; ponów później.")
    if status in (401, 403):
        return core.ToolError("permission", reason, "Serwer odmawia dostępu; narzędzie nie przesyła danych logowania.")
    code = "network" if status >= 500 else "invalid_argument"
    return core.ToolError(code, reason, "Status i nagłówki: result_format=headers.")


def _options(arg: dict, fmt: str, main_only: bool) -> web_render.RenderOptions:
    return web_render.RenderOptions(
        result_format=fmt, main_only=main_only,
        links=core.choice_argument(arg, "links", ("inline", "list", "none"), str(_setting("FETCH_LINKS", "inline"))),
        images=core.choice_argument(arg, "images", ("drop", "alt"), str(_setting("FETCH_IMAGES", "alt"))),
        section=core.text_argument(arg, "section", high=300), find=core.text_argument(arg, "find", high=300),
        find_context=core.integer_argument(arg, "find_context", 1, 0, 10), json_path=core.text_argument(arg, "json_path", high=300),
        links_filter=core.text_argument(arg, "links_filter", high=300), same_host=core.boolean_argument(arg, "same_host", False),
        outline_first=core.boolean_argument(arg, "outline_first", False),
        outline_threshold=int(_setting("FETCH_OUTLINE_THRESHOLD", 0, "int")),
        charset=core.text_argument(arg, "charset", high=40), table=_table_argument(arg, fmt))


def _table_argument(arg: dict, fmt: str) -> int:
    """Zwraca numer tabeli (od 1) z pola table; 0 oznacza wszystkie. Pole wymaga result_format=tables."""
    if arg.get("table") is None:
        return 0
    if fmt != "tables":
        raise core.ArgumentError("table wymaga result_format=tables")
    return core.integer_argument(arg, "table", 1, 1, 10**6)


def _progress_message(host: str, received: int, total: int | None) -> str:
    """Zwraca opis postępu pobrania: `pobieram <host> · <MB> MB z <MB> MB` (bez całości, gdy brak Content-Length)."""
    def megabytes(value: float) -> str:
        return f"{value / 1048576:.1f}".replace(".", ",") + " MB"

    if total:
        return f"pobieram {host} · {megabytes(received)} z {megabytes(total)}"
    return f"pobieram {host} · {megabytes(received)}"


class _Progress:
    """Powiadomienia postępu jednego pobrania (PW-01): bajty po przekroczeniu progu i ponowienia; wartość `progress` rośnie."""

    def __init__(self, url: str) -> None:
        self.host = urllib.parse.urlsplit(url.strip()).hostname or "host"
        self.minimum = max(0, int(_setting("PROGRESS_MIN_BYTES", 262144, "int")))
        self.last = 0.0

    def _send(self, value: float, total: float | None, message: str) -> None:
        if value <= self.last:
            value, total = self.last + 1, None
        if total is not None and value > total:
            total = None
        self.last = value
        mcp_notify.progress(value, total, message)

    def bytes_read(self, received: int, total: int | None) -> None:
        if received > self.minimum:
            self._send(received, total, _progress_message(self.host, received, total))

    def retry(self, number: int, attempts: int, reason: str) -> None:
        self._send(number, attempts, f"ponawiam ({number}/{attempts}) po {reason}")


def _progress_hooks(url: str) -> dict:
    """Zwraca haki postępu dla `web_http.fetch`; są puste poza wywołaniem z tokenem postępu (na przykład w wątkach pobierania wsadowego)."""
    ctx = mcp_notify.current()
    if ctx is None or ctx.token is None:
        return {}
    progress = _Progress(url)
    return {"on_progress": progress.bytes_read, "on_retry": progress.retry}


def _emit_preview(url: str, resp: web_http.Response | None, summary: str) -> None:
    """Zdarzenie podglądu operatora po pobraniu (rodzaj `web`); błąd pobrania zgłasza stan `error` bez kodu HTTP."""
    if resp is None:
        preview.emit("web", FETCH, state="error", target=url, summary=summary)
        return
    preview.emit("web", FETCH, state="error" if resp.status >= 400 else "ok", target=url, summary=summary,
                 status=resp.status, bytes=len(resp.body))


def _fetch_one(url: str, request: FetchRequest, cfg: web_http.FetchConfig) -> tuple:
    """Zwraca parę (odpowiedź, wynik renderowania) jednego adresu; błędy sieciowe zgłasza jako core.ToolError."""
    fmt = request.options.result_format
    resp = None
    try:
        resp = web_http.fetch(url, method=request.method, headers=request.headers, cfg=cfg, cache_mode=request.cache_mode,
                              follow_redirects=request.follow, timeout=request.timeout, retries=request.retries,
                              **_progress_hooks(url))
        if fmt not in ("headers", "meta"):
            failure = http_error(resp)
            if failure:
                raise failure
            if resp.status in web_http.REDIRECT_STATUSES and not request.follow:
                _emit_preview(url, resp, f"HTTP {resp.status} · przekierowanie bez podążania · {len(resp.body)} B")
                return resp, web_render.Rendered(f"{resp.status} {resp.headers.get('location', '')}".strip(), kind="redirect")
        rendered = web_render.render_response(resp, request.options)
    except web_http.WebError as error:
        _emit_preview(url, None, error.message)
        raise to_tool_error(error) from None
    except core.ToolError as error:
        _emit_preview(url, resp, error.message)
        raise
    kind = resp.headers.get("content-type", "").split(";")[0].strip() or "brak typu"
    _emit_preview(url, resp, f"HTTP {resp.status} · {kind} · {len(resp.body)} B")
    return resp, rendered


def _fetch_mode(arg: dict) -> tuple[str, str, bool]:
    """(metoda, postać wyniku, tylko treść główna); HEAD dopuszcza wyłącznie postacie headers i meta."""
    method = core.choice_argument(arg, "method", ("GET", "HEAD"), "GET")
    fmt = core.choice_argument(arg, "result_format", web_render.RESULT_FORMATS, "headers" if method == "HEAD" else "markdown")
    if method == "HEAD" and fmt not in ("headers", "meta"):
        raise core.ToolError("invalid_argument", "Metoda HEAD nie ma treści.", 'Użyj result_format="headers" albo "meta".')
    main_only = core.boolean_argument(arg, "main_only", None, allow_none=True)
    if main_only is None:
        main_only = bool(_setting("FETCH_MAIN_ONLY", True, "bool"))
    return method, fmt, main_only


def _fetch_request(arg: dict, cfg: web_http.FetchConfig, mode: tuple[str, str, bool]) -> FetchRequest:
    """Buduje parametry pobrania z pól wywołania (opcje renderowania, limity czasu i prób, przekierowania, pamięć podręczna)."""
    method, fmt, main_only = mode
    return FetchRequest(
        method=method, options=_options(arg, fmt, main_only), headers=arg.get("headers"),
        timeout=core.number_argument(arg, "timeout_s", cfg.timeout_s, 1, 300, integer=False) if "timeout_s" in arg else None,
        follow=core.boolean_argument(arg, "follow_redirects", True),
        cache_mode=core.choice_argument(arg, "cache", ("use", "revalidate", "bypass", "only"), "use"),
        retries=core.integer_argument(arg, "retries", cfg.retries, 0, 5) if "retries" in arg else None)


def fetch_handler(arg: dict, ctx: core.Context) -> core.ToolResult:
    url = core.text_argument(arg, "url", required=True, high=8192)
    mode = _fetch_mode(arg)
    cfg = fetch_config()
    max_bytes = core.integer_argument(arg, "max_bytes", page_default(), 200, page_limit())
    offset = core.integer_argument(arg, "offset", 0, 0, 10**9)
    request = _fetch_request(arg, cfg, mode)
    fmt = mode[1]
    extra = arg.get("urls")
    if extra is not None:
        if not batch_enabled():
            raise core.ToolError("disabled", "Pobieranie wsadowe jest wyłączone (DANACO_CODE_MCP_WEB_FETCH_BATCH=0).")
        return _batch(url, extra, request, cfg, max_bytes)
    resp, rendered = _fetch_one(url, request, cfg)
    text = full_text = rendered.text
    if fmt in ("headers", "raw"):
        text = full_text = mcp_guard.mask(text)
    control: list = []
    next_offset = omitted = 0
    size = len(text.encode("utf-8"))
    if not ctx.save_to:  # Przy save_to zapisywana jest cała treść, strona nie jest ucinana.
        text, next_offset, omitted, size = web_render.paginate(text, offset, max_bytes)
        if next_offset:
            overflow_path = core.store_overflow("web", full_text) if offset == 0 else ""
            control.append(f"…[+{omitted}L, offset={next_offset}" + (f", file={overflow_path}" if overflow_path else "") + "]")
    if resp.truncated:
        control.append(f"warn: pobrano tylko pierwsze {len(resp.body)} B treści (limit DANACO_CODE_MCP_WEB_FETCH_MAX_BYTES)")
    data = {"http_status": resp.status, "content_type": resp.headers.get("content-type", "").split(";")[0].strip(),
            "charset": rendered.charset, "title": rendered.title, "bytes": len(resp.body), "size": size, "offset": offset,
            "next_offset": next_offset, "redirects": len(resp.redirects), "cache": resp.cache,
            "truncated_download": resp.truncated, "outlined": rendered.outlined, "matches": rendered.matches}
    if resp.redirects:
        data["final_url"] = resp.url
    return core.ToolResult(data=data, text=text, verbatim=text, etag=cache.etag(text), control=control,
                           truncated=bool(next_offset) or resp.truncated, cached=resp.cache in ("hit", "revalidated"), target=url)


def _batch(first: str, extra, request: FetchRequest, cfg: web_http.FetchConfig, max_bytes: int) -> core.ToolResult:
    if not isinstance(extra, list) or not all(isinstance(item, str) and item.strip() for item in extra):
        raise core.ArgumentError("Pole urls musi być listą niepustych adresów.")
    limit = int(_setting("FETCH_BATCH_MAX", 8, "int"))
    urls = [first] + extra
    if len(urls) > limit:
        raise core.ToolError("limit", f"Zbyt wiele adresów ({len(urls)}); dopuszczalnie {limit}.")
    per_address = max(200, max_bytes // len(urls))
    masked = request.options.result_format in ("headers", "raw")

    def run(address: str):
        try:
            resp, rendered = _fetch_one(address, request, cfg)
            text = mcp_guard.mask(rendered.text) if masked else rendered.text
            chunk, next_offset, omitted, _ = web_render.paginate(text, 0, per_address)
            return address, resp.status, chunk + (f"\n…[+{omitted}L]" if next_offset else ""), ""
        except core.ToolError as error:
            return address, 0, f"ERR {error.code}: {error.message}", error.code

    with ThreadPoolExecutor(max_workers=min(4, len(urls))) as pool:
        outcomes = list(pool.map(run, urls))
    text = "\n\n".join(f"{address}\n{body}" for address, _, body, _ in outcomes)
    rows = [{"url": address, "http_status": status, **({"error": code} if code else {})} for address, status, _, code in outcomes]
    return core.ToolResult(data={"results": rows, "count": len(rows)}, text=text, verbatim=[body for _, _, body, _ in outcomes],
                           etag=cache.etag(text), target=first)


def page_limit() -> int:
    """Zwraca największą stronę: limit wyniku rdzenia pomniejszony o miejsce na linię sterującą."""
    return max(200, min(MAX_PAGE_BYTES, core.result_limit() - PAGE_MARGIN))


def page_default() -> int:
    return min(page_limit(), int(_setting("FETCH_PAGE_BYTES", DEFAULT_PAGE_BYTES, "int")))


def _string(description: str) -> dict:
    return {"type": "string", "description": description}


def _fetch_properties() -> tuple:
    retries = int(_setting("FETCH_RETRIES", 1, "int"))
    props = {
        "url": _string("Adres http lub https do pobrania. Domyślnie brak (wymagany)."),
        "method": {"type": "string", "enum": ["GET", "HEAD"], "description": "Metoda: GET albo HEAD (HEAD wymaga result_format headers lub meta; domyślnie headers). Domyślnie GET."},
        "result_format": {"type": "string", "enum": list(web_render.RESULT_FORMATS),
                          "description": "Wynik: markdown/text/raw/headers/links/headings/meta/tables. Domyślnie markdown."},
        "table": {"type": "integer", "minimum": 1,
                  "description": "Numer tabeli (od 1) przy result_format=tables. Domyślnie wszystkie."},
        "main_only": {"type": "boolean", "description": "Zwraca tylko treść główną, bez nawigacji, stopek i skryptów. Domyślnie true."},
        "links": {"type": "string", "enum": ["inline", "list", "none"],
                  "description": "Odnośniki: inline (w tekście), list (przypisy) albo none (usunięte). Domyślnie inline."},
        "images": {"type": "string", "enum": ["drop", "alt"], "description": "Obrazy: drop (pominięte) albo alt (tekst alternatywny). Domyślnie alt."},
        "section": _string("Tekst nagłówka sekcji do zwrócenia; reszta strony jest pomijana. Domyślnie cała strona."),
        "find": _string("Wyrażenie regularne (do 300 znaków); wynik zawiera tylko pasujące akapity z kontekstem. Domyślnie brak."),
        "find_context": {"type": "integer", "minimum": 0, "maximum": 10,
                         "description": "Liczba akapitów kontekstu wokół trafienia find. Domyślnie 1."},
        "json_path": _string("Wycinek treści JSON (items[0].name albo data[*].id). Domyślnie cała treść."),
        "outline_first": {"type": "boolean", "description": "Zwraca zarys z nagłówkami zamiast treści strony. Domyślnie false."},
        "max_bytes": {"type": "integer", "minimum": 200, "maximum": page_limit(),
                      "description": f"Największy fragment wyniku w bajtach UTF-8; dalszą część zwraca wywołanie z offset. "
                                     f"Domyślnie {page_default()}."},
        "offset": {"type": "integer", "minimum": 0, "description": "Początek fragmentu wyniku w bajtach UTF-8. Domyślnie 0."},
        "timeout_s": {"type": "number", "minimum": 1, "maximum": 300,
                      "description": "Timeout pobrania w sekundach. Domyślnie 30."},
        "follow_redirects": {"type": "boolean", "description": "Podąża za przekierowaniami z ponowną kontrolą hosta. Domyślnie true."},
        "cache": {"type": "string", "enum": ["use", "revalidate", "bypass", "only"],
                  "description": "Pamięć podręczna: use, revalidate (zawsze warunkowe GET), bypass albo only (bez sieci; bez wpisu błąd not_found). Domyślnie use."},
        "retries": {"type": "integer", "minimum": 0, "maximum": 5,
                    "description": f"Liczba retry po błędzie sieci, 429 i 5xx. Domyślnie {retries}."},
        "links_filter": _string("Wyrażenie regularne zawężające odnośniki przy result_format=links. Domyślnie brak."),
        "same_host": {"type": "boolean", "description": "Przy result_format=links zwraca tylko odnośniki do tego samego hosta. Domyślnie false."},
        "charset": _string("Wymuszone kodowanie znaków treści (iso-8859-2). Domyślnie wykrywane."),
        "headers": {"type": "object", "additionalProperties": {"type": "string"},
                    "description": "Dodatkowe nagłówki żądania {nazwa: wartość} z listy dozwolonej. Domyślnie brak."},
    }
    levels = {"links": "S", "images": "S", "section": "S", "find": "S", "find_context": "S", "json_path": "S", "outline_first": "S",
              "cache": "S", "retries": "S", "links_filter": "S", "same_host": "S", "charset": "F", "headers": "S", "table": "S"}
    if batch_enabled():
        props["urls"] = {"type": "array", "items": {"type": "string"},
                         "description": "Dodatkowe adresy pobierane równolegle razem z url, w jednym wyniku. Domyślnie brak."}
        levels["urls"] = "F"
    return props, levels


FETCH_DESCRIPTION = """Pobiera stronę lub dane spod adresu http/https i zwraca treść jako markdown, tekst, nagłówki HTTP, odnośniki albo metadane.

# Instrukcje
- Wynik to sama treść strony, bez streszczenia modelem; długą stronę czytają offset z max_bytes.
- Informację bez treści zwracają result_format=headers, result_format=meta i method=HEAD.
- result_format=tables zwraca tabele HTML jako tabele markdown z numerem i nagłówkiem sekcji; table wybiera jedną z nich.
- Adresy prywatne, lokalne i metadane chmury są zablokowane; host jest sprawdzany ponownie po każdym przekierowaniu.
- Powtórne pobranie tego samego adresu korzysta z pamięci podręcznej (ETag, If-Modified-Since); cache=bypass wymusza pobranie.
- Pierwszy wiersz wyniku (@ etag=…) zawiera etag; unchanged_since o wartości etag zwraca wynik bez treści, gdy strona nie zmieniła się.
- Pliki binarne (obrazy, PDF, archiwa) nie są pobierane; dla nich działają tylko result_format=headers i meta.
- headers przyjmuje tylko Accept, Accept-Language, Cache-Control, If-None-Match, If-Modified-Since, Range, Referer i User-Agent.

NIE należy używać do plików lokalnych; służy do tego Read. NIE należy obchodzić blokady adresów ani przesyłać haseł i tokenów w headers.

Przykład: url „https://example.org/”, result_format „markdown”, section „Instalacja”."""


def tool_definitions() -> dict:
    props, levels = _fetch_properties()
    return {FETCH: core.ToolSpec(
        FETCH, fetch_handler, "Pobranie strony", FETCH_DESCRIPTION, props, ["url"], dict(READ_ONLY),
        {"http_status": {"type": "integer"}, "content_type": {"type": "string"}, "charset": {"type": "string"},
         "title": {"type": "string"}, "bytes": {"type": "integer"}, "size": {"type": "integer"}, "offset": {"type": "integer"},
         "next_offset": {"type": "integer"}, "redirects": {"type": "integer"}, "final_url": {"type": "string"},
         "cache": {"type": "string"}, "truncated_download": {"type": "boolean"}, "outlined": {"type": "boolean"},
         "matches": {"type": "integer"}, "results": {"type": "array"}, "count": {"type": "integer"}},
        "net", levels=levels, target=lambda a: str(a.get("url") or "-"), etag_line=True, mask_output=True)}

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
