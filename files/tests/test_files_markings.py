# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Kontrola nagłówka producenta w plikach zapisywanych przez Write, Edit i NotebookEdit oraz w kodzie i dokumentach programu Files."""
from __future__ import annotations

import base64
import datetime
import json
import re
import unittest
from pathlib import Path
from unittest import mock

from danaco_core import mcp_core as core
from danaco_files import write_tools as fw
from test_files_write_tools import Base

PROGRAM_DIR = Path(__file__).resolve().parents[1]
COMPANY = "Danaco Holding Group Sp. z o.o."
LEGACY_MARK = core.MARK_FULL


def header_for(extension: str, year: int | None = None) -> list[str]:
    return fw.header_lines(extension, year if year is not None else fw.current_year())


def header_patterns(extension: str) -> list[re.Pattern[str]]:
    """Wzorce trzech wierszy nagłówka w składni rozszerzenia; rok dowolny, bo plik zachowuje rok pierwszego wstawienia."""
    opening, closing = fw.comment_syntax(extension) or ("", "")
    year = re.escape("{year}")
    return [re.compile(re.escape(opening + text + closing).replace(year, r"\d{4}")) for text in fw.HEADER_TEMPLATE.split("\n")]


class WrittenFileMarkingTests(Base):
    """Sprawdza, że pliki zapisywane na polecenie dostają nagłówek producenta w formatach z komentarzem i nie zmieniają się w pozostałych."""

    def write(self, name: str, content: str, **extra) -> Path:
        path = self.root / name
        result = self.call("Write", {"file_path": str(path), "content": content, "mode": "create", **extra})
        self.assertFalse(result["isError"], self.text(result))
        return path

    def test_every_syntax_gets_three_comment_lines_at_the_insert_position(self) -> None:
        cases = [
            ("a.py", "#!/usr/bin/env python3\n\"\"\"Doc.\"\"\"\nx = 1\n", 1, "# ", ""),
            ("a2.py", "#!/usr/bin/env python3\n# -*- coding: utf-8 -*-\nx = 1\n", 2, "# ", ""),
            ("b.sh", "#!/bin/sh\necho x\n", 1, "# ", ""),
            ("c.md", "---\ntytul: x\n---\n# Tytuł\n", 3, "<!-- ", " -->"),
            ("d.html", "<!DOCTYPE html>\n<p>x</p>\n", 1, "<!-- ", " -->"),
            ("e.xml", "<?xml version=\"1.0\"?>\n<a/>\n", 1, "<!-- ", " -->"),
            ("f.js", "let a = 1;\n", 0, "// ", ""),
            ("g.css", "a { color: red; }\n", 0, "/* ", " */"),
            ("h.sql", "select 1;\n", 0, "-- ", ""),
            ("i.php", "<?php\necho 1;\n", 1, "// ", ""),
            ("j.toml", "a = 1\n", 0, "# ", ""),
            ("k.lua", "print(1)\n", 0, "-- ", ""),
            ("l.go", "package main\n", 0, "// ", ""),
        ]
        for name, content, index, opening, closing in cases:
            with self.subTest(name=name):
                lines = self.write(name, content).read_text(encoding="utf-8").split("\n")
                expected = [opening + text + closing for text in fw.HEADER_TEMPLATE.format(year=fw.current_year()).split("\n")]
                self.assertEqual(len(expected), 3)
                self.assertEqual(lines[index:index + 3], expected)
                self.assertEqual(lines[:index] + lines[index + 3:], content.split("\n"))
                self.assertTrue("\n".join(expected).isascii())

    def test_the_template_is_the_single_source_of_the_header_text(self) -> None:
        lines = fw.HEADER_TEMPLATE.split("\n")
        self.assertEqual(len(lines), 3)
        self.assertIn("{year}", lines[0])
        self.assertTrue(fw.HEADER_TEMPLATE.isascii())
        self.assertEqual(header_for(".sh", 2031)[0], "# " + lines[0].format(year=2031))

    def test_second_write_does_not_duplicate_the_header(self) -> None:
        path = self.write("a.py", "x = 1\n")
        first = path.read_text(encoding="utf-8")
        self.mark_read(str(path))
        result = self.call("Write", {"file_path": str(path), "content": first, "mode": "overwrite"})
        self.assertFalse(result["isError"], self.text(result))
        self.assertEqual(path.read_text(encoding="utf-8"), first)
        self.assertEqual(first.count(COMPANY), 1)
        self.mark_read(str(path))
        self.call("Write", {"file_path": str(path), "content": "y = 2\n", "mode": "overwrite"})
        self.assertEqual(path.read_text(encoding="utf-8").count(COMPANY), 1)

    def test_year_is_the_current_utc_year_and_does_not_change_later(self) -> None:
        path = self.write("y.py", "x = 1\n")
        self.assertIn(f"Copyright (c) {datetime.datetime.now(datetime.timezone.utc).year} Danaco Official", path.read_text(encoding="utf-8"))
        with mock.patch.object(fw, "current_year", return_value=2031):
            second = self.write("z.py", "x = 1\n")
        self.assertEqual(second.read_text(encoding="utf-8").split("\n")[0], header_for(".py", 2031)[0])
        self.mark_read(str(second))
        with mock.patch.object(fw, "current_year", return_value=2040):
            result = self.call("Write", {"file_path": str(second), "content": second.read_text(encoding="utf-8") + "y = 2\n", "mode": "overwrite"})
        self.assertFalse(result["isError"], self.text(result))
        self.assertEqual(second.read_text(encoding="utf-8").split("\n")[0], header_for(".py", 2031)[0])
        self.assertNotIn("2040", second.read_text(encoding="utf-8"))

    def test_foreign_copyright_or_spdx_in_the_first_ten_lines_gets_no_header(self) -> None:
        cases = {
            "a.py": "# Copyright (c) 2019 Acme Corp\n# Licensed under MIT\nx = 1\n",
            "b.js": "// SPDX-License-Identifier: MIT\nlet a = 1;\n",
            "c.html": "<!-- Copyright 2020 Someone -->\n<p>x</p>\n",
            "d.py": "\n" * 9 + "# Copyright 2018 Acme\nx = 1\n",
        }
        for name, content in cases.items():
            with self.subTest(name=name):
                self.assertEqual(self.write(name, content).read_text(encoding="utf-8"), content)

    def test_copyright_after_the_tenth_line_does_not_block_the_header(self) -> None:
        content = "\n" * 10 + "# Copyright 2018 Acme\nx = 1\n"
        text = self.write("late.py", content).read_text(encoding="utf-8")
        self.assertTrue(text.startswith(header_for(".py")[0]))

    def test_existing_producer_header_is_not_duplicated(self) -> None:
        content = f"# Copyright (c) 2020 Danaco Official | {COMPANY} All rights reserved.\nx = 1\n"
        self.assertEqual(self.write("p.py", content).read_text(encoding="utf-8"), content)

    def test_legacy_full_mark_is_replaced_by_the_header(self) -> None:
        cases = {
            "a.py": (f"# {LEGACY_MARK}\nx = 1\n", 0),
            "b.sh": (f"#!/bin/sh\n# {LEGACY_MARK}\necho x\n", 1),
            "c.md": (f"<!-- {LEGACY_MARK} -->\n# Tytuł\n", 0),
            "d.js": (f"// {LEGACY_MARK}\nlet a;\n", 0),
            "e.css": (f"/* {LEGACY_MARK} */\na {{}}\n", 0),
            "f.sql": (f"-- {LEGACY_MARK}\nselect 1;\n", 0),
        }
        for name, (content, index) in cases.items():
            with self.subTest(name=name):
                lines = self.write(name, content).read_text(encoding="utf-8").split("\n")
                self.assertEqual(lines[index:index + 3], header_for(Path(name).suffix))
                self.assertNotIn(LEGACY_MARK, "\n".join(lines))
                self.assertEqual(len(lines), len(content.split("\n")) + 2)

    def test_license_pair_from_the_sibling_project_is_replaced_by_the_header(self) -> None:
        cases = {
            "a.py": "# Copyright 2026 Danaco Holding Group Sp. z o.o.\n# SPDX-License-Identifier: Apache-2.0\nx = 1\n",
            "b.ts": "// Copyright 2026 Danaco Holding Group Sp. z o.o.\n// SPDX-License-Identifier: Apache-2.0\nlet a = 1;\n",
            "c.html": "<!-- Copyright 2026 Danaco Holding Group Sp. z o.o. -->\n<!-- SPDX-License-Identifier: Apache-2.0 -->\n<p>x</p>\n",
        }
        for name, content in cases.items():
            with self.subTest(name=name):
                lines = self.write(name, content).read_text(encoding="utf-8").split("\n")
                self.assertEqual(lines[:3], header_for(Path(name).suffix))
                self.assertEqual(lines[3:], content.split("\n")[2:])
                self.assertNotIn("SPDX", "\n".join(lines))

    def test_json_and_other_formats_stay_unchanged_and_get_no_marking_file(self) -> None:
        cases = {"o.json": '{\n  "a": 1\n}\n', "t.json": "[1, 2]", "w.csv": "a,b\n1,2\n", "x.tsv": "a\tb\n", "plain.txt": "zwykły tekst\n"}
        for name, content in cases.items():
            with self.subTest(name=name):
                self.assertEqual(self.write(name, content).read_text(encoding="utf-8"), content)
        path = self.root / "b.bin"
        result = self.call("Write", {"file_path": str(path), "content": base64.b64encode(b"\x00\x01\x02png").decode(),
                                     "encoding": "base64", "mode": "create"})
        self.assertFalse(result["isError"], self.text(result))
        self.assertEqual(path.read_bytes(), b"\x00\x01\x02png")
        self.assertEqual(list(self.root.glob("*.danaco.txt")), [])

    def test_edit_marks_a_changed_file_once(self) -> None:
        path = self.make("e.py", "x = 1\n")
        for new in ("x = 2", "x = 3"):
            old = "x = 1" if new == "x = 2" else "x = 2"
            result = self.call("Edit", {"file_path": path, "old_string": old, "new_string": new})
            self.assertFalse(result["isError"], self.text(result))
            self.mark_read(path)
        self.assertEqual(Path(path).read_text(encoding="utf-8"), "\n".join(header_for(".py")) + "\nx = 3\n")

    def test_edit_migrates_the_legacy_mark(self) -> None:
        path = self.make("m.py", f"# {LEGACY_MARK}\nx = 1\n")
        result = self.call("Edit", {"file_path": path, "old_string": "x = 1", "new_string": "x = 2"})
        self.assertFalse(result["isError"], self.text(result))
        self.assertEqual(Path(path).read_text(encoding="utf-8"), "\n".join(header_for(".py")) + "\nx = 2\n")

    def test_edit_that_creates_a_file_adds_the_header(self) -> None:
        path = self.root / "new.py"
        result = self.call("Edit", {"file_path": str(path), "old_string": "", "new_string": "x = 1\n"})
        self.assertFalse(result["isError"], self.text(result))
        self.assertEqual(path.read_text(encoding="utf-8"), "\n".join(header_for(".py")) + "\nx = 1\n")

    def test_notebook_gets_no_marking_metadata_and_no_marking_file(self) -> None:
        path = self.notebook_file()
        result = self.call("NotebookEdit", {"file_path": path, "action": "replace", "index": 2, "source": "z = 3"})
        self.assertFalse(result["isError"], self.text(result))
        document = json.loads(Path(path).read_text(encoding="utf-8"))
        self.assertNotIn("danaco", document["metadata"])
        self.assertNotIn("_danaco", document)
        self.assertEqual(list(self.root.glob("*.danaco.txt")), [])


