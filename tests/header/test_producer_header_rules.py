# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           tests/header/test_producer_header_rules.py
# Responsibility:   Testy reguł nagłówka producenta polecenia `danaco-header`.
# Dependencies:     tools/header/producer_header.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy reguł nagłówka producenta: składnia komentarza, pozycja wstawienia, stany nagłówka, migracja i pliki pomijane."""
from __future__ import annotations

import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
# Moduł polecenia leży poza pakietami serwera, więc jego katalog trafia na ścieżkę importu przed importem.
if str(ROOT / "tools" / "header") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools" / "header"))

import producer_header as header

COMPANY = "Danaco Holding Group Sp. z o.o."
LEGACY_MARK = header.LEGACY_MARK


def header_for(extension: str, year: int | None = None) -> list[str]:
    return header.header_lines(extension, year if year is not None else header.current_year())


def stamp(name: str, content: str) -> str:
    """Zwraca treść pliku `name` po wstawieniu nagłówka przez reguły polecenia."""
    return header.stamp_header(Path(name).suffix, content.encode("utf-8")).decode("utf-8")


class InsertionTests(unittest.TestCase):
    """Sprawdza wstawianie trzech wierszy nagłówka w każdej składni komentarza i w miejscu wstawienia."""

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
                lines = stamp(name, content).split("\n")
                expected = [opening + text + closing for text in header.HEADER_TEMPLATE.format(year=header.current_year()).split("\n")]
                self.assertEqual(len(expected), 3)
                self.assertEqual(lines[index:index + 3], expected)
                self.assertEqual(lines[:index] + lines[index + 3:], content.split("\n"))
                self.assertTrue("\n".join(expected).isascii())

    def test_the_template_is_the_single_source_of_the_header_text(self) -> None:
        lines = header.HEADER_TEMPLATE.split("\n")
        self.assertEqual(len(lines), 3)
        self.assertIn("{year}", lines[0])
        self.assertTrue(header.HEADER_TEMPLATE.isascii())
        self.assertEqual(header_for(".sh", 2031)[0], "# " + lines[0].format(year=2031))

    def test_second_stamp_does_not_duplicate_the_header_and_keeps_the_first_year(self) -> None:
        once = header.apply_header(".py", "x = 1\n", 2031)[1]
        self.assertEqual(header.apply_header(".py", once, 2040)[1], once)
        self.assertEqual(once.count(COMPANY), 1)
        self.assertNotIn("2040", once)

    def test_foreign_copyright_or_spdx_in_the_first_ten_lines_gets_no_header(self) -> None:
        cases = {
            "a.py": "# Copyright (c) 2019 Acme Corp\n# Licensed under MIT\nx = 1\n",
            "b.js": "// SPDX-License-Identifier: MIT\nlet a = 1;\n",
            "c.html": "<!-- Copyright 2020 Someone -->\n<p>x</p>\n",
            "d.py": "\n" * 9 + "# Copyright 2018 Acme\nx = 1\n",
        }
        for name, content in cases.items():
            with self.subTest(name=name):
                self.assertEqual(stamp(name, content), content)

    def test_copyright_after_the_tenth_line_does_not_block_the_header(self) -> None:
        self.assertTrue(stamp("late.py", "\n" * 10 + "# Copyright 2018 Acme\nx = 1\n").startswith(header_for(".py")[0]))

    def test_existing_producer_header_is_not_duplicated(self) -> None:
        content = f"# Copyright (c) 2020 Danaco Official | {COMPANY} All rights reserved.\nx = 1\n"
        self.assertEqual(stamp("p.py", content), content)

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
                lines = stamp(name, content).split("\n")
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
                lines = stamp(name, content).split("\n")
                self.assertEqual(lines[:3], header_for(Path(name).suffix))
                self.assertEqual(lines[3:], content.split("\n")[2:])

    def test_formats_without_comments_stay_unchanged(self) -> None:
        for name, content in {"o.json": '{\n  "a": 1\n}\n', "w.csv": "a,b\n1,2\n", "x.tsv": "a\tb\n", "plain.txt": "zwykły tekst\n"}.items():
            with self.subTest(name=name):
                self.assertEqual(stamp(name, content), content)


