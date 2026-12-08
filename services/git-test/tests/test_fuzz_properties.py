#!/usr/bin/env python3
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/tests/test_fuzz_properties.py
# Responsibility:   Corpus of the fuzzing of properties: Go native fuzzing, cargo-fuzz of Rust and fast-check of TypeScript.
# Dependencies:     services/git-test/src/danaco_git_test/techniques/properties/go_fuzz.py, services/git-test/src/danaco_git_test/techniques/properties/rust_fuzz.py, services/git-test/src/danaco_git_test/techniques/properties/typescript_fuzz.py, services/git-test/tests/support.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Korpus fuzzingu właściwości. Programy `go`, `cargo`, `cargo-fuzz` i `vitest` zastępują skrypty, które wypisują zapisany wynik i kończą się zapisanym kodem; w tabelach `{root}`
oznacza korzeń repozytorium. Przypadek tabeli to para (wynik programu, kod wyjścia), a dla TypeScript raport JSON vitest."""
import json
import os
import stat
import subprocess
import unittest

import support
from danaco_git_test.providers import LocalProvider, ProviderChain
from danaco_git_test.techniques.compat import ToolFailure, use_chain
from danaco_git_test.techniques.properties import go_fuzz, rust_fuzz, typescript_fuzz

GO_BUGS = (("--- FAIL: FuzzParse (0.01s)\n    panic: runtime error: index out of range [3] with length 3\n\tgoroutine 1 [running]:\n\t{root}/a.go:7 +0x1d\n"
            "    Failing input written to testdata/fuzz/FuzzParse/abc\n", 1),
           ("--- FAIL: FuzzParse (0.02s)\n    a_test.go:9: boom\n", 1), ("--- FAIL: FuzzParse (0.03s)\n    --- FAIL: FuzzParse (0.00s)\n        testing.go:1927: panic: runtime error: index out of range [77] with length 3\n"
                                                                "            x.Parse(...)\n            \t{root}/a.go:5\n", 1), ("fuzzing process hung or terminated unexpectedly: exit status 2\n", 1),
           ("panic: nil pointer dereference\n\t{root}/a.go:12 +0x1\n", 1), ("--- FAIL: FuzzParse (0.00s)\n    panic: boom\n    Failing input written to testdata/fuzz/FuzzParse/ff\n", 2))
GO_OKS = (("ok  \tx\t5.0s\n", 0), ("PASS\n", 0), ("fuzz: elapsed: 3s, execs: 100 (33/sec), new interesting: 2\nPASS\n", 0))
RUST_BUGS = (("thread '<unnamed>' panicked at src/lib.rs:10:5:\nindex out of bounds: the len is 3 but the index is 7\nFailing input:\n\n\tfuzz/artifacts/parse/crash-abc\n", 77),
             ("thread '<unnamed>' panicked at src/lib.rs:3:9:\nattempt to subtract with overflow\n", 77))
RUST_OKS = (("Done 100 runs in 5 second(s)\n", 0),)
FAILED_REPORT = {"numTotalTests": 1, "testResults": [{"name": "zz", "assertionResults": [{"title": "src/a.ts::parse", "status": "failed", "failureMessages": [
    'Error: Property failed after 3 tests\n{ seed: 42, path: "2:0", endOnFailure: true }\nCounterexample: [""]\nShrunk 1 time(s)\nGot error: TypeError: boom']}]}]}
BARE_REPORT = {"numTotalTests": 1, "testResults": [{"name": "zz", "assertionResults": [{"title": "src/a.ts::parse", "status": "failed", "failureMessages": ["Error: Property failed after 1 tests"]}]}]}
SEEDLESS_REPORT = {"numTotalTests": 1, "testResults": [{"name": "zz", "assertionResults": [{"title": "src/a.ts::parse", "status": "failed", "failureMessages": ["Got error: RangeError: x"]}]}]}
PASSED_REPORT = {"numTotalTests": 1, "testResults": [{"name": "zz", "assertionResults": [{"title": "src/a.ts::parse", "status": "passed", "failureMessages": []}]}]}
TS_BUGS = (FAILED_REPORT, BARE_REPORT, SEEDLESS_REPORT)
TS_OKS = (PASSED_REPORT, {"numTotalTests": 0, "testResults": []}, {"numTotalTests": 1, "testResults": [{"name": "zz", "assertionResults": [{"title": "src/a.ts::parse", "status": "pending"}]}]})
GO_FILES = {"go.mod": "module x\n\ngo 1.22\n", "a.go": "package x\n\nfunc Parse(s string) int { return len(s) }\n",
            "a_test.go": 'package x\n\nimport "testing"\n\nfunc FuzzParse(f *testing.F) {\n\tf.Fuzz(func(t *testing.T, s string) { Parse(s) })\n}\n'}
GO_GENERATED_FILES = {"go.mod": "module x\n\ngo 1.22\n", "a.go": "package x\n\nfunc Parse(s string, n int) int { return len(s) + n }\nfunc Skip(m map[string]int) {}\n"}
RUST_FILES = {"Cargo.toml": '[package]\nname = "x"\nversion = "0.1.0"\n', "src/lib.rs": "pub fn f() {}\n", "fuzz/Cargo.toml": '[package]\nname = "x-fuzz"\n', "fuzz/fuzz_targets/parse.rs": "fn main() {}\n"}
TS_FILES = {"package.json": '{"devDependencies": {"fast-check": "^3.0.0", "vitest": "^2.0.0"}}\n', "src/a.ts": "export function parse(s: string): number {\n  return s.length;\n}\n"}


class FuzzRepository(support.Repository):
    """Klasa FuzzRepository buduje repozytorium z plikami ekosystemu i katalog z programami zastępującymi `go`, `cargo`, `cargo-fuzz` i `vitest`."""

    def setUp(self) -> None:
        super().setUp()
        self.bin = os.path.join(self.directory.name, "bin")
        os.makedirs(self.bin)

    def tool(self, name: str, output: str, code: int, directory: str | None = None) -> str:
        """Metoda zapisuje skrypt programu, który dopisuje argumenty do dziennika, wypisuje zapisany wynik i kończy się zapisanym kodem; zwraca ścieżkę dziennika."""
        return support.write_tool(directory or self.bin, name, output.replace("{root}", self.root), code)

    def names(self, files: dict) -> list[str]:
        """Metoda zapisuje pliki repozytorium i zwraca nazwy plików śledzonych przez git."""
        for name, text in files.items():
            self.write(name, text)
        return subprocess.run(["git", "-C", self.root, "ls-files"], capture_output=True, text=True, check=True).stdout.split()

    def run_go(self, files: dict, output: str, code: int) -> tuple[list, str]:
        """Metoda uruchamia fuzzing Go z programem zastępczym i zwraca ustalenia oraz dziennik wywołań."""
        log = self.tool("go", output, code)
        names = self.names(files)
        with use_chain(ProviderChain(LocalProvider([self.bin]))):
            found = go_fuzz.analyze(self.root, names, {}, self.directory.name)
        return found, open(log, encoding="utf-8").read() if os.path.exists(log) else ""

    def run_rust(self, output: str, code: int) -> list:
        """Metoda uruchamia cele cargo-fuzz z programami zastępczymi i zwraca ustalenia."""
        self.tool("cargo", output, code)
        self.tool("cargo-fuzz", "", 0)
        names = self.names(RUST_FILES)
        with use_chain(ProviderChain(LocalProvider([self.bin]))):
            return rust_fuzz.analyze(self.root, names, {}, self.directory.name)

    def run_typescript(self, report: dict, files: dict | None = None) -> list:
        """Metoda uruchamia test fast-check z programem vitest zastępującym: skrypt kopiuje zapisany raport do pliku wskazanego opcją `--outputFile.json`."""
        folder = os.path.join(self.root, "node_modules", ".bin")
        os.makedirs(folder)
        with open(os.path.join(folder, "report.json"), "w", encoding="utf-8") as stream:
            json.dump(report, stream)
        script = os.path.join(folder, "vitest")
        with open(script, "w", encoding="utf-8") as stream:
            stream.write('#!/usr/bin/env python3\nimport os, shutil, sys\ntarget = [a.split("=", 1)[1] for a in sys.argv if a.startswith("--outputFile.json=")][0]\n'
                         'shutil.copy(os.path.join(os.path.dirname(os.path.abspath(__file__)), "report.json"), target)\n')
        os.chmod(script, os.stat(script).st_mode | stat.S_IXUSR)
        names = self.names(files or TS_FILES)
        with use_chain(ProviderChain(LocalProvider([]))):
            return typescript_fuzz.analyze(self.root, names, {}, self.directory.name)

    def test_go_crashes_are_reported_with_the_place_and_the_input(self) -> None:
        for output, code in GO_BUGS:
            found, _ = self.run_go(GO_FILES, output, code)
            self.assertTrue(found and all(item.rule == "properties.fuzz-crash" and item.path and item.line >= 1 and item.expected for item in found), (output, code))
            self.setUp()

    def test_go_clean_runs_are_not_reported(self) -> None:
        for output, code in GO_OKS:
            self.assertEqual([], self.run_go(GO_FILES, output, code)[0], (output, code))
            self.setUp()

    def test_go_panic_message_is_read_from_the_testing_prefix(self) -> None:
        found, _ = self.run_go(GO_FILES, GO_BUGS[2][0], 1)
        self.assertIn("index out of range [77]", found[0].message)
        self.assertEqual(("a.go", 5), (found[0].path, found[0].line))

    def test_go_panic_place_is_the_first_frame_inside_the_repository(self) -> None:
        found, _ = self.run_go(GO_FILES, GO_BUGS[0][0], 1)
        self.assertEqual(("a.go", 7), (found[0].path, found[0].line))
        self.assertIn("testdata/fuzz/FuzzParse/abc", found[0].message)

    def test_go_targets_are_generated_through_an_overlay_without_touching_the_tree(self) -> None:
        found, log = self.run_go(GO_GENERATED_FILES, "ok\n", 0)
        self.assertEqual([], found)
        self.assertIn("-fuzz ^FuzzGitTestParse$", log)
        self.assertIn("-overlay=", log)
        self.assertFalse(os.path.exists(os.path.join(self.root, go_fuzz.GENERATED_FILE)))
        overlay = os.path.join(self.directory.name, "go-fuzz-root", "overlay.json")
        replaced = json.load(open(overlay, encoding="utf-8"))["Replace"]
        self.assertEqual([os.path.join(os.path.realpath(self.root), go_fuzz.GENERATED_FILE)], list(replaced))
        self.assertIn("Parse(a0, a1)", open(next(iter(replaced.values())), encoding="utf-8").read())

    def test_go_build_failure_is_an_error_not_a_pass(self) -> None:
        with self.assertRaises(ToolFailure):
            self.run_go(GO_FILES, "FAIL\tx [build failed]\n", 1)

    def test_go_parameter_types_accept_only_simple_types(self) -> None:
        self.assertEqual(("string", "string", "int"), go_fuzz.parameter_types("a, b string, c int"))
        self.assertEqual(("string", "[]byte"), go_fuzz.parameter_types("string, []byte"))
        self.assertIsNone(go_fuzz.parameter_types("m map[string]int"))
        self.assertIsNone(go_fuzz.parameter_types(""))
        self.assertIsNone(go_fuzz.parameter_types("a ...string"))

    def test_rust_crashes_are_reported_with_the_panic_place(self) -> None:
        for output, code in RUST_BUGS:
            found = self.run_rust(output, code)
            self.assertTrue(found and all(item.rule == "properties.fuzz-crash" and item.path == "src/lib.rs" and item.line >= 1 and item.expected for item in found), (output, code))
            self.setUp()

    def test_rust_clean_runs_are_not_reported(self) -> None:
        for output, code in RUST_OKS:
            self.assertEqual([], self.run_rust(output, code), (output, code))
            self.setUp()

    def test_rust_build_failure_is_an_error_not_a_pass(self) -> None:
        with self.assertRaises(ToolFailure):
            self.run_rust("error: could not compile\n", 101)

    def test_typescript_counterexamples_are_reported_with_the_seed(self) -> None:
        for report in TS_BUGS:
            found = self.run_typescript(report)
            self.assertTrue(found and all(item.rule == "properties.fuzz-crash" and item.path == "src/a.ts" and item.line == 1 and item.expected for item in found), report)
            self.setUp()

    def test_typescript_passing_properties_are_not_reported(self) -> None:
        for report in TS_OKS:
            self.assertEqual([], self.run_typescript(report), report)
            self.setUp()

    def test_typescript_generated_test_is_removed_and_impure_functions_are_skipped(self) -> None:
        files = {**TS_FILES, "src/b.ts": "export function risky(s: string): number {\n  if (!s) { throw new Error('x'); }\n  return 1;\n}\n"}
        self.assertEqual([], self.run_typescript(PASSED_REPORT, files))
        self.assertFalse(os.path.exists(os.path.join(self.root, typescript_fuzz.GENERATED_FILE)))
        names = ["src/a.ts", "src/b.ts"]
        self.assertEqual(["parse"], [item[1] for item in typescript_fuzz.candidates(self.root, ".", names)])

    def test_package_without_fast_check_is_not_fuzzed(self) -> None:
        files = {**TS_FILES, "package.json": '{"devDependencies": {"vitest": "^2.0.0"}}\n'}
        self.assertEqual([], self.run_typescript(FAILED_REPORT, files))

    def test_rust_targets_are_listed_per_project(self) -> None:
        self.assertEqual([("crate", "lex"), (".", "parse")], rust_fuzz.fuzz_targets(["fuzz/fuzz_targets/parse.rs", "crate/fuzz/fuzz_targets/lex.rs", "src/lib.rs"]))


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