class HeaderStateTests(unittest.TestCase):
    """Sprawdza funkcje `header_state`, `apply_header` i `stamp_header` na tekście i bajtach, bez serwera."""

    def kind(self, extension: str, text: str) -> str:
        return fw.header_state(extension, text.split("\n")).kind

    def test_states(self) -> None:
        self.assertEqual(self.kind(".json", "{}"), "unsupported")
        self.assertEqual(self.kind(".py", "x = 1\n"), "missing")
        self.assertEqual(self.kind(".py", "\n".join(header_for(".py")) + "\nx = 1\n"), "present")
        self.assertEqual(self.kind(".py", "# Copyright 2019 Acme\nx = 1\n"), "foreign")
        self.assertEqual(self.kind(".py", f"# {LEGACY_MARK}\nx = 1\n"), "legacy")
        self.assertEqual(self.kind(".py", "# Copyright 2026 Danaco Holding Group Sp. z o.o.\n# SPDX-License-Identifier: Apache-2.0\n"), "pair")

    def test_legacy_line_next_to_a_producer_header_only_disappears(self) -> None:
        text = "\n".join(header_for(".py")) + f"\n# {LEGACY_MARK}\nx = 1\n"
        state, result = fw.apply_header(".py", text, 2030)
        self.assertTrue(state.redundant)
        self.assertEqual(result, "\n".join(header_for(".py")) + "\nx = 1\n")

    def test_legacy_line_next_to_a_foreign_license_is_left_alone(self) -> None:
        text = f"# Copyright 2019 Acme\n# {LEGACY_MARK}\nx = 1\n"
        self.assertEqual(fw.apply_header(".py", text, 2030), (fw.HeaderState("foreign"), text))

    def test_a_string_with_the_legacy_text_is_not_a_legacy_line(self) -> None:
        text = f"MARK = \"{LEGACY_MARK}\"\n"
        self.assertEqual(self.kind(".py", text), "missing")

    def test_stamp_header_keeps_the_byte_order_mark_line_endings_and_encoding(self) -> None:
        crlf = fw.stamp_header(".py", b"\xef\xbb\xbfx = 1\r\ny = 2\r\n")
        self.assertTrue(crlf.startswith(b"\xef\xbb\xbf# Copyright"))
        self.assertEqual(crlf.count(b"\r\n"), 5)
        self.assertEqual(crlf.count(b"\n"), 5)
        polish = "# zażółć\nx = 1\n".encode("cp1250")
        stamped = fw.stamp_header(".py", polish)
        self.assertEqual(stamped.decode("cp1250").split("\n")[3:], ["# zażółć", "x = 1", ""])

    def test_stamp_header_is_idempotent_and_leaves_other_input_alone(self) -> None:
        once = fw.stamp_header(".py", b"x = 1\n")
        self.assertEqual(fw.stamp_header(".py", once), once)
        for extension, data in ((".json", b"{}"), (".py", b"\x00\x01\x02"), (".py", b"\xff\xfe\xfa\xfb\xfc"), (".png", b"\x89PNG")):
            with self.subTest(extension=extension):
                self.assertEqual(fw.stamp_header(extension, data), data)

    def test_empty_file_gets_the_header_with_a_final_newline(self) -> None:
        self.assertEqual(fw.stamp_header(".py", b"").decode(), "\n".join(header_for(".py")) + "\n")


