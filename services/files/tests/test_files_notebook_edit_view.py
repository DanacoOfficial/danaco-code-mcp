# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/files/tests/test_files_notebook_edit_view.py
# Responsibility:   Odnośniki `resource_link` w wynikach `NotebookEdit`.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Odnośniki `resource_link` w wynikach `NotebookEdit`: tekst wyniku bez zmian, bloki po bloku tekstowym."""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest import mock


from test_files_write_tools import Base  # noqa: E402  (przygotowanie serwera próbnego i notatnika)


class NotebookLinkTests(Base):
    def run_action(self, path: str, action: str, **fields) -> dict:
        return self.call("NotebookEdit", {"file_path": path, "action": action, **fields})

    @staticmethod
    def links(result: dict) -> list[dict]:
        return [block for block in result["content"] if block.get("type") == "resource_link"]

    def text_without_links(self, path: str, action: str, **fields) -> str:
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_RESULT_LINKS": "0"}):
            return self.text(self.run_action(path, action, **fields))

    def test_read_has_text_and_no_link_blocks(self):
        path = self.notebook_file()
        expected = self.text_without_links(path, "read")
        result = self.run_action(path, "read")
        self.assertEqual(self.text(result), expected)
        self.assertEqual(len(result["content"]), 1)
        self.assertEqual(self.links(result), [])

    def test_read_cut_by_the_limit_links_the_notebook(self):
        path = self.notebook_file()
        self.run_action(path, "replace", cell_id="c2", source="x = 1\n" * 400)
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_RESULT_MAX_CHARS": "600"}):
            result = self.run_action(path, "read", source_max_chars=0, outputs="none")
        descriptions = {block["description"]: block for block in self.links(result)}
        self.assertIn("notatnik", descriptions)
        self.assertEqual(descriptions["notatnik"]["uri"], Path(path).as_uri())

    def test_unchanged_read_has_no_link_blocks(self):
        path = self.notebook_file()
        etag = self.data(self.run_action(path, "read"))["etag"]
        result = self.run_action(path, "read", unchanged_since=etag)
        self.assertEqual(self.text(result), f"= {etag}")
        self.assertEqual(self.links(result), [])

    def test_replace_keeps_text_and_links_the_saved_notebook(self):
        path = self.notebook_file()
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_RESULT_LINKS": "0"}):
            self.run_action(path, "replace", index=0, source="# inny tytuł")
        self.notebook_file()
        result = self.run_action(path, "replace", index=0, source="# inny tytuł")
        self.assertRegex(self.text(result), rf"^OK replace {self.sha8_pattern()}$")
        self.assertEqual(result["content"][0]["type"], "text")
        links = self.links(result)
        self.assertEqual(len(links), 1)
        self.assertEqual(links[0]["uri"], Path(path).as_uri())
        self.assertEqual(links[0]["description"], "zapisano: 3 komórek")

    def test_export_keeps_text_and_adds_no_link_without_an_export_file(self):
        path = self.notebook_file()
        expected = self.text_without_links(path, "export", export_format="py")
        result = self.run_action(path, "export", export_format="py")
        self.assertEqual(self.text(result), expected)
        self.assertEqual(self.links(result), [])

    def test_dry_run_insert_links_the_preview_and_leaves_the_file_unchanged(self):
        path = self.notebook_file()
        before = Path(path).read_bytes()
        result = self.run_action(path, "insert", index=1, cell_type="markdown", source="nowa", dry_run=True)
        self.assertFalse(result["isError"])
        self.assertEqual([block["description"] for block in self.links(result)], ["podgląd (dry_run)"])
        self.assertEqual(Path(path).read_bytes(), before)

    def test_backup_adds_a_copy_link(self):
        path = self.notebook_file()
        backups = self.root / "backups"
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_FILES_BACKUP_DIR": str(backups)}):
            result = self.run_action(path, "delete", cell_id="c2", backup=True)
        descriptions = [block["description"] for block in self.links(result)]
        self.assertEqual(descriptions, ["zapisano: 2 komórek", "kopia"])
        copy = self.links(result)[1]["uri"]
        self.assertTrue(copy.startswith(backups.as_uri()), copy)

    def test_delete_out_of_range_is_an_error_without_link_blocks(self):
        path = self.notebook_file()
        result = self.run_action(path, "delete", index=99)
        self.assertTrue(result["isError"])
        self.assertEqual(len(result["content"]), 1)
        self.assertEqual(self.links(result), [])

    @staticmethod
    def sha8_pattern() -> str:
        return r"[0-9a-f]{8}"


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
