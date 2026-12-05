# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/web/tests/test_web_search.py
# Responsibility:   Testy narzędzia SearchWeb.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy narzędzia SearchWeb: parser wyników na plikach-wzorcach HTML, żądanie do dostawcy, zabezpieczenia adresów (SSRF),
wyłączanie zmienną oraz zdarzenia podglądu operatora. Bez dostępu do sieci (lokalny serwer HTTP)."""
from __future__ import annotations

import http.server
import json
import os
import sys
import threading
import unittest
import urllib.parse
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import web_fixtures as fixtures  # noqa: E402
from danaco_web import search  # noqa: E402
from test_web_mcp import WebServerCase  # noqa: E402

PATTERNS = Path(__file__).resolve().parent / "fixtures" / "search"
BASE = "https://html.duckduckgo.com/html/"


def pattern(name: str) -> str:
    return (PATTERNS / name).read_text(encoding="utf-8")


class SearchHandler(fixtures.Handler):
    """Dostawca próbny: ścieżka `/search/<wzorzec>` zwraca plik z `fixtures/search`, `/search-status/<kod>` zwraca kod HTTP."""

    def do_GET(self):
        parts = urllib.parse.urlsplit(self.path)
        if not parts.path.startswith(("/search/", "/search-status/")):
            super().do_GET()
            return
        fixtures.Handler.hits.append((self.command, self.path, {k.lower(): v for k, v in self.headers.items()}))
        name = parts.path.rsplit("/", 1)[1]
        if parts.path.startswith("/search-status/"):
            self.reply(int(name), body=b"odmowa")
        else:
            self.reply(body=pattern(name).encode("utf-8"))


class ParserTests(unittest.TestCase):
    def test_provider_layout_skips_advertisements_and_unwraps_redirects(self):
        rows = search.parse_results(pattern("duckduckgo-html.html"), BASE)
        self.assertEqual([row["url"] for row in rows],
                         ["https://docs.python.org/3/library/unittest.mock.html", "https://example.org/artykul?a=1&b=2", "https://example.net/"])
        self.assertEqual(rows[0]["title"], "unittest.mock — mock object library")
        self.assertEqual(rows[0]["snippet"], "Pozwala zastępować części systemu w testach.")
        self.assertEqual(rows[1]["title"], "Artykuł o testach")
        self.assertEqual(rows[1]["snippet"], "Drugi wynik z pogrubieniem.")
        self.assertEqual(rows[2]["snippet"], "")

    def test_changed_layout_falls_back_to_headings(self):
        rows = search.parse_results(pattern("changed-layout.html"), BASE)
        self.assertEqual([(row["title"], row["url"], row["snippet"]) for row in rows], [
            ("Pierwszy wynik", "https://example.org/pierwszy", "Opis pierwszego wyniku."),
            ("Drugi wynik", "https://example.net/drugi", "Opis drugiego.")])

    def test_lite_layout(self):
        rows = search.parse_results(pattern("lite.html"), BASE)
        self.assertEqual(rows, [{"title": "Wynik lite", "url": "https://example.org/lite", "snippet": "Fragment w układzie lite."}])

    def test_pages_without_results(self):
        self.assertEqual(search.parse_results(pattern("no-results.html"), BASE), [])
        self.assertEqual(search.parse_results("", BASE), [])
        self.assertEqual(search.parse_results("<a class='result__a'>bez adresu</a><<<", BASE), [])

    def test_duplicates_and_non_http_targets_are_dropped(self):
        html = ('<a class="result__a" href="https://a.test/">A</a><a class="result__a" href="https://a.test/">A bis</a>'
                '<a class="result__a" href="ftp://a.test/">F</a><a class="result__a" href="mailto:x@a.test">M</a>')
        self.assertEqual([row["title"] for row in search.parse_results(html, BASE)], ["A"])

    def test_snippet_is_limited(self):
        html = '<a class="result__a" href="https://a.test/">A</a><div class="result__snippet">' + "x" * 1000 + "</div>"
        self.assertEqual(len(search.parse_results(html, BASE)[0]["snippet"]), search.MAX_SNIPPET)

    def test_advertisement_snippet_is_not_attached_to_previous_result(self):
        html = ('<div class="result"><a class="result__a" href="https://b.test/">B</a></div>'
                '<div class="result result--ad"><a class="result__a" href="https://ad.test/">Reklama</a>'
                '<div class="result__snippet">REKLAMA snippet</div></div>')
        self.assertEqual(search.parse_results(html, BASE), [{"title": "B", "url": "https://b.test/", "snippet": ""}])

    def test_resolve_target_accepts_only_provider_domain_and_subdomains(self):
        foreign = "https://notduckduckgo.com/page?uddg=https%3A%2F%2Fa.test%2F"
        self.assertEqual(search.resolve_target(foreign, BASE), foreign)
        self.assertEqual(search.resolve_target("https://duckduckgo.com/l/?uddg=https%3A%2F%2Fa.test%2F", BASE), "https://a.test/")
        self.assertEqual(search.resolve_target("https://x.duckduckgo.com/l/?uddg=https%3A%2F%2Fa.test%2F", BASE), "https://a.test/")

    def test_region_for_full_language_code_and_site_validation(self):
        query = urllib.parse.urlsplit(search.request_address("a", "pt-BR")).query
        self.assertEqual(urllib.parse.parse_qs(query)["kl"], ["br-pt"])
        self.assertIsNone(search.SITE_PATTERN.match("a..b"))
        self.assertIsNotNone(search.SITE_PATTERN.match("docs.python.org"))
        self.assertEqual(search.MAX_LIMIT, 10)

    def test_request_address_contains_only_query_and_region(self):
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_WEB_SEARCH_URL": ""}):
            plain = urllib.parse.urlsplit(search.request_address("a b", ""))
            self.assertEqual((plain.scheme, plain.netloc, plain.path), ("https", "html.duckduckgo.com", "/html/"))
            self.assertEqual(urllib.parse.parse_qs(plain.query), {"q": ["a b"]})
            self.assertEqual(urllib.parse.parse_qs(urllib.parse.urlsplit(search.request_address("a", "pl")).query), {"q": ["a"], "kl": ["pl-pl"]})
            self.assertEqual(urllib.parse.parse_qs(urllib.parse.urlsplit(search.request_address("a", "sv")).query), {"q": ["a"]})
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_WEB_SEARCH_URL": "http://p.test/s?x=1"}):
            self.assertEqual(search.request_address("a", ""), "http://p.test/s?x=1&q=a")


class SearchToolTests(WebServerCase):
    @classmethod
    def setUpClass(cls):
        cls.http = http.server.ThreadingHTTPServer(("127.0.0.1", 0), SearchHandler)
        threading.Thread(target=cls.http.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.http.server_address[1]}"

    def setUp(self):
        super().setUp()
        self.session = self.root / "session"
        self.session.mkdir()
        os.environ["DANACO_SESSION"] = str(self.session)
        os.environ["DANACO_CODE_MCP_WEB_SEARCH_URL"] = f"{self.base}/search/duckduckgo-html.html"

    def search(self, **arguments) -> dict:
        return self.call("SearchWeb", arguments)

    def events(self) -> list:
        journal = self.session / "preview" / "events.jsonl"
        return [json.loads(line) for line in journal.read_text(encoding="utf-8").splitlines()] if journal.exists() else []

    def test_results_list_with_title_address_and_snippet(self):
        result = self.search(query="unittest mock")
        self.assertFalse(result["isError"])
        data = result["structuredContent"]
        self.assertEqual(data["count"], 3)
        self.assertEqual(set(data["results"][0]), {"title", "url", "snippet"})
        text = self.text(result)
        self.assertTrue(text.startswith("1. unittest.mock — mock object library\n   https://docs.python.org/3/library/unittest.mock.html\n"))
        self.assertIn("\n\n2. Artykuł o testach\n", text)

    def test_limit_restricts_and_defaults_to_eight(self):
        self.assertEqual(self.search(query="x", limit=2)["structuredContent"]["count"], 2)
        self.assertEqual(self.search(query="x")["structuredContent"]["count"], 3)
        properties = self.tools()["SearchWeb"]["inputSchema"]["properties"]
        self.assertEqual((properties["limit"]["minimum"], properties["limit"]["maximum"]), (1, 10))
        self.assertIn("Domyślnie 8.", properties["limit"]["description"])

    def test_invalid_arguments_are_rejected_without_a_request(self):
        for arguments in ({"query": "x", "limit": 0}, {"query": "x", "limit": 21}, {"query": "   "}, {"query": "x", "site": "a b/c d"},
                          {"query": "x", "lang": "pl_PL!"}, {}):
            with self.subTest(arguments=arguments):
                self.assertTrue(self.search(**arguments)["isError"])
        self.assertEqual(fixtures.Handler.hits, [])

    def test_only_the_query_is_sent_with_a_generic_user_agent(self):
        self.search(query="zażółć gęślą")
        method, path, headers = fixtures.Handler.hits[0]
        self.assertEqual(method, "GET")
        parts = urllib.parse.urlsplit(path)
        self.assertEqual(urllib.parse.parse_qs(parts.query), {"q": ["zażółć gęślą"]})
        self.assertEqual(headers["user-agent"], "Danaco Code CLI")
        self.assertNotIn("@", headers["user-agent"])
        for name in ("cookie", "authorization", "referer", "x-api-key"):
            self.assertNotIn(name, headers)

    def test_site_and_language_are_added_to_the_request(self):
        self.search(query="mock", site="https://Docs.Python.org/3/", lang="pl")
        _, path, headers = fixtures.Handler.hits[0]
        self.assertEqual(urllib.parse.parse_qs(urllib.parse.urlsplit(path).query), {"q": ["site:docs.python.org mock"], "kl": ["pl-pl"]})
        self.assertEqual(headers["accept-language"], "pl")

    def test_empty_and_unrecognized_pages(self):
        os.environ["DANACO_CODE_MCP_WEB_SEARCH_URL"] = f"{self.base}/search/no-results.html"
        empty = self.search(query="x")
        self.assertFalse(empty["isError"])
        self.assertEqual((empty["structuredContent"]["count"], self.text(empty)), (0, "Brak wyników."))
        os.environ["DANACO_CODE_MCP_WEB_SEARCH_URL"] = f"{self.base}/search/unrecognized.html"
        broken = self.search(query="x")
        self.assertTrue(broken["isError"])
        self.assertRegex(self.text(broken), r"^ERR network: Nie rozpoznano wyników")

    def test_provider_statuses_map_to_errors(self):
        for status, code in ((202, "limit"), (429, "limit"), (403, "permission"), (404, "not_found")):
            with self.subTest(status=status):
                os.environ["DANACO_CODE_MCP_WEB_SEARCH_URL"] = f"{self.base}/search-status/{status}"
                result = self.search(query="x")
                self.assertTrue(result["isError"])
                self.assertRegex(self.text(result), rf"^ERR {code}: ")

    def test_provider_address_passes_the_same_ssrf_checks_as_fetch(self):
        os.environ["DANACO_CODE_MCP_WEB_LOCAL_ALLOWED"] = "0"
        for provider in (f"{self.base}/search/duckduckgo-html.html", "http://169.254.169.254/latest/", "http://10.0.0.5/html/"):
            with self.subTest(provider=provider):
                os.environ["DANACO_CODE_MCP_WEB_SEARCH_URL"] = provider
                result = self.search(query="x")
                self.assertTrue(result["isError"])
                self.assertRegex(self.text(result), r"^ERR ssrf_blocked: ")
        self.assertEqual(fixtures.Handler.hits, [])

    def test_hosts_denied_applies_to_the_provider(self):
        os.environ["DANACO_CODE_MCP_WEB_HOSTS_DENIED"] = "127.0.0.1"
        self.assertRegex(self.text(self.search(query="x")), r"^ERR ssrf_blocked: ")

    def test_search_enabled_variable_removes_the_tool(self):
        self.assertIn("SearchWeb", self.tools())
        for value in ("0", "false"):
            with self.subTest(value=value), mock.patch.dict(os.environ, {"DANACO_CODE_MCP_WEB_SEARCH_ENABLED": value}):
                self.assertEqual(list(self.tools()), ["Fetch"])
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_WEB_SEARCH_ENABLED": "1"}):
            self.assertEqual(list(self.tools()), ["Fetch", "SearchWeb"])

    def test_schema(self):
        tool = self.tools()["SearchWeb"]
        schema = tool["inputSchema"]
        self.assertEqual(schema["required"], ["query"])
        self.assertIs(schema["additionalProperties"], False)
        for field in ("query", "limit", "site", "lang"):
            self.assertIn(field, schema["properties"], field)
        self.assertTrue(tool["annotations"]["readOnlyHint"])
        self.assertIn("# Instrukcje", tool["description"])
        self.assertNotIn("danaco_", tool["description"])

    def test_preview_event_after_search(self):
        self.search(query="unittest mock")
        event = self.events()[-1]
        self.assertEqual((event["kind"], event["tool"], event["state"], event["target"], event["summary"]),
                         ("web", "SearchWeb", "ok", "unittest mock", "3 wyników"))
        self.assertEqual(event["hits"], {"count": 3, "first": ["https://docs.python.org/3/library/unittest.mock.html",
                                                                "https://example.org/artykul?a=1&b=2", "https://example.net/"]})

    def test_preview_event_lists_three_first_addresses_only(self):
        html = "".join(f'<a class="result__a" href="https://h{n}.test/">W{n}</a>' for n in range(6))
        with mock.patch.object(search.web_http, "fetch", return_value=search.web_http.Response(200, "OK", "https://p.test/", {}, [], html.encode())):
            self.search(query="wiele", limit=5)
        event = self.events()[-1]
        self.assertEqual(event["hits"]["count"], 5)
        self.assertEqual(event["hits"]["first"], ["https://h0.test/", "https://h1.test/", "https://h2.test/"])

    def test_preview_event_after_failure(self):
        os.environ["DANACO_CODE_MCP_WEB_SEARCH_URL"] = f"{self.base}/search-status/404"
        self.search(query="zły")
        event = self.events()[-1]
        self.assertEqual((event["tool"], event["state"], event["target"]), ("SearchWeb", "error", "zły"))

    def test_preview_failure_does_not_break_the_tool(self):
        with mock.patch.object(search.preview, "_append", side_effect=OSError("brak miejsca")):
            self.assertFalse(self.search(query="x")["isError"])


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
