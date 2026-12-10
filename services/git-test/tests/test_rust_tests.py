#!/usr/bin/env python3
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/tests/test_rust_tests.py
# Responsibility:   Tests of the Rust test runner: choice of cargo-nextest or cargo test, failing tests and doctests with their location.
# Dependencies:     services/git-test/src/danaco_git_test/techniques/detect_rust.py, services/git-test/tests/support.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy programu testów Rust: wybór programu (`test_runner`: auto, nextest, cargo), odczyt niezaliczonych testów z paniki i niezaliczonych doctestów
z nagłówka sekcji niepowodzenia oraz przebieg na prawdziwym projekcie Cargo (z cargo-nextest i bez niego), gdy programy są dostępne."""
import os
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

import support  # noqa: F401
from danaco_git_test.providers import ProgramMissing
from danaco_git_test.techniques import detect_rust
from danaco_git_test.techniques.compat import ToolFailure

CARGO_OUTPUT = """
running 2 tests
test tests::ok ... ok
test tests::bad ... FAILED

failures:

---- tests::bad stdout ----

thread 'tests::bad' (101) panicked at src/lib.rs:6:81:
assertion `left == right` failed
  left: 2
 right: 5

running 1 test
src/lib.rs - two (line 1) --- FAILED

failures:

---- src/lib.rs - two (line 1) stdout ----
Test executable failed (exit status: 101).

stderr:

thread 'main' (102) panicked at src/lib.rs:5:1:
assertion `left == right` failed

failures:
    src/lib.rs - two (line 1)
"""
DOCTEST_WITHOUT_PANIC = """
---- src/parse.rs - parse::Reader::read (line 12) stdout ----
error[E0425]: cannot find value `missing` in this scope

failures:
"""
PROJECT = {
    "Cargo.toml": '[package]\nname = "nx"\nversion = "0.1.0"\nedition = "2021"\n',
    "src/lib.rs": ("/// ```\n/// assert_eq!(nx::two(), 3);\n/// ```\npub fn two() -> i32 { 2 }\n\n#[cfg(test)]\nmod tests {\n"
                   "    #[test]\n    fn ok() { assert_eq!(super::two(), 2); }\n    #[test]\n    fn bad() { assert_eq!(super::two(), 5); }\n}\n"),
}


class Runner(unittest.TestCase):
    """Klasa Runner sprawdza wybór programu testów."""

    def test_explicit_choice_is_kept(self):
        self.assertEqual(detect_rust.test_runner({"test_runner": "cargo"}), "cargo")
        self.assertEqual(detect_rust.test_runner({"test_runner": "nextest"}), "nextest")
        with self.assertRaises(ToolFailure):
            detect_rust.test_runner({"test_runner": "pytest"})

    def test_auto_uses_nextest_only_when_it_is_local(self):
        with mock.patch.object(detect_rust, "need", return_value="/bin/cargo-nextest"):
            self.assertEqual(detect_rust.test_runner({}), "nextest")
        with mock.patch.object(detect_rust, "need", return_value="remote:cargo-nextest"):
            self.assertEqual(detect_rust.test_runner({}), "cargo")
        with mock.patch.object(detect_rust, "need", side_effect=ProgramMissing("cargo-nextest", [])):
            self.assertEqual(detect_rust.test_runner({"test_runner": "auto"}), "cargo")


class Failures(unittest.TestCase):
    """Klasa Failures sprawdza ustalenia niezaliczonych testów i doctestów z wyjścia programów."""

    def test_doctest_failures_point_at_the_documentation_block(self):
        found = detect_rust._doctest_findings("/repo", "/repo/crate", CARGO_OUTPUT)
        self.assertEqual([(item.rule, item.path, item.line, item.reproduction) for item in found],
                         [("test.failed.assertion", "crate/src/lib.rs", 1, "cargo test --doc two")])
        self.assertIn("doctest two nie przeszedł", found[0].message)
        found = detect_rust._doctest_findings("/repo", "/repo", DOCTEST_WITHOUT_PANIC)
        self.assertEqual([(item.rule, item.path, item.line) for item in found], [("test.failed.exception", "src/parse.rs", 12)])
        self.assertIn("cannot find value", found[0].message)

    def test_test_panics_exclude_doctest_sections(self):
        text = detect_rust.DOCTEST_SECTION.sub("", CARGO_OUTPUT)
        found = detect_rust._panic_findings("/repo", "/repo", text, "cargo test")
        self.assertEqual([(item.path, item.line, item.column, item.reproduction) for item in found], [("src/lib.rs", 6, 81, "cargo test tests::bad")])


@unittest.skipUnless(shutil.which("cargo"), "brak programu cargo")
class RealProject(unittest.TestCase):
    """Klasa RealProject uruchamia testy prawdziwego projektu Cargo z niezaliczonym testem i niezaliczonym doctestem."""

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = os.path.join(self.directory.name, "repository")
        for name, text in PROJECT.items():
            os.makedirs(os.path.dirname(os.path.join(self.root, name)), exist_ok=True)
            with open(os.path.join(self.root, name), "w", encoding="utf-8") as stream:
                stream.write(text)
        os.makedirs(os.path.join(self.root, ".cargo"))
        with open(os.path.join(self.root, ".cargo", "config.toml"), "w", encoding="utf-8") as stream:
            stream.write('[build]\ntarget-dir = "../shared-target"\n')
        subprocess.run(["git", "init", "-q", self.root], check=True)
        subprocess.run(["git", "-C", self.root, "add", "-A"], check=True)

    def located(self, runner):
        found = detect_rust.failed_tests(self.root, {"test_runner": runner}, os.path.join(self.directory.name, "work"))
        return sorted((item.rule, item.path, item.line, item.message.split(": ")[0]) for item in found)

    def expected(self):
        return [("test.failed.assertion", "src/lib.rs", 1, "doctest two nie przeszedł"), ("test.failed.assertion", "src/lib.rs", 11, "test tests::bad nie przeszedł")]

    def test_cargo_test_reports_tests_and_doctests_in_the_project_build_directory(self):
        self.assertEqual(self.located("cargo"), self.expected())
        self.assertTrue(os.path.isdir(os.path.join(self.directory.name, "shared-target", "debug")))
        self.assertFalse(os.path.exists(os.path.join(self.directory.name, "work", "cargo-target")))

    @unittest.skipUnless(shutil.which("cargo-nextest"), "brak programu cargo-nextest")
    def test_nextest_reports_tests_and_doctests_run_separately(self):
        self.assertEqual(self.located("nextest"), self.expected())


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
