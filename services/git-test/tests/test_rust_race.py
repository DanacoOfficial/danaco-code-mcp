#!/usr/bin/env python3
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/tests/test_rust_race.py
# Responsibility:   Corpus of the Rust concurrency checks: ThreadSanitizer data races and Miri undefined behavior.
# Dependencies:     services/git-test/src/danaco_git_test/techniques/detect_rust_race.py, services/git-test/tests/support.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Korpus kontroli współbieżności Rust. Programy `cargo` i `rustc` zastępują skrypty, które wypisują zapisany wynik i kończą się zapisanym kodem; w tabelach `{root}` oznacza korzeń
repozytorium. Przypadek tabeli to para (wynik programu, kod wyjścia)."""
import os
import subprocess
import unittest

import support
from danaco_git_test.providers import LocalProvider, ProviderChain
from danaco_git_test.techniques import detect_rust_race
from danaco_git_test.techniques.compat import ToolFailure, use_chain

REPORT = ("WARNING: ThreadSanitizer: data race (pid=1)\n  Write of size 4 at 0x1 by thread T1:\n    #0 x::bump {root}/src/lib.rs:12:5 (x+0x1)\n\n"
          "  Previous read of size 4 at 0x1 by main thread:\n    #0 x::get {root}/src/lib.rs:20:9 (x+0x2)\n==================\n")
RACE_BUGS = ((REPORT, 101), (REPORT.replace("lib.rs:12:5", "main.rs:7").replace("/src/lib.rs:20:9", "/src/main.rs:20"), 101),
             ("WARNING: ThreadSanitizer: data race (pid=1)\n  Write of size 8 at 0x1 by thread T1:\n    #0 core::ptr /usr/local/cargo/registry/src/x/lib.rs:1:1 (x+0x1)\n"
              "    #1 x::f {root}/src/lib.rs:3:1 (x+0x2)\n==================\n", 101),
             ("WARNING: ThreadSanitizer: data race on vptr (ctor/dtor vs virtual call) (pid=2)\n  Write of size 8 at 0x1 by thread T1:\n    #0 x::new {root}/src/lib.rs:5:1 (x+0x1)\n", 101),
             (REPORT + REPORT.replace("12:5", "30:5"), 66))
RACE_OKS = (("", 0), ("running 2 tests\n..\ntest result: ok. 2 passed\n", 0), ("test result: ok. 3 passed; 0 failed\n", 0))
UB_BUGS = (("error: Undefined Behavior: attempting a read access using <1> at alloc1[0x0], but that tag does not exist\n --> src/lib.rs:9:14\n  |\n", 101),
           ("error: Undefined Behavior: Data race detected between (1) non-atomic write on thread `main` and (2) non-atomic read\n --> src/lib.rs:20:5\n", 101),
           ("error: Undefined Behavior: dereferencing pointer failed: alloc is a dangling pointer\n   --> src/ptr.rs:4:1\n", 101),
           ("error: Undefined Behavior: constructing invalid value: encountered a null reference\n --> src/lib.rs:2:2\n", 101),
           ("error: Undefined Behavior: out-of-bounds pointer arithmetic\n --> src/lib.rs:31:9\n", 101))
UB_OKS = (("test result: ok. 1 passed\n", 0), ("", 0), ("running 1 test\ntest t ... ok\n", 0))
SAFE_FILES = {"Cargo.toml": '[package]\nname = "x"\nversion = "0.1.0"\n', "src/lib.rs": "pub fn f() -> u32 { 1 }\n"}
UNSAFE_FILES = {**SAFE_FILES, "src/lib.rs": "pub fn f(p: *const u32) -> u32 { unsafe { *p } }\n"}


class RustRaceCorpus(support.Repository):
    """Klasa RustRaceCorpus uruchamia kontrole współbieżności Rust z programami `cargo` i `rustc` zastępującymi prawdziwe."""

    def run_checks(self, files: dict, output: str, code: int, config: dict) -> tuple[list, str]:
        """Metoda zapisuje repozytorium i programy zastępcze, uruchamia kontrolę i zwraca ustalenia oraz dziennik wywołań `cargo`."""
        bin_directory = os.path.join(self.directory.name, "bin")
        log = support.write_tool(bin_directory, "cargo", output.replace("{root}", self.root), code)
        support.write_tool(bin_directory, "rustc", "release: 1.0\nhost: x86_64-unknown-linux-gnu\n", 0)
        for name, text in files.items():
            self.write(name, text)
        with use_chain(ProviderChain(LocalProvider([bin_directory]))):
            found = detect_rust_race.race_tests(self.root, config, self.directory.name)
        return found, open(log, encoding="utf-8").read() if os.path.exists(log) else ""

    def test_data_races_are_reported_with_the_first_repository_frame(self) -> None:
        for output, code in RACE_BUGS:
            found, _ = self.run_checks(SAFE_FILES, output, code, {"miri": False})
            self.assertTrue(found and all(item.rule == "race.data-race" and item.path in ("src/lib.rs", "src/main.rs") for item in found), (output, code))
            self.assertTrue(all(item.line >= 1 and item.expected for item in found), (output, code))
            self.setUp()

    def test_clean_sanitizer_runs_are_not_reported(self) -> None:
        for output, code in RACE_OKS:
            self.assertEqual([], self.run_checks(SAFE_FILES, output, code, {"miri": False})[0], (output, code))
            self.setUp()

    def test_data_race_message_lists_the_accesses_and_the_run_uses_build_std(self) -> None:
        found, log = self.run_checks(SAFE_FILES, RACE_BUGS[0][0], 101, {"miri": False})
        self.assertIn("Write of size 4", found[0].message)
        self.assertEqual(("src/lib.rs", 12, 5), (found[0].path, found[0].line, found[0].column))
        self.assertIn("+nightly test -Zbuild-std --target x86_64-unknown-linux-gnu", log)

    def test_two_reports_give_two_findings(self) -> None:
        found, _ = self.run_checks(SAFE_FILES, RACE_BUGS[4][0], 66, {"miri": False})
        self.assertEqual([12, 30], sorted(item.line for item in found))

    def test_undefined_behavior_is_reported_with_the_place(self) -> None:
        for output, code in UB_BUGS:
            found, _ = self.run_checks(UNSAFE_FILES, output, code, {"thread_sanitizer": False})
            self.assertTrue(found and all(item.rule == "race.undefined-behavior" and item.path.startswith("src/") and item.line >= 1 and item.expected for item in found), (output, code))
            self.setUp()

    def test_clean_miri_runs_are_not_reported(self) -> None:
        for output, code in UB_OKS:
            self.assertEqual([], self.run_checks(UNSAFE_FILES, output, code, {"thread_sanitizer": False})[0], (output, code))
            self.setUp()

    def test_miri_runs_only_for_crates_with_unsafe_code(self) -> None:
        found, log = self.run_checks(SAFE_FILES, UB_BUGS[0][0], 101, {"thread_sanitizer": False})
        self.assertEqual(([], ""), (found, log))

    def test_missing_miri_component_is_environmental_not_a_pass(self) -> None:
        found, _ = self.run_checks(UNSAFE_FILES, "error: 'cargo-miri' is not installed for the toolchain 'nightly'\n", 1, {"thread_sanitizer": False})
        self.assertEqual(["environment.miri-missing"], [item.rule for item in found])

    def test_build_failure_under_the_sanitizer_is_an_error_not_a_pass(self) -> None:
        with self.assertRaises(ToolFailure):
            self.run_checks(SAFE_FILES, "error: could not compile `x`\n", 101 + 1, {"miri": False})

    def test_unsafe_detection_ignores_line_comments(self) -> None:
        self.write("Cargo.toml", SAFE_FILES["Cargo.toml"])
        self.write("src/lib.rs", "// unsafe is not used here\npub fn f() {}\n")
        subprocess.run(["git", "-C", self.root, "add", "-A"], check=True)
        self.assertFalse(detect_rust_race.has_unsafe(self.root, "."))
        self.write("src/lib.rs", "pub fn f(p: *const u8) -> u8 { unsafe { *p } }\n")
        self.assertTrue(detect_rust_race.has_unsafe(self.root, "."))


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
