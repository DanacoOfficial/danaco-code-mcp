# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/files/tests/test_files_read_symbols.py
# Responsibility:   Testy `Read`.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy `Read`: `syntax=symbols`, powiadomienia postępu (PDF jako obrazy, odczyt wielu plików, ticker) i odnośnik do pliku źródłowego.

Serwer plików działa w procesie testu na rdzeniu `mcp_core`; powiadomienia trafiają do tej samej listy co odpowiedzi.
"""
from __future__ import annotations

import os
import re
import sys
import unittest
from pathlib import Path
from unittest import mock


from danaco_files import ops
from danaco_files import read_tools as tools
from danaco_core import mcp_core as core
from danaco_core import mcp_notify
import test_files_mcp as files_tests

FIXTURES = Path(__file__).resolve().parent / "fixtures"
SNAPSHOT_FIXTURES = Path(__file__).resolve().parent / "snapshots" / "fixtures"
SNAPSHOT_RESULTS = Path(__file__).resolve().parent / "snapshots" / "results"
PROGRESS_ENV = {"DANACO_CODE_MCP_CORE_PROGRESS_AFTER_MS": "0", "DANACO_CODE_MCP_CORE_PROGRESS_INTERVAL_MS": "0"}
HAVE_PDF_IMAGES = bool(ops.find_program("pdfinfo") and ops.find_program("pdftoppm"))


def links_of(result: dict) -> list[dict]:
    return [block for block in result["content"] if block["type"] == "resource_link"]


class ReadCase(files_tests.FilesCase):
    def module_path(self) -> str:
        return self.put("symbols_module.py", (FIXTURES / "symbols_module.py").read_bytes())

    def call_with_token(self, arguments: dict, env: dict | None = None, token: object = "tok") -> tuple[dict, list[dict]]:
        """Zwraca parę (odpowiedź, powiadomienia postępu) jednego wywołania `Read` z `progressToken`; odstęp i próg czasu zerowane przez środowisko."""
        self.out.clear()
        params = {"name": "Read", "arguments": arguments, "_meta": {"progressToken": token}}
        with mock.patch.dict(os.environ, env if env is not None else PROGRESS_ENV), mock.patch.object(mcp_notify, "MIN_INTERVAL_MS", 0):
            self.server.handle({"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": params}, sync=True)
        notes = [message["params"] for message in self.out if message.get("method") == "notifications/progress"]
        responses = [message["result"] for message in self.out if "result" in message]
        self.assertEqual(len(responses), 1, self.out)
        return responses[0], notes


class SymbolsTests(ReadCase):
    def test_python_module_lists_only_symbols_with_line_numbers(self):
        result = self.ok("Read", {"file_path": self.module_path(), "syntax": "symbols"})
        raw = core.strip_mark(result["content"][0]["text"])
        self.assertRegex(raw.split("\n")[0], r"^@ etag=[0-9a-f]+$")
        rows = files_tests.strip_etag(raw).split("\n")
        self.assertEqual(len(rows), 6, rows)
        patterns = (r"class A", r"def A\.m\(self, x\)", r"class B", r"def f\(a, b=1\)", r"def g\(\)", r"async def h\(\*items, key=None\)")
        for row, pattern in zip(rows, patterns):
            self.assertRegex(row, rf"^\d+: {pattern}$")
        numbers = [int(row.split(":")[0]) for row in rows]
        self.assertEqual(numbers, sorted(numbers))
        self.assertEqual(result["structuredContent"]["outline"], "ast")
        for hidden in ("Dokumentacja", "return", "BODY_MARKER", "tekst, który"):
            self.assertNotIn(hidden, raw)

    def test_line_numbers_point_at_the_definitions(self):
        path = self.module_path()
        lines = Path(path).read_text(encoding="utf-8").split("\n")
        for row in self.body("Read", {"file_path": path, "syntax": "symbols"}).split("\n"):
            number, text = row.split(": ", 1)
            self.assertIn(text.split("(")[0].split(".")[-1].split(" ")[-1], lines[int(number) - 1])

    def test_outline_is_identical_to_the_pw_01_snapshot(self):
        path = self.put("sample_module.py", (SNAPSHOT_FIXTURES / "sample_module.py").read_bytes())
        stored = (SNAPSHOT_RESULTS / "Read-08.txt").read_text(encoding="utf-8").split("\n", 2)[2]
        self.assertEqual(self.body("Read", {"file_path": path, "syntax": "outline"}), stored)

    def test_non_python_file_gives_the_same_message_as_outline(self):
        path = self.put("notatki.txt", "wstęp\nclass Z\nkoniec\n")
        outline = self.body("Read", {"file_path": path, "syntax": "outline"})
        self.assertEqual(self.body("Read", {"file_path": path, "syntax": "symbols"}), outline)
        empty = self.put("pusty.txt", "tekst bez symboli\n")
        self.assertEqual(self.body("Read", {"file_path": empty, "syntax": "symbols"}),
                         self.body("Read", {"file_path": empty, "syntax": "outline"}))

    def test_unknown_value_is_an_argument_error(self):
        """Ścieżka `ToolSpec` zgłasza `ArgumentError` jako kod `invalid_argument` z komunikatem o polu (napis „Błąd argumentów:” dotyczy serwerów krotkowych)."""
        result = self.result("Read", {"file_path": self.module_path(), "syntax": "x"})
        self.assertTrue(result["isError"])
        self.assertEqual(result["structuredContent"]["error"]["code"], "invalid_argument")
        self.assertIn("Pole syntax przyjmuje wyłącznie wartości: outline, symbols; podano 'x'.", result["structuredContent"]["error"]["message"])

    def test_symbols_win_over_symbol_like_outline(self):
        path = self.module_path()
        both = self.body("Read", {"file_path": path, "syntax": "symbols", "symbol": "A"})
        self.assertEqual(both, self.body("Read", {"file_path": path, "syntax": "symbols"}))
        self.assertEqual(self.body("Read", {"file_path": path, "syntax": "outline", "symbol": "A"}),
                         self.body("Read", {"file_path": path, "syntax": "outline"}))

    def test_python_file_with_a_syntax_error_falls_back_to_outline(self):
        path = self.put("zepsuty.py", "def broken(:\n    pass\nclass K:\n    pass\n")
        self.assertEqual(self.body("Read", {"file_path": path, "syntax": "symbols"}),
                         self.body("Read", {"file_path": path, "syntax": "outline"}))

    def test_empty_python_file_returns_zero_like_outline(self):
        path = self.put("pusty.py", "x = 1\n")
        self.assertEqual(self.body("Read", {"file_path": path, "syntax": "symbols"}), "0")

    def test_read_is_recorded_as_partial(self):
        path = self.module_path()
        self.ok("Read", {"file_path": path, "syntax": "symbols"})
        self.assertIn("syntax", tools.tool_specs()["Read"].definition("standard")["inputSchema"]["properties"])


class SymbolRowsTests(unittest.TestCase):
    def test_qualified_names_nesting_decorators_and_bases(self):
        source = ("import functools\n\n\nclass Base:\n    pass\n\n\nclass Child(Base, metaclass=type):\n    @functools.cache\n"
                  "    def method(self, *, flag=True):\n        def inner(z):\n            return z\n        return inner\n\n\n"
                  "async def runner(a: int = 0) -> None:\n    pass\n")
        self.assertEqual(ops.python_symbol_rows(source), [
            "4: class Base", "8: class Child(Base)", "9: def Child.method(self, *, flag=True)",
            "11: def Child.method.inner(z)", "16: async def runner(a: int=0)"])

    def test_long_argument_lists_are_shortened(self):
        source = "def wide(" + ", ".join(f"argument_{index}=None" for index in range(12)) + "):\n    pass\n"
        row = ops.python_symbol_rows(source)[0]
        self.assertTrue(row.endswith("…)"), row)
        self.assertLessEqual(len(row), 100)

    def test_syntax_error_is_raised_to_the_caller(self):
        with self.assertRaises(SyntaxError):
            ops.python_symbol_rows("def broken(:\n")


class SchemaTests(unittest.TestCase):
    def test_syntax_enum_and_description_keep_the_level_and_the_limit(self):
        spec = tools.tool_specs()["Read"]
        for level in ("standard", "full"):
            syntax = spec.definition(level)["inputSchema"]["properties"]["syntax"]
            self.assertEqual(syntax["enum"], ["outline", "symbols"])
            self.assertIn("symbols zwraca wyłącznie listę funkcji i klas Pythona z numerami wierszy (bez treści)", syntax["description"])
        self.assertNotIn("syntax", spec.definition("basic")["inputSchema"]["properties"])
        self.assertLessEqual(len(spec.definition("full")["description"]), core.DESCRIPTION_MAX_CHARS)
        self.assertIn("syntax=symbols", spec.definition("full")["description"])


@unittest.skipUnless(HAVE_PDF_IMAGES, "pdfinfo/pdftoppm niedostępne")
class PdfProgressTests(ReadCase):
    def setUp(self) -> None:
        super().setUp()
        self.pdf = self.put("trzy.pdf", (FIXTURES / "three_pages.pdf").read_bytes())

    def test_each_rendered_page_is_reported(self):
        result, notes = self.call_with_token({"file_path": self.pdf, "pdf_mode": "image"})
        self.assertFalse(result["isError"], result)
        self.assertEqual([note["message"] for note in notes], [f"renderuję stronę {index} z 3" for index in (1, 2, 3)])
        self.assertEqual([(note["progress"], note["total"]) for note in notes], [(1, 3), (2, 3), (3, 3)])
        self.assertEqual({note["progressToken"] for note in notes}, {"tok"})
        self.assertEqual([block["type"] for block in result["content"]], ["text", "image", "image", "image", "resource_link"])

    def test_limit_of_pages_sets_the_total(self):
        _result, notes = self.call_with_token({"file_path": self.pdf, "pdf_mode": "image"},
                                             {**PROGRESS_ENV, "DANACO_CODE_MCP_FILES_READ_PDF_IMAGE_PAGES": "2"})
        self.assertEqual([note["message"] for note in notes], ["renderuję stronę 1 z 2", "renderuję stronę 2 z 2"])

    def test_without_token_or_before_the_threshold_nothing_is_sent(self):
        self.out.clear()
        self.ok("Read", {"file_path": self.pdf, "pdf_mode": "image"})
        self.assertEqual([m for m in self.out if m.get("method") == "notifications/progress"], [])
        _result, notes = self.call_with_token({"file_path": self.pdf, "pdf_mode": "image"}, {"DANACO_CODE_MCP_CORE_PROGRESS_AFTER_MS": "60000"})
        self.assertEqual(notes, [])

    def test_text_is_not_changed_by_progress(self):
        quiet = self.ok("Read", {"file_path": self.pdf, "pdf_mode": "image"})["content"][0]["text"]
        loud, _notes = self.call_with_token({"file_path": self.pdf, "pdf_mode": "image"})
        self.assertEqual(quiet, loud["content"][0]["text"])

    def test_pdf_result_links_to_the_source_file(self):
        result = self.ok("Read", {"file_path": self.pdf, "pdf_mode": "image"})
        self.assertEqual([(b["uri"], b["description"]) for b in links_of(result)], [(Path(self.pdf).as_uri(), "plik źródłowy")])
        text_mode = self.ok("Read", {"file_path": self.pdf})
        self.assertEqual(links_of(text_mode)[0]["uri"], Path(self.pdf).as_uri())

    def test_ticker_wraps_long_text_pdf(self):
        calls: list = []

        @mock.patch.object(tools, "READ_BUSY_PDF_PAGES", 2)
        def run() -> None:
            with mock.patch.object(tools.notify, "ticker", side_effect=lambda fn, *a, **k: calls.append(fn) or mock.MagicMock()):
                self.ok("Read", {"file_path": self.pdf})

        run()
        self.assertEqual(len(calls), 1)
        self.assertRegex(calls[0](), r"^przetwarzam trzy\.pdf · \d\d:\d\d:\d\d$")
        with mock.patch.object(tools.notify, "ticker") as ticker:
            self.ok("Read", {"file_path": self.pdf})
        ticker.assert_not_called()


class BatchProgressTests(ReadCase):
    def setUp(self) -> None:
        super().setUp()
        self.paths = [self.put(f"{name}.txt", f"treść {name}\n") for name in ("a", "b", "c", "d")]

    def test_every_file_is_announced_with_its_name(self):
        first, others = self.paths[3], self.paths[:3]
        result, notes = self.call_with_token({"paths": others, "file_path": first})
        self.assertFalse(result["isError"], result)
        self.assertEqual([note["message"] for note in notes],
                         ["czytam 1/4: d.txt", "czytam 2/4: a.txt", "czytam 3/4: b.txt", "czytam 4/4: c.txt"])
        self.assertEqual([(note["progress"], note["total"]) for note in notes], [(1, 4), (2, 4), (3, 4), (4, 4)])

    def test_fast_batch_is_silent_before_the_threshold(self):
        _result, notes = self.call_with_token({"paths": self.paths[:3], "file_path": self.paths[3]}, {})
        self.assertEqual(notes, [])

    def test_batch_text_is_not_changed_by_progress(self):
        arguments = {"paths": self.paths[:3], "file_path": self.paths[3]}
        quiet = self.ok("Read", arguments)["content"][0]["text"]
        loud, _notes = self.call_with_token(arguments)
        self.assertEqual(quiet, loud["content"][0]["text"])

    def test_batch_links_only_image_and_pdf_sources(self):
        image = self.put("obraz.png", files_tests.png_bytes())
        result = self.ok("Read", {"file_path": self.paths[0], "paths": [image]})
        self.assertEqual([block["uri"] for block in links_of(result)], [Path(image).as_uri()])
        text_only = self.ok("Read", {"file_path": self.paths[0], "paths": self.paths[1:3]})
        self.assertEqual(links_of(text_only), [])


class ImageTests(ReadCase):
    def test_image_result_has_text_image_and_source_link(self):
        path = self.put("obraz.png", files_tests.png_bytes())
        result = self.ok("Read", {"file_path": path})
        self.assertEqual([block["type"] for block in result["content"]], ["text", "image", "resource_link"])
        link = result["content"][2]
        self.assertEqual((link["uri"], link["name"], link["mimeType"], link["description"]),
                         (Path(path).as_uri(), "obraz.png", "image/png", "plik źródłowy"))
        self.assertTrue(link["uri"].startswith("file:///"))

    def test_text_file_has_no_source_link(self):
        self.assertEqual([b["type"] for b in self.ok("Read", {"file_path": self.put("a.txt", "x\n")})["content"]], ["text"])

    def test_unchanged_result_has_no_blocks(self):
        path = self.put("obraz.png", files_tests.png_bytes())
        first = core.strip_mark(self.ok("Read", {"file_path": path})["content"][0]["text"])
        etag = re.match(r"@ etag=([0-9a-f]+)", first).group(1)
        again = self.ok("Read", {"file_path": path, "unchanged_since": etag})
        self.assertEqual([block["type"] for block in again["content"]], ["text"])
        self.assertEqual(core.strip_mark(again["content"][0]["text"]), f"= {etag}")

    def test_describe_mode_keeps_the_source_link(self):
        path = self.put("obraz.png", files_tests.png_bytes())
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_FILES_READ_IMAGE_MODE": "describe"}):
            result = self.ok("Read", {"file_path": path})
        self.assertEqual([block["type"] for block in result["content"]], ["text", "resource_link"])

    def test_large_image_is_wrapped_by_the_ticker(self):
        path = self.put("obraz.png", files_tests.png_bytes())
        calls: list = []
        with mock.patch.object(tools, "READ_BUSY_IMAGE_BYTES", 10), \
                mock.patch.object(tools.notify, "ticker", side_effect=lambda fn, *a, **k: calls.append(fn) or mock.MagicMock()):
            self.ok("Read", {"file_path": path})
        self.assertEqual(len(calls), 1)
        self.assertRegex(calls[0](), r"^przetwarzam obraz\.png · \d\d:\d\d:\d\d$")
        with mock.patch.object(tools.notify, "ticker") as ticker:
            self.ok("Read", {"file_path": path})
        ticker.assert_not_called()


class ClockTests(unittest.TestCase):
    def test_clock_format(self):
        self.assertEqual([tools._read_clock(value) for value in (0, 59.9, 61, 3725)], ["00:00:00", "00:00:59", "00:01:01", "01:02:05"])

    def test_inactive_busy_block_is_a_plain_context(self):
        with tools._read_busy("/a/b.pdf", False):
            pass


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
