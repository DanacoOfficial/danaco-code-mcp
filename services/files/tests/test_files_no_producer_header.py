# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/files/tests/test_files_no_producer_header.py
# Responsibility:   Kontrola, że Write, Edit i NotebookEdit zapisują treść bez nagłówka producenta i bez oznaczeń.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Kontrola, że Write, Edit i NotebookEdit zapisują dokładnie podaną treść: bez nagłówka producenta, bez migracji starych oznaczeń,
bez pól `_danaco` i bez plików `*.danaco.txt`. Nagłówek wstawia świadomie polecenie `danaco-header` albo kontrola standardu projektu."""
from __future__ import annotations

import base64
import json
from pathlib import Path

from danaco_core import mcp_core as core
from test_files_write_tools import Base

COMPANY = "Danaco Holding Group Sp. z o.o."
PAIR = "# Copyright 2026 Danaco Holding Group Sp. z o.o.\n# SPDX-License-Identifier: Apache-2.0\nx = 1\n"
CODE_SAMPLES = {
    "a.py": "#!/usr/bin/env python3\nx = 1\n",
    "b.sh": "#!/bin/sh\necho x\n",
    "c.md": "# Tytuł\n",
    "d.html": "<!DOCTYPE html>\n<p>x</p>\n",
    "e.js": "let a = 1;\n",
    "f.css": "a { color: red; }\n",
    "g.sql": "select 1;\n",
    "h.go": "package main\n",
    "i.toml": "a = 1\n",
}


class WriteKeepsContentTests(Base):
    """Sprawdza, że Write zapisuje treść bez zmian w każdym formacie z komentarzem."""

    def write(self, name: str, content: str, mode: str = "create") -> Path:
        path = self.root / name
        result = self.call("Write", {"file_path": str(path), "content": content, "mode": mode})
        self.assertFalse(result["isError"], self.text(result))
        return path

    def test_new_files_get_no_producer_header(self) -> None:
        for name, content in CODE_SAMPLES.items():
            with self.subTest(name=name):
                text = self.write(name, content).read_text(encoding="utf-8")
                self.assertEqual(text, content)
                self.assertNotIn(COMPANY, text)

    def test_overwrite_keeps_the_legacy_mark_and_the_license_pair(self) -> None:
        cases = {"legacy.py": f"# {core.MARK_FULL}\nx = 1\n", "pair.py": PAIR}
        for name, content in cases.items():
            with self.subTest(name=name):
                path = self.write(name, "x = 0\n")
                self.mark_read(str(path))
                self.assertEqual(self.write(name, content, mode="overwrite").read_text(encoding="utf-8"), content)

    def test_json_and_binary_content_stay_unchanged(self) -> None:
        for name, content in {"o.json": '{\n  "a": 1\n}\n', "settings.json": '{\n  "a": 1\n}\n', "w.csv": "a,b\n"}.items():
            with self.subTest(name=name):
                text = self.write(name, content).read_text(encoding="utf-8")
                self.assertEqual(text, content)
                self.assertNotIn("_danaco", text)
        path = self.root / "b.bin"
        result = self.call("Write", {"file_path": str(path), "content": base64.b64encode(b"\x00\x01\x02png").decode(),
                                     "encoding": "base64", "mode": "create"})
        self.assertFalse(result["isError"], self.text(result))
        self.assertEqual(path.read_bytes(), b"\x00\x01\x02png")
        self.assertEqual(list(self.root.glob("*.danaco.txt")), [])


class EditKeepsContentTests(Base):
    """Sprawdza, że Edit zmienia wyłącznie wskazany fragment: bez nagłówka, bez migracji i przy tworzeniu pliku."""

    def edit(self, path: str, old: str, new: str) -> None:
        result = self.call("Edit", {"file_path": path, "old_string": old, "new_string": new})
        self.assertFalse(result["isError"], self.text(result))

    def test_edit_changes_only_the_requested_fragment(self) -> None:
        path = self.make("e.py", "x = 1\n")
        self.edit(path, "x = 1", "x = 2")
        self.assertEqual(Path(path).read_text(encoding="utf-8"), "x = 2\n")

    def test_edit_leaves_the_legacy_mark_and_the_license_pair_in_place(self) -> None:
        legacy = self.make("m.py", f"# {core.MARK_FULL}\nx = 1\n")
        self.edit(legacy, "x = 1", "x = 2")
        self.assertEqual(Path(legacy).read_text(encoding="utf-8"), f"# {core.MARK_FULL}\nx = 2\n")
        pair = self.make("p.py", PAIR)
        self.edit(pair, "x = 1", "x = 2")
        self.assertEqual(Path(pair).read_text(encoding="utf-8"), PAIR.replace("x = 1", "x = 2"))

    def test_edit_that_creates_a_file_writes_only_the_new_text(self) -> None:
        path = self.root / "new.py"
        result = self.call("Edit", {"file_path": str(path), "old_string": "", "new_string": "x = 1\n"})
        self.assertFalse(result["isError"], self.text(result))
        self.assertEqual(path.read_text(encoding="utf-8"), "x = 1\n")

    def test_crlf_file_keeps_its_line_endings_without_a_header(self) -> None:
        path = self.make("w.py", b"\xef\xbb\xbfx = 1\r\ny = 2\r\n")
        self.edit(path, "y = 2", "y = 3")
        self.assertEqual(Path(path).read_bytes(), b"\xef\xbb\xbfx = 1\r\ny = 3\r\n")


class NotebookKeepsContentTests(Base):
    """Sprawdza, że NotebookEdit nie dopisuje metadanych oznaczenia ani plików `*.danaco.txt`."""

    def test_notebook_gets_no_marking_metadata_and_no_marking_file(self) -> None:
        path = self.notebook_file()
        result = self.call("NotebookEdit", {"file_path": path, "action": "replace", "index": 2, "source": "z = 3"})
        self.assertFalse(result["isError"], self.text(result))
        document = json.loads(Path(path).read_text(encoding="utf-8"))
        self.assertNotIn("danaco", document["metadata"])
        self.assertNotIn("_danaco", document)
        self.assertEqual(list(self.root.glob("*.danaco.txt")), [])

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
