# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           tests/header/test_producer_header_command.py
# Responsibility:   Testy polecenia `danaco-header`.
# Dependencies:     tools/header/producer_header.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy polecenia `danaco-header`: kontrola i wstawianie nagłówka producenta w plikach na dysku."""
from __future__ import annotations

import collections
import contextlib
import io
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LAUNCHER = ROOT / "tools" / "danaco-header"
# Moduł polecenia leży poza pakietami serwera, więc jego katalog trafia na ścieżkę importu przed importem.
if str(ROOT / "tools" / "header") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools" / "header"))

import producer_header as header

PYTHON_HEADER = "\n".join(header.header_lines(".py", header.current_year())) + "\n"
PAIR = "# Copyright 2026 Danaco Holding Group Sp. z o.o.\n# SPDX-License-Identifier: Apache-2.0\n"


class HeaderCommandCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(os.path.realpath(self.tmp.name))

    def put(self, name: str, data: str | bytes) -> Path:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data if isinstance(data, bytes) else data.encode("utf-8"))
        return path

    def run_main(self, *arguments: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = header.main(list(arguments))
            except SystemExit as error:
                code = int(error.code or 0)
        return code, out.getvalue(), err.getvalue()

    def reasons(self, *arguments: str, apply: bool = False) -> dict[str, str]:
        return {Path(o.path).relative_to(self.root).as_posix(): o.reason for o in header.scan([str(self.root / a) for a in arguments] or [str(self.root)], apply)
                if o.status == "skipped"}


class CheckTests(HeaderCommandCase):
    def test_check_lists_files_without_header_with_legacy_mark_or_with_the_pair(self) -> None:
        self.put("a.py", "x = 1\n")
        self.put("b.py", f"# {header.LEGACY_MARK}\nx = 1\n")
        self.put("c.py", PAIR + "x = 1\n")
        self.put("d.py", PYTHON_HEADER + "x = 1\n")
        code, out, _ = self.run_main("--check", str(self.root))
        self.assertEqual(code, 1)
        self.assertIn(f"wymaga zmiany (bez nagłówka): {self.root / 'a.py'}", out)
        self.assertIn(f"wymaga zmiany (stare oznaczenie): {self.root / 'b.py'}", out)
        self.assertIn(f"wymaga zmiany (para Copyright i SPDX (Danaco Nurt)): {self.root / 'c.py'}", out)
        self.assertNotIn("d.py", out)
        self.assertIn("Do wstawienia: 1; do migracji: 2; bez zmian: 1; pominięte: 0", out)

    def test_check_does_not_modify_files_and_returns_zero_when_clean(self) -> None:
        path = self.put("a.py", "x = 1\n")
        self.run_main("--check", str(path))
        self.assertEqual(path.read_text(encoding="utf-8"), "x = 1\n")
        self.put("a.py", PYTHON_HEADER + "x = 1\n")
        code, out, _ = self.run_main("--check", str(path))
        self.assertEqual(code, 0)
        self.assertIn("Do wstawienia: 0; do migracji: 0; bez zmian: 1; pominięte: 0", out)

    def test_check_names_the_reason_for_every_skipped_file(self) -> None:
        self.put("data.json", "{}")
        code, out, _ = self.run_main("--check", str(self.root))
        self.assertEqual(code, 0)
        self.assertIn(f"pominięty (format bez komentarza): {self.root / 'data.json'}", out)
        self.assertIn("pominięte: 1 (format bez komentarza: 1)", out)

    def test_quiet_prints_only_the_summary(self) -> None:
        self.put("a.py", "x = 1\n")
        _, out, _ = self.run_main("--check", "--quiet", str(self.root))
        self.assertEqual(len(out.strip().split("\n")), 1)

    def test_missing_path_is_an_error(self) -> None:
        code, _, err = self.run_main("--check", str(self.root / "missing.py"))
        self.assertEqual(code, 2)
        self.assertIn("ścieżka nie istnieje", err)

    def test_one_mode_is_required(self) -> None:
        self.assertEqual(self.run_main(str(self.root))[0], 2)
        self.assertEqual(self.run_main("--check", "--apply", str(self.root))[0], 2)


class ApplyTests(HeaderCommandCase):
    def test_apply_inserts_the_header_and_migrates_and_a_second_run_changes_nothing(self) -> None:
        a = self.put("a.py", "#!/usr/bin/env python3\nx = 1\n")
        b = self.put("b.py", f"# {header.LEGACY_MARK}\nx = 1\n")
        c = self.put("c.py", PAIR + "x = 1\n")
        d = self.put("doc.md", f"<!-- {header.LEGACY_MARK} -->\n# Tytuł\n")
        code, out, _ = self.run_main("--apply", str(self.root))
        self.assertEqual(code, 0)
        self.assertIn("Zmienione: 1; zmigrowane: 3; bez zmian: 0; pominięte: 0", out)
        self.assertEqual(a.read_text(encoding="utf-8"), "#!/usr/bin/env python3\n" + PYTHON_HEADER + "x = 1\n")
        self.assertEqual(b.read_text(encoding="utf-8"), PYTHON_HEADER + "x = 1\n")
        self.assertEqual(c.read_text(encoding="utf-8"), PYTHON_HEADER + "x = 1\n")
        self.assertEqual(d.read_text(encoding="utf-8"), "\n".join(header.header_lines(".md", header.current_year())) + "\n# Tytuł\n")
        before = {p: p.read_bytes() for p in (a, b, c, d)}
        code, out, _ = self.run_main("--apply", str(self.root))
        self.assertEqual(code, 0)
        self.assertIn("Zmienione: 0; zmigrowane: 0; bez zmian: 4; pominięte: 0", out)
        self.assertEqual({p: p.read_bytes() for p in before}, before)
        self.assertEqual(self.run_main("--check", str(self.root))[0], 0)

    def test_apply_keeps_byte_order_mark_line_endings_encoding_and_mode(self) -> None:
        bom = self.put("bom.py", b"\xef\xbb\xbfx = 1\r\ny = 2\r\n")
        polish = self.put("pl.py", "# zażółć\nx = 1\n".encode("cp1250"))
        script = self.put("run.sh", "#!/bin/sh\necho x\n")
        script.chmod(0o755)
        self.run_main("--apply", str(self.root))
        data = bom.read_bytes()
        self.assertTrue(data.startswith(b"\xef\xbb\xbf# Copyright"))
        self.assertEqual(data.count(b"\r\n"), data.count(b"\n"))
        self.assertEqual(data.count(b"\n"), 5)
        self.assertEqual(polish.read_bytes().decode("cp1250").split("\n")[3:], ["# zażółć", "x = 1", ""])
        self.assertEqual(stat.S_IMODE(script.stat().st_mode), 0o755)
        self.assertEqual(script.read_text(encoding="utf-8").split("\n")[0], "#!/bin/sh")
        self.assertEqual(list(self.root.glob(".danaco-header-*")), [])

    def test_apply_leaves_foreign_license_untouched_and_reports_it(self) -> None:
        content = "# Copyright (c) 2019 Acme Corp\n# SPDX-License-Identifier: MIT\nx = 1\n"
        path = self.put("vendored.py", content)
        code, out, _ = self.run_main("--apply", str(self.root))
        self.assertEqual(code, 0)
        self.assertEqual(path.read_text(encoding="utf-8"), content)
        self.assertIn("cudzy nagłówek licencyjny: 1", out)

    def test_apply_year_is_the_year_of_the_first_insertion(self) -> None:
        old = PYTHON_HEADER.replace(str(header.current_year()), "2024")
        path = self.put("a.py", old + "x = 1\n")
        self.run_main("--apply", str(path))
        self.assertEqual(path.read_text(encoding="utf-8"), old + "x = 1\n")

    def test_apply_on_a_single_file_argument(self) -> None:
        path = self.put("a.py", "x = 1\n")
        other = self.put("b.py", "x = 2\n")
        self.run_main("--apply", str(path))
        self.assertTrue(path.read_text(encoding="utf-8").startswith(PYTHON_HEADER))
        self.assertEqual(other.read_text(encoding="utf-8"), "x = 2\n")


class SkipTests(HeaderCommandCase):
    def test_excluded_directories_are_skipped_but_an_argument_directory_is_processed(self) -> None:
        names = [".git", "node_modules", "vendor", "third_party", "target", "dist", "build", "__pycache__", ".venv",
                 "testdata", "fixtures", "golden", "corpus", "snapshots", "__snapshots__"]
        for name in names:
            self.put(f"{name}/inner.py", "x = 1\n")
        self.put("src/ok.py", "x = 1\n")
        self.put("src/build/nested.py", "x = 1\n")
        reasons = self.reasons(apply=True)
        for name in names:
            self.assertEqual((self.root / name / "inner.py").read_text(encoding="utf-8"), "x = 1\n")
            self.assertEqual(reasons[name], "directory")
        self.assertEqual(reasons["src/build"], "directory")
        self.assertTrue((self.root / "src" / "ok.py").read_text(encoding="utf-8").startswith(PYTHON_HEADER))
        header.scan([str(self.root / "build")], True)
        self.assertTrue((self.root / "build" / "inner.py").read_text(encoding="utf-8").startswith(PYTHON_HEADER))

    def test_minified_lock_license_and_generated_files_are_skipped(self) -> None:
        cases = {
            "app.min.js": ("let a=1;\n", "minified"),
            "package-lock.json": ("{}", "lock"),
            "Cargo.lock": ("# lock\n", "lock"),
            "poetry.lock": ("# lock\n", "lock"),
            "pnpm-lock.yaml": ("lockfileVersion: '9.0'\n", "lock"),
            "npm-shrinkwrap.json": ("{}", "lock"),
            "LICENSE": ("MIT\n", "license"),
            "LICENSE.md": ("MIT\n", "license"),
            "NOTICE": ("Notice\n", "license"),
            "COPYING.txt": ("GPL\n", "license"),
            "gen.py": ("# @generated by tool\nx = 1\n", "generated"),
            "gen.go": ("// Code generated by protoc. DO NOT EDIT.\npackage x\n", "generated"),
        }
        for name, (content, _) in cases.items():
            self.put(name, content)
        reasons = self.reasons(apply=True)
        for name, (content, reason) in cases.items():
            with self.subTest(name=name):
                self.assertEqual(reasons[name], reason)
                self.assertEqual((self.root / name).read_text(encoding="utf-8"), content)

    def test_binary_undecodable_and_formats_without_comments_are_skipped(self) -> None:
        self.put("bin.py", b"\x00\x01\x02\x03binary")
        self.put("bad.py", b"\xff\xfe\xfa\xfb\xfc")
        self.put("img.png", b"\x89PNG\r\n\x1a\n\x00\x00")
        self.put("data.json", "{}")
        self.put("table.csv", "a,b\n")
        self.put("notes.txt", "tekst\n")
        reasons = self.reasons(apply=True)
        self.assertEqual(reasons, {"bin.py": "binary", "bad.py": "undecodable", "img.png": "binary", "data.json": "no_comment",
                                   "table.csv": "no_comment", "notes.txt": "no_comment"})
        self.assertEqual((self.root / "bin.py").read_bytes(), b"\x00\x01\x02\x03binary")
        self.assertEqual(list(self.root.glob("*.danaco.txt")), [])

    def test_symlinks_are_skipped(self) -> None:
        target = self.put("real.py", "x = 1\n")
        os.symlink(target, self.root / "link.py")
        reasons = self.reasons("link.py")
        self.assertEqual(reasons, {"link.py": "symlink"})
        self.assertTrue((self.root / "link.py").is_symlink())

    def test_summary_counts_skipped_files_by_reason(self) -> None:
        self.put("a.py", "x = 1\n")
        self.put("b.json", "{}")
        self.put("c.json", "{}")
        self.put("LICENSE", "MIT\n")
        outcomes = header.scan([str(self.root)], False)
        counts = collections.Counter(o.reason for o in outcomes if o.status == "skipped")
        self.assertEqual(counts, {"no_comment": 2, "license": 1})
        self.assertIn("pominięte: 3 (plik licencji: 1, format bez komentarza: 2)", header.summary(outcomes, False))


class RuleTests(HeaderCommandCase):
    """Sprawdza reguły wstawiania: shebang, pragmy, XML, znaczniki polskie, pliki podane wprost."""

    def test_shebang_and_pragma_stay_first_and_the_header_follows(self) -> None:
        node = self.put("a.mjs", "#!/usr/bin/env node\nlet a;\n")
        bun = self.put("b.ts", "#!/usr/bin/env bun\n// @bun\nlet a;\n")
        pragma = self.put("c.js", "// @bun\nlet a;\n")
        self.run_main("--apply", str(self.root))
        self.assertEqual(node.read_text(encoding="utf-8").split("\n")[:4], ["#!/usr/bin/env node", *header.header_lines(".mjs", header.current_year())])
        self.assertEqual(bun.read_text(encoding="utf-8").split("\n")[:2], ["#!/usr/bin/env bun", "// @bun"])
        self.assertEqual(pragma.read_text(encoding="utf-8").split("\n")[1:4], header.header_lines(".js", header.current_year()))
        self.assertEqual(self.run_main("--check", str(self.root))[0], 0)

    def test_bytecode_pragma_is_reported_as_a_compiled_file(self) -> None:
        path = self.put("a.js", "// @bun @bytecode\nlet a;\n")
        self.assertEqual(self.reasons(apply=True), {"a.js": "compiled"})
        self.assertEqual(path.read_text(encoding="utf-8"), "// @bun @bytecode\nlet a;\n")

    def test_xml_content_in_a_conf_file_gets_an_xml_comment(self) -> None:
        path = self.put("a.conf", "<?xml version=\"1.0\"?>\n<config/>\n")
        self.run_main("--apply", str(self.root))
        lines = path.read_text(encoding="utf-8").split("\n")
        self.assertEqual(lines[1:4], header.header_lines(".xml", header.current_year()))
        self.assertEqual(lines[4], "<config/>")

    def test_polish_generated_markers_skip_the_file(self) -> None:
        names = {}
        for index, marker in enumerate(("Plik wygenerowany", "Wygenerowano automatycznie", "Wygenerowane przez x", "Nie edytować",
                                        "NIE EDYTOWAĆ", "Nie edytuj ręcznie")):
            names[f"g{index}.py"] = self.put(f"g{index}.py", f"# {marker}\nx = 1\n")
        reasons = self.reasons(apply=True)
        self.assertEqual(reasons, {name: "generated" for name in names})
        for path in names.values():
            self.assertTrue(path.read_text(encoding="utf-8").startswith("# "))
            self.assertEqual(path.read_text(encoding="utf-8").count("Copyright"), 0)

    def test_explicit_file_under_a_skipped_directory_is_skipped_but_a_listed_directory_argument_is_processed(self) -> None:
        inner = self.put("vendor/lib/a.py", "x = 1\n")
        outcomes = header.scan([str(inner)], True)
        self.assertEqual([(o.status, o.reason) for o in outcomes], [("skipped", "directory")])
        self.assertEqual(inner.read_text(encoding="utf-8"), "x = 1\n")
        header.scan([str(self.root / "vendor")], True)
        self.assertTrue(inner.read_text(encoding="utf-8").startswith(PYTHON_HEADER))
        fixture = self.put("fixtures/b.py", "x = 1\n")
        self.assertEqual([o.reason for o in header.scan([str(fixture)], True)], ["directory"])
        self.assertEqual(fixture.read_text(encoding="utf-8"), "x = 1\n")

    def test_explicit_file_with_a_lock_or_license_name_is_skipped(self) -> None:
        self.assertEqual([o.reason for o in header.scan([str(self.put("LICENSE", "MIT\n"))], True)], ["license"])
        self.assertEqual([o.reason for o in header.scan([str(self.put("a.min.js", "x"))], True)], ["minified"])


class LauncherTests(unittest.TestCase):
    def test_launcher_runs_the_standalone_command(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "a.py"
            path.write_text("x = 1\n", encoding="utf-8")
            command = [sys.executable, "-I", str(LAUNCHER)]
            check = subprocess.run([*command, "--check", str(path)], capture_output=True, text=True, check=False)
            self.assertEqual(check.returncode, 1, check.stderr)
            applied = subprocess.run([*command, "--apply", str(path)], capture_output=True, text=True, check=False)
            self.assertEqual(applied.returncode, 0, applied.stderr)
            self.assertTrue(path.read_text(encoding="utf-8").startswith(PYTHON_HEADER))
            self.assertEqual(subprocess.run([*command, "--check", str(path)], capture_output=True, text=True, check=False).returncode, 0)


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
