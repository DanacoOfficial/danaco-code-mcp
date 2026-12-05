# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/web/tests/test_web_mcp.py
# Responsibility:   Testy programu Web (narzędzie Fetch).
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy programu Web (narzędzie Fetch): schemat, wywołania na lokalnym serwerze HTTP, mapowanie błędów, save_to, stronicowanie,
proces stdio serwera Danaco."""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
for entry in ("packages/core/src", "services/web/src"):
    sys.path.insert(0, str(ROOT / entry))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from danaco_core import mcp_core as core  # noqa: E402
from danaco_web import program as web_program  # noqa: E402

import web_fixtures as fixtures  # noqa: E402

ETAG_LINE = re.compile(r"\A@ etag=[0-9a-f]+(\n|\Z)")
CONTROLLED_PREFIXES = ("DANACO_CODE_MCP_", "DANACO_CODE_MCP_", "DANACO_CODE_MCP_", "DANACO_CODE_MCP_")
KEPT_VARIABLES = ("DANACO_CODE_MCP_CORE_RESULTS_DIR", "DANACO_CODE_MCP_CORE_AUDIT_FILE", "DANACO_CODE_MCP_CORE_CACHE_DIR")


class WebServerCase(unittest.TestCase):
    base: str

    @classmethod
    def setUpClass(cls):
        cls.http, cls.base = fixtures.start_server()

    @classmethod
    def tearDownClass(cls):
        cls.http.shutdown()
        cls.http.server_close()

    def setUp(self):
        fixtures.Handler.hits.clear()
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(os.path.realpath(self.tmp.name))
        patcher = mock.patch.dict(os.environ, {
            "TMPDIR": str(self.root), "DANACO_CODE_MCP_CORE_RESULTS_DIR": str(self.root / "out"), "CLAUDE_CODE_SESSION_ID": "sess-web",
            "DANACO_CODE_MCP_CORE_AUDIT_FILE": str(self.root / "audit.jsonl"), "DANACO_CODE_MCP_CORE_CACHE_DIR": str(self.root / "cache")})
        patcher.start()
        self.addCleanup(patcher.stop)
        for name in [n for n in os.environ if n.startswith(CONTROLLED_PREFIXES) and n not in KEPT_VARIABLES]:
            os.environ.pop(name)
        os.environ["DANACO_CODE_MCP_WEB_LOCAL_ALLOWED"] = "1"
        os.environ["DANACO_CODE_MCP_WEB_FETCH_RETRIES"] = "0"
        os.environ["DANACO_CODE_MCP_CORE_STRUCTURED_OUTPUT"] = "1"  # Testy danych czytają kopertę; tryb domyślny: DefaultOutputTests.
        self.out: list = []
        self.server = core.Server("web", web_program.VERSION, web_program.tool_definitions, web_program.instructions,
                                  area="WEB", emit=self.out.append)
        self.addCleanup(self.tmp.cleanup)

    def call(self, name: str, arguments: dict) -> dict:
        self.out.clear()
        self.server.handle({"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": name, "arguments": arguments}}, sync=True)
        self.assertEqual(len(self.out), 1)
        return self.out[0]["result"]

    def fetch(self, path: str, **arguments) -> dict:
        return self.call("Fetch", dict(url=self.base + path, **arguments))

    def text(self, result: dict) -> str:
        """Tekst wyniku bez pierwszego wiersza `@ etag=…` (tryb domyślny); sam wiersz sprawdza `raw_text`."""
        return ETAG_LINE.sub("", self.raw_text(result), count=1)

    @staticmethod
    def raw_text(result: dict) -> str:
        return str(core.strip_mark(result["content"][0]["text"]))

    def tools(self) -> dict:
        self.out.clear()
        self.server.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}, sync=True)
        return {tool["name"]: tool for tool in self.out[0]["result"]["tools"]}


class SchemaTests(WebServerCase):
    def test_program_registers_fetch_and_search(self):
        self.assertEqual(list(self.tools()), ["Fetch", "SearchWeb"])

    def test_search_can_be_disabled_by_variable(self):
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_WEB_SEARCH_ENABLED": "0"}):
            self.assertEqual(list(self.tools()), ["Fetch"])

    def test_fetch_schema(self):
        tool = self.tools()["Fetch"]
        schema = tool["inputSchema"]
        self.assertEqual(schema["required"], ["url"])
        self.assertIs(schema["additionalProperties"], False)
        for field in ("url", "method", "result_format", "main_only", "section", "find", "json_path", "max_bytes", "offset",
                      "follow_redirects", "cache", "headers", "format", "save_to", "unchanged_since"):
            self.assertIn(field, schema["properties"], field)
        self.assertEqual(schema["properties"]["result_format"]["enum"], ["markdown", "text", "raw", "headers", "links", "headings", "meta", "tables"])
        self.assertNotIn("urls", schema["properties"])
        self.assertTrue(tool["annotations"]["readOnlyHint"])
        self.assertIn("# Instrukcje", tool["description"])
        self.assertLessEqual(len(tool["description"]), core.DESCRIPTION_MAX_CHARS)
        self.assertLessEqual(len(tool["description"].split("\n", 1)[0]), 160)
        for field, definition in schema["properties"].items():
            self.assertRegex(definition["description"], r"^[A-ZĄĆĘŁŃÓŚŹŻ].*[.)]$", field)
            if field != "url":
                self.assertIn("Domyślnie", definition["description"], field)

    def test_defaults_in_descriptions_follow_settings(self):
        os.environ["DANACO_CODE_MCP_WEB_FETCH_PAGE_BYTES"] = "5000"
        os.environ["DANACO_CODE_MCP_WEB_FETCH_RETRIES"] = "3"
        properties = self.tools()["Fetch"]["inputSchema"]["properties"]
        self.assertIn("Domyślnie 5000.", properties["max_bytes"]["description"])
        self.assertIn("Domyślnie 3.", properties["retries"]["description"])

    def test_batch_field_is_hidden_by_default_and_gated(self):
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_WEB_FETCH_BATCH": "1", "DANACO_CODE_MCP_CORE_SCHEMA_LEVEL": "full"}):
            self.assertIn("urls", self.tools()["Fetch"]["inputSchema"]["properties"])
        result = self.fetch("/article", urls=[self.base + "/json"])
        self.assertTrue(result["isError"])
        self.assertIn("ERR invalid_argument", self.text(result))


class FetchToolTests(WebServerCase):
    def test_markdown_result_and_structured_content(self):
        result = self.fetch("/article")
        self.assertFalse(result["isError"])
        text = self.text(result)
        self.assertTrue(text.startswith("# Główny tytuł"))
        self.assertNotIn("Stopka firmy", text)
        data = result["structuredContent"]
        self.assertEqual((data["http_status"], data["content_type"], data["charset"], data["title"]),
                         (200, "text/html", "utf-8", "Tytuł strony"))
        self.assertTrue(data["etag"])
        self.assertNotIn("url", data)

    def test_unchanged_since_returns_no_content(self):
        etag = self.fetch("/article")["structuredContent"]["etag"]
        result = self.fetch("/article", unchanged_since=etag)
        self.assertEqual(self.text(result), f"= {etag}")
        self.assertTrue(result["structuredContent"]["unchanged"])

    def test_default_result_starts_with_the_etag_line_that_unchanged_since_accepts(self):
        first = self.fetch("/article")
        line = self.raw_text(first).split("\n")[0]
        self.assertEqual(line, f"@ etag={first['structuredContent']['etag']}")
        again = self.fetch("/article", unchanged_since=line.split("=", 1)[1])
        self.assertEqual(self.raw_text(again), f"= {line.split('=', 1)[1]}")
        self.assertEqual(core.strip_mark(self.fetch("/article", fields=["etag"])["content"][0]["text"]), f"etag={line.split('=', 1)[1]}")
        self.assertFalse(self.raw_text(self.fetch("/article", verbosity="quiet")).startswith("@ etag="))
        self.assertTrue(self.raw_text(self.fetch("/article", verbosity="verbose")).startswith("@ web_fetch "))

    def test_cache_state_is_reported(self):
        self.fetch("/etag")
        self.assertEqual(self.fetch("/etag")["structuredContent"]["cache"], "hit")
        self.assertEqual(len(fixtures.Handler.hits), 1)

    def test_pagination_with_offset(self):
        first = self.fetch("/long", max_bytes=600, result_format="text")
        lines = self.text(first).split("\n")
        next_offset = first["structuredContent"]["next_offset"]
        self.assertRegex(lines[-1], rf"^…\[\+\d+L, offset={next_offset}, file=\S+\]$")
        full_file = Path(lines[-1].rsplit("file=", 1)[1].rstrip("]"))
        self.assertIn("Akapit numer 399", full_file.read_text(encoding="utf-8"))
        second = self.fetch("/long", max_bytes=600, result_format="text", offset=next_offset)
        self.assertNotEqual(self.text(second).split("\n")[0], lines[0])
        self.assertEqual(second["structuredContent"]["offset"], next_offset)
        self.assertRegex(self.text(second).split("\n")[-1], r"^…\[\+\d+L, offset=\d+\]$")

    def test_max_bytes_above_page_limit_is_rejected(self):
        self.assertRegex(self.text(self.fetch("/long", max_bytes=20000)), r"^ERR invalid_argument: ")

    def test_default_page_fits_in_result_limit(self):
        result = self.fetch("/long", result_format="text")
        self.assertLessEqual(len(self.text(result)), 10000)
        self.assertGreater(result["structuredContent"]["next_offset"], 0)

    def test_save_to_writes_full_content(self):
        result = self.fetch("/long", result_format="text", save_to="page.txt", max_bytes=600)
        saved = Path(result["structuredContent"]["saved_to"])
        self.assertTrue(saved.is_file())
        self.assertEqual(saved.stat().st_mode & 0o007, 0)
        self.assertIn("Akapit numer 399", saved.read_text(encoding="utf-8"))
        self.assertTrue(str(saved).startswith(str(self.root / "out")))

    def test_save_to_outside_allowed_roots_is_rejected(self):
        result = self.fetch("/article", save_to="/etc/passwd-copy")
        self.assertTrue(result["isError"])
        self.assertIn("ERR invalid_argument", self.text(result))

    def test_save_to_protected_path_is_denied(self):
        protected = self.root / ".ssh" / "key.txt"
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_SAVE_TO_ROOTS": str(self.root)}):
            result = self.fetch("/article", save_to=str(protected))
        self.assertTrue(result["isError"])
        self.assertFalse(protected.exists())

    def test_http_status_mapping(self):
        expectations = {404: "not_found", 410: "not_found", 429: "limit", 503: "limit", 504: "timeout", 500: "network", 502: "network",
                        418: "invalid_argument", 401: "permission", 403: "permission"}
        for status, code in expectations.items():
            with self.subTest(status=status):
                result = self.fetch(f"/status/{status}")
                self.assertTrue(result["isError"])
                self.assertRegex(self.text(result), rf"^ERR {code}: HTTP {status}")

    def test_status_is_available_through_headers_format(self):
        result = self.fetch("/status/404", result_format="headers")
        self.assertFalse(result["isError"])
        self.assertTrue(self.text(result).startswith("HTTP/1.1 404"))

    def test_ssrf_error_code_and_no_request(self):
        os.environ["DANACO_CODE_MCP_WEB_LOCAL_ALLOWED"] = "0"
        result = self.fetch("/article")
        self.assertTrue(result["isError"])
        self.assertRegex(self.text(result), r"^ERR ssrf_blocked: ")
        self.assertEqual(fixtures.Handler.hits, [])
        self.assertNotIn(self.base, self.text(result))
        for url in ("http://169.254.169.254/latest/meta-data/", "http://[::1]/", "http://10.0.0.1/", "http://0x7f.1/"):
            with self.subTest(url=url):
                self.assertRegex(self.text(self.call("Fetch", {"url": url})), r"^ERR ssrf_blocked: ")

    def test_hosts_denied_setting(self):
        os.environ["DANACO_CODE_MCP_WEB_HOSTS_DENIED"] = "127.0.0.0/8"
        self.assertRegex(self.text(self.fetch("/article")), r"^ERR ssrf_blocked: ")
        os.environ["DANACO_CODE_MCP_WEB_HOSTS_DENIED"] = "::1/128, example.org"
        self.assertRegex(self.text(self.call("Fetch", {"url": "http://[::1]:9/"})), r"^ERR ssrf_blocked: ")

    def test_head_defaults_to_headers_and_rejects_content_formats(self):
        result = self.fetch("/article", method="HEAD")
        self.assertTrue(self.text(result).startswith("HTTP/1.1 200"))
        rejected = self.fetch("/article", method="HEAD", result_format="markdown")
        self.assertRegex(self.text(rejected), r"^ERR invalid_argument: ")

    def test_json_path_and_binary_error(self):
        self.assertEqual(self.text(self.fetch("/json", json_path="items[0].name")), "a")
        self.assertRegex(self.text(self.fetch("/png")), r"^ERR binary: ")

    def test_set_cookie_value_is_not_exposed(self):
        self.assertNotIn("abcdef123456", self.text(self.fetch("/cookie", result_format="headers")))

    def test_invalid_arguments(self):
        cases = [({"url": ""}, "invalid_argument"), ({"url": "ftp://x/"}, "invalid_argument"),
                 ({"url": self.base + "/", "headers": {"Authorization": "Bearer abc"}}, "invalid_argument"),
                 ({"url": self.base + "/article", "section": "brak takiej sekcji"}, "no_match")]
        for arguments, code in cases:
            with self.subTest(arguments=arguments):
                self.assertRegex(self.text(self.call("Fetch", arguments)), rf"^ERR {code}: ")
        unknown = self.call("Fetch", {"url": self.base + "/", "prompt": "streść"})
        self.assertTrue(unknown["isError"])

    def test_disabled_area(self):
        os.environ["DANACO_CODE_MCP_WEB_ENABLED"] = "0"
        self.assertRegex(self.text(self.fetch("/article")), r"^ERR disabled: ")

    def test_batch_fetch_when_enabled(self):
        os.environ["DANACO_CODE_MCP_WEB_FETCH_BATCH"] = "1"
        os.environ["DANACO_CODE_MCP_CORE_SCHEMA_LEVEL"] = "full"
        result = self.fetch("/etag", urls=[self.base + "/json", self.base + "/status/404"], result_format="text")
        text = self.text(result)
        self.assertIn(self.base + "/json\n", text)
        self.assertIn("ERR not_found", text)
        self.assertEqual([row["http_status"] for row in result["structuredContent"]["results"]], [200, 200, 0])
        too_many = self.fetch("/etag", urls=[self.base + f"/json?{i}" for i in range(8)])
        self.assertRegex(self.text(too_many), r"^ERR limit: ")

    def test_clean_output_contract(self):
        for path in ("/article", "/json", "/long"):
            for fmt in ("text", "compact"):
                with self.subTest(path=path, format=fmt):
                    result = self.fetch(path, format=fmt, result_format="raw" if path == "/json" else "text")
                    self.assertNotIn("elapsed_ms", self.text(result))
                    self.assertNotIn("cached=", self.text(result))
        self.assertEqual(core.lint_text(self.text(self.fetch("/json", result_format="raw"))), [])


class DefaultOutputTests(WebServerCase):
    """Domyślnie wynik nie ma structuredContent, a tools/list nie deklaruje outputSchema."""

    def setUp(self):
        super().setUp()
        os.environ.pop("DANACO_CODE_MCP_CORE_STRUCTURED_OUTPUT")

    def test_result_is_plain_text_without_structured_content(self):
        result = self.fetch("/article")
        self.assertNotIn("structuredContent", result)
        self.assertTrue(self.text(result).startswith("# Główny tytuł"))
        audit = self.root / "audit.jsonl"
        self.assertNotIn('"lint"', audit.read_text(encoding="utf-8") if audit.exists() else "")
        self.assertNotIn("outputSchema", self.tools()["Fetch"])

    def test_pagination_line_carries_offset_without_data(self):
        result = self.fetch("/long", max_bytes=600, result_format="text")
        self.assertNotIn("structuredContent", result)
        match = re.search(r"offset=(\d+)", self.text(result).split("\n")[-1])
        self.assertTrue(match)
        second = self.fetch("/long", max_bytes=600, result_format="text", offset=int(match.group(1)))
        self.assertNotEqual(self.text(second).split("\n")[0], self.text(result).split("\n")[0])

    def test_errors_keep_text_form(self):
        result = self.fetch("/status/404")
        self.assertTrue(result["isError"])
        self.assertRegex(self.text(result), r"^ERR not_found: HTTP 404")


class ProcessTests(WebServerCase):
    """Serwer uruchomiony jako osobny proces stdio: filtr środowiska musi przepuścić zmienne DANACO_CODE_MCP_WEB_*."""

    def exchange(self, **extra_env) -> dict:
        messages = [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
                    {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                     "params": {"name": "Fetch", "arguments": {"url": self.base + "/json", "result_format": "raw"}}}]
        env = dict(os.environ, **extra_env)
        completed = subprocess.run([sys.executable, str(ROOT / "services" / "server" / "src" / "mcp_server.py")], input="\n".join(json.dumps(m) for m in messages) + "\n",
                                   text=True, capture_output=True, env=env, timeout=60, check=True)
        return {reply["id"]: reply for reply in map(json.loads, completed.stdout.splitlines())}

    def test_local_allowed_variable_reaches_the_process(self):
        reply = self.exchange(DANACO_CODE_MCP_WEB_LOCAL_ALLOWED="1")[2]["result"]
        self.assertFalse(reply["isError"])
        self.assertEqual(json.loads(ETAG_LINE.sub("", core.strip_mark(reply["content"][0]["text"]), count=1))["total"], 2)

    def test_loopback_is_blocked_in_the_process_by_default(self):
        reply = self.exchange(DANACO_CODE_MCP_WEB_LOCAL_ALLOWED="0")[2]["result"]
        self.assertTrue(reply["isError"])
        self.assertRegex(core.strip_mark(reply["content"][0]["text"]), r"^ERR ssrf_blocked: ")


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
