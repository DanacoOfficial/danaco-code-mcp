# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/files/tests/test_files_preview.py
# Responsibility:   Testy zdarzeń podglądu operatora.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy zdarzeń podglądu operatora: `change` po Write, Edit i NotebookEdit oraz `search` po SearchFile i SearchContent."""
from __future__ import annotations

import json
import os
import unittest
from pathlib import Path
from unittest import mock

import test_files_mcp as base
from danaco_core import mcp_core as core
from danaco_core import mcp_settings
from danaco_core import preview
from danaco_files import program as files_program
from danaco_files import read_tools, write_tools

NOTEBOOK = {"nbformat": 4, "nbformat_minor": 5, "metadata": {}, "cells": [
    {"cell_type": "code", "id": "c1", "metadata": {}, "execution_count": None, "outputs": [], "source": ["x = 1\n"]}]}


class PreviewCase(base.FilesCase):
    def setUp(self) -> None:
        super().setUp()
        self.session_dir = self.root / "session"
        self.session_dir.mkdir()
        patch = mock.patch.dict(os.environ, {"DANACO_SESSION": str(self.session_dir), "DANACO_CODE_MCP_CORE_SCHEMA_LEVEL": "full"})
        patch.start()
        self.addCleanup(patch.stop)
        tools = {**read_tools.tool_specs(), **write_tools.tool_specs()}
        self.server = core.Server("Danaco", "test", lambda: tools, "instructions", area="FILES", emit=self.out.append)

    def events(self, kind: str) -> list[dict]:
        return preview.latest(kind)

    def diff_of(self, event: dict) -> str:
        return Path(event["diff_ref"]).read_text(encoding="utf-8")


class ChangeEventTests(PreviewCase):
    def test_write_emits_change_with_stored_unified_diff(self):
        path = str(self.work / "new.txt")
        self.ok("Write", {"file_path": path, "content": "alfa\nbeta\n", "diff": "none"})
        event = self.events("change")[0]
        self.assertEqual((event["tool"], event["target"], event["summary"], event["added"], event["removed"]), ("Write", path, "+2 -0", 2, 0))
        self.assertIn("+alfa", self.diff_of(event))

    def test_overwrite_counts_added_and_removed_lines(self):
        path = self.put("a.txt", "jeden\ndwa\n")
        self.ok("Read", {"file_path": path})
        self.ok("Write", {"file_path": path, "content": "jeden\ntrzy\n", "mode": "overwrite"})
        event = self.events("change")[0]
        self.assertEqual((event["summary"], event["added"], event["removed"]), ("+1 -1", 1, 1))
        self.assertIn("-dwa", self.diff_of(event))

    def test_edit_emits_change_with_diff_even_when_result_has_no_diff(self):
        path = self.put("a.txt", "jeden\ndwa\n")
        self.ok("Read", {"file_path": path})
        self.ok("Edit", {"file_path": path, "old_string": "dwa", "new_string": "DWA", "diff": "none"})
        event = self.events("change")[0]
        self.assertEqual((event["tool"], event["target"], event["summary"]), ("Edit", path, "+1 -1"))
        self.assertIn("+DWA", self.diff_of(event))

    def test_edit_creating_a_file_emits_change(self):
        path = str(self.work / "created.txt")
        self.ok("Edit", {"file_path": path, "old_string": "", "new_string": "treść\n"})
        self.assertEqual(self.events("change")[0]["summary"], "+1 -0")

    def test_edit_undo_emits_change(self):
        path = self.put("a.txt", "jeden\n")
        self.ok("Read", {"file_path": path})
        done = self.ok("Edit", {"file_path": path, "old_string": "jeden", "new_string": "dwa"})
        undo_id = done["structuredContent"]["undo_id"]
        self.ok("Edit", {"file_path": path, "undo": undo_id})
        self.assertEqual([event["tool"] for event in self.events("change")], ["Edit", "Edit"])
        self.assertIn("+jeden", self.diff_of(self.events("change")[0]))

    def test_notebook_edit_emits_change(self):
        path = self.put("n.ipynb", json.dumps(NOTEBOOK))
        self.ok("NotebookEdit", {"file_path": path, "action": "read"})
        self.ok("NotebookEdit", {"file_path": path, "action": "replace", "cell_id": "c1", "source": "x = 2"})
        event = self.events("change")[0]
        self.assertEqual((event["tool"], event["target"]), ("NotebookEdit", path))
        self.assertGreaterEqual(event["added"], 1)
        self.assertIn("x = 2", self.diff_of(event))

    def test_dry_run_and_skipped_identical_write_emit_nothing(self):
        path = self.put("a.txt", "jeden\n")
        self.ok("Read", {"file_path": path})
        self.ok("Write", {"file_path": path, "content": "inny\n", "mode": "overwrite", "dry_run": True})
        self.ok("Edit", {"file_path": path, "old_string": "jeden", "new_string": "dwa", "dry_run": True})
        self.ok("Write", {"file_path": path, "content": "jeden\n", "mode": "overwrite", "skip_if_identical": True})
        self.assertEqual(self.events("change"), [])
        notebook = self.put("n.ipynb", json.dumps(NOTEBOOK))
        self.ok("NotebookEdit", {"file_path": notebook, "action": "read"})
        self.ok("NotebookEdit", {"file_path": notebook, "action": "replace", "cell_id": "c1", "source": "x = 3", "dry_run": True})
        self.assertEqual(self.events("change"), [])

    def test_failed_write_emits_nothing(self):
        self.result("Write", {"file_path": str(self.work / "missing" / "a.txt"), "content": "x"})
        self.assertEqual(self.events("change"), [])

    def test_preview_failure_does_not_break_the_tool(self):
        with mock.patch.object(preview, "store_diff", side_effect=OSError("brak miejsca")):
            self.ok("Write", {"file_path": str(self.work / "a.txt"), "content": "x\n"})
        self.assertEqual((self.work / "a.txt").read_text(encoding="utf-8"), "x\n")


