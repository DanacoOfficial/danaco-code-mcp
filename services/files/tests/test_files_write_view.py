# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/files/tests/test_files_write_view.py
# Responsibility:   Testy odnośników `resource_link` w wyniku `Write` (PW-34).
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy odnośników `resource_link` w wyniku `Write` (PW-34): zapis, brak zmian, dry_run, kopia, odrzucenia."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path


import test_files_write_tools as base


def links_of(result: dict) -> list[dict]:
    return [block for block in result["content"] if block["type"] == "resource_link"]


class WriteLinkTests(base.Base):
    def test_create_has_one_link_with_size(self):
        path = self.root / "a.txt"
        result = self.call("Write", {"file_path": str(path), "content": "pierwszy\ndrugi\n"})
        self.assertFalse(result["isError"])
        self.assertRegex(self.text(result), rf"^OK {base.SHA8} 15B \+2-0$")
        links = links_of(result)
        self.assertEqual(len(links), 1)
        self.assertEqual(links[0]["uri"], path.as_uri())
        self.assertEqual(links[0]["description"], "zapisano 15 B")
        self.assertEqual(result["content"][0]["type"], "text")

    def test_skip_identical_link_says_unchanged(self):
        path = self.root / "a.txt"
        arguments = {"file_path": str(path), "content": "abc\n", "skip_if_identical": True}
        self.call("Write", arguments)
        result = self.call("Write", arguments)
        self.assertFalse(result["isError"])
        links = links_of(result)
        self.assertEqual([(l["uri"], l["description"]) for l in links], [(path.as_uri(), "bez zmian")])

    def test_dry_run_links_only_existing_file(self):
        missing = self.root / "new.txt"
        result = self.call("Write", {"file_path": str(missing), "content": "x\n", "dry_run": True})
        self.assertFalse(result["isError"])
        self.assertEqual(links_of(result), [])
        self.assertFalse(missing.exists())
        existing = self.make("b.txt", "stary\n")
        result = self.call("Write", {"file_path": existing, "mode": "overwrite", "content": "nowy\n", "dry_run": True})
        links = links_of(result)
        self.assertEqual(len(links), 1)
        self.assertEqual(links[0]["description"], "podgląd (dry_run)")
        self.assertEqual(Path(existing).read_text(encoding="utf-8"), "stary\n")

    def test_backup_adds_second_link_to_copy(self):
        existing = self.make("c.txt", "stary\n")
        result = self.call("Write", {"file_path": existing, "mode": "overwrite", "content": "nowy\n", "backup": True})
        self.assertFalse(result["isError"])
        links = links_of(result)
        self.assertEqual(len(links), 2)
        self.assertEqual(links[0]["uri"], Path(existing).as_uri())
        self.assertEqual(links[1]["description"], "kopia przed zapisem")
        copy = Path(links[1]["uri"].removeprefix("file://"))
        self.assertTrue(links[1]["uri"].startswith("file://") and copy.name.endswith(".bak"), links[1]["uri"])
        self.assertEqual(copy.read_text(encoding="utf-8"), "stary\n")

    def test_validate_reject_has_error_and_no_links(self):
        path = self.root / "bad.json"
        result = self.call("Write", {"file_path": str(path), "content": "{zly", "validate": "reject"})
        self.assertTrue(result["isError"])
        self.assertEqual(links_of(result), [])

    def test_expect_sha_mismatch_has_error_and_no_links(self):
        existing = self.make("d.txt", "stary\n")
        result = self.call("Write", {"file_path": existing, "mode": "overwrite", "content": "nowy\n", "expect_sha256": "0" * 64})
        self.assertTrue(result["isError"])
        self.assertEqual(links_of(result), [])


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