class CodeFileMarkTests(unittest.TestCase):
    """Każdy plik kodu programu Files ma nagłówek producenta w miejscu wstawienia (po shebangu i wierszu kodowania)."""

    def code_files(self) -> list[Path]:
        return sorted(p for p in PROGRAM_DIR.rglob("*.py") if p.is_file() and "__pycache__" not in p.parts)

    def test_every_code_file_has_the_producer_header_at_the_insert_position(self) -> None:
        files = self.code_files()
        self.assertGreater(len(files), 10)
        patterns = header_patterns(".py")
        problems = []
        for path in files:
            lines = path.read_text(encoding="utf-8").split("\n")
            index = fw._insert_position(".py", lines)
            if not all(pattern.fullmatch(line) for pattern, line in zip(patterns, lines[index:index + 3], strict=False)) or len(lines) < index + 3:
                problems.append(str(path))
        self.assertEqual(problems, [])

    def test_the_header_is_present_once_and_the_legacy_mark_is_gone_from_comments(self) -> None:
        for path in self.code_files():
            with self.subTest(path=path.name):
                lines = path.read_text(encoding="utf-8").split("\n")
                self.assertEqual(sum(COMPANY in line and line.startswith("# Copyright") for line in lines), 1)
                self.assertNotIn(f"# {LEGACY_MARK}", lines[:fw.MARK_SCAN_LINES])


class DocMarkTests(unittest.TestCase):
    """Każdy dokument `.md` programu Files niesie nagłówek producenta jako trzy komentarze HTML."""

    def test_every_program_document_carries_the_producer_header(self) -> None:
        files = sorted(p for p in PROGRAM_DIR.rglob("*.md") if p.is_file())
        self.assertGreaterEqual(len(files), 2)
        patterns = header_patterns(".md")
        problems = []
        for path in files:
            lines = path.read_text(encoding="utf-8").split("\n")
            index = fw._insert_position(".md", lines)
            if len(lines) < index + 3 or not all(pattern.fullmatch(line) for pattern, line in zip(patterns, lines[index:index + 3], strict=False)):
                problems.append(str(path.relative_to(PROGRAM_DIR)))
        self.assertEqual(problems, [])


if __name__ == "__main__":
    unittest.main()
