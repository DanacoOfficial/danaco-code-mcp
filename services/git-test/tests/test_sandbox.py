# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/tests/test_sandbox.py
# Responsibility:   Tests of the rule tests.leaves-no-files: own temporary directory of the test run and detection of files left behind.
# Dependencies:     danaco_git_test/sandbox.py, danaco_git_test/settings.py, danaco_git_test/engine.py, git
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy reguły tests.leaves-no-files: katalog przebiegu trafia tylko do środowiska programów potomnych, pliki pozostawione w nim, w repozytorium
i w katalogu projektu są zgłaszane z miejscem, a obszary bez testów nie dostają katalogu przebiegu."""
import os
import unittest

import support
from danaco_git_test import engine, sandbox, settings
from danaco_git_test.finding import FAIL, OK


class SandboxTests(support.Repository):
    def guarded(self, areas=("tests",)):
        results = []
        return results, sandbox.guarded(self.root, list(areas), self.directory.name, results)

    def test_clean_run_passes_and_the_process_environment_stays_unchanged(self) -> None:
        before = os.environ.get("TMPDIR")
        results, block = self.guarded()
        with block:
            directory = settings.child_environment()["TMPDIR"]
            self.assertTrue(os.path.isdir(directory))
            self.assertEqual(settings.child_environment()["TEMP"], directory)
            self.assertEqual(os.environ.get("TMPDIR"), before)
        self.assertEqual([(result.name, result.status) for result in results], [(sandbox.RULE, OK)])
        self.assertFalse(os.path.exists(directory))
        self.assertNotEqual(settings.child_environment().get("TMPDIR"), directory)

    def test_file_left_in_the_run_directory_is_reported_with_its_place(self) -> None:
        results, block = self.guarded()
        with block:
            directory = settings.child_environment()["TMPDIR"]
            os.makedirs(os.path.join(directory, "pytest-of-x"))
            with open(os.path.join(directory, "pytest-of-x", "log.txt"), "w", encoding="utf-8") as stream:
                stream.write("x")
        self.assertEqual(results[0].status, FAIL)
        self.assertEqual([item.path for item in results[0].findings], ["pytest-of-x/", "pytest-of-x/log.txt"])

    def test_new_untracked_file_in_the_repository_is_reported_and_old_ones_are_not(self) -> None:
        self.write("old.txt", "x", add=False)
        results, block = self.guarded()
        with block:
            self.write("new.txt", "x", add=False)
        self.assertEqual([item.path for item in results[0].findings], ["new.txt"])

    def test_new_entry_in_the_project_directory_is_reported(self) -> None:
        self.assertEqual(sandbox.project_entries(self.directory.name), set())
        results, block = self.guarded()
        with block, open(os.path.join(self.directory.name, "result.txt"), "w", encoding="utf-8") as stream:
            stream.write("x")
        self.assertEqual([item.path for item in results[0].findings], ["result.txt"])

    def test_areas_without_tests_get_no_run_directory(self) -> None:
        results, block = self.guarded(("conflicts", "config"))
        with block:
            self.assertEqual(settings.child_environment().get("TMPDIR"), os.environ.get("TMPDIR"))
        self.assertEqual(results, [])

    def test_engine_reports_a_file_left_by_the_tests_of_the_repository(self) -> None:
        self.write("tests/run-all.sh", "touch \"$TMPDIR/zostawiony\"\n")
        report = engine.run(self.root, scope="full", areas=["shell-tests"], settings=self.settings)
        rule = [result for result in report.results if result.name == sandbox.RULE]
        self.assertEqual([(result.status, [item.path for item in result.findings]) for result in rule], [(FAIL, ["zostawiony"])])
        self.assertFalse(report.passed)


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
