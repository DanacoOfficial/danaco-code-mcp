# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/files/tests/test_files_grep_view.py
# Responsibility:   Widok wyniku `SearchContent` (PW-32).
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Widok wyniku `SearchContent` (PW-32): odnośniki `file://` przy `files_with_matches` (PW-03) i powiadomienia postępu `przeszukuję` (PW-01).

Tekst wyniku pozostaje bez zmian: test porównuje go z tekstem tego samego wywołania przy wyłączonych odnośnikach, a zrzuty
`result_snapshot.py` pilnują tożsamości bajtowej.
"""
from __future__ import annotations

import os
import re
import shutil
import sys
import unittest
from pathlib import Path
from unittest import mock


from danaco_core import mcp_core as core
import test_files_mcp as base

TREE = Path(__file__).resolve().parent / "snapshots" / "fixtures" / "drzewo"
PATTERN = "wzor"
CURSOR = re.compile(r"cursor=\S+?\]")


def tool_links(result: dict) -> list[dict]:
    return [block for block in result["content"] if block["type"] == "resource_link"]


@unittest.skipUnless(base.HAVE_RG, "rg niedostępny")
class GrepViewCase(base.FilesCase):
    def setUp(self) -> None:
        super().setUp()
        self.tree = self.work / "tree"
        shutil.copytree(TREE, self.tree)

    def grep(self, **arguments: object) -> dict:
        return self.ok("SearchContent", {"pattern": PATTERN, "path": str(self.tree), "sort": "path", **arguments})

    def plain_text(self, **arguments: object) -> str:
        """Zwraca tekst wyniku z wyłączonymi odnośnikami."""
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_RESULT_LINKS": "0"}):
            return self.grep(**arguments)["content"][0]["text"]


class GrepLinksTests(GrepViewCase):
    def test_files_with_matches_links_every_matched_file_in_result_order(self):
        result = self.grep()
        text = core.strip_mark(result["content"][0]["text"])
        self.assertEqual(result["content"][0]["text"], self.plain_text())
        paths = [line for line in base.strip_etag(text).split("\n") if line]
        self.assertGreaterEqual(len(paths), 2)
        links = tool_links(result)
        self.assertEqual([block["uri"] for block in links], [Path(path).as_uri() for path in paths])
        for block in links:
            self.assertEqual(block["description"], "")
            self.assertTrue(block["uri"].startswith("file://"))
        self.assertEqual([block["type"] for block in result["content"]], ["text"] + ["resource_link"] * len(paths))

    def test_content_and_count_modes_carry_no_tool_links(self):
        for mode in ("content", "count"):
            with self.subTest(mode=mode):
                result = self.grep(output_mode=mode)
                self.assertEqual(result["content"][0]["text"], self.plain_text(output_mode=mode))
                self.assertEqual(tool_links(result), [])

    def test_count_by_and_files_without_match_carry_no_links(self):
        self.assertEqual(tool_links(self.grep(count_by="ext")), [])
        self.assertEqual(tool_links(self.grep(files_without_match=True, pattern="zzz-brak-takiego-tekstu")), [])

    def test_links_max_one_gives_one_block_for_one_matched_file(self):
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_RESULT_LINKS_MAX": "1"}):
            result = self.grep(glob="a.txt")
            self.assertEqual(len(tool_links(result)), 1)
            self.assertEqual(result["content"][0]["text"], self.plain_text(glob="a.txt"))
            self.assertEqual(tool_links(self.grep()), [])  # Przy większej liczbie plików niż limit wynik nie ma odnośników.

    def test_more_files_than_links_max_gives_no_links_and_unchanged_text(self):
        for index in range(30):
            self.put(f"tree/many/file{index:02d}.txt", f"{PATTERN} {index}\n")
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_RESULT_LINKS_MAX": "20"}):
            result = self.grep()
        self.assertEqual(tool_links(result), [])
        self.assertEqual(result["content"][0]["text"], self.plain_text())

    def test_truncated_result_keeps_text_and_behaviour(self):
        for index in range(50):
            self.put(f"tree/more/file{index:02d}.txt", f"{PATTERN} {index}\n")
        result = self.grep(output_mode="content", head_limit=1)
        self.assertEqual(CURSOR.sub("cursor=X", result["content"][0]["text"]),
                         CURSOR.sub("cursor=X", self.plain_text(output_mode="content", head_limit=1)))
        self.assertTrue(result["structuredContent"]["truncated"])
        self.assertTrue(result["structuredContent"]["next_cursor"])
        self.assertEqual(tool_links(result), [])  # Przy cursor nie ma nadwyżki, tak jak przed zmianą.
        cursor = result["structuredContent"]["next_cursor"]
        self.assertFalse(self.ok("SearchContent", {"cursor": cursor, "head_limit": 1})["isError"])


class GrepProgressTests(base.FilesCase):
    def test_notification_with_search_message_for_a_large_tree(self):
        for index in range(3000):
            self.put(f"large/d{index % 30:02d}/plik{index:04d}.txt", f"linia {index}\nwzorzec {index}\n")
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_PROGRESS": "1", "DANACO_CODE_MCP_CORE_PROGRESS_AFTER_MS": "0"}):
            self.out.clear()
            self.server.handle({"jsonrpc": "2.0", "id": 9, "method": "tools/call",
                                "params": {"name": "SearchContent", "arguments": {"pattern": "wzorzec", "path": str(self.work / "large")},
                                           "_meta": {"progressToken": "g1"}}}, sync=True)
        notices = [m for m in self.out if m.get("method") == "notifications/progress"]
        responses = [m for m in self.out if m.get("id") == 9]
        self.assertEqual(len(responses), 1)
        self.assertFalse(responses[0]["result"]["isError"])
        self.assertGreaterEqual(len(notices), 1)
        self.assertEqual({m["params"]["progressToken"] for m in notices}, {"g1"})
        self.assertTrue(all(m["params"]["message"].startswith("przeszukuję") for m in notices), notices)

    def test_no_token_means_no_notification(self):
        self.put("a.txt", "wzorzec\n")
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_PROGRESS_AFTER_MS": "0"}):
            self.out.clear()
            self.server.handle({"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                                "params": {"name": "SearchContent", "arguments": {"pattern": "wzorzec", "path": str(self.work)}}}, sync=True)
        self.assertEqual([m for m in self.out if m.get("method") == "notifications/progress"], [])


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
