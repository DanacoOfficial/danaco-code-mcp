# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           packages/core/tests/test_results_output.py
# Responsibility:   Testy results_output.py.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy results_output.py: katalog wyników, save_to (ścieżki względne i bezwzględne, kolizje, dowiązania, mcp_guard)."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from danaco_core import mcp_core
from danaco_core import mcp_guard
from danaco_core import results_output


class SaveToTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(os.path.realpath(self.tmp.name))
        self.results = self.root / "activity"
        self.outside = self.root / "outside"
        self.outside.mkdir()
        self.env = mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_RESULTS_DIR": str(self.results),
                                                "DANACO_CODE_MCP_CORE_AUDIT_FILE": str(self.root / "audit.jsonl"),
                                                "DANACO_CODE_MCP_FILES_PATHS_PROTECTED": str(self.root / "protected")})
        self.env.start()
        for name in ("DANACO_CODE_MCP_CORE_SAVE_TO_ROOTS", "DANACO_CODE_MCP_CORE_SAVE_TO_OVERWRITE", "DANACO_CODE_MCP_CORE_SAVE_PREVIEW_LINES"):
            os.environ.pop(name, None)

    def tearDown(self) -> None:
        self.env.stop()
        self.tmp.cleanup()

    def test_relative_path_saved_under_session_files_directory(self):
        result = results_output.save_text("a\nb\nc\n", "report/result.txt", "session-1", "danaco_grep")
        expected = self.results / "session-1" / "files" / "report" / "result.txt"
        self.assertEqual(result["saved_to"], str(expected))
        self.assertEqual(expected.read_text(encoding="utf-8").partition("\n")[2], "a\nb\nc\n")
        self.assertEqual((result["bytes"], result["lines"], len(result["sha8"])), (len((mcp_core.MARK_FULL + "\n").encode()) + 6, 3, 8))
        self.assertEqual(expected.stat().st_mode & 0o660, expected.stat().st_mode & 0o777 & 0o660)
        self.assertEqual(expected.stat().st_mode & 0o007, 0)

    def test_preview_is_limited_and_full_on_request(self):
        text = "\n".join(f"w{i}" for i in range(30))
        short = results_output.save_text(text, "a.txt", "s")
        self.assertEqual(short["preview"].splitlines(), [f"w{i}" for i in range(10)])
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_SAVE_PREVIEW_LINES": "3"}):
            self.assertEqual(len(results_output.save_text(text, "b.txt", "s")["preview"].splitlines()), 3)
        self.assertEqual(len(results_output.save_text(text, "c.txt", "s", full_preview=True)["preview"].splitlines()), 30)

    def test_name_collision_gets_suffix_unless_overwrite(self):
        first = results_output.save_text("1", "x.txt", "s")["saved_to"]
        second = results_output.save_text("2", "x.txt", "s")["saved_to"]
        third = results_output.save_text("3", "x.txt", "s")["saved_to"]
        self.assertEqual([Path(p).name for p in (first, second, third)], ["x.txt", "x-2.txt", "x-3.txt"])
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_SAVE_TO_OVERWRITE": "1"}):
            again = results_output.save_text("new", "x.txt", "s")["saved_to"]
        self.assertEqual((again, Path(first).read_text(encoding="utf-8").partition("\n")[2]), (first, "new"))
        self.assertEqual(sorted(p.name for p in Path(first).parent.iterdir()), ["x-2.txt", "x-3.txt", "x.txt"])

    def test_relative_traversal_rejected(self):
        for value in ("../x.txt", "a/../../x.txt", ".", ""):
            with self.subTest(value=value), self.assertRaises(results_output.SaveError):
                results_output.save_text("x", value, "s")

    def test_symlink_escape_from_session_directory_rejected(self):
        base = self.results / "s" / "files"
        base.mkdir(parents=True)
        (base / "link").symlink_to(self.outside)
        with self.assertRaises(results_output.SaveError):
            results_output.save_text("x", "link/leak.txt", "s")
        self.assertEqual(list(self.outside.iterdir()), [])

    def test_absolute_path_only_in_allowed_roots(self):
        with self.assertRaises(results_output.SaveError):
            results_output.save_text("x", str(self.outside / "a.txt"), "s")
        inside = results_output.save_text("x", str(self.results / "s" / "custom.txt"), "s")
        self.assertTrue(Path(inside["saved_to"]).is_file())
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_SAVE_TO_ROOTS": str(self.outside)}):
            extra = results_output.save_text("x", str(self.outside / "a.txt"), "s")
        self.assertEqual(extra["saved_to"], str(self.outside / "a.txt"))

    def test_protected_path_rejected_through_guard(self):
        protected = self.root / "protected"
        protected.mkdir()
        with (mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_SAVE_TO_ROOTS": str(protected)}),
              self.assertRaises(mcp_guard.PolicyDenied)):
            results_output.save_text("x", str(protected / "a.txt"), "s")
        self.assertEqual(list(protected.iterdir()), [])

    def test_session_identifier_is_sanitized(self):
        self.assertNotIn("/", results_output.safe_session("../../etc"))
        self.assertEqual(results_output.safe_session(""), "bez-sesji")


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