class PlacementRuleTests(unittest.TestCase):
    """Sprawdza shebang, pragmy Bun, pliki skompilowane, XML w plikach z komentarzem `#` i polskie znaczniki plików wygenerowanych."""

    def test_shebang_stays_first_in_every_comment_syntax(self) -> None:
        for name in ("a.js", "a.ts", "a.mjs", "a.cjs", "a.php", "a.go", "a.sql", "a.lua"):
            with self.subTest(name=name):
                lines = stamp(name, "#!/usr/bin/env node\nlet a = 1;\n").split("\n")
                self.assertEqual(lines[0], "#!/usr/bin/env node")
                self.assertEqual(lines[1:4], header_for(Path(name).suffix))
                self.assertEqual(lines[4:], ["let a = 1;", ""])

    def test_bun_pragma_stays_first_and_the_header_follows_it(self) -> None:
        lines = stamp("a.js", "// @bun\nlet a = 1;\n").split("\n")
        self.assertEqual(lines[0], "// @bun")
        self.assertEqual(lines[1:4], header_for(".js"))
        lines = stamp("b.js", "#!/usr/bin/env bun\n// @bun\nlet a = 1;\n").split("\n")
        self.assertEqual(lines[:2], ["#!/usr/bin/env bun", "// @bun"])
        self.assertEqual(lines[2:5], header_for(".js"))

    def test_bytecode_pragma_marks_a_compiled_file_that_is_skipped(self) -> None:
        for content in ("// @bun @bytecode\nlet a = 1;\n", "// @bytecode\nlet a = 1;\n", "#!/usr/bin/env bun\n// @bun @bytecode\nlet a;\n"):
            with self.subTest(content=content):
                self.assertEqual(stamp("c.js", content), content)

    def test_xml_content_in_a_hash_extension_gets_an_xml_comment(self) -> None:
        lines = stamp("a.conf", "<?xml version=\"1.0\"?>\n<config/>\n").split("\n")
        self.assertEqual(lines[0], "<?xml version=\"1.0\"?>")
        self.assertEqual(lines[1:4], header_for(".xml"))
        self.assertEqual(lines[4], "<config/>")
        self.assertEqual(stamp("b.conf", "\n  <config/>\n").split("\n")[:3], header_for(".xml"))
        for name, content in (("c.conf", "key = value\n"), ("d.yaml", "a: 1\n"), ("e.ini", "[x]\n")):
            self.assertEqual(stamp(name, content).split("\n")[:3], header_for(".py"))

    def test_generated_markers_are_recognised_in_any_case(self) -> None:
        markers = ("Plik wygenerowany automatycznie", "WYGENEROWANO AUTOMATYCZNIE", "Wygenerowane przez narzędzie", "Nie edytować",
                   "NIE EDYTOWAĆ", "nie edytuj ręcznie", "@generated", "Code generated by x. DO NOT EDIT.")
        for marker in markers:
            with self.subTest(marker=marker):
                for name, prefix in (("g.py", "# "), ("g.js", "// ")):
                    content = f"{prefix}{marker}\nx = 1\n"
                    self.assertEqual(stamp(name, content), content)

    def test_files_in_skipped_directories_are_left_alone_by_the_command(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in sorted(header.SKIP_DIRECTORIES):
                with self.subTest(directory=name):
                    path = root / "project" / name / "a.py"
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text("x = 1\n", encoding="utf-8")
            header.scan([str(root / "project")], True)
            for name in sorted(header.SKIP_DIRECTORIES):
                self.assertEqual((root / "project" / name / "a.py").read_text(encoding="utf-8"), "x = 1\n")
        self.assertTrue({"testdata", "fixtures", "golden", "corpus", "snapshots", "__snapshots__"} <= header.SKIP_DIRECTORIES)


class HeaderStateTests(unittest.TestCase):
    """Sprawdza funkcje `header_state`, `apply_header` i `stamp_header` na tekście i bajtach."""

    def kind(self, extension: str, text: str) -> str:
        return header.header_state(extension, text.split("\n")).kind

    def test_states(self) -> None:
        self.assertEqual(self.kind(".json", "{}"), "unsupported")
        self.assertEqual(self.kind(".py", "x = 1\n"), "missing")
        self.assertEqual(self.kind(".py", "\n".join(header_for(".py")) + "\nx = 1\n"), "present")
        self.assertEqual(self.kind(".py", "# Copyright 2019 Acme\nx = 1\n"), "foreign")
        self.assertEqual(self.kind(".py", f"# {LEGACY_MARK}\nx = 1\n"), "legacy")
        self.assertEqual(self.kind(".py", "# Copyright 2026 Danaco Holding Group Sp. z o.o.\n# SPDX-License-Identifier: Apache-2.0\n"), "pair")

    def test_legacy_line_next_to_a_producer_header_only_disappears(self) -> None:
        text = "\n".join(header_for(".py")) + f"\n# {LEGACY_MARK}\nx = 1\n"
        state, result = header.apply_header(".py", text, 2030)
        self.assertTrue(state.redundant)
        self.assertEqual(result, "\n".join(header_for(".py")) + "\nx = 1\n")

    def test_legacy_line_next_to_a_foreign_license_is_left_alone(self) -> None:
        text = f"# Copyright 2019 Acme\n# {LEGACY_MARK}\nx = 1\n"
        self.assertEqual(header.apply_header(".py", text, 2030), (header.HeaderState("foreign"), text))

    def test_a_string_with_the_legacy_text_is_not_a_legacy_line(self) -> None:
        self.assertEqual(self.kind(".py", f"MARK = \"{LEGACY_MARK}\"\n"), "missing")

    def test_stamp_header_keeps_the_byte_order_mark_line_endings_and_encoding(self) -> None:
        crlf = header.stamp_header(".py", b"\xef\xbb\xbfx = 1\r\ny = 2\r\n")
        self.assertTrue(crlf.startswith(b"\xef\xbb\xbf# Copyright"))
        self.assertEqual(crlf.count(b"\r\n"), 5)
        self.assertEqual(crlf.count(b"\n"), 5)
        stamped = header.stamp_header(".py", "# zażółć\nx = 1\n".encode("cp1250"))
        self.assertEqual(stamped.decode("cp1250").split("\n")[3:], ["# zażółć", "x = 1", ""])

    def test_stamp_header_is_idempotent_and_leaves_other_input_alone(self) -> None:
        once = header.stamp_header(".py", b"x = 1\n")
        self.assertEqual(header.stamp_header(".py", once), once)
        for extension, data in ((".json", b"{}"), (".py", b"\x00\x01\x02"), (".py", b"\xff\xfe\xfa\xfb\xfc"), (".png", b"\x89PNG")):
            with self.subTest(extension=extension):
                self.assertEqual(header.stamp_header(extension, data), data)

    def test_empty_file_gets_the_header_with_a_final_newline(self) -> None:
        self.assertEqual(header.stamp_header(".py", b"").decode(), "\n".join(header_for(".py")) + "\n")


class SyntaxRuleTests(unittest.TestCase):
    """Sprawdza składnię komentarza, pozycję wstawienia i powody pominięcia."""

    def test_syntax_extension_switches_hash_extensions_with_xml_content(self) -> None:
        self.assertEqual(header.syntax_extension(".conf", ["<?xml?>", "<a/>"]), ".xml")
        self.assertEqual(header.syntax_extension(".conf", ["", "  <a/>"]), ".xml")
        self.assertEqual(header.syntax_extension(".conf", ["a = 1"]), ".conf")
        self.assertEqual(header.syntax_extension(".js", ["<a/>"]), ".js")

    def test_insert_position_after_shebang_and_pragma(self) -> None:
        self.assertEqual(header.insert_position(".js", ["#!/usr/bin/env node", "x"]), 1)
        self.assertEqual(header.insert_position(".js", ["// @bun", "x"]), 1)
        self.assertEqual(header.insert_position(".ts", ["#!/usr/bin/env bun", "// @bun", "x"]), 2)
        self.assertEqual(header.insert_position(".php", ["#!/usr/bin/env php", "<?php", "x"]), 2)
        self.assertEqual(header.insert_position(".css", ["a {}"]), 0)
        self.assertEqual(header.insert_position(".md", ["#!not a shebang", "x"]), 0)

    def test_content_skip_reason(self) -> None:
        self.assertEqual(header.content_skip_reason(["// @bun @bytecode", "x"]), "compiled")
        self.assertEqual(header.content_skip_reason(["# Wygenerowano automatycznie", "x"]), "generated")
        self.assertEqual(header.content_skip_reason(["x = 1", "# Nie edytować"]), "generated")
        self.assertEqual(header.content_skip_reason(["x = 'Nie edytować'", "y"]), "")
        self.assertEqual(header.content_skip_reason([""] * 10 + ["# Nie edytować"]), "")

    def test_path_in_skipped_directory_checks_directories_not_the_file_name(self) -> None:
        self.assertTrue(header.path_in_skipped_directory("/x/node_modules/a/b.py"))
        self.assertTrue(header.path_in_skipped_directory("fixtures/a.py"))
        self.assertFalse(header.path_in_skipped_directory("/x/src/build.py"))
        self.assertFalse(header.path_in_skipped_directory("a.py"))

    def test_header_patterns_match_the_template_in_every_syntax(self) -> None:
        for extension in (".py", ".js", ".md", ".css", ".sql"):
            opening, closing = header.comment_syntax(extension) or ("", "")
            year = re.escape("{year}")
            patterns = [re.compile(re.escape(opening + text + closing).replace(year, r"\d{4}")) for text in header.HEADER_TEMPLATE.split("\n")]
            with self.subTest(extension=extension):
                self.assertTrue(all(p.fullmatch(line) for p, line in zip(patterns, header_for(extension, 2027), strict=True)))


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
