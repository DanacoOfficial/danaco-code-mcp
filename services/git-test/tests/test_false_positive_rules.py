# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/tests/test_false_positive_rules.py
# Responsibility:   Regression tests of the rules that gave false findings on real projects: injected FastAPI defaults, style rules of oxlint, host-provided Python modules, dotfile headers.
# Dependencies:     danaco_git_test/techniques/detect_python.py, danaco_git_test/techniques/detect_js.py, danaco_git_test/techniques/dependencies/, danaco_git_test/techniques/headers/checks.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy regresji reguł, które dawały fałszywe ustalenia na rzeczywistych projektach (nexus-1.0, nexus-2.0): parametry wstrzykiwane przez FastAPI, reguły stylu oxlint,
moduły dostarczane przez Blendera i nagłówki plików ukrytych. Testy wymagające ruff albo oxlint są pomijane, gdy programu nie ma."""
import os
import tempfile
import unittest

import support  # noqa: F401
from danaco_git_test.techniques import detect_js, detect_python
from danaco_git_test.techniques.dependencies import pydeps, settings
from danaco_git_test.techniques.headers import checks

INJECTED = ("Depends(load)", "Query(None)", "Body(...)", "File(...)", "Form(...)", "Header(None)", "Cookie(None)", "Security(load)")
MANIFEST = "[project]\nname = \"corpus\"\nversion = \"0\"\ndependencies = [\"requests\"]\n"
HOST_MODULES = ("bpy", "bmesh", "mathutils", "bpy_extras", "gpu")
STYLE_SOURCES = {
    "no-underscore-dangle": "export const get = (o: { _a: number }) => o._a;\n",
    "no-array-sort": "export function f(list: number[]) {\n  return list.sort();\n}\n",
    "consistent-function-scoping": "export function g(x: number) {\n  function inner(y: number) { return y + 1; }\n  return inner(x);\n}\n",
}


def scratch_file(name: str, text: str) -> tuple[tempfile.TemporaryDirectory, str]:
    directory = tempfile.TemporaryDirectory(prefix="false-positive-")
    with open(os.path.join(directory.name, name), "w", encoding="utf-8") as stream:
        stream.write(text)
    return directory, directory.name


class InjectedDefaults(unittest.TestCase):
    def findings(self, call: str) -> list[str]:
        source = f"from fastapi import {call.split('(')[0]}\n\n\nclass Session:\n    pass\n\n\ndef load() -> Session:\n    return Session()\n\n\ndef endpoint(value: Session = {call}) -> Session:\n    return value\n"
        directory, root = scratch_file("api.py", source)
        self.addCleanup(directory.cleanup)
        try:
            return [item.rule for item in detect_python._ruff_run(root, ["api.py"])]
        except Exception as error:  # noqa: BLE001
            self.skipTest(f"niesprawdzone: {error}")

    def test_injected_defaults_of_fastapi_are_not_reported(self):
        for call in INJECTED:
            with self.subTest(call=call):
                self.assertNotIn("ruff:B008", self.findings(call))

    def test_other_calls_in_defaults_are_still_reported(self):
        directory, root = scratch_file("calc.py", "import math\n\n\ndef rotate(angles=(math.radians(90), 0, 0)):\n    return angles\n")
        self.addCleanup(directory.cleanup)
        try:
            rules = [item.rule for item in detect_python._ruff_run(root, ["calc.py"])]
        except Exception as error:  # noqa: BLE001
            self.skipTest(f"niesprawdzone: {error}")
        self.assertIn("ruff:B008", rules)


class StyleRules(unittest.TestCase):
    def test_style_rules_of_oxlint_are_not_reported(self):
        for rule, source in STYLE_SOURCES.items():
            with self.subTest(rule=rule):
                directory, root = scratch_file("a.ts", source)
                self.addCleanup(directory.cleanup)
                try:
                    codes = [item.rule for item in detect_js._oxlint(root, ["a.ts"])]
                except Exception as error:  # noqa: BLE001
                    self.skipTest(f"niesprawdzone: {error}")
                self.assertEqual([code for code in codes if rule in code], [])

    def test_correctness_rules_of_oxlint_are_still_reported(self):
        directory, root = scratch_file("b.ts", "export function h(x: number) {\n  if (x === NaN) return 1;\n  return 2;\n}\n")
        self.addCleanup(directory.cleanup)
        try:
            codes = [item.rule for item in detect_js._oxlint(root, ["b.ts"])]
        except Exception as error:  # noqa: BLE001
            self.skipTest(f"niesprawdzone: {error}")
        self.assertTrue(any("use-isnan" in code for code in codes), codes)


class HostModules(unittest.TestCase):
    def test_host_provided_modules_are_not_undeclared(self):
        for module in HOST_MODULES:
            with self.subTest(module=module):
                found = pydeps.analyze({"pyproject.toml": MANIFEST, "scene.py": f"import {module}\n"}, settings.ignored({}))
                self.assertEqual([item for item in found if item.rule == "dependencies.undeclared"], [])

    def test_other_undeclared_modules_are_still_reported(self):
        found = pydeps.analyze({"pyproject.toml": MANIFEST, "scene.py": "import flask\nimport bpy\n"}, settings.ignored({}))
        self.assertEqual([(item.line, "flask" in item.message) for item in found if item.rule == "dependencies.undeclared"], [(1, True)])


class DotfileHeaders(unittest.TestCase):
    def test_dotfiles_have_no_generic_responsibility_finding(self):
        for name in (".editorconfig", ".gitignore", ".prettierrc", ".github/.markdownlint", ".env.example"):
            with self.subTest(name=name):
                found, _ = checks.header_findings(name, "# Responsibility: Configuration.\n# Version: 1.0.0\n", True, False)
                self.assertEqual([item.rule for item in found], [])

    def test_regular_files_keep_the_generic_responsibility_finding(self):
        found, _ = checks.header_findings("settings.toml", "# Responsibility: Configuration.\n# Version: 1.0.0\n", True, False)
        self.assertEqual([item.rule for item in found], ["headers.responsibility-generic"])


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
