# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/tests/test_reported_defects.py
# Responsibility:   Regression tests of the twelve defects found in a real run: fuzz crashes, comment language, ignored pages, Node test runner, leftovers, flaky tree, severity, summary, audit, staging, mypy groups, message length.
# Dependencies:     danaco_git_test
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy regresji dwunastu wad wykrytych w przebiegu na rzeczywistym repozytorium: każda klasa testów odpowiada jednej wadzie i sprawdza zachowanie po poprawce."""
from __future__ import annotations

import json
import os
import subprocess
import unittest
from unittest import mock

import support
from danaco_git_test import runs, sandbox, tool_actions
from danaco_git_test.area import AreaContext
from danaco_git_test.areas import project, staging
from danaco_git_test.finding import BLOCKER, ENVIRONMENT, ERROR, MESSAGE_LIMIT, SKIPPED, STYLE, WARNING, AreaResult, Finding, severity_of
from danaco_git_test.providers import LocalProvider, ProviderChain, ProviderError
from danaco_git_test.report import Report, breakdown
from danaco_git_test.techniques import detect_js, detect_python
from danaco_git_test.techniques.headers import checks as headers
from danaco_git_test.techniques.properties import rust_fuzz
from danaco_git_test.techniques.web import runtime_check

TOOL_FAILURE_BUGS = ("cargo fuzz zakończył się kodem 1", "przekroczono limit czasu 900 s: cargo", "pytest nie zapisał raportu (kod 4)", "vitest nie zapisał raportu (kod 1)",
                     "nie uruchomiono ruff: brak pliku")
TOOL_FAILURE_GOODS = ((), (Finding("conflict.marker", "a.py", 1, 1, "znacznik"),), (Finding("environment.missing-dependency", "a.py", 1, 1, "brak"),))
SCRIPT_BUGS = ((1, "1 failing\nAssertionError: expected 2 to equal 3"), (2, "Error: Test failed"), (1, "FAIL test/a.test.js"), (3, "tests: 4 failed, 10 passed"),
               (1, "Segmentation fault"))
SCRIPT_GOODS = ((0, "10 passing"), (0, ""), (0, "All tests passed"))


class FuzzCrashTests(support.Repository):
    """Wada 1: awaria fuzzingu Rust trafia do ustaleń z celem, wejściem i poleceniem odtworzenia."""

    def test_cargo_fuzz_exit_code_one_with_crash_file_is_a_finding(self):
        self.write("crates/c/fuzz/fuzz_targets/correct.rs", "fn main() {}\n")

        def fake_run(arguments, cwd, timeout, environment=None):
            prefix = next(item.split("=", 1)[1] for item in arguments if item.startswith("-artifact_prefix="))
            with open(os.path.join(prefix, "crash-0d9ecf15"), "wb") as stream:
                stream.write(b"if]")
            os.makedirs(os.path.join(cwd, "fuzz", "artifacts", "correct"), exist_ok=True)
            return 1, "", "thread '<unnamed>' panicked at src/lib.rs:10:5:\nindex out of bounds\n==1== ERROR: libFuzzer: deadly signal\n"

        with mock.patch.object(rust_fuzz, "need", lambda name: name), mock.patch.object(rust_fuzz, "run_tool", fake_run):
            found = rust_fuzz.analyze(self.root, ["crates/c/fuzz/fuzz_targets/correct.rs"], {}, self.directory.name)
        self.assertEqual([item.rule for item in found], ["properties.fuzz-crash"])
        self.assertIn("'if]'", found[0].message)
        self.assertIn("cargo +nightly fuzz run correct", found[0].reproduction)
        self.assertEqual(found[0].severity, BLOCKER)
        self.assertFalse(os.path.exists(os.path.join(self.root, "crates/c/fuzz/artifacts")))

    def test_provider_error_gives_a_finding_instead_of_an_empty_failure(self):
        from danaco_git_test.area import Area

        class Broken(Area):
            id = "broken"
            title = "obszar próbny"

            def analyze(self, ctx):
                raise ProviderError("cargo fuzz zakończył się kodem 1")

        context = AreaContext(self.root, "full", "check", [], {}, self.settings, ProviderChain(LocalProvider()), self.directory.name)
        for message in TOOL_FAILURE_BUGS:
            with self.subTest(message=message):
                Broken.analyze = lambda self, ctx, message=message: (_ for _ in ()).throw(ProviderError(message))
                result = Broken().run(context)[0]
                self.assertEqual((result.status, [item.rule for item in result.findings]), ("fail", ["engine.tool-failed"]))
                self.assertIn(message, result.findings[0].message)
        for found in TOOL_FAILURE_GOODS:
            with self.subTest(found=found):
                Broken.analyze = lambda self, ctx, found=found: list(found)
                self.assertNotIn("engine.tool-failed", [item.rule for result in Broken().run(context) for item in result.findings])


class CommentLanguageTests(unittest.TestCase):
    """Wada 2: język komentarzy wynika z przeważającej części repozytorium, a sprzeczna konfiguracja daje jedno ustalenie."""

    ENGLISH = {f"src/m{index}.py": f'def f{index}():\n    """Returns the value of the item and the name."""\n    return 1\n' for index in range(30)}

    def test_auto_language_follows_the_majority(self):
        texts = {**self.ENGLISH, "src/pl.py": 'def g():\n    """Funkcja zwraca sumę wartości i liczbę elementów."""\n    return 1\n'}
        found = headers.language_findings(texts, "auto", False)
        self.assertEqual([item.path for item in found], ["src/pl.py"])

    def test_configured_language_against_the_majority_gives_one_finding(self):
        found = headers.language_findings(self.ENGLISH, "pl", True)
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0].path, ".github/git-test.json")


class IgnoredPagesTests(support.Repository):
    """Wada 3: obszar runtime pomija strony wykluczone przez `.gitignore`."""

    def test_generated_documentation_is_not_a_route(self):
        self.write(".gitignore", "/target/\n")
        self.write("index.html", "<html></html>\n")
        self.write("target/doc/index.html", "<html></html>\n", add=False)
        self.assertEqual(runtime_check.discover_routes(self.root, {}, self.root), ["/"])


class NodeTestRunnerTests(support.Repository):
    """Wada 4: program testowy wynika ze skryptu `test` pliku `package.json`."""

    def test_runner_is_taken_from_the_test_script(self):
        cases = (({"scripts": {"test": "node --test test/"}}, detect_js.NODE_TEST), ({"scripts": {"test": "vitest run"}}, detect_js.VITEST),
                 ({"scripts": {"test": "tree-sitter test"}}, detect_js.SCRIPT), ({"devDependencies": {"vitest": "1"}}, detect_js.VITEST), ({}, detect_js.NO_RUNNER))
        for manifest, runner in cases:
            with self.subTest(manifest=manifest):
                self.write("pkg/package.json", json.dumps({"name": "p", **manifest}))
                self.assertEqual(detect_js.test_runner(self.root, "pkg"), runner)

    def test_failing_script_gives_a_finding_at_the_script_line(self):
        self.write("pkg/package.json", '{\n  "name": "p",\n  "scripts": {\n    "test": "tree-sitter test"\n  }\n}\n')
        os.makedirs(os.path.join(self.root, "pkg", "node_modules"), exist_ok=True)
        for code, output in SCRIPT_BUGS + SCRIPT_GOODS:
            with self.subTest(code=code, output=output), mock.patch.object(detect_js, "need", lambda name: name), \
                    mock.patch.object(detect_js, "run_tool", lambda *arguments, code=code, output=output: (code, output, "")):
                found = detect_js.failed_tests(self.root, "pkg", {}, self.directory.name)
                expected = [("test.failed.script", "pkg/package.json", 4)] if code else []
                self.assertEqual([(item.rule, item.path, item.line) for item in found], expected)

    def test_tap_failures_have_place_and_message(self):
        output = ("TAP version 13\nnot ok 1 - parses input\n  ---\n  duration_ms: 1\n  location: '" + self.root + "/pkg/test/a.test.js:12:3'\n"
                  "  failureType: 'testCodeFailure'\n  error: 'Expected values to be strictly equal'\n  ...\nnot ok 2 - suite\n  ---\n  failureType: 'subtestsFailed'\n  ...\n")
        self.assertEqual(detect_js.parse_tap(self.root, "pkg", output), [("parses input", "pkg/test/a.test.js", 12, 3, "Expected values to be strictly equal")])


class LeftoverFilesTests(support.Repository):
    """Wada 5: pozostałości uruchomień utworzone w trakcie przebiegu są usuwane."""

    def test_generated_directories_created_during_the_run_are_removed(self):
        self.write("pkg/index.js", "module.exports = 1;\n")
        before = sandbox.untracked_files(self.root)
        self.write("pkg/node_modules/x/index.js", "1\n", add=False)
        self.write("crates/c/fuzz/corpus/t/abc", "1\n", add=False)
        self.write("notes.txt", "1\n", add=False)
        removed = sandbox.remove_generated(self.root, before, sandbox.untracked_files(self.root))
        self.assertEqual(sorted(removed), ["crates/c/fuzz/corpus/", "pkg/node_modules/"])
        self.assertTrue(os.path.exists(os.path.join(self.root, "notes.txt")))

    def test_cleanup_is_reported_at_the_moment_of_removal(self):
        self.write("pkg/index.js", "module.exports = 1;\n")
        events, results = [], []
        for areas in (["conflicts"], ["tests"]):
            with self.subTest(areas=areas):
                events.clear()
                with sandbox.guarded(self.root, areas, self.directory.name, results, (), lambda text, removed: events.append((text, removed))):
                    self.write("pkg/node_modules/x/index.js", "1\n", add=False)
                self.assertEqual([removed for _text, removed in events], [["pkg/node_modules/"]])
                self.assertIn("powód", events[0][0])
                self.assertIn(sandbox.CLEANUP_TEXT.strip(), "\n".join(results[-1].detail))


class FlakyTreeTests(support.Repository):
    """Wada 6: zmiana plików między powtórzeniami nie jest zgłaszana jako niestabilność testu."""

    def test_changed_tree_gives_an_environment_finding(self):
        self.write("tests/test_a.py", "def test_a():\n    assert True\n")
        subprocess.run(["git", "-C", self.root, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "a"], check=True)
        calls = []

        def fake_junit(root, config, workdir, label, extra=None):
            calls.append(label)
            self.write("tests/test_a.py", f"def test_a():\n    assert {len(calls) % 2 == 0}\n")
            return []

        with mock.patch.object(detect_python, "run_junit", fake_junit):
            found = detect_python.flaky_tests(self.root, {}, self.directory.name, 3)
        self.assertEqual([item.rule for item in found], ["environment.tree-changed"])


class SeverityAndSummaryTests(unittest.TestCase):
    """Wady 7, 8 i 12: ustalenie ma poziom ważności, przebieg podaje zestawienie według reguł i obszarów, a długi komunikat jest skracany."""

    def test_severity_levels(self):
        cases = {"test.failed.assertion": BLOCKER, "properties.fuzz-crash": BLOCKER, "mypy:error": ERROR, "mypy:arg-type": STYLE, "ruff:E999": ERROR,
                 "headers.comment-language": STYLE, "environment.no-tests-run": ENVIRONMENT, "hollow.no-assertion": WARNING, "flaky.test": ERROR}
        self.assertEqual({rule: severity_of(rule) for rule in cases}, cases)

    def test_message_is_shortened(self):
        item = Finding("test.failed.assertion", "a.py", 1, 1, "x" * 20000)
        self.assertLessEqual(len(item.message), MESSAGE_LIMIT + 60)
        self.assertIn("pominięto", item.message)

    def test_report_and_results_give_the_summary(self):
        findings = [Finding("test.failed.assertion", "a.py", 1, 1, "m", area="tests"), Finding("headers.comment-language", "b.py", 2, 1, "m", area="headers")]
        report = Report("/r", "full", "check", [AreaResult("tests", "t", "fail", 0.0, [], findings[:1]), AreaResult("headers", "h", "fail", 0.0, [], findings[1:])], 1.0)
        data = report.to_dict()
        self.assertEqual((data["blocking_total"], data["by_severity"], data["by_area"]), (1, {"blocker": 1, "style": 1}, {"headers": 1, "tests": 1}))
        log = runs.RunLog.create()
        log.write_state({"id": log.id, "status": "failed"})
        log.write_report(data)
        page = tool_actions.results(log.id, 0, 10, severity="blocker")
        self.assertEqual((page["total"], page["summary"]["total"], page["run_directory"]), (1, 2, log.directory))
        self.assertEqual(breakdown([item.to_dict() for item in findings])["by_area_rule"]["tests"], {"test.failed.assertion": 1})


class AuditTests(unittest.TestCase):
    """Wada 9: ustalenie audytu podaje pakiet, wersję, identyfikator podatności i wersję z poprawką."""

    def test_json_report_gives_package_findings(self):
        report = {"results": [{"source": {"path": "Cargo.lock"}, "packages": [{"package": {"name": "smallvec", "version": "1.0.0", "ecosystem": "crates.io"},
                  "vulnerabilities": [{"id": "RUSTSEC-2021-0003", "summary": "Buffer overflow", "affected": [{"package": {"name": "smallvec"}, "ranges": [{"events": [{"introduced": "0"}, {"fixed": "1.6.1"}]}]}]}],
                  "groups": [{"ids": ["RUSTSEC-2021-0003"], "max_severity": "9.8"}]}]}]}
        found = project.audit_findings("/nieistniejacy", report)
        self.assertEqual(len(found), 1)
        self.assertIn("smallvec 1.0.0", found[0].message)
        self.assertIn("RUSTSEC-2021-0003", found[0].message)
        self.assertIn("1.6.1", found[0].expected)


class StagingTests(support.Repository):
    """Wada 10: repozytorium bez układu wydań Danaco ma obszar staging pominięty z powodem."""

    def test_missing_release_script_skips_the_area(self):
        self.write("deploy/release.conf", "[element:web]\npath = web\n")
        context = AreaContext(self.root, "release", "check", [], {}, self.settings, ProviderChain(LocalProvider()), self.directory.name)
        result = staging.Staging().run(context)[0]
        self.assertEqual((result.status, result.findings), (SKIPPED, []))
        self.assertIn("deploy/releases.py", result.detail[0])


class MypyGroupTests(unittest.TestCase):
    """Wada 11: pliki o tej samej nazwie modułu trafiają do osobnych wywołań mypy."""

    def test_duplicate_module_names_are_split(self):
        groups = detect_python.mypy_groups(["integrations/examples/gemini-python/agent.py", "integrations/examples/anthropic-python/agent.py", "src/pkg/a.py"])
        self.assertEqual(groups, [["integrations/examples/gemini-python/agent.py", "src/pkg/a.py"], ["integrations/examples/anthropic-python/agent.py"]])


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
