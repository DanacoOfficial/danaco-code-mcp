# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/files/tests/test_files_read_safety.py
# Responsibility:   Testy bezpieczeństwa i odporności narzędzi odczytu.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy bezpieczeństwa i odporności narzędzi odczytu: pliki nieregularne, filtry czasu przez politykę ścieżek, nazwy plików spoza UTF-8
oraz budżety wyników wyliczane z `MAX_MCP_OUTPUT_TOKENS`."""
from __future__ import annotations

import json
import os
import re
import socket
import subprocess
import sys
import threading
import unittest
from pathlib import Path
from unittest import mock


from danaco_files import ops
from danaco_core import mcp_core as core
import test_files_mcp as base

DEADLINE_S = 15


class SpecialFileTests(base.FilesCase):
    def call_within_deadline(self, name: str, arguments: dict) -> dict:
        """Wywołanie w osobnym wątku; zawieszenie kończy test niepowodzeniem zamiast blokować zestaw."""
        box: list[dict] = []
        worker = threading.Thread(target=lambda: box.append(self.result(name, arguments)), daemon=True)
        worker.start()
        worker.join(DEADLINE_S)
        self.assertFalse(worker.is_alive(), f"{name} nie odpowiedziało w {DEADLINE_S} s")
        return box[0]

    def test_read_rejects_fifo_without_blocking(self):
        fifo = str(self.work / "pipe")
        os.mkfifo(fifo)
        result = self.call_within_deadline("Read", {"file_path": fifo})
        self.assertTrue(result["isError"])
        self.assertEqual(result["structuredContent"]["error"]["code"], "invalid_argument")

    def test_read_rejects_character_device(self):
        result = self.call_within_deadline("Read", {"file_path": "/dev/zero"})
        self.assertEqual(result["structuredContent"]["error"]["code"], "invalid_argument")

    def test_read_rejects_unix_socket(self):
        path = str(self.work / "s.sock")
        with socket.socket(socket.AF_UNIX) as server:
            previous = os.getcwd()
            os.chdir(self.work)  # krótka ścieżka względna: gniazdo UNIX przyjmuje najwyżej 108 znaków
            try:
                server.bind("s.sock")
            finally:
                os.chdir(previous)
            result = self.call_within_deadline("Read", {"file_path": path})
        self.assertEqual(result["structuredContent"]["error"]["code"], "invalid_argument")

    def test_batch_reports_special_file_per_entry(self):
        fifo = str(self.work / "pipe")
        os.mkfifo(fifo)
        regular = self.put("a.txt", "AAA\n")
        text = core.strip_mark(self.call_within_deadline("Read", {"file_path": regular, "paths": [fifo]})["content"][0]["text"])
        self.assertIn("  ERR invalid_argument: ", text)
        self.assertIn("1\tAAA", text)

    def test_scan_file_and_open_regular_refuse_non_regular_objects(self):
        fifo = str(self.work / "pipe")
        os.mkfifo(fifo)
        for target in (fifo, "/dev/zero"):
            with self.subTest(target=target), self.assertRaises(ops.NotRegularFileError):
                ops.scan_file(target)
        with self.assertRaises(ops.NotRegularFileError), mock.patch.object(ops.os, "close", wraps=os.close) as closed:
            try:
                ops.open_regular(fifo)
            finally:
                self.assertEqual(closed.call_count, 1)

    def test_stat_with_hash_does_not_hang_on_fifo(self):
        fifo = str(self.work / "pipe")
        os.mkfifo(fifo)
        result = self.call_within_deadline("Stat", {"paths": [fifo], "columns": ["type", "sha256"]})
        self.assertFalse(result["isError"])
        self.assertIn("o", core.strip_mark(result["content"][0]["text"]))


class EtagLineTests(base.FilesCase):
    """Pierwszy wiersz wyniku `Read` w trybie domyślnym niesie etag, więc `unchanged_since` działa bez dodatkowego wywołania."""

    def setUp(self) -> None:
        super().setUp()
        self.path = self.put("a.txt", "one\ntwo\n")

    def raw(self, **extra) -> dict:
        return self.ok("Read", {"file_path": self.path, **extra})

    def test_default_result_starts_with_the_etag_of_the_result(self):
        result = self.raw()
        first_line = core.strip_mark(result["content"][0]["text"]).split("\n")[0]
        self.assertEqual(first_line, f"@ etag={result['structuredContent']['etag']}")
        self.assertEqual(base.strip_etag(core.strip_mark(result["content"][0]["text"])), "1\tone\n2\ttwo")

    def test_etag_from_the_first_line_gives_an_unchanged_answer_and_a_changed_file_gives_content(self):
        etag = core.strip_mark(self.raw()["content"][0]["text"]).split("\n")[0].split("=", 1)[1]
        self.assertEqual(core.strip_mark(self.raw(unchanged_since=etag)["content"][0]["text"]), f"= {etag}")
        Path(self.path).write_text("one\nTWO\n", encoding="utf-8")
        changed = core.strip_mark(self.raw(unchanged_since=etag)["content"][0]["text"])
        self.assertEqual(base.strip_etag(changed), "1\tone\n2\tTWO")
        self.assertNotEqual(changed.split("\n")[0], f"@ etag={etag}")

    def test_fields_etag_returns_the_etag(self):
        etag = self.raw()["structuredContent"]["etag"]
        self.assertEqual(core.strip_mark(self.raw(fields=["etag"])["content"][0]["text"]), f"etag={etag}")

    def test_quiet_and_json_modes_have_no_etag_line_and_verbose_keeps_its_header(self):
        self.assertFalse(core.strip_mark(self.raw(verbosity="quiet")["content"][0]["text"]).startswith("@ etag="))
        self.assertFalse(core.strip_mark(self.raw(format="json")["content"][0]["text"]).startswith("@ "))
        self.assertRegex(core.strip_mark(self.raw(verbosity="verbose")["content"][0]["text"]).split("\n")[0], r"^@ read \d+ms etag=[0-9a-f]{12} cached=0$")

    def test_other_tools_keep_their_plain_text(self):
        self.assertFalse(core.strip_mark(self.ok("SearchFile", {"pattern": "*", "path": str(self.work)})["content"][0]["text"]).startswith("@ "))

    def test_batch_read_carries_one_etag_line(self):
        other = self.put("b.txt", "x\n")
        text = core.strip_mark(self.raw(paths=[other])["content"][0]["text"])
        self.assertEqual(len(re.findall(r"^@ etag=", text, re.MULTILINE)), 1)

    def test_etag_line_does_not_break_the_page_budget(self):
        path = self.put("long.txt", "".join(f"wiersz numer {i:05d}\n" for i in range(1, 3001)))
        with mock.patch.dict(os.environ, {"MAX_MCP_OUTPUT_TOKENS": "4000"}):
            text = core.strip_mark(self.ok("Read", {"file_path": path})["content"][0]["text"])
        self.assertLessEqual(len(text), 6400)
        self.assertRegex(text.split("\n")[-1], r"^…\[\+\d+L, offset=\d+\]$")


class GlobTimeFilterPolicyTests(base.FilesCase):
    """`newer_than` i `older_than` wskazujące plik wzorcowy przechodzą politykę ścieżek jak każde inne pole ścieżki."""

    def setUp(self) -> None:
        super().setUp()
        self.secret = self.put(".sekrety/key.txt", base.SECRET)
        self.put("a.txt", "x")
        self.public = self.put("reference.txt", "y")

    def glob(self, **extra) -> dict:
        return self.result("SearchFile", {"pattern": "*.txt", "path": str(self.work), **extra})

    def test_protected_reference_file_is_refused_for_both_filters(self):
        missing = str(self.work / ".sekrety" / "absent.txt")
        for key in ("newer_than", "older_than"):
            for reference in (self.secret, missing):
                with self.subTest(key=key, reference=Path(reference).name):
                    result = self.glob(**{key: reference})
                    self.assertTrue(result["isError"])
                    self.assertEqual(result["structuredContent"]["error"]["code"], "protected_path")
                    self.assertNotIn(base.SECRET, str(result))

    def test_denial_does_not_depend_on_existence_of_the_reference(self):
        existing = core.strip_mark(self.glob(newer_than=self.secret)["content"][0]["text"])
        absent = core.strip_mark(self.glob(newer_than=str(self.work / ".sekrety" / "absent.txt"))["content"][0]["text"])
        self.assertEqual(existing, absent)

    def test_public_reference_dates_and_relative_times_still_work(self):
        old = 1_000_000_000
        os.utime(self.work / "a.txt", (old, old))
        self.assertEqual(core.strip_mark(self.glob(newer_than=self.public)["content"][0]["text"]), "0")
        self.assertIn("reference.txt", core.strip_mark(self.glob(older_than="2099-01-01")["content"][0]["text"]))
        self.assertIn("reference.txt", core.strip_mark(self.glob(newer_than="1d")["content"][0]["text"]))

    def test_non_string_filter_value_is_an_argument_error(self):
        result = self.glob(newer_than=5)
        self.assertEqual(result["structuredContent"]["error"]["code"], "invalid_argument")


class NonUtf8NameTests(base.FilesCase):
    """Nazwy plików zapisane poza UTF-8 nie powodują błędu `internal` i nie zrywają odpowiedzi."""

    BAD = b"bad\xff\xfename.txt"

    def setUp(self) -> None:
        super().setUp()
        with open(os.path.join(os.fsencode(self.work), self.BAD), "wb") as stream:
            stream.write(b"needle in a haystack\n")
        self.put("good.txt", "needle\n")

    def test_glob_lists_such_names_with_escaped_bytes(self):
        result = self.ok("SearchFile", {"pattern": "*.txt", "path": str(self.work)})
        text = core.strip_mark(result["content"][0]["text"])
        self.assertIn("bad\\xff\\xfename.txt", text)
        self.assertIn("good.txt", text)
        for pattern in ("bad*", "*name.txt"):
            with self.subTest(pattern=pattern):
                self.assertIn("name.txt", self.body("SearchFile", {"pattern": pattern, "path": str(self.work)}))

    def test_glob_columns_json_and_paging_survive(self):
        columns = self.body("SearchFile", {"pattern": "*.txt", "path": str(self.work), "columns": ["size", "lines"]})
        self.assertIn("bad\\xff\\xfename.txt\t", columns)
        as_json = self.ok("SearchFile", {"pattern": "*.txt", "path": str(self.work), "format": "json"})
        self.assertNotIn("internal", str(as_json))
        first = self.ok("SearchFile", {"pattern": "*.txt", "path": str(self.work), "limit": 1, "sort": "name"})
        cursor = first["structuredContent"]["next_cursor"]
        second = self.ok("SearchFile", {"pattern": "*.txt", "path": str(self.work), "cursor": cursor})
        joined = core.strip_mark(first["content"][0]["text"]) + core.strip_mark(second["content"][0]["text"])
        self.assertIn("bad\\xff\\xfename.txt", joined)
        self.assertIn("good.txt", joined)

    def test_grep_reports_such_files_without_internal_error(self):
        self.assertTrue(base.HAVE_RG, "brak programu rg wymaganego przez test")
        for mode in ("files_with_matches", "content", "count"):
            with self.subTest(mode=mode):
                result = self.ok("SearchContent", {"pattern": "needle", "path": str(self.work), "output_mode": mode})
                self.assertIn("good.txt", core.strip_mark(result["content"][0]["text"]))
                self.assertNotIn("internal", str(result))

    def test_cache_etag_accepts_surrogate_characters(self):
        self.assertEqual(len(core.cache.etag("bad\udcff.txt")), 12)
        self.assertEqual(core.cache.etag("bad\udcff.txt"), core.cache.etag("bad\udcff.txt"))
        self.assertNotEqual(core.cache.etag("bad\udcff.txt"), core.cache.etag("bad\udcfe.txt"))

    def test_scrub_replaces_only_surrogates(self):
        self.assertEqual(core.scrub("a\udcffb\ud800c"), "a\\xffb�c")
        self.assertEqual(core.scrub({"k\udcff": ["x\udc80", ("zażółć", 3)]}), {"k\\xff": ["x\\x80", ("zażółć", 3)]})

    def test_server_process_writes_valid_json_for_such_names(self):
        request = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                   "params": {"name": "SearchFile", "arguments": {"pattern": "*.txt", "path": str(self.work), "format": "json"}}}
        environment = {name: value for name, value in os.environ.items() if not name.startswith(("DANACO_CODE_CLI_TOOLS_", "DANACO_TOOLS_"))}
        done = subprocess.run([sys.executable, str(Path(__file__).resolve().parents[3] / "services" / "server" / "src" / "mcp_server.py")], input=json.dumps(request) + "\n", text=True,
                              capture_output=True, env=environment, timeout=60, check=False)
        self.assertEqual(done.returncode, 0, done.stderr)
        reply = json.loads(done.stdout.splitlines()[0])
        self.assertFalse(reply["result"]["isError"], reply)
        paths = [entry["path"] for entry in json.loads(core.strip_mark(reply["result"]["content"][0]["text"]))["entries"]]
        self.assertTrue(any(path.endswith("bad\\xff\\xfename.txt") for path in paths), paths)


class OutputBudgetTests(base.FilesCase):
    """Przy `MAX_MCP_OUTPUT_TOKENS=4000` (limit 6400 znaków) wiersze stronicowania mieszczą się w odpowiedzi."""

    def setUp(self) -> None:
        super().setUp()
        patcher = mock.patch.dict(os.environ, {"MAX_MCP_OUTPUT_TOKENS": "4000"})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.limit = core.result_limit()

    def test_limit_is_derived_from_the_token_variable(self):
        self.assertEqual(self.limit, 6400)

    def test_read_ends_with_offset_line_and_the_next_page_continues(self):
        path = self.put("long.txt", "".join(f"wiersz numer {i:05d}\n" for i in range(1, 3001)))
        first = self.body("Read", {"file_path": path})
        self.assertLessEqual(len(first), self.limit)
        last = first.split("\n")[-1]
        self.assertRegex(last, r"^…\[\+\d+L, offset=\d+\]$")
        offset = int(last.rsplit("=", 1)[1].rstrip("]"))
        second = self.body("Read", {"file_path": path, "offset": offset, "limit": 3})
        self.assertTrue(second.startswith(f"{offset}\twiersz numer {offset:05d}"))

    def test_read_with_explicit_max_chars_above_the_limit_still_pages(self):
        path = self.put("long.txt", "".join(f"wiersz numer {i:05d}\n" for i in range(1, 3001)))
        text = self.body("Read", {"file_path": path, "max_chars": 10000})
        self.assertLessEqual(len(text), self.limit)
        self.assertIn("offset=", text.split("\n")[-1])

    def test_glob_ends_with_cursor_line_and_the_cursor_works(self):
        for index in range(400):
            self.put(f"d/file-with-a-fairly-long-name-{index:04d}.txt", "x")
        first = self.body("SearchFile", {"pattern": "d/*.txt", "path": str(self.work), "sort": "name"})
        self.assertLessEqual(len(first), self.limit)
        last = first.split("\n")[-1]
        self.assertRegex(last, r"^…\[\+\d+L, cursor=\S+\]$")
        cursor = last.split("cursor=")[1].rstrip("]")
        second = self.body("SearchFile", {"pattern": "d/*.txt", "path": str(self.work), "cursor": cursor})
        self.assertNotIn(first.split("\n")[0], second)

    def test_grep_ends_with_cursor_line(self):
        self.assertTrue(base.HAVE_RG, "brak programu rg wymaganego przez test")
        self.put("m.txt", "".join(f"trafienie numer {i:05d} z dluga trescia wiersza\n" for i in range(1, 1500)))
        text = self.body("SearchContent", {"pattern": "trafienie", "path": str(self.work), "output_mode": "content"})
        self.assertLessEqual(len(text), self.limit)
        self.assertRegex(text.split("\n")[-1], r"^…\[\+\d+L, cursor=\S+\]$")

    def test_glob_lines_column_reads_only_the_shown_page_not_every_match(self):
        """WYD-2: przy kolumnie lines odczyt plików (liczenie wierszy) następuje tylko dla wpisów renderowanej strony, nie dla wszystkich dopasowań."""
        for index in range(200):
            self.put(f"many/f-{index:04d}.txt", "a\nb\nc\n")
        calls: list[str] = []
        original = base.tools._count_lines
        with mock.patch.object(base.tools, "_count_lines", lambda path, size, limit_kb=1024: (calls.append(path), original(path, size, limit_kb))[1]):
            shown = self.body("SearchFile", {"pattern": "many/*.txt", "path": str(self.work), "columns": ["lines"], "limit": 5, "sort": "name"})
        rows = [line for line in shown.split("\n") if "\t" in line]
        self.assertEqual(len(rows), 5)
        self.assertEqual(len(calls), len(rows))
        self.assertLess(len(calls), 200)

    def test_glob_lines_column_renders_only_the_budget_page_without_limit(self):
        """WYD-1: bez pola limit (domyślnie 1000) odczyt plików obejmuje tylko wiersze mieszczące się w budżecie strony, nie całe okno limitu."""
        for index in range(400):
            self.put(f"many/file-with-a-fairly-long-name-{index:04d}.txt", "a\nb\n")
        calls: list[str] = []
        original = base.tools._count_lines
        with mock.patch.object(base.tools, "_count_lines", lambda path, size, limit_kb=1024: (calls.append(path), original(path, size, limit_kb))[1]):
            first = self.body("SearchFile", {"pattern": "many/*.txt", "path": str(self.work), "columns": ["lines"], "sort": "name"})
        rows = [line for line in first.split("\n") if "\t" in line]
        self.assertLessEqual(len(first), self.limit)
        self.assertLess(len(rows), 400)
        self.assertLessEqual(len(calls), len(rows) + 1)

    def test_glob_columns_second_cursor_page_renders_rows_and_reads_only_its_page(self):
        """WYD-2: druga strona kursora z columns odtwarza render z migawki — wiersze z kolumnami, odczyt tylko dla pokazanych wpisów."""
        for index in range(30):
            self.put(f"many/f-{index:02d}.txt", "a\nb\nc\n")
        first = self.ok("SearchFile", {"pattern": "many/*.txt", "path": str(self.work), "columns": ["size", "lines"], "limit": 4, "sort": "name"})
        cursor = first["structuredContent"]["next_cursor"]
        self.assertTrue(cursor)
        calls: list[str] = []
        original = base.tools._count_lines
        with mock.patch.object(base.tools, "_count_lines", lambda path, size, limit_kb=1024: (calls.append(path), original(path, size, limit_kb))[1]):
            second = self.body("SearchFile", {"pattern": "many/*.txt", "path": str(self.work), "columns": ["size", "lines"], "limit": 4, "cursor": cursor})
        rows = [line for line in second.split("\n") if "\t" in line]
        self.assertEqual(len(rows), 4)
        self.assertEqual(len(calls), 4)
        for row in rows:
            self.assertRegex(row, r"^/.*/many/f-\d\d\.txt\t6\t3$")
        self.assertNotIn(core.strip_mark(first["content"][0]["text"]).split("\n")[0], second)


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
