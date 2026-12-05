# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/files/tests/test_files_stat_view.py
# Responsibility:   Testy odnośników `resource_link` i postępu narzędzia `Stat` (PW-33).
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy odnośników `resource_link` i postępu narzędzia `Stat` (PW-33): bloki dla istniejących plików zwykłych spoza listy chronionej,
`DANACO_CODE_MCP_CORE_RESULT_LINKS=0`, odpowiedź „bez zmian” oraz powiadomienie postępu haszowania."""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest import mock


from danaco_files import read_tools as tools
from danaco_core import mcp_core as core
import test_files_mcp as files_tests


def links_of(result: dict) -> list[dict]:
    return [block for block in result["content"] if block["type"] == "resource_link"]


class StatLinkTests(files_tests.FilesCase):
    def setUp(self) -> None:
        super().setUp()
        self.file = self.put("plik.txt", "treść\n")
        self.dir = str(self.work / "directory")
        os.mkdir(self.dir)
        self.missing = str(self.work / "missing.txt")
        self.ssh = self.put(".gnupg/config", "Host x\n")  # Katalog .gnupg jest chroniony zawsze (.ssh/config zależy od secrets_guard).
        self.link = self.work / "link.txt"
        self.link.symlink_to(self.file)
        self.arguments = {"paths": [self.file, self.dir, self.missing, self.ssh]}

    def test_only_existing_unprotected_regular_file_has_link(self):
        result = self.ok("Stat", self.arguments)
        blocks = links_of(result)
        self.assertEqual(len(blocks), 1)
        self.assertEqual(blocks[0]["uri"], Path(self.file).as_uri())
        self.assertEqual(blocks[0]["name"], "plik.txt")
        self.assertEqual(blocks[0]["mimeType"], "text/plain")
        self.assertEqual(result["content"][0]["type"], "text")
        lines = core.strip_mark(result["content"][0]["text"]).split("\n")
        self.assertEqual(lines[2], f"{self.missing}\tmissing")
        self.assertEqual(lines[3], f"{self.ssh}\tprotected")

    def test_text_is_identical_with_links_disabled(self):
        enabled = self.ok("Stat", self.arguments)
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_RESULT_LINKS": "0"}):
            disabled = self.ok("Stat", self.arguments)
        self.assertEqual(links_of(disabled), [])
        self.assertEqual(enabled["content"][0]["text"], disabled["content"][0]["text"])

    def test_symlink_and_directory_have_no_link(self):
        self.assertEqual(links_of(self.ok("Stat", {"paths": [str(self.link), self.dir]})), [])

    def test_unchanged_since_returns_no_links(self):
        first = self.ok("Stat", {"paths": [self.file]})
        self.assertEqual(len(links_of(first)), 1)
        etag = first["structuredContent"]["meta"]["etag"] if "etag" in first["structuredContent"].get("meta", {}) else None
        if etag is None:
            etag = core.strip_mark(first["content"][0]["text"])
        again = self.ok("Stat", {"paths": [self.file], "unchanged_since": etag})
        self.assertTrue(core.strip_mark(again["content"][0]["text"]).startswith("= "))
        self.assertEqual(links_of(again), [])


class StatProgressTests(files_tests.FilesCase):
    def test_hash_plan_counts_regular_files(self):
        first, second = self.put("a.bin", b"1234"), self.put("b.bin", b"56")
        self.assertEqual(tools._stat_hash_plan([first, second, str(self.work / "x")], ["type"], True, {}), (2, 6))
        self.assertEqual(tools._stat_hash_plan([first], ["type"], False, {}), (0, 0))

    def test_ticker_used_only_above_threshold(self):
        path = self.put("a.bin", b"1234")
        with mock.patch.object(tools.mcp_notify, "ticker", wraps=tools.mcp_notify.ticker) as ticker:
            self.ok("Stat", {"paths": [path], "hash": True})
            ticker.assert_not_called()
            with mock.patch.object(tools, "STAT_HASH_PROGRESS_BYTES", 1):
                self.ok("Stat", {"paths": [path], "hash": True})
            ticker.assert_called_once()


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
