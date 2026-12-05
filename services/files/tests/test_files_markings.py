# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/files/tests/test_files_markings.py
# Responsibility:   Kontrola nagłówka producenta w plikach zapisywanych przez Write, Edit i NotebookEdit oraz w kodzie i dokumentach programu Files.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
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
                self.assertEqual(sum(COMPANY in line and line.startswith("# Copyright") for line in lines[:fw.MARK_SCAN_LINES]), 1)  # Stopka pliku powtarza notę prawną.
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


class ToolPathRulesTests(Base):
    """Sprawdza, że Write i Edit stosują te same reguły co `danaco-header` (shebang, pragmy, XML, pliki pomijane, ustawienia JSON)."""

    def write(self, name: str, content: str) -> Path:
        path = self.root / name
        result = self.call("Write", {"file_path": str(path), "content": content, "mode": "create", "mkdir_parents": True})
        self.assertFalse(result["isError"], self.text(result))
        return path

    def lines_of(self, path: Path) -> list[str]:
        return path.read_text(encoding="utf-8").split("\n")

    def test_shebang_stays_first_in_every_comment_syntax(self) -> None:
        """Przed poprawką wiersz `#!` w plikach `//` schodził na czwarte miejsce; teraz nagłówek wchodzi po nim."""
        for name in ("a.js", "a.ts", "a.mjs", "a.cjs", "a.php", "a.go", "a.sql", "a.lua"):
            with self.subTest(name=name):
                extension = Path(name).suffix
                content = "#!/usr/bin/env node\nlet a = 1;\n"
                lines = self.lines_of(self.write(name, content))
                self.assertEqual(lines[0], "#!/usr/bin/env node")
                self.assertEqual(lines[1:4], header_for(extension))
                self.assertEqual(lines[4:], ["let a = 1;", ""])

    def test_bun_pragma_stays_first_and_the_header_follows_it(self) -> None:
        lines = self.lines_of(self.write("a.js", "// @bun\nlet a = 1;\n"))
        self.assertEqual(lines[0], "// @bun")
        self.assertEqual(lines[1:4], header_for(".js"))
        lines = self.lines_of(self.write("b.js", "#!/usr/bin/env bun\n// @bun\nlet a = 1;\n"))
        self.assertEqual(lines[:2], ["#!/usr/bin/env bun", "// @bun"])
        self.assertEqual(lines[2:5], header_for(".js"))

    def test_bytecode_pragma_marks_a_compiled_file_that_is_skipped(self) -> None:
        for content in ("// @bun @bytecode\nlet a = 1;\n", "// @bytecode\nlet a = 1;\n", "#!/usr/bin/env bun\n// @bun @bytecode\nlet a;\n"):
            with self.subTest(content=content):
                self.assertEqual(self.write(f"c{len(content)}.js", content).read_text(encoding="utf-8"), content)

    def test_xml_content_in_a_hash_extension_gets_an_xml_comment(self) -> None:
        """Przed poprawką plik `.conf` z XML dostawał komentarz `#` (unieważniał dokument); teraz komentarz XML po deklaracji."""
        lines = self.lines_of(self.write("a.conf", "<?xml version=\"1.0\"?>\n<config/>\n"))
        self.assertEqual(lines[0], "<?xml version=\"1.0\"?>")
        self.assertEqual(lines[1:4], header_for(".xml"))
        self.assertEqual(lines[4], "<config/>")
        lines = self.lines_of(self.write("b.conf", "\n  <config/>\n"))
        self.assertEqual(lines[:3], header_for(".xml"))
        for name, content in (("c.conf", "key = value\n"), ("d.yaml", "a: 1\n"), ("e.ini", "[x]\n")):
            self.assertEqual(self.lines_of(self.write(name, content))[:3], header_for(".py"))

    def test_polish_generated_markers_are_recognised_in_any_case(self) -> None:
        markers = ("Plik wygenerowany automatycznie", "WYGENEROWANO AUTOMATYCZNIE", "Wygenerowane przez narzędzie", "Nie edytować",
                   "NIE EDYTOWAĆ", "nie edytuj ręcznie", "@generated", "Code generated by x. DO NOT EDIT.")
        for index, marker in enumerate(markers):
            with self.subTest(marker=marker):
                for name, prefix in ((f"g{index}.py", "# "), (f"g{index}.js", "// ")):
                    content = f"{prefix}{marker}\nx = 1\n"
                    self.assertEqual(self.write(name, content).read_text(encoding="utf-8"), content)

    def test_files_in_skipped_directories_get_no_header_from_write_or_edit(self) -> None:
        for directory in sorted(fw.SKIP_DIRECTORIES):
            with self.subTest(directory=directory):
                path = self.write(f"{directory}/a.py", "x = 1\n")
                self.assertEqual(path.read_text(encoding="utf-8"), "x = 1\n")
                self.mark_read(str(path))
                result = self.call("Edit", {"file_path": str(path), "old_string": "x = 1", "new_string": "x = 2"})
                self.assertFalse(result["isError"], self.text(result))
                self.assertEqual(path.read_text(encoding="utf-8"), "x = 2\n")
        self.assertTrue({"testdata", "fixtures", "golden", "corpus", "snapshots", "__snapshots__"} <= fw.SKIP_DIRECTORIES)

    def test_edit_does_not_add_a_header_to_a_generated_file(self) -> None:
        path = self.root / "gen.py"
        path.write_text("# Plik wygenerowany automatycznie\nx = 1\n", encoding="utf-8")
        self.mark_read(str(path))
        self.call("Edit", {"file_path": str(path), "old_string": "x = 1", "new_string": "x = 2"})
        self.assertEqual(path.read_text(encoding="utf-8"), "# Plik wygenerowany automatycznie\nx = 2\n")

    def test_settings_json_files_are_written_without_a_marking_field(self) -> None:
        """Pole `_danaco` nie jest dopisywane do żadnego JSON (usunięte razem ze starym oznaczeniem); test pilnuje plików ustawień."""
        names = ("settings.json", "settings.local.json", "managed-settings.json", "package.json", "tsconfig.json",
                 "tsconfig.build.json", "composer.json", "schema.json")
        for name in names:
            with self.subTest(name=name):
                content = '{\n  "$schema": "https://json.schemastore.org/claude-code-settings.json",\n  "a": 1\n}\n'
                path = self.write(name, content)
                self.assertEqual(path.read_text(encoding="utf-8"), content)
                self.assertNotIn("_danaco", path.read_text(encoding="utf-8"))


