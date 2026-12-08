# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/tests/test_ecosystem_examples.py
# Responsibility:   Examples of the rules ecosystem.tool-missing, ecosystem.no-suite and suite.unreadable: five faulty and three correct cases per rule.
# Dependencies:     danaco_git_test/techniques/languages/ecosystems.py, danaco_git_test/techniques/languages/suites.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Przykłady reguł wykrywania ekosystemów i czytelności plików: tabele błędnych i poprawnych przypadków, które liczy test_rule_corpus.py; reguły są funkcjami bez dostępu do sieci."""
import os
import tempfile
import unittest

import support  # noqa: F401
from danaco_git_test.techniques.languages import ecosystems, suites

ALL_TOOLS = {tool for spec in ecosystems.ECOSYSTEMS.values() for tool in spec["tools"]}
TOOL_BUGS = (
    (["src/app.py"], "ruff"),
    (["src/app.ts"], "tsc"),
    (["main.go"], "staticcheck"),
    (["Cargo.toml"], "cargo-clippy"),
    (["scripts/run.sh"], "shellcheck"),
)
TOOL_OKS = ((["src/app.py"], "python"), (["package.json"], "typescript"), (["docs/readme.md"], "docs"))
NO_SUITE_BUGS = (["lib/app.rb"], ["index.php"], ["App.swift"], ["lib/main.dart"], ["init.lua"])
NO_SUITE_OKS = ((["lib/app.rb"], {"ecosystems": {"accepted": ["ruby"]}}), (["src/app.py"], {}), (["docs/readme.md"], {}))
UNREADABLE_BUGS = ("a.py", "b.go", "c.sh", "d.sql", "e.ts")
UNREADABLE_OKS = (("a.py", "x = 1\n"), ("b.go", "package b\n"), ("c.sh", "echo ok\n"))


class EcosystemExamples(unittest.TestCase):
    def test_missing_tool_is_reported_for_the_detected_language(self):
        for files, tool in TOOL_BUGS:
            with self.subTest(tool=tool):
                found = ecosystems.check(files, {}, ALL_TOOLS - {tool})
                self.assertIn(("ecosystem.tool-missing", files[0]), [(item.rule, item.path) for item in found])
                self.assertTrue(any(tool in item.message for item in found))

    def test_complete_toolset_gives_no_missing_tool_finding(self):
        for files, name in TOOL_OKS:
            with self.subTest(case=name):
                self.assertEqual([item for item in ecosystems.check(files, {}, ALL_TOOLS) if item.rule == "ecosystem.tool-missing"], [])

    def test_language_without_suite_is_reported(self):
        for files in NO_SUITE_BUGS:
            with self.subTest(files=files):
                found = ecosystems.check(files, {}, ALL_TOOLS)
                self.assertEqual([item.rule for item in found if item.rule == "ecosystem.no-suite"], ["ecosystem.no-suite"])

    def test_accepted_or_supported_language_gives_no_suite_finding(self):
        for files, config in NO_SUITE_OKS:
            with self.subTest(files=files):
                self.assertEqual([item for item in ecosystems.check(files, config, ALL_TOOLS) if item.rule == "ecosystem.no-suite"], [])


class SuiteExamples(unittest.TestCase):
    def test_unreadable_source_is_reported(self):
        for name in UNREADABLE_BUGS:
            with self.subTest(name=name), tempfile.TemporaryDirectory(prefix="suite-unreadable-") as root:
                os.mkdir(os.path.join(root, name))
                found = suites.analyze_files(root, [name])
                self.assertEqual([(item.rule, item.path) for item in found], [("suite.unreadable", name)])

    def test_readable_source_gives_no_unreadable_finding(self):
        for name, text in UNREADABLE_OKS:
            with self.subTest(name=name), tempfile.TemporaryDirectory(prefix="suite-readable-") as root:
                with open(os.path.join(root, name), "w", encoding="utf-8") as stream:
                    stream.write(text)
                self.assertEqual([item for item in suites.analyze_files(root, [name]) if item.rule == "suite.unreadable"], [])


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
