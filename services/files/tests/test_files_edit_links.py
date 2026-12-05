# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/files/tests/test_files_edit_links.py
# Responsibility:   Testy bloków `resource_link` w wyniku `Edit` (PW-35).
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy bloków `resource_link` w wyniku `Edit` (PW-35): zmieniony plik, kopia `backup=true`, `undo`, `dry_run`, błędy bez bloków."""
from __future__ import annotations

import hashlib
import os
import sys
import unittest
from pathlib import Path
from unittest import mock


from danaco_files import write_tools as fw  # noqa: E402
from test_files_write_tools import SHA8, Base  # noqa: E402


class EditLinkTests(Base):
    def edit(self, path: str, **fields) -> dict:
        return self.call("Edit", {"file_path": path, **fields})

    @staticmethod
    def links(result: dict) -> list[dict]:
        return [block for block in result["content"] if block["type"] == "resource_link"]

    def test_replacement_keeps_text_and_adds_file_link(self):
        path = self.make("a.txt", "x = 1\ny = 2\n")
        result = self.edit(path, old_string="y = 2", new_string="y = 3")
        self.assertRegex(self.text(result), rf"^OK 1x {SHA8} \+1-1 undo={SHA8}$")
        self.assertEqual([block["type"] for block in result["content"]], ["text", "resource_link"])
        link = self.links(result)[0]
        self.assertEqual(link["uri"], Path(path).as_uri())
        self.assertEqual(link["description"], "zmieniono: +1/−1 wierszy")

    def test_edits_batch_gives_one_link(self):
        path = self.make("a.txt", "a\nb\nc\n")
        result = self.edit(path, edits=[{"old_string": "a", "new_string": "A"}, {"old_string": "c", "new_string": "C"}])
        self.assertFalse(result["isError"])
        self.assertEqual(len(self.links(result)), 1)
        self.assertEqual(self.links(result)[0]["uri"], Path(path).as_uri())

    def test_undo_gives_restored_link(self):
        path = self.make("a.txt", "jeden\n")
        undo_id = self.data(self.edit(path, old_string="jeden", new_string="dwa"))["undo_id"]
        result = self.edit(path, undo=undo_id)
        self.assertFalse(result["isError"])
        self.assertEqual(Path(path).read_text(), "jeden\n")
        links = self.links(result)
        self.assertEqual(len(links), 1)
        self.assertIn("przywrócono", links[0]["description"])
        self.assertEqual(links[0]["uri"], Path(path).as_uri())

    def test_errors_have_no_links(self):
        path = self.make("a.txt", "foo\nbar\nfoo\n")
        for fields, code in (({"old_string": "brak", "new_string": "x"}, "no_match"),
                             ({"old_string": "foo", "new_string": "x", "expected_count": 3}, "ambiguous")):
            result = self.edit(path, **fields)
            self.assert_error(result, code)
            self.assertEqual(self.links(result), [])
        self.assertEqual(Path(path).read_text(), "foo\nbar\nfoo\n")

    def test_dry_run_gives_preview_link_and_leaves_file(self):
        path = self.make("a.txt", "jeden\ndwa\n")
        before = hashlib.sha256(Path(path).read_bytes()).hexdigest()
        result = self.edit(path, old_string="dwa", new_string="trzy", dry_run=True)
        links = self.links(result)
        self.assertEqual(len(links), 1)
        self.assertEqual(links[0]["description"], "podgląd (dry_run)")
        self.assertEqual(hashlib.sha256(Path(path).read_bytes()).hexdigest(), before)

    def test_backup_adds_copy_link(self):
        path = self.make("a.txt", "stara\n")
        backups = self.root / "backups"
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_FILES_BACKUP_DIR": str(backups)}):
            result = self.edit(path, old_string="stara", new_string="nowa", backup=True)
        links = self.links(result)
        self.assertEqual(len(links), 2)
        self.assertEqual(links[0]["uri"], Path(path).as_uri())
        copies = list(backups.iterdir())
        self.assertEqual(len(copies), 1)
        self.assertEqual(links[1]["uri"], copies[0].as_uri())
        self.assertEqual(copies[0].read_text(), "stara\n")

    def test_backup_path_helper_without_source_is_empty(self):
        self.assertEqual(fw.edit_backup_path(str(self.root / "a.txt"), None), "")


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
