# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/files/tests/test_files_preview_limits.py
# Responsibility:   Testy regresji podglądu zmian.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy regresji podglądu zmian: pomijanie diffu (rozmiar, sekrety, binaria), długie nazwy, tryby SearchContent, oznaczenie `.py`."""
from __future__ import annotations

import base64
import time
import unittest
from unittest import mock

import test_files_mcp as base
from danaco_core import preview
from danaco_files import write_tools
from test_files_preview import PreviewCase


class DiffLimitTests(PreviewCase):
    def test_large_file_gets_summary_without_diff_and_without_delay(self):
        old = "".join(f"wiersz {i}\n" for i in range(0, 60000, 2))
        new = "".join(f"wiersz {i}\n" for i in range(1, 60001, 2))
        path = self.put("big.txt", old)
        self.ok("Read", {"file_path": path})
        started = time.monotonic()
        self.ok("Write", {"file_path": path, "content": new, "mode": "overwrite", "diff": "none"})
        self.assertLess(time.monotonic() - started, 5)
        event = self.events("change")[0]
        self.assertIn("diff pominięty: rozmiar", event["summary"])
        self.assertNotIn("diff_ref", event)

    def test_line_stat_is_fast_for_scattered_changes(self):
        old = "\n".join(f"w{i}" for i in range(10000))
        new = "\n".join(f"w{i}" if i % 2 else f"x{i}" for i in range(10000))
        started = time.monotonic()
        write_tools.line_stat(old, new)
        self.assertLess(time.monotonic() - started, 2)

    def test_secret_named_file_has_summary_only(self):
        with mock.patch.object(write_tools.mcp_guard, "is_protected", return_value=False):
            write_tools.emit_change("Write", str(self.work / "prod.credentials.json"), "", "klucz\n")
        event = self.events("change")[0]
        self.assertNotIn("diff_ref", event)
        self.assertIn("plik chroniony", event["summary"])

    def test_protected_path_has_summary_only(self):
        with mock.patch.object(write_tools.mcp_guard, "is_protected", return_value=True):
            write_tools.emit_change("Write", str(self.work / "a.txt"), "", "x\n")
        event = self.events("change")[0]
        self.assertNotIn("diff_ref", event)

    def test_binary_write_reports_size(self):
        path = str(self.work / "b.bin")
        self.ok("Write", {"file_path": path, "content": base64.b64encode(b"\x00\x01\x02").decode(), "encoding": "base64"})
        self.assertEqual(self.events("change")[0]["summary"], "+0 -0, binarny: 3 B")

    def test_identical_overwrite_emits_nothing(self):
        path = self.put("a.txt", "x\n")
        self.ok("Read", {"file_path": path})
        self.ok("Write", {"file_path": path, "content": "x\n", "mode": "overwrite", "skip_if_identical": False})
        self.assertEqual(self.events("change"), [])

    def test_long_file_name_keeps_the_event(self):
        for name in ("a" * 240 + ".txt", "ż" * 120 + ".txt"):
            self.ok("Write", {"file_path": str(self.work / name), "content": "x\n"})
        events = self.events("change")
        self.assertEqual(len(events), 2)
        self.assertTrue(all(event.get("diff_ref") for event in events))

    def test_diff_store_failure_still_emits_event(self):
        with mock.patch.object(preview, "store_diff", side_effect=OSError("ENOSPC")):
            self.ok("Write", {"file_path": str(self.work / "a.txt"), "content": "x\n"})
        event = self.events("change")[0]
        self.assertEqual(event["summary"], "+1 -0")
        self.assertNotIn("diff_ref", event)

    def test_edit_preview_includes_the_producer_header_lines(self):
        path = self.put("m.py", "x = 1\ny = 2\n")
        self.ok("Read", {"file_path": path})
        self.ok("Edit", {"file_path": path, "old_string": "y = 2", "new_string": "y = 3"})
        event = self.events("change")[0]
        self.assertEqual((event["added"], event["removed"]), (4, 1))
        self.assertIn("Danaco Holding Group Sp. z o.o.", self.diff_of(event))


@unittest.skipUnless(base.HAVE_RG, "rg niedostępny")
class GrepModeEventTests(PreviewCase):
    def setUp(self) -> None:
        super().setUp()
        self.put("a.txt", "w w w\nw\nw\nw w\nw\nw\n")
        self.put("b.txt", "w\n")

    def hits(self, mode: str) -> dict:
        self.ok("SearchContent", {"pattern": "w", "path": str(self.work), "output_mode": mode, "sort": "path"})
        return self.events("search")[0]["hits"]

    def test_files_with_matches_lists_paths(self):
        self.assertEqual(self.hits("files_with_matches"), {"count": 2, "first": [f"{self.work}/a.txt", f"{self.work}/b.txt"]})

    def test_count_lists_file_and_number(self):
        hits = self.hits("count")
        self.assertEqual(hits["first"], [f"{self.work}/a.txt:9", f"{self.work}/b.txt:1"])
        self.assertEqual(hits["count"], 10)


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
