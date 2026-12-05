# Copyright (c) @@YEAR@@ Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           tests/verify/test_techniques.py
# Responsibility:   Tests of the deep detection modules: parsers of tool output, mutator, test hollowness detectors, ecosystem detection and step statuses.
# Dependencies:     tools/verify/techniques.py, detect.py, detect_python.py, detect_js.py, detect_go.py, detect_rust.py, jsmutate.py, findings.py
# Author:           Danaco Official
# Version:          @@VERSION@@, @@DATE@@
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy modułów głębokiego wykrywania błędów na tymczasowych repozytoriach git i próbkach wyjścia programów."""
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.realpath(__file__))
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(HERE, "..", "..", "tools", "verify"))
import detect  # noqa: E402
import detect_go  # noqa: E402
import detect_js  # noqa: E402
import detect_python  # noqa: E402
import detect_rust  # noqa: E402
import detect_sql  # noqa: E402
import jsmutate  # noqa: E402
import techniques  # noqa: E402
from findings import Finding, Step, ToolFailure, ToolMissing, need, relative, run_tool  # noqa: E402


class TemporaryRepository(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = self.directory.name
        subprocess.run(["git", "-C", self.root, "init", "-q"], check=True)

    def write(self, path, text):
        full = os.path.join(self.root, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8") as stream:
            stream.write(text)
        subprocess.run(["git", "-C", self.root, "add", "-A"], check=True)


class FindingTests(unittest.TestCase):
    def test_place_and_render_contain_the_exact_position_and_the_expected_value(self):
        item = Finding("mypy:union-attr", "src/a.py", 12, 7, "wartość może być None", "sprawdź None", reproduction="pytest a")
        self.assertEqual(item.place(), "src/a.py:12:7")
        self.assertEqual(item.render(), "[mypy:union-attr] src/a.py:12:7: wartość może być None Oczekiwane: sprawdź None Odtworzenie: pytest a")
        self.assertEqual(Finding("r", "a.py", 3, 0, "m").place(), "a.py:3")
        self.assertEqual(Finding("r", "a.py", 0, 0, "m").place(), "a.py")

    def test_to_dict_has_the_documented_fields(self):
        data = Finding("r", "a.py", 1, 2, "m", "e", stack=("x:1",)).to_dict()
        self.assertEqual({key: data[key] for key in ("rule", "path", "line", "column", "message", "expected", "fix_applied")},
                         {"rule": "r", "path": "a.py", "line": 1, "column": 2, "message": "m", "expected": "e", "fix_applied": False})
        self.assertEqual(data["stack"], ["x:1"])

    def test_relative_keeps_outside_paths_and_strips_the_root(self):
        self.assertEqual(relative("/repo", "/repo/src/a.py"), os.path.join("src", "a.py"))
        self.assertEqual(relative("/repo", "/elsewhere/a.py"), "/elsewhere/a.py")
        self.assertEqual(relative("/repo", "src/../a.py"), "a.py")

    def test_missing_program_and_timeout_are_reported_not_ignored(self):
        with self.assertRaises(ToolMissing):
            need("program-that-does-not-exist-anywhere")
        with self.assertRaises(ToolFailure):
            run_tool([sys.executable, "-c", "import time; time.sleep(5)"], ".", 1)
        with self.assertRaises(ToolFailure):
            run_tool(["/nonexistent/program"], ".", 1)

    def test_step_fails_on_failure_and_on_missing_only_in_strict_mode(self):
        self.assertTrue(Step("a", "b", "fail").failed(False))
        self.assertFalse(Step("a", "b", "missing").failed(False))
        self.assertTrue(Step("a", "b", "missing").failed(True))
        self.assertFalse(Step("a", "b", "unsupported").failed(True))


class StatusTests(TemporaryRepository):
    def run_stage(self, effect, include_unsupported=False):
        self.write("a.py", "A = 1\n")
        patch = mock.patch.object(detect, "analyze", return_value=effect) if isinstance(effect, list) else mock.patch.object(detect, "analyze", side_effect=effect)
        with patch:
            return techniques.run_stage(self.root, {}, "deep", None, self.directory.name, include_unsupported)

    def test_missing_program_gives_an_unchecked_step_with_the_program_name(self):
        steps = self.run_stage(ToolMissing("mypy"))
        self.assertEqual([(step.status, step.name) for step in steps], [("missing", "analiza głęboka python")])
        self.assertIn("brak programu mypy", steps[0].detail[0])

    def test_unsupported_technique_is_hidden_unless_requested(self):
        self.assertEqual(self.run_stage(detect.NotSupported("brak")), [])
        self.assertEqual([step.status for step in self.run_stage(detect.NotSupported("brak"), True)], ["unsupported"])

    def test_tool_failure_is_a_failure_and_never_a_pass(self):
        steps = self.run_stage(ToolFailure("przekroczono limit"))
        self.assertEqual(steps[0].status, "fail")
        self.assertIn("przekroczono limit", steps[0].detail[0])

    def test_findings_fail_and_environment_findings_are_unchecked(self):
        real = Finding("mypy:x", "a.py", 1, 1, "błąd")
        environment = Finding("environment.missing-dependency", ".", 0, 0, "brak zależności")
        self.assertEqual(self.run_stage([real])[0].status, "fail")
        self.assertEqual(self.run_stage([environment])[0].status, "missing")
        self.assertEqual(self.run_stage([real, environment])[0].status, "fail")
        self.assertEqual(self.run_stage([])[0].status, "ok")

    def test_long_finding_lists_are_truncated_in_the_detail_but_kept_in_findings(self):
        many = [Finding("r", "a.py", number, 1, "m") for number in range(1, 31)]
        step = self.run_stage(many)[0]
        self.assertEqual(len(step.findings), 30)
        self.assertEqual(step.detail[-1], "… oraz 5 kolejnych ustaleń")

    def test_summary_counts_findings_by_rule_without_environment_findings(self):
        steps = [Step("deep", "a", "fail", findings=[Finding("b", "x", 1, 1, "m"), Finding("a", "x", 2, 1, "m"), Finding("a", "x", 3, 1, "m"), Finding("environment.x", ".", 0, 0, "m")])]
        self.assertEqual(techniques.summarize_findings(steps), (3, {"a": 2, "b": 1}))


class EcosystemTests(TemporaryRepository):
    def test_ecosystems_are_detected_from_files_in_fixed_order_without_the_corpus(self):
        for name in ("a.sql", "b.rs", "c.py", "d.go", "e.ts", "corpus_data/x.py", "tests/corpus/y.go", "node_modules/z/w.js"):
            self.write(name, "x\n")
        self.assertEqual(detect.detect_ecosystems(self.root), ["python", "typescript", "go", "rust", "sql"])
        self.assertEqual(detect.detect_ecosystems(self.root, ["only.py"]), ["python"])

    def test_missing_handler_raises_not_supported(self):
        with self.assertRaises(detect.NotSupported):
            detect.analyze("race", "python", self.root, None, {}, self.root)
        with self.assertRaises(detect.NotSupported):
            detect.analyze("unknown", "go", self.root, None, {}, self.root)


class PythonDetectorTests(TemporaryRepository):
    def test_hollow_python_tests_are_found_with_line_and_column(self):
        self.write("tests/test_a.py", "def test_empty():\n    pass\n\n\ndef test_none():\n    total = 1 + 1\n\n\ndef test_same():\n    assert total() == total()\n\n\ndef test_ok():\n    assert 1 + 1 == 2\n")
        found = detect_python.hollow_tests(self.root, None)
        self.assertEqual([(item.rule, item.line, item.column) for item in found], [("hollow.empty-body", 1, 1), ("hollow.no-assertion", 5, 1), ("hollow.tautology", 10, 5)])

    def test_assertion_through_context_manager_and_mock_counts(self):
        self.write("tests/test_b.py", "import pytest\n\n\ndef test_raises():\n    with pytest.raises(ValueError):\n        int('x')\n\n\ndef test_mock(mocked):\n    mocked.assert_called_once()\n")
        self.assertEqual(detect_python.hollow_tests(self.root, None), [])

    def test_mutant_location_comes_from_the_hunk_and_the_changed_column(self):
        diff = "--- src/price.py\n+++ src/price.py\n" + "@" * 2 + " -1,4 +1,4 " + "@" * 2 + "\n def price(q):\n-    if q > 10:\n+    if q >= 10:\n         return 1\n"
        self.assertEqual(detect_python._mutant_location(diff), ("src/price.py", 2, 11, "if q > 10:", "if q >= 10:"))

    def test_locate_test_finds_the_function_line_from_the_junit_class_name(self):
        self.write("tests/test_c.py", "def helper():\n    pass\n\n\ndef test_x():\n    assert True\n")
        self.assertEqual(detect_python._locate_test(self.root, "tests.test_c", "test_x[param]"), ("tests/test_c.py", 5))
        self.assertEqual(detect_python._locate_test(self.root, "tests.missing", "test_x")[1], 0)

    def test_python_files_skip_the_corpus_and_missing_files(self):
        self.write("src/a.py", "A = 1\n")
        self.write("tests/corpus/b.py", "B = 1\n")
        self.assertEqual(detect_python.python_files(self.root, None), ["src/a.py"])
        self.assertEqual(detect_python.python_files(self.root, ["src/a.py", "gone.py", "x.txt"]), ["src/a.py"])


class JavaScriptDetectorTests(TemporaryRepository):
    def test_hollow_tests_are_found_for_missing_tautological_and_snapshot_only_assertions(self):
        self.write("src/a.test.ts", 'import { expect, it } from "vitest";\n\nit("empty", () => {\n  run();\n});\n\nit("same", () => {\n  expect(true).toBe(true);\n});\n\nit("snap", () => {\n  expect(run()).toMatchSnapshot();\n});\n\nit("good", () => {\n  expect(run()).toBe(1);\n});\n')
        found = detect_js.hollow_tests(self.root, None)
        self.assertEqual([(item.rule, item.line) for item in found], [("hollow.no-assertion", 3), ("hollow.tautology", 7), ("hollow.snapshot-only", 11)])

    def test_tsc_lines_are_parsed_and_environment_codes_are_recognised(self):
        match = detect_js.TSC_ERROR.match("src/a.ts(2,3): error TS2322: Type 'number | undefined' is not assignable to type 'number'.")
        self.assertEqual((match.group("path"), match.group("line"), match.group("column"), match.group("code")), ("src/a.ts", "2", "3", "TS2322"))
        self.assertIn("TS2307", detect_js.ENVIRONMENT_CODES)

    def test_body_matches_braces_and_ignores_braces_in_strings(self):
        text = 'it("x", () => { const a = "}"; if (a) { run(); } });'
        body, end = detect_js._body(text, text.index("{"))
        self.assertIn('const a = "}"', body)
        self.assertEqual(text[end], "}")

    def test_source_files_exclude_dependencies_declarations_of_build_and_corpus(self):
        for name in ("src/a.ts", "node_modules/x/b.js", "dist/c.js", "src/d.min.js", "tests/corpus/e.ts", "README.md"):
            self.write(name, "x\n")
        self.assertEqual(detect_js.source_files(self.root, None), ["src/a.ts"])


class MutatorTests(unittest.TestCase):
    def kinds(self, line):
        return sorted((before, after) for _, _, before, after in jsmutate.mutants_of_line(line))

    def test_comparison_logic_arithmetic_boolean_and_number_mutants(self):
        self.assertEqual(self.kinds("  if (a > 10) {"), [("10", "11"), (">", ">=")])
        self.assertEqual(self.kinds("x = a && b;"), [("&&", "||")])
        self.assertEqual(self.kinds("x = a * 2;"), [("*", "/"), ("2", "3")])
        self.assertEqual(self.kinds("ok = true;"), [("true", "false")])
        self.assertEqual(self.kinds("a === b"), [("===", "!==")])

    def test_strings_comments_imports_types_and_logging_are_not_mutated(self):
        for line in ('const s = "a > 10 && true";', "// a > 10", " * a > 10", 'import { a } from "./a";', "type A = { n: 5 };", "interface B { n: 5 }", "console.log(1 + 2);", "", "   "):
            self.assertEqual(jsmutate.mutants_of_line(line), [], line)

    def test_mutated_line_replaces_only_the_operator_and_keeps_the_rest(self):
        position, mutated, before, after = jsmutate.mutants_of_line("  if (a > 10) {")[0]
        self.assertEqual((position, mutated, before, after), (8, "  if (a >= 10) {", ">", ">="))

    def test_mask_keeps_the_length_of_the_line(self):
        line = 'x = "abc" + y // note'
        self.assertEqual(len(jsmutate.mask(line)), len(line))


class GoDetectorTests(TemporaryRepository):
    def test_hollow_go_tests_are_found(self):
        self.write("a_test.go", 'package a\n\nimport "testing"\n\nfunc TestEmpty(t *testing.T) {\n\tRun()\n}\n\nfunc TestGood(t *testing.T) {\n\tif Run() != 1 {\n\t\tt.Fatal("bad")\n\t}\n}\n')
        found = detect_go.hollow_tests(self.root, None)
        self.assertEqual([(item.rule, item.line) for item in found], [("hollow.no-assertion", 5)])

    def test_race_report_is_located_at_the_first_repository_frame(self):
        self.write("c.go", "package a\n")
        lines = ["WARNING: DATA RACE", "Read at 0x00 by goroutine 7:", "  a.Increment()", f"      {self.root}/c.go:15 +0x74", "Previous write at 0x00 by goroutine 6:"]
        finding = detect_go._race_finding(self.root, ".", "TestX", lines)
        self.assertEqual((finding.rule, finding.path, finding.line), ("race.data-race", "c.go", 15))
        self.assertIn("Read at 0x00 by goroutine 7", finding.message)

    def test_failure_with_panic_is_located_at_the_source_frame_and_assertion_at_the_test_line(self):
        self.write("t.go", "package a\n")
        panic = detect_go._failure_finding(self.root, ".", "TestP", ["panic: runtime error: index out of range [3] with length 3", f"\t{self.root}/t.go:8 +0x6c"])
        self.assertEqual((panic.rule, panic.path, panic.line), ("test.failed.exception", "t.go", 8))
        assertion = detect_go._failure_finding(self.root, ".", "TestA", ["    price_test.go:9: price: 10"])
        self.assertEqual((assertion.rule, assertion.path, assertion.line), ("test.failed.assertion", "price_test.go", 9))

    def test_mutesting_output_is_parsed_into_a_survivor_at_the_changed_line(self):
        self.write("price.go", "package a\n\nfunc Price(q int) int {\n\tif q > 10 {\n\t\treturn q * 9\n\t}\n\treturn q * 10\n}\n")
        output = "PASS \"/t/price.go.0\" with checksum x\n--- Original\n+++ New\n" + "@" * 2 + " -2,5 +2,5 " + "@" * 2 + "\n \n func Price(q int) int {\n-\tif q > 10 {\n+\tif q <= 10 {\n \t\treturn q * 9\n \t}\nFAIL \"/t/price.go.1\" with checksum y\n"
        found = detect_go._parse_mutesting(self.root, self.root, output)
        self.assertEqual([(item.rule, item.path, item.line) for item in found], [("mutation.survived", "price.go", 4)])

    def test_module_path_and_event_grouping(self):
        self.write("go.mod", "module example.org/app\n\ngo 1.22\n")
        self.assertEqual(detect_go.module_path(self.root), "example.org/app")
        events = '{"Action":"output","Package":"p","Test":"T","Output":"boom\\n"}\n{"Action":"fail","Package":"p","Test":"T"}\n{"Action":"output","Package":"p","Test":"U","Output":"fine\\n"}\n'
        self.assertEqual(detect_go._test_events(events), {"p|T": ["boom"]})


class RustDetectorTests(TemporaryRepository):
    def test_hollow_rust_tests_are_found_and_assertions_unwrap_and_should_panic_count(self):
        self.write("src/lib.rs", "#[test]\nfn empty() {\n    run();\n}\n\n#[test]\nfn good() {\n    assert_eq!(run(), 1);\n}\n\n#[test]\n#[should_panic]\nfn panics() {\n    run();\n}\n")
        found = detect_rust.hollow_tests(self.root, None)
        self.assertEqual([(item.rule, item.line) for item in found], [("hollow.no-assertion", 1)])

    def test_panic_and_missed_mutant_lines_are_parsed_with_position(self):
        match = detect_rust.PANIC.search("thread 'tests::last' (123) panicked at src/lib.rs:12:9:\nassertion `left == right` failed\n")
        self.assertEqual((match.group("test"), match.group("path"), match.group("line"), match.group("column")), ("tests::last", "src/lib.rs", "12", "9"))
        missed = detect_rust.MISSED.search("src/lib.rs:4:17: replace > with >= in price\n")
        self.assertEqual((missed.group("path"), missed.group("line"), missed.group("column")), ("src/lib.rs", "4", "17"))

    def test_workspace_members_are_not_separate_projects(self):
        self.write("Cargo.toml", '[workspace]\nmembers = ["a"]\n')
        self.write("a/Cargo.toml", '[package]\nname = "a"\n')
        self.write("b/Cargo.toml", '[package]\nname = "b"\n')
        self.assertEqual(detect_rust.cargo_directories(self.root), ["."])


class TemplateAndAnnotationTests(TemporaryRepository):
    def test_sql_template_placeholders_are_replaced_in_copies_with_unchanged_line_numbers(self):
        self.write("db/001.sql", "CREATE TABLE a (\n    v vector({{VECTOR_DIM}}),\n    n int\n);\n")
        self.write("db/002.sql", "SELECT 1;\n")
        workdir = os.path.join(self.directory.name, "work")
        os.makedirs(workdir)
        prepared, origin = detect_sql._prepared(self.root, ["db/001.sql", "db/002.sql"], workdir)
        self.assertEqual(prepared[1], "db/002.sql")
        with open(prepared[0], encoding="utf-8") as stream:
            self.assertEqual(stream.read().splitlines()[1], "    v vector(1),")
        self.assertEqual(list(origin.values()), ["db/001.sql"])

    def test_annotation_completeness_is_not_reported_and_test_paths_are_recognised(self):
        self.assertIn("no-untyped-def", detect_python.ANNOTATION_CODES)
        self.assertEqual(detect_python.ANNOTATION_ARGUMENTS[:2], ["--disable-error-code", detect_python.ANNOTATION_CODES[0]])
        for path in ("tests/unit/a.py", "pkg/test_a.py", "pkg/a_test.py"):
            self.assertTrue(detect_python.is_test_path(path), path)
        self.assertFalse(detect_python.is_test_path("pkg/a.py"))


if __name__ == "__main__":
    unittest.main()

# Copyright (c) @@YEAR@@ Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
