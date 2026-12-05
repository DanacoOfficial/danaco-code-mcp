# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/files/tests/test_files_glob_sizes.py
# Responsibility:   Testy `SearchFile` (PW-31).
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy `SearchFile` (PW-31): widok `view=sizes` (agregacja rozmiarów według katalogów, `razem`, `count_only`, `type=d`, stronicowanie
kursorem) oraz powiadomienia postępu przeszukiwania (`przeszukuję · … wpisów · … trafień · hh:mm:ss`)."""
from __future__ import annotations

import os
import re
import sys
import unittest
from pathlib import Path
from unittest import mock


from danaco_files import search  # noqa: E402
from danaco_core import mcp_core as core  # noqa: E402
import test_files_mcp as base  # noqa: E402

CURSOR_LINE = re.compile(r"^…\[\+(\d+)L, cursor=(\S+)\]$")


def cells(row: str) -> list[str]:
    """Wiersz widoku sizes rozbity na (rozmiar z jednostką, liczba plików, ścieżka); rozmiar `1,1 kB` zawiera spację."""
    found = re.fullmatch(r"\s*(\d+(?:,\d)? (?:B|kB|MB|GB|TB)) (\d+)  (.+)", row)
    assert found, row
    return list(found.groups())


class SizesCase(base.FilesCase):
    def make_tree(self) -> str:
        """Tworzy katalog a z 3 plikami po 100 B (300 B), katalog b z 1 plikiem 1000 B i katalog c w b z 2 plikami po 50 B."""
        for index in range(3):
            self.put(f"tree/a/f{index}.txt", "x" * 100)
        self.put("tree/b/big.bin", "y" * 1000)
        for index in range(2):
            self.put(f"tree/b/c/s{index}.txt", "z" * 50)
        return str(self.work / "tree")

    def sizes(self, **extra) -> list[str]:
        return self.body("SearchFile", {"pattern": "**/*", "path": self.make_tree(), "view": "sizes", "path_style": "relative", **extra}).split("\n")


class SizesViewTests(SizesCase):
    def test_rows_per_directory_descending_with_total(self):
        lines = self.sizes()
        self.assertEqual([cells(line)[1:] for line in lines[:-1]], [["3", "b"], ["3", "a"]])
        self.assertEqual([cells(line)[0] for line in lines[:-1]], ["1,1 kB", "300 B"], "b zawiera katalog c: 1000 + 2 × 50 B")
        self.assertEqual(lines[-1], "razem: 1,4 kB w 6 plikach")

    def test_size_column_is_right_aligned(self):
        lines = self.sizes()[:-1]
        self.assertEqual(len({len(line.split("  ")[0]) for line in lines}), 1)
        self.assertTrue(lines[1].startswith(" 300 B"))

    def test_group_depth_two_adds_nested_directory_row(self):
        lines = self.sizes(group_depth=2)
        self.assertEqual([cells(line)[2] for line in lines[:-1]], ["b", "a", "b/c"])
        self.assertEqual(cells(lines[-2]), ["100 B", "2", "b/c"])
        self.assertEqual(lines[-1], "razem: 1,4 kB w 6 plikach")

    def test_absolute_path_style_is_the_default(self):
        root = self.make_tree()
        lines = self.body("SearchFile", {"pattern": "**/*", "path": root, "view": "sizes"}).split("\n")
        self.assertEqual([cells(line)[2] for line in lines[:-1]], [f"{root}/b", f"{root}/a"])

    def test_files_in_root_form_a_dot_row(self):
        root = self.make_tree()
        self.put("tree/top.txt", "t" * 10)
        lines = self.body("SearchFile", {"pattern": "**/*", "path": root, "view": "sizes", "path_style": "relative"}).split("\n")
        self.assertEqual(cells(lines[-2]), ["10 B", "1", "."])
        self.assertEqual(lines[-1], "razem: 1,4 kB w 7 plikach")

    def test_sizes_follow_filters_of_the_pattern_not_the_whole_directory(self):
        root = self.make_tree()
        lines = self.body("SearchFile", {"pattern": "**/*.txt", "path": root, "view": "sizes", "path_style": "relative"}).split("\n")
        self.assertEqual([cells(line)[1:] for line in lines[:-1]], [["3", "a"], ["2", "b"]])
        self.assertEqual(lines[-1], "razem: 400 B w 5 plikach")
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_SCHEMA_LEVEL": "full"}):  # Pole min_size ma poziom full.
            lines = self.body("SearchFile", {"pattern": "**/*", "path": root, "view": "sizes", "min_size": "100", "path_style": "relative"}).split("\n")
        self.assertEqual(lines[-1], "razem: 1,3 kB w 4 plikach")

    def test_count_only_returns_only_the_total_line(self):
        self.assertEqual(self.sizes(count_only=True), ["razem: 1,4 kB w 6 plikach"])

    def test_empty_result_returns_zero_total(self):
        root = self.make_tree()
        self.assertEqual(self.body("SearchFile", {"pattern": "**/*.none", "path": root, "view": "sizes"}), "razem: 0 B w 0 plikach")

    def test_type_directory_is_an_argument_error(self):
        result = self.result("SearchFile", {"pattern": "**/*", "path": self.make_tree(), "view": "sizes", "type": "d"})
        self.assertTrue(result["isError"])
        self.assertEqual(result["structuredContent"]["error"]["code"], "invalid_argument")  # W narzędziach nowego typu ArgumentError oznacza kod invalid_argument.
        self.assertIn("type=d", core.strip_mark(result["content"][0]["text"]))

    def test_list_and_tree_views_are_unchanged(self):
        root = self.make_tree()
        plain = self.body("SearchFile", {"pattern": "**/*", "path": root})
        self.assertEqual(self.body("SearchFile", {"pattern": "**/*", "path": root, "view": "list"}), plain)
        tree = self.body("SearchFile", {"pattern": "**/*", "path": root, "view": "tree"}).split("\n")
        self.assertIn("b/\t3", tree)
        self.assertIn("  c/\t2", tree)


class SizesPagingTests(SizesCase):
    def test_limit_one_then_cursor_gives_second_row_and_total(self):
        first = self.sizes(limit=1)
        self.assertEqual(len(first), 2)
        self.assertEqual(cells(first[0])[2], "b")
        match = CURSOR_LINE.match(first[1])
        self.assertTrue(match, first[1])
        self.assertEqual(match.group(1), "1")
        second = self.body("SearchFile", {"pattern": "**/*", "path": str(self.work / "tree"), "view": "sizes", "cursor": match.group(2)}).split("\n")
        self.assertEqual(len(second), 2)
        self.assertEqual(cells(second[0])[1:], ["3", "a"])
        self.assertEqual(second[1], "razem: 1,4 kB w 6 plikach")

    def test_offset_skips_rows_and_total_stays_on_the_last_page(self):
        lines = self.sizes(offset=1)
        self.assertEqual(len(lines), 2)
        self.assertEqual(lines[-1], "razem: 1,4 kB w 6 plikach")

    def test_first_page_without_truncation_has_no_cursor_line(self):
        self.assertFalse(any(CURSOR_LINE.match(line) for line in self.sizes()))


class SizesHelpersTests(unittest.TestCase):
    def test_size_text(self):
        for size, text in ((0, "0 B"), (300, "300 B"), (1023, "1023 B"), (1024, "1,0 kB"), (1400, "1,4 kB"), (1048576, "1,0 MB"),
                           (5 * 1024 ** 3, "5,0 GB")):
            with self.subTest(size=size):
                self.assertEqual(search.glob_size_text(size), text)

    def test_groups_depth_and_tie_order(self):
        entries = [{"path": "/r/x/a.txt", "size": 10}, {"path": "/r/x/y/b.txt", "size": 10}, {"path": "/r/z/c.txt", "size": 20}]
        rows, total, count = search.glob_size_groups(entries, "/r", 1)
        self.assertEqual([(r["key"], r["size"], r["files"]) for r in rows], [("x", 20, 2), ("z", 20, 1)])
        self.assertEqual((total, count), (40, 3))
        rows, _, _ = search.glob_size_groups(entries, "/r", 2)
        self.assertIn(("x/y", 10, 1), [(r["key"], r["size"], r["files"]) for r in rows])


class GlobProgressTests(base.FilesCase):
    def test_progress_notification_during_search_of_5000_files(self):
        for index in range(5000):
            self.put(f"many/d{index % 50:02d}/f{index:04d}.txt", "x")
        request = {"jsonrpc": "2.0", "id": 9, "method": "tools/call",
                  "params": {"name": "SearchFile", "arguments": {"pattern": "**/*.txt", "path": str(self.work / "many"), "count_only": True},
                             "_meta": {"progressToken": "glob-p"}}}
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_PROGRESS_AFTER_MS": "0"}):
            self.out.clear()
            self.server.handle(request, sync=True)
        notices = [m for m in self.out if m.get("method") == "notifications/progress"]
        self.assertGreaterEqual(len(notices), 1)
        self.assertTrue(all(m["params"]["progressToken"] == "glob-p" for m in notices))
        self.assertTrue(any(re.fullmatch(r"przeszukuję · \d+ wpisów · \d+ trafień · \d\d:\d\d:\d\d", m["params"]["message"]) for m in notices),
                        [m["params"].get("message") for m in notices])
        response = [m for m in self.out if m.get("id") == 9][0]
        self.assertEqual(core.strip_mark(response["result"]["content"][0]["text"]), "5000")

    def test_on_progress_is_called_every_thousand_entries(self):
        for index in range(2500):
            self.put(f"p/f{index:04d}.txt", "x")
        seen: list[tuple[int, int]] = []
        options = search.GlobOptions(pattern="**/*", root=str(self.work / "p"), types="f", on_progress=lambda s, m: seen.append((s, m)))
        search.glob_search(options, lambda path: False)
        self.assertEqual([s for s, _ in seen], [1000, 2000])
        self.assertTrue(all(0 < m <= s for s, m in seen))

    def test_no_notification_without_token(self):
        self.put("one/a.txt", "x")
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_PROGRESS_AFTER_MS": "0"}):
            self.body("SearchFile", {"pattern": "**/*.txt", "path": str(self.work / "one")})
        self.assertEqual([m for m in self.out if m.get("method") == "notifications/progress"], [])


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
