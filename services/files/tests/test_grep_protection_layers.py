# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/files/tests/test_grep_protection_layers.py
# Responsibility:   Warstwy ochrony wyniku `SearchContent` (filtr wyniku i wykluczenie w poleceniu `rg`).
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Warstwy ochrony wyniku `SearchContent` (filtr wyniku i wykluczenie w poleceniu `rg`): znacznik z drzewa chronionego nie może
pojawić się w wyniku, a wyłączenie obu warstw musi to ujawnić (test sprawdza własną czułość)."""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest import mock


import test_files_mcp as base

MARKER = "MARKER-FROM-PROTECTED-TREE-7731"


@unittest.skipUnless(base.HAVE_RG, "rg niedostępny")
class GrepProtectionLayerTests(base.FilesCase):
    def setUp(self) -> None:
        super().setUp()
        self.put("private/inside.txt", f"{MARKER} wewnątrz\n")
        self.put("public.txt", f"{MARKER} jawny\n")
        patcher = mock.patch.dict(os.environ, {"DANACO_CODE_MCP_FILES_PATHS_PROTECTED": str(self.work / "private")})
        patcher.start()
        self.addCleanup(patcher.stop)

    def search(self, mode: str = "content") -> str:
        return self.body("SearchContent", {"pattern": MARKER, "path": str(self.work), "output_mode": mode})

    def assert_only_public(self, text: str) -> None:
        self.assertIn("public.txt", text)
        self.assertNotIn("inside.txt", text)
        self.assertNotIn("private", text)

    def test_both_layers_on_hide_the_protected_tree_in_every_mode(self):
        for mode in ("content", "files_with_matches", "count"):
            with self.subTest(mode=mode):
                self.assert_only_public(self.search(mode))

    def test_result_filter_alone_hides_the_protected_tree(self):
        with mock.patch.object(base.tools.guard, "exclusion_globs", return_value=[]):
            self.assert_only_public(self.search())

    def test_command_exclusion_alone_hides_the_protected_tree(self):
        with mock.patch.object(base.tools.guard, "is_protected", return_value=False):
            self.assert_only_public(self.search())

    def test_control_with_both_layers_off_the_marker_leaks(self):
        with mock.patch.object(base.tools.guard, "exclusion_globs", return_value=[]), \
                mock.patch.object(base.tools.guard, "is_protected", return_value=False):
            self.assertIn("inside.txt", self.search())

    def test_files_without_match_does_not_list_the_protected_tree(self):
        text = self.body("SearchContent", {"pattern": "no-such-text-7731", "path": str(self.work), "output_mode": "files_with_matches",
                                         "files_without_match": True})
        self.assertNotIn("inside.txt", text)


class DestinationFieldTests(base.FilesCase):
    """Narzędzia serwera nie mają pola `destination`: hook sprawdza je w `secret_candidates`, a serwer odrzuca je jako nieznane."""

    def test_destination_is_rejected_as_unknown_by_every_read_tool(self):
        target = str(self.work / "out.txt")
        calls = {"Read": {"file_path": self.put("a.txt", "x\n")}, "SearchFile": {"pattern": "*", "path": str(self.work)},
                 "Stat": {"paths": [target]}, "SearchContent": {"pattern": "x", "path": str(self.work)}}
        for name, arguments in calls.items():
            with self.subTest(tool=name):
                result = self.result(name, {**arguments, "destination": str(self.work / ".sekrety" / "key")})
                self.assertTrue(result["isError"])
                self.assertIn("destination", result["content"][0]["text"])
        self.assertFalse((self.work / ".sekrety").exists())


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
