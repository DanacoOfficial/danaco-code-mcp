# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/web/tests/web_fixtures.py
# Responsibility:   Wspólne zasoby testów narzędzia Fetch.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Wspólne zasoby testów narzędzia Fetch: strony próbne, lokalny serwer HTTP i klasa bazowa testów."""
from __future__ import annotations

import gzip
import http.server
import json
import os
import sys
import tempfile
import threading
import time
import unittest
import zlib
from pathlib import Path
from typing import ClassVar

ROOT = Path(__file__).resolve().parents[3]
for entry in ("packages/core/src", "services/web/src"):
    sys.path.insert(0, str(ROOT / entry))

from danaco_web import http as web_http  # noqa: E402
from danaco_web import render as web_render  # noqa: E402

ARTICLE = """<!DOCTYPE html><html lang="pl"><head><meta charset="utf-8"><title>Tytuł strony</title>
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
<footer>Stopka firmy</footer><script>track()</script></body></html>"""

NO_MAIN = """<html><head><title>Bez main</title></head><body>
<div class="menu"><a href="/a">Menu A</a><a href="/b">Menu B</a><a href="/c">Menu C</a></div>
<div id="wrapper"><div class="sidebar"><a href="/x">Boczny odnośnik</a><p>Reklama boczna</p></div>
<div class="content"><h1>Artykuł</h1>
<p>{p1}</p><p>{p2}</p><p>{p3}</p></div></div>
<div class="footer"><a href="/f">Stopka odnośnik</a></div></body></html>""".format(
    p1="Pierwszy długi akapit artykułu. " * 8, p2="Drugi długi akapit artykułu. " * 8, p3="Trzeci długi akapit artykułu. " * 8)


STATIC_ROUTES: dict[str, dict] = {
    "/article": {"body": ARTICLE.encode()},
    "/nomain": {"body": NO_MAIN.encode()},
    "/redirect": {"status": 302, "headers": {"Location": "/article"}},
    "/loop": {"status": 302, "headers": {"Location": "/loop"}},
    "/to-metadata": {"status": 302, "headers": {"Location": "http://169.254.169.254/latest/meta-data/"}},
    "/to-internal": {"status": 302, "headers": {"Location": "http://internal.test/secret"}},
    "/gzip": {"body": gzip.compress("zażółć gęślą jaźń".encode() * 3), "ctype": "text/plain; charset=utf-8",
              "headers": {"Content-Encoding": "gzip"}},
    "/bomb": {"body": zlib.compress(b"0" * 20_000_000), "ctype": "text/plain", "headers": {"Content-Encoding": "deflate"}},
    "/nostore": {"body": b"<p>bez zapisu</p>", "headers": {"Cache-Control": "no-store"}},
    "/json": {"body": json.dumps({"items": [{"id": 1, "name": "a"}, {"id": 2, "name": "b"}], "total": 2}).encode(),
              "ctype": "application/json"},
    "/latin2": {"body": "<html><head><meta charset=\"iso-8859-2\"></head><body><p>zażółć gęślą jaźń</p></body></html>".encode("iso-8859-2"),
                "ctype": "text/html"},
    "/png": {"body": b"\x89PNG\r\n\x1a\n\x00\x00", "ctype": "image/png"},
    "/cookie": {"body": b"<p>x</p>", "headers": {"Set-Cookie": "session=abcdef123456; Path=/"}},
    "/secret-page": {"body": "<html><body><main><h1>Konfiguracja</h1><p>Klucz usługi: API_SECRET=wartosc-poufna-1234567890 oraz dalszy opis "
                             "strony, dość długi, aby spełnić próg treści głównej.</p></main></body></html>".encode()},
    "/long": {"body": "".join(f"<p>Akapit numer {i} zażółć gęślą jaźń</p>" for i in range(400)).encode()},
}
DYNAMIC_ROUTES = {"/etag": "route_etag", "/slow": "route_slow", "/flaky": "route_flaky", "/headers": "route_headers"}


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    hits: ClassVar[list] = []

    def log_message(self, *args):
        pass

    def reply(self, status=200, body=b"", ctype="text/html; charset=utf-8", headers=None):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "close")
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        path = self.path
        Handler.hits.append((self.command, path, {k.lower(): v for k, v in self.headers.items()}))
        if path.startswith("/status/"):
            self.reply(int(path.rsplit("/", 1)[1]), body=b"blad")
        elif path in STATIC_ROUTES:
            self.reply(**STATIC_ROUTES[path])
        elif path in DYNAMIC_ROUTES:
            getattr(self, DYNAMIC_ROUTES[path])()
        else:
            self.reply(404, body=b"brak")

    def route_etag(self):
        if self.headers.get("If-None-Match") == '"v1"':
            self.send_response(304)
            self.send_header("ETag", '"v1"')
            self.send_header("Connection", "close")
            self.end_headers()
        else:
            self.reply(body="<html><body><p>Treść z ETag, dostatecznie długa dla testu pamięci podręcznej.</p></body></html>".encode(),
                       headers={"ETag": '"v1"'})

    def route_slow(self):
        time.sleep(2)
        self.reply(body=b"late")

    def route_flaky(self):
        count = sum(1 for hit in Handler.hits if hit[1] == "/flaky")
        self.reply(503 if count == 1 else 200, body="<p>po powtórzeniu</p>".encode(), headers={"Retry-After": "0"})

    def route_headers(self):
        self.reply(body=json.dumps({k.lower(): v for k, v in self.headers.items()}).encode(), ctype="application/json")


def start_server() -> tuple:
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_address[1]}"


class ServerCase(unittest.TestCase):
    """Klasa uruchamia lokalny serwer HTTP na klasę testową, konfiguracja z dozwolonymi adresami lokalnymi i osobnym katalogiem pamięci podręcznej."""

    @classmethod
    def setUpClass(cls):
        cls.server, cls.base = start_server()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        Handler.hits.clear()
        self.tmp = tempfile.TemporaryDirectory()
        self.cfg = web_http.FetchConfig(allow_local=True, cache_dir=os.path.join(self.tmp.name, "cache"), timeout_s=5, retries=0)

    def tearDown(self):
        self.tmp.cleanup()

    def get(self, path, **kwargs):
        return web_http.fetch(self.base + path, cfg=kwargs.pop("cfg", self.cfg), **kwargs)

    def render(self, path, **options):
        return web_render.render_response(self.get(path), web_render.RenderOptions(**options))

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