class SearchEventTests(PreviewCase):
    def setUp(self) -> None:
        super().setUp()
        for index in range(12):
            self.put(f"plik{index:02d}.txt", f"wzorzec {index}\n")

    def test_search_file_emits_count_and_first_ten_paths(self):
        self.ok("SearchFile", {"pattern": "*.txt", "path": str(self.work), "sort": "name"})
        event = self.events("search")[0]
        self.assertEqual((event["tool"], event["target"], event["pattern"]), ("SearchFile", str(self.work), "*.txt"))
        self.assertEqual(event["hits"]["count"], 12)
        self.assertEqual(len(event["hits"]["first"]), 10)
        self.assertTrue(all(item.startswith(str(self.work)) for item in event["hits"]["first"]))

    def test_search_file_without_hits_emits_zero(self):
        self.ok("SearchFile", {"pattern": "*.nie", "path": str(self.work)})
        self.assertEqual(self.events("search")[0]["hits"]["count"], 0)

    @unittest.skipUnless(base.HAVE_RG, "rg niedostępny")
    def test_search_content_emits_file_and_line_of_first_hits(self):
        self.ok("SearchContent", {"pattern": "wzorzec", "path": str(self.work), "output_mode": "content", "sort": "path"})
        event = self.events("search")[0]
        self.assertEqual((event["tool"], event["pattern"]), ("SearchContent", "wzorzec"))
        self.assertEqual(event["hits"]["count"], 12)
        self.assertEqual(len(event["hits"]["first"]), 10)
        self.assertEqual(event["hits"]["first"][0], f"{self.work}/plik00.txt:1")

    @unittest.skipUnless(base.HAVE_RG, "rg niedostępny")
    def test_search_content_files_without_match_lists_paths(self):
        self.put("inny.dat", "nic\n")
        self.ok("SearchContent", {"pattern": "wzorzec", "path": str(self.work), "files_without_match": True})
        event = self.events("search")[0]
        self.assertEqual(event["hits"], {"count": 1, "first": [f"{self.work}/inny.dat"]})

    def test_non_utf8_names_do_not_break_the_search(self):
        with open(os.path.join(os.fsencode(self.work), b"bad\xff.txt"), "wb") as stream:
            stream.write(b"x\n")
        self.ok("SearchFile", {"pattern": "bad*", "path": str(self.work)})
        self.assertIn("bad\\xff.txt", self.events("search")[0]["hits"]["first"][0])


class ProgramRegistrationTests(unittest.TestCase):
    def setUp(self) -> None:
        patch = mock.patch.object(mcp_settings, "READ_TOOL", mcp_settings.READ_TOOL)
        patch.start()
        self.addCleanup(patch.stop)

    def test_program_server_exposes_built_names(self):
        info = files_program.program()
        self.assertEqual(sorted(info.tool_names()),
                         ["Edit", "NotebookEdit", "Read", "SearchContent", "SearchFile", "Stat", "Write"])


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
