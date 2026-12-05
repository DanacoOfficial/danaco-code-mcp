# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/web/tests/test_web_tables.py
# Responsibility:   Testy PW-45.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy PW-45: `result_format=tables` i pole `table` oraz powiadomienia postępu pobrania `Fetch` (lokalny serwer HTTP
z `DANACO_CODE_MCP_WEB_LOCAL_ALLOWED=1`)."""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))

import web_fixtures as fixtures  # noqa: E402
from danaco_web import http as web_http  # noqa: E402
from danaco_web import render as web_render  # noqa: E402
from danaco_web import fetch as SERVER_MODULE  # noqa: E402
from test_web_mcp import WebServerCase  # noqa: E402

PAGES = TESTS / "fixtures" / "web"
LONG_CELL = "x" * 300
BIG_BODY = (b"0123456789abcdef" * 4096) * 32  # Treść ma 2 097 152 B, a testy ustawiają wyższy limit pobierania.
fixtures.STATIC_ROUTES["/tables.html"] = {"body": (PAGES / "tables.html").read_text(encoding="utf-8").replace("LONG_CELL", LONG_CELL).encode()}
fixtures.STATIC_ROUTES["/no-tables.html"] = {"body": (PAGES / "no-tables.html").read_bytes()}
fixtures.STATIC_ROUTES["/big.txt"] = {"body": BIG_BODY, "ctype": "text/plain"}


class TablesTests(WebServerCase):
    def tables(self, **arguments) -> dict:
        return self.fetch("/tables.html", result_format="tables", **arguments)

    def test_tables_main_only(self):
        result = self.tables()
        self.assertFalse(result["isError"])
        raw = self.raw_text(result)
        self.assertRegex(raw, r"\A@ etag=[0-9a-f]+\n")
        text = self.text(result)
        self.assertIn("## Tabela 1 — Cennik\n\n| Plan | Cena | Okres |\n|---|---|---|\n| Mały | 10 zł | a\\|b |", text)
        self.assertIn("## Tabela 2 — Cennik\n\n| kol. 1 | kol. 2 |\n|---|---|\n| Połączone | Połączone |\n| a | b |", text)
        self.assertNotIn("Menu", text)
        self.assertNotIn("Tabela 3", text)
        self.assertIn("x" * 200 + "…", text)
        self.assertNotIn("x" * 201, text)

    def test_main_only_false_returns_three_tables(self):
        text = self.text(self.tables(main_only=False))
        self.assertIn("## Tabela 3", text)
        self.assertNotIn("## Tabela 4", text)
        self.assertIn("| Menu | Start |", text)

    def test_single_table_and_errors(self):
        text = self.text(self.tables(table=2))
        self.assertTrue(text.startswith("## Tabela 2"))
        self.assertNotIn("Plan", text)
        missing = self.tables(table=9)
        self.assertTrue(missing["isError"])
        self.assertIn("ERR not_found: tabela 9; strona ma 2 tabel", self.text(missing))
        wrong = self.fetch("/tables.html", table=1)
        self.assertTrue(wrong["isError"])
        self.assertIn("table wymaga result_format=tables", self.text(wrong))

    def test_page_without_tables(self):
        result = self.fetch("/no-tables.html", result_format="tables")
        self.assertFalse(result["isError"])
        self.assertEqual(self.text(result), "OK 0 tabel")

    def test_pagination_and_unchanged_since(self):
        first = self.tables(max_bytes=300)
        self.assertFalse(first["isError"])
        self.assertRegex(self.text(first), r"…\[\+\d+L, offset=\d+")
        offset = int(self.text(first).split("offset=")[1].split(",")[0].split("]")[0])
        rest = self.text(self.tables(max_bytes=5000, offset=offset))
        self.assertIn("Tabela 2", rest)
        etag = self.tables()["structuredContent"]["etag"]
        self.assertEqual(self.raw_text(self.tables(unchanged_since=etag)), f"= {etag}")

    def test_section_and_find_apply_to_table_blocks(self):
        self.assertTrue(self.text(self.tables(section="Tabela 2")).startswith("## Tabela 2"))
        self.assertIn("Połączone", self.text(self.tables(find="Połączone", find_context=0)))

    def test_markdown_unchanged(self):
        text = self.text(self.fetch("/tables.html", result_format="markdown"))
        self.assertIn("| --- | --- | --- |", text)
        self.assertNotIn("## Tabela", text)

    def test_tables_need_html(self):
        result = self.fetch("/json", result_format="tables")
        self.assertTrue(result["isError"])
        self.assertIn("ERR invalid_argument", self.text(result))

    def test_schema(self):
        properties = self.tools()["Fetch"]["inputSchema"]["properties"]
        self.assertIn("tables", properties["result_format"]["enum"])
        self.assertEqual((properties["table"]["type"], properties["table"]["minimum"]), ("integer", 1))
        self.assertIn("Domyślnie", properties["table"]["description"])


class TableParserTests(unittest.TestCase):
    def render(self, html: str, **options) -> str:
        resp = web_http.Response(200, "OK", "http://x/", {"content-type": "text/html"}, [], html.encode())
        return web_render.render_response(resp, web_render.RenderOptions(result_format="tables", main_only=False, **options)).text

    def test_nested_table_is_flattened_and_th_row_becomes_header(self):
        text = self.render("<table><tr><th>A</th><th>B</th></tr><tr><td><table><tr><td>x</td><td>y</td></tr></table></td><td>z</td></tr></table>")
        self.assertEqual(text, "## Tabela 1\n\n| A | B |\n|---|---|\n| x y | z |")

    def test_short_rows_are_padded_and_heading_is_cut(self):
        text = self.render(f"<h2>{'N' * 100}</h2><table><tr><td>1</td><td>2</td><td>3</td></tr><tr><td>4</td></tr></table>")
        self.assertTrue(text.startswith("## Tabela 1 — " + "N" * 79 + "…\n"))
        self.assertIn("| kol. 1 | kol. 2 | kol. 3 |", text)
        self.assertTrue(text.endswith("| 4 |  |  |"))

    def test_table_without_rows_is_skipped(self):
        self.assertEqual(self.render("<table></table>"), "OK 0 tabel")


class ProgressTests(WebServerCase):
    def call_with_token(self, path: str, token: object = "tok", **arguments) -> tuple[dict, list[dict]]:
        """(wynik, powiadomienia postępu) wywołania z `_meta.progressToken`; serwer sam otwiera kontekst powiadomień."""
        self.out.clear()
        params: dict = {"name": "Fetch", "arguments": dict(url=self.base + path, **arguments)}
        if token is not None:
            params["_meta"] = {"progressToken": token}
        self.server.handle({"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": params}, sync=True)
        notices = [m for m in self.out if m.get("method") == "notifications/progress"]
        return [m for m in self.out if "result" in m][0]["result"], notices

    def run_fetch(self, **env: str) -> list[dict]:
        os.environ["DANACO_CODE_MCP_WEB_FETCH_MAX_BYTES"] = "4000000"
        os.environ["DANACO_CODE_MCP_CORE_PROGRESS_AFTER_MS"] = "0"
        os.environ["DANACO_CODE_MCP_CORE_PROGRESS_INTERVAL_MS"] = "100"
        os.environ.update(env)
        result, notices = self.call_with_token("/big.txt", result_format="raw", cache="bypass")
        self.assertFalse(result["isError"])
        return notices

    def test_progress_when_threshold_is_zero(self):
        messages = self.run_fetch(DANACO_CODE_MCP_WEB_PROGRESS_MIN_BYTES="0")
        self.assertGreaterEqual(len(messages), 1)
        texts = [m["params"]["message"] for m in messages]
        self.assertTrue(all(text.startswith("pobieram 127.0.0.1 · ") and "MB" in text for text in texts), texts)
        values = [m["params"]["progress"] for m in messages]
        self.assertEqual(values, sorted(set(values)))
        self.assertEqual(messages[-1]["params"]["total"], len(BIG_BODY))

    def test_no_progress_below_threshold(self):
        self.assertEqual(self.run_fetch(DANACO_CODE_MCP_WEB_PROGRESS_MIN_BYTES="10000000"), [])

    def test_retry_notification(self):
        os.environ.update({"DANACO_CODE_MCP_CORE_PROGRESS_AFTER_MS": "0", "DANACO_CODE_MCP_WEB_FETCH_RETRIES": "2"})
        _result, notices = self.call_with_token("/flaky", cache="bypass")
        self.assertEqual([m["params"]["message"] for m in notices], ["ponawiam (2/3) po 503"])

    def test_no_notifications_without_token(self):
        os.environ.update({"DANACO_CODE_MCP_CORE_PROGRESS_AFTER_MS": "0", "DANACO_CODE_MCP_WEB_PROGRESS_MIN_BYTES": "0"})
        _result, notices = self.call_with_token("/big.txt", token=None, result_format="raw", cache="bypass")
        self.assertEqual(notices, [])

    def test_hooks_are_empty_without_call_context(self):
        self.assertEqual(SERVER_MODULE._progress_hooks("http://127.0.0.1/"), {})

    def test_message_without_content_length(self):
        self.assertEqual(SERVER_MODULE._progress_message("h", 1572864, None), "pobieram h · 1,5 MB")
        self.assertEqual(SERVER_MODULE._progress_message("h", 1048576, 2097152), "pobieram h · 1,0 MB z 2,0 MB")


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
