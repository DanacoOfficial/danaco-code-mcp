# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/web/tests/test_web_render.py
# Responsibility:   Testy modułu web_render.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy modułu web_render: dekodowanie, konwersja HTML na markdown i tekst, wybór treści głównej, sekcji i fragmentów, JSON,
stronicowanie. Dane pochodzą z lokalnego serwera HTTP."""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import web_fixtures as fixtures
from danaco_web import http as web_http
from danaco_web import render as web_render


class HtmlRenderTests(fixtures.ServerCase):
    def test_markdown_main_content(self):
        text = self.render("/article", result_format="markdown").text
        for expected in ("# Główny tytuł", "## Sekcja A", "### Podsekcja B1", "**pogrubieniem**", "*kursywą*",
                         f"[odnośnikiem]({self.base}/podstrona#czesc)", "- Pierwszy", "- Drugi\n  - Zagnieżdżony",
                         "```python\nprint(\"x\")\n    wcięcie\n```", "| Nazwa | Wartość |", "| --- | --- |", "| a | 1 |",
                         "[obraz: Rysunek]"):
            self.assertIn(expected, text)
        for absent in ("Start", "O nas", "Stopka", "var hidden", "track()", "color: red", "Tytuł strony"):
            self.assertNotIn(absent, text)

    def test_full_page_when_main_only_disabled(self):
        text = self.render("/article", result_format="markdown", main_only=False).text
        self.assertIn("Stopka firmy", text)
        self.assertIn("Start", text)
        self.assertNotIn("var hidden", text)

    def test_text_format_has_no_markup(self):
        text = self.render("/article", result_format="text").text
        self.assertNotIn("**", text)
        self.assertFalse(any(line.startswith("#") for line in text.split("\n")))
        self.assertIn(f"odnośnikiem ({self.base}/podstrona#czesc)", text)
        self.assertIn("Nazwa | Wartość", text)

    def test_link_modes(self):
        none = self.render("/article", links="none").text
        self.assertIn("odnośnikiem", none)
        self.assertNotIn("/podstrona", none)
        listed = self.render("/article", links="list").text
        self.assertIn("odnośnikiem[1]", listed)
        self.assertTrue(listed.rstrip().endswith(f"[1] {self.base}/podstrona#czesc"))

    def test_image_modes(self):
        self.assertNotIn("Rysunek", self.render("/article", images="drop").text)
        self.assertNotIn("[obraz: ]", self.render("/article").text)

    def test_heuristic_main_without_semantic_tags(self):
        text = self.render("/nomain").text
        self.assertIn("# Artykuł", text)
        self.assertIn("Trzeci długi akapit", text)
        for absent in ("Menu A", "Boczny odnośnik", "Reklama boczna", "Stopka odnośnik"):
            self.assertNotIn(absent, text)

    def test_section(self):
        text = self.render("/article", section="sekcja b").text
        self.assertTrue(text.startswith("## Sekcja B"))
        self.assertIn("### Podsekcja B1", text)
        self.assertNotIn("Sekcja A", text)
        self.assertNotIn("Treść sekcji A", text)
        sub = self.render("/article", section="Sekcja A").text
        self.assertNotIn("Sekcja B", sub)
        with self.assertRaises(web_http.WebError) as caught:
            self.render("/article", section="Nie ma takiej")
        self.assertEqual(caught.exception.code, "no_match")
        self.assertIn("Sekcja A", caught.exception.hint)

    def test_find_with_context(self):
        result = self.render("/article", find="ZEBRA", find_context=0)
        self.assertEqual(result.matches, 1)
        self.assertIn("słowo kluczowe zebra", result.text)
        self.assertNotIn("Sekcja B", result.text)
        wide = self.render("/article", find="ZEBRA", find_context=1).text
        self.assertIn("## Sekcja A", wide)
        self.assertEqual(self.render("/article", find="nieistniejące").text, "0")

    def test_find_rejects_dangerous_pattern(self):
        for pattern in ("(a+)+$", "(.*)*x", "x" * 301, "(unclosed"):
            with self.subTest(pattern=pattern), self.assertRaises(web_http.WebError) as caught:
                self.render("/article", find=pattern)
            self.assertEqual(caught.exception.code, "invalid_argument")

    def test_outline_uses_english_keys(self):
        result = self.render("/long", outline_first=True, outline_threshold=1000)
        self.assertTrue(result.outlined)
        for key in ("chars:", "hint:"):
            self.assertIn(key, result.text)
        self.assertNotIn("znaków:", result.text)
        self.assertFalse(self.render("/article", outline_first=True, outline_threshold=100000).outlined)

    def test_headings_links_meta(self):
        headings = self.render("/article", result_format="headings").text
        self.assertEqual(headings.split("\n"), ["1\tGłówny tytuł", "2\tSekcja A", "2\tSekcja B", "3\tPodsekcja B1"])
        links = self.render("/article", result_format="links").text.split("\n")
        self.assertIn(f"Start\t{self.base}/", links)
        self.assertIn(f"odnośnikiem\t{self.base}/podstrona#czesc", links)
        filtered = self.render("/article", result_format="links", links_filter="podstrona").text
        self.assertEqual(filtered, f"odnośnikiem\t{self.base}/podstrona#czesc")
        self.assertEqual(self.render("/article", result_format="links", links_filter="brak").text, "0")

    def test_meta_keys_are_english_and_keep_all_alternates(self):
        meta = self.render("/article", result_format="meta").text
        for expected in ("title: Tytuł strony", "description: Opis strony", "lang: pl", f"canonical: {self.base}/kanon", "site: Serwis",
                         "status: 200 OK", "charset: utf-8", "content_type: text/html; charset=utf-8",
                         f"alternate_1: Kanał {self.base}/rss.xml", f"alternate_2: application/atom+xml {self.base}/atom.xml"):
            self.assertIn(expected, meta)

    def test_same_host_filter(self):
        html = '<html><body><a href="http://other.test/x">Obcy</a><a href="/lokalny">Lokalny</a></body></html>'
        resp = web_http.Response(200, "OK", self.base + "/", {"content-type": "text/html"}, [], html.encode())
        result = web_render.render_response(resp, web_render.RenderOptions(result_format="links", same_host=True))
        self.assertEqual(result.text, f"Lokalny\t{self.base}/lokalny")

    def test_raw_and_headers(self):
        raw = self.render("/article", result_format="raw").text
        self.assertTrue(raw.startswith("<!DOCTYPE html>"))
        headers = self.render("/cookie", result_format="headers").text
        self.assertTrue(headers.startswith("HTTP/1.1 200 OK"))
        self.assertIn("set-cookie: session=[ZAMASKOWANO]", headers)
        self.assertNotIn("abcdef123456", headers)

    def test_binary_content(self):
        with self.assertRaises(web_http.WebError) as caught:
            self.render("/png", result_format="markdown")
        self.assertEqual(caught.exception.code, "binary")
        self.assertIn("image/png", self.render("/png", result_format="meta").text)

    def test_charset_detection(self):
        self.assertIn("zażółć gęślą jaźń", self.render("/latin2", result_format="text").text)
        self.assertEqual(web_render.decode_body("zażółć".encode("cp1250"))[1], "cp1250")
        self.assertEqual(web_render.decode_body("zażółć".encode())[1], "utf-8")
        self.assertEqual(web_render.decode_body("zażółć".encode(), forced="iso-8859-2")[1], "iso-8859-2")

    def test_option_combinations_are_validated(self):
        with self.assertRaises(web_http.WebError):
            self.render("/article", result_format="raw", section="x")
        with self.assertRaises(web_http.WebError):
            self.render("/article", json_path="a")
        with self.assertRaises(web_http.WebError):
            self.render("/article", result_format="links", links_filter="[")

    def test_malformed_and_deep_html_do_not_fail(self):
        broken = "<div><p>akapit <b>pogrubiony <i>kursywa</div></p></b>tekst<ul><li>a<li>b<table><td>c<td>d</table>" + "<div>" * 500 + "głęboko"
        resp = web_http.Response(200, "OK", self.base + "/", {"content-type": "text/html"}, [], broken.encode())
        text = web_render.render_response(resp, web_render.RenderOptions(main_only=False)).text
        for fragment in ("akapit", "tekst", "- a", "- b", "głęboko"):
            self.assertIn(fragment, text)

    def test_empty_page(self):
        resp = web_http.Response(200, "OK", self.base + "/", {"content-type": "text/html"}, [], b"<html><body></body></html>")
        self.assertEqual(web_render.render_response(resp, web_render.RenderOptions()).text, "0")


class JsonAndTextTests(fixtures.ServerCase):
    def test_json_formats(self):
        raw = self.render("/json", result_format="raw").text
        self.assertEqual(json.loads(raw)["total"], 2)
        self.assertEqual(json.loads(self.render("/json").text), {"items": [{"id": 1, "name": "a"}, {"id": 2, "name": "b"}], "total": 2})

    def test_json_path(self):
        self.assertEqual(self.render("/json", json_path="items[1].name").text, "b")
        self.assertEqual(self.render("/json", json_path="$.total").text, "2")
        self.assertEqual(json.loads(self.render("/json", json_path="items[*].id").text), [1, 2])
        self.assertEqual(json.loads(self.render("/json", json_path='["items"][0]').text), {"id": 1, "name": "a"})
        for path in ("items[5]", "nope", "items[", "total.x"):
            with self.subTest(path=path), self.assertRaises(web_http.WebError):
                self.render("/json", json_path=path)

    def test_plain_text_and_xml(self):
        resp = web_http.Response(200, "OK", "http://x/", {"content-type": "text/plain"}, [], b"linia 1\r\n\r\nlinia 2 https://example.org/a\r\n")
        self.assertEqual(web_render.render_response(resp, web_render.RenderOptions(result_format="text")).text,
                         "linia 1\n\nlinia 2 https://example.org/a")
        links = web_render.render_response(resp, web_render.RenderOptions(result_format="links")).text
        self.assertEqual(links, "https://example.org/a")
        found = web_render.render_response(resp, web_render.RenderOptions(find="linia 2", find_context=0)).text
        self.assertEqual(found, "linia 2 https://example.org/a")
        xml = web_http.Response(200, "OK", "http://x/", {"content-type": "application/rss+xml"}, [], b"<rss><item>a</item></rss>")
        self.assertEqual(web_render.render_response(xml, web_render.RenderOptions()).text, "<rss><item>a</item></rss>")


class PaginationTests(unittest.TestCase):
    def test_pages_reassemble_without_losing_text(self):
        text = "\n".join(f"wiersz {i} zażółć gęślą jaźń" for i in range(300))
        data, offset, pages = text.encode(), 0, []
        while True:
            chunk, nxt, omitted, total = web_render.paginate(text, offset, 500)
            self.assertLessEqual(len(chunk.encode()), 500)
            pages.append(chunk)
            if not nxt:
                self.assertEqual(omitted, 0)
                break
            self.assertGreater(omitted, 0)
            self.assertIn(data[offset + len(chunk.encode()):nxt], (b"", b"\n"))
            offset = nxt
        self.assertEqual("\n".join(pages), text)
        self.assertEqual(total, len(data))

    def test_multibyte_boundaries(self):
        text = "ż" * 1000
        offset, collected = 0, ""
        while True:
            chunk, nxt, _, _ = web_render.paginate(text, offset, 101)
            collected += chunk
            if not nxt:
                break
            offset = nxt
        self.assertEqual(collected, text)
        chunk, _, _, _ = web_render.paginate(text, 1, 10)
        self.assertEqual(chunk, "ż" * 5)

    def test_offset_beyond_text(self):
        with self.assertRaises(web_http.WebError):
            web_render.paginate("abc", 10, 100)
        self.assertEqual(web_render.paginate("", 0, 100)[0], "")


class JsonSelectTests(unittest.TestCase):
    def test_quoted_and_negative_keys(self):
        data = {"a.b": [10, 20, 30], "c": {"d": None}}
        self.assertEqual(web_render.json_select(data, '["a.b"][-1]'), 30)
        self.assertEqual(web_render.json_select(data, "c.d"), None)
        self.assertEqual(web_render.json_select(data, '["a.b"][*]'), [10, 20, 30])

    def test_literal_star_in_key_stays_scalar(self):
        """POPR-3: dosłowna gwiazdka w kluczu nie jest wieloznacznikiem [*] — wynik jest skalarem, nie listą."""
        self.assertEqual(web_render.json_select({"a*b": 42}, '["a*b"]'), 42)
        self.assertEqual(web_render.json_select({"a*b": 42}, "a*b"), 42)
        self.assertEqual(web_render.json_select({"x": [1, 2]}, "x[*]"), [1, 2])


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
