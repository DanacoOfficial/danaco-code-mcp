# Copyright (c) @@YEAR@@ Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           tests/verify/test_rules.py
# Responsibility:   Tests of the code and text rules: exact positions, limits, import graph, automatic fixes and the check mode that changes nothing.
# Dependencies:     tools/verify/rules.py, rules_source.py, rules_graph.py, rules_code.py, rules_text.py, configurability.py, verify.py
# Author:           Danaco Official
# Version:          @@VERSION@@, @@DATE@@
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy reguł kodu i tekstu na tymczasowych repozytoriach git: dokładne miejsca ustaleń, limity, graf importów, poprawki automatyczne (idempotentne) i tryb sprawdzania."""
import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

HERE = os.path.dirname(os.path.realpath(__file__))
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(HERE, "..", "..", "tools", "verify"))
import configurability  # noqa: E402
import rules  # noqa: E402
import rules_code  # noqa: E402
import rules_graph  # noqa: E402
import rules_source  # noqa: E402
import rules_text  # noqa: E402
import verify  # noqa: E402


class Repository(unittest.TestCase):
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

    def digest(self):
        result = {}
        for directory, names, files in os.walk(self.root):
            names[:] = [name for name in names if name != ".git"]
            for name in files:
                with open(os.path.join(directory, name), "rb") as stream:
                    result[os.path.join(directory, name)] = hashlib.sha256(stream.read()).hexdigest()
        return result

    def files(self):
        return subprocess.run(["git", "-C", self.root, "ls-files"], capture_output=True, text=True, check=True).stdout.splitlines()


class SourceTests(unittest.TestCase):
    def test_mask_keeps_layout_and_hides_comments_and_strings(self):
        text = 'const a = "if (x) {";  // if\nlet b = `x`; /* } */\n'
        masked = rules_source.mask(text, "script")
        self.assertEqual(len(masked), len(text))
        self.assertEqual(masked.count("\n"), 2)
        self.assertNotIn("if", masked)
        self.assertNotIn("}", masked)

    def test_python_units_have_exact_position_length_and_complexity(self):
        source = "class A:\n    def f(self, x):\n        if x and x > 1:\n            return 1\n        for _ in range(x):\n            pass\n        return 0\n"
        unit = rules_source.units_of("a.py", source)[0]
        self.assertEqual((unit.name, unit.line, unit.column, unit.lines, unit.complexity), ("f", 2, 5, 6, 4))

    def test_nested_python_function_does_not_raise_the_complexity_of_the_parent(self):
        source = "def outer(x):\n    def inner(y):\n        if y:\n            return 1\n        return 0\n    return inner(x)\n"
        units = {unit.name: unit for unit in rules_source.units_of("a.py", source)}
        self.assertEqual((units["outer"].complexity, units["inner"].complexity), (1, 2))

    def test_brace_languages_give_functions_with_position_and_branches(self):
        script = "export function pick(a: number): number {\n  if (a > 1 && a < 5) {\n    return a;\n  }\n  return a ? 1 : 0;\n}\n"
        unit = rules_source.units_of("a.ts", script)[0]
        self.assertEqual((unit.name, unit.line, unit.lines, unit.complexity), ("pick", 1, 6, 4))
        go = "package a\n\nfunc (s *S) Pick(a int) int {\n\tswitch a {\n\tcase 1:\n\t\treturn 1\n\t}\n\treturn 0\n}\n"
        self.assertEqual(rules_source.units_of("a.go", go)[0].complexity, 2)
        rust = "fn pick(a: i32) -> i32 {\n    match a {\n        1 => 1,\n        _ => 0,\n    }\n}\n"
        self.assertEqual(rules_source.units_of("a.rs", rust)[0].complexity, 3)


class GraphTests(Repository):
    def test_components_scc_finds_cycles_and_ignores_acyclic_edges(self):
        graph = {"a": {"b"}, "b": {"c"}, "c": {"a"}, "d": {"a"}, "e": set()}
        self.assertEqual(rules_graph.strongly_connected(set(graph), graph), [["a", "b", "c"]])

    def test_relative_python_imports_and_submodules_form_edges(self):
        self.write("pkg/__init__.py", "")
        self.write("pkg/a.py", "from . import b\n")
        self.write("pkg/b.py", "from .a import thing\n")
        edges = rules_graph.python_edges(self.root, self.files())
        self.assertIn(("pkg/a.py", "pkg/b.py", 1, 1), edges)
        found = rules_graph.cycle_findings(edges)
        self.assertTrue(any(item.rule == "structure.import-cycle" and item.path == "pkg/a.py" and item.line == 1 for item in found))

    def test_dependency_matrix_follows_the_component_standard(self):
        edges = [("apps/web/a.ts", "apps/admin/b.ts", 3, 1), ("apps/web/a.ts", "packages/ui/c.ts", 4, 1), ("services/api/s.py", "apps/web/a.ts", 5, 1),
                 ("packages/ui/c.ts", "services/api/s.py", 6, 1), ("contracts/x.ts", "packages/ui/c.ts", 7, 1), ("services/api/s.py", "databases/m.sql", 8, 1), ("apps/web/a.ts", "apps/web/z.ts", 9, 1)]
        found = rules_graph.dependency_findings(edges)
        self.assertEqual(sorted((item.path, item.line) for item in found), [("apps/web/a.ts", 3), ("contracts/x.ts", 7), ("packages/ui/c.ts", 6), ("services/api/s.py", 5)])

    def test_script_imports_resolve_extensions_and_index_files(self):
        self.write("apps/web/src/a.ts", 'import { x } from "./lib";\nimport y from "../../../packages/ui/index.js";\n')
        self.write("apps/web/src/lib/index.ts", "export const x = 1;\n")
        self.write("packages/ui/index.ts", "export default 1;\n")
        edges = rules_graph.script_edges(self.root, self.files())
        self.assertEqual(sorted((a, b) for a, b, _, _ in edges), [("apps/web/src/a.ts", "apps/web/src/lib/index.ts"), ("apps/web/src/a.ts", "packages/ui/index.ts")])


class CodeRuleTests(Repository):
    def test_duplicates_report_the_second_occurrence_and_the_first_place(self):
        body = "".join(f"value_{index} = {index} + 1\n" for index in range(6))
        self.write("src/a.py", body)
        self.write("src/b.py", "x = 0\n" + body)
        found = rules_code.duplicate_findings(self.root, self.files(), {"rules": {"duplicate_window": 5, "max_duplicate_ratio": 1}})
        self.assertEqual([(item.path, item.line) for item in found], [("src/b.py", 2)])
        self.assertIn("src/a.py:1", found[0].message)

    def test_duplicate_ratio_over_the_limit_is_reported_once(self):
        body = "".join(f"value_{index} = {index} + 1\n" for index in range(6))
        self.write("src/a.py", body)
        self.write("src/b.py", body)
        found = rules_code.duplicate_findings(self.root, self.files(), {"rules": {"duplicate_window": 5, "max_duplicate_ratio": 0.1}})
        self.assertEqual(sorted(item.rule for item in found), ["structure.duplicate-code", "structure.duplicate-ratio"])

    def test_directory_rules_depth_pass_through_and_single_file(self):
        files = ["a/b/c/d.py", "a/b/c/e.py", "x/y/only.py", "x/z/p.py", "x/z/q.py", "top.py"]
        found = {(item.rule, item.path) for item in rules_code.directory_findings(files, {"rules": {"max_depth": 2}})}
        self.assertEqual(found, {("structure.depth", "a/b/c"), ("structure.pass-through-directory", "a/b"), ("structure.single-file-directory", "x/y")})

    def test_limits_come_from_the_rules_section_and_files_over_the_limit_are_reported_at_the_first_excess_line(self):
        self.write("src/a.py", "\n".join(["# komentarz"] * 7) + "\n")
        found = rules_code.length_findings(self.root, self.files(), {"rules": {"max_file_lines": 5}})
        self.assertEqual([(item.rule, item.line, item.column) for item in found], [("structure.file-length", 6, 1)])


class TextRuleTests(Repository):
    def test_setext_heading_is_not_a_conflict_marker_but_a_real_conflict_is(self):
        self.write("a.md", "Tytuł\n=======\n")
        self.write("b.py", "x = 1\n<<<<<<< HEAD\ny = 2\n=======\ny = 3\n>>>>>>> topic\n")
        found = rules_text.conflict_findings(self.root, self.files())
        self.assertEqual([(item.path, item.line) for item in found], [("b.py", 2), ("b.py", 4), ("b.py", 6)])

    def test_documents_report_missing_targets_with_column_and_ignore_code_fences(self):
        self.write("docs/a.md", "# A\n\nSee [b](b.md) and `docs/gone.md` here.\n\n```\n[x](nope.md)\n```\n")
        self.write("docs/b.md", "# B\n")
        found = rules_text.documentation_findings(self.root, self.files(), {})
        self.assertEqual([(item.rule, item.line, item.column) for item in found], [("docs.dangling-reference", 3, 20)])

    def test_header_version_must_match_the_single_source_and_fix_is_idempotent(self):
        self.write("VERSION", "2.0.0\n")
        self.write("src/a.py", "# Version:          1.0.0\nX = 1\n")
        found = rules.run_rules(self.root, {}, self.files(), None, "versions")[0].findings
        self.assertEqual([(item.path, item.line, item.column) for item in found], [("src/a.py", 1, 21)])
        fixed = rules.run_rules(self.root, {}, self.files(), None, "versions", True)[0]
        self.assertEqual((fixed.status, [item.fix_applied for item in fixed.findings]), ("ok", [True]))
        after = self.digest()
        again = rules.run_rules(self.root, {}, self.files(), None, "versions", True)[0]
        self.assertEqual((again.status, again.findings), ("ok", []))
        self.assertEqual(self.digest(), after)

    def test_check_mode_changes_no_file(self):
        self.write("VERSION", "2.0.0\n")
        self.write("src/a.py", "# Version:          1.0.0\nX = 1\n")
        before = self.digest()
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            verify.main(["--root", self.root, "--level", "full", "--only", "rules", "--check", "--json"])
        self.assertEqual(self.digest(), before)

    def test_json_output_has_the_documented_fields_and_the_summary_counts_fixed_findings(self):
        self.write("VERSION", "2.0.0\n")
        self.write("src/a.py", "# Version:          1.0.0\nX = 1\n")
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            verify.main(["--root", self.root, "--level", "full", "--only", "rules", "--fix", "--json"])
        item = [finding for step in json.loads(out.getvalue())["steps"] for finding in step["findings"]][0]
        self.assertEqual({key: item[key] for key in ("rule", "path", "line", "column", "fix_applied")}, {"rule": "headers.version-source", "path": "src/a.py", "line": 1, "column": 21, "fix_applied": True})
        self.assertIn("poprawionych automatycznie 1, do poprawy ręcznej 0", err.getvalue())

    def test_function_comments_are_required_and_must_end_with_a_sentence(self):
        self.write("src/a.py", 'def f(x):\n    """opis"""\n    y = x\n    return y\n\n\ndef g(x):\n    y = x\n    return y\n')
        found = rules_text.comment_findings(self.root, self.files(), {})
        self.assertEqual([(item.rule, item.line) for item in found], [("comments.sentence", 1), ("comments.function-missing", 7)])


class EnvironmentRuleTests(unittest.TestCase):
    def test_name_prefix_read_outside_config_and_missing_description(self):
        files = {"src/config.py": 'import os\nA = os.environ["DANACO_X_A"]\n', "src/app.py": 'import os\nB = os.environ["OTHER"]\n'}
        found, _ = configurability.scan(files, "# opis\nDANACO_X_A=1\nOTHER=2\n", {"env_prefix": "DANACO_X_"})
        self.assertEqual(sorted((item.rule, item.path, item.line) for item in found),
                         [("variable-description-missing", ".env.example", 3), ("variable-name", "src/app.py", 2), ("variable-read-outside-config", "src/app.py", 2)])

    def test_prefix_comes_from_the_repository_name(self):
        self.assertEqual(verify.environment_prefix("/srv/x/danaco-pulse-app", {}), "DANACO_PULSE_APP_")
        self.assertEqual(verify.environment_prefix("/srv/x/danaco-too/repository", {}), "DANACO_TOO_")
        self.assertEqual(verify.environment_prefix("/srv/x/y", {"env_prefix": "ZZ_"}), "ZZ_")


if __name__ == "__main__":
    unittest.main()

# Copyright (c) @@YEAR@@ Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