class SyntaxRuleTests(unittest.TestCase):
    """Sprawdza funkcje wspólne dla narzędzi i polecenia: składnia, pozycja, powody pominięcia."""

    def test_syntax_extension_switches_hash_extensions_with_xml_content(self) -> None:
        self.assertEqual(fw.syntax_extension(".conf", ["<?xml?>", "<a/>"]), ".xml")
        self.assertEqual(fw.syntax_extension(".conf", ["", "  <a/>"]), ".xml")
        self.assertEqual(fw.syntax_extension(".conf", ["a = 1"]), ".conf")
        self.assertEqual(fw.syntax_extension(".js", ["<a/>"]), ".js")

    def test_insert_position_after_shebang_and_pragma(self) -> None:
        self.assertEqual(fw._insert_position(".js", ["#!/usr/bin/env node", "x"]), 1)
        self.assertEqual(fw._insert_position(".js", ["// @bun", "x"]), 1)
        self.assertEqual(fw._insert_position(".ts", ["#!/usr/bin/env bun", "// @bun", "x"]), 2)
        self.assertEqual(fw._insert_position(".php", ["#!/usr/bin/env php", "<?php", "x"]), 2)
        self.assertEqual(fw._insert_position(".css", ["a {}"]), 0)
        self.assertEqual(fw._insert_position(".md", ["#!not a shebang", "x"]), 0)

    def test_content_skip_reason(self) -> None:
        self.assertEqual(fw.content_skip_reason(["// @bun @bytecode", "x"]), "compiled")
        self.assertEqual(fw.content_skip_reason(["# Wygenerowano automatycznie", "x"]), "generated")
        self.assertEqual(fw.content_skip_reason(["x = 1", "# Nie edytować"]), "generated")
        self.assertEqual(fw.content_skip_reason(["x = 'Nie edytować'", "y"]), "")
        self.assertEqual(fw.content_skip_reason([""] * 10 + ["# Nie edytować"]), "")

    def test_path_in_skipped_directory_checks_directories_not_the_file_name(self) -> None:
        self.assertTrue(fw.path_in_skipped_directory("/x/node_modules/a/b.py"))
        self.assertTrue(fw.path_in_skipped_directory("fixtures/a.py"))
        self.assertFalse(fw.path_in_skipped_directory("/x/src/build.py"))
        self.assertFalse(fw.path_in_skipped_directory("a.py"))


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
