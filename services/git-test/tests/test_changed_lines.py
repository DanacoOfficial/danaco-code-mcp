# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/tests/test_changed_lines.py
# Responsibility:   Tests narrowing function-level findings of the staged scope to functions with lines changed in the git index.
# Dependencies:     services/git-test/src/danaco_git_test/changed_lines.py, services/git-test/src/danaco_git_test/engine.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy zawężenia reguł funkcji do zmian: odczyt `git diff -U0` (plik nowy, przeniesiony bez zmian i ze zmianą, usunięcie wierszy), decyzja dla ustalenia
oraz przebieg programu git-test w zakresie `staged` na repozytorium tymczasowym: przeniesienie pliku nie zgłasza dawnej złożoności, zmiana wewnątrz funkcji ją zgłasza."""
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.realpath(__file__))
sys.dont_write_bytecode = True
import support  # noqa: F401
from danaco_git_test import changed_lines, engine  # noqa: E402
from danaco_git_test.finding import FAIL, OK, AreaResult, Finding  # noqa: E402

MODIFIED = "diff --git a/src/a.py b/src/a.py\nindex 1..2 100644\n--- a/src/a.py\n+++ b/src/a.py\n@@ -3,0 +4,2 @@ def f():\n+x\n+y\n@@ -9 +11 @@\n-a\n+b\n@@ -20,2 +22,0 @@\n-c\n-d\n"
NEW = "diff --git a/src/b.py b/src/b.py\nnew file mode 100644\nindex 0..1\n--- /dev/null\n+++ b/src/b.py\n@@ -0,0 +1,3 @@\n+a\n+b\n+c\n"
RENAMED = "diff --git a/old/c.py b/new/c.py\nsimilarity index 100%\nrename from old/c.py\nrename to new/c.py\n"
RENAMED_CHANGED = "diff --git a/old/d.py b/new/d.py\nsimilarity index 90%\nrename from old/d.py\nrename to new/d.py\nindex 1..2 100644\n--- a/old/d.py\n+++ b/new/d.py\n@@ -2 +2 @@\n-import a\n+import b\n"
BRANCHES = "".join(f"    if value == {number}:\n        return {number}\n" for number in range(20))
COMPLEX = f'"""Moduł próbny."""\n\n\ndef pick(value):\n    """Funkcja zwraca wartość z tablicy przypadków."""\n{BRANCHES}    return -1\n'


def finding(rule, line, end_line=0, path="src/a.py"):
    """Funkcja zwraca ustalenie próbne reguły w pliku `path` od wiersza `line` do `end_line`."""
    return Finding(rule, path, line, 1, "opis", end_line=end_line)


def git(root, *arguments):
    """Funkcja wykonuje git w repozytorium próbnym z ustaloną tożsamością autora i zwraca standardowe wyjście."""
    command = ["git", "-C", root, "-c", "user.name=Test", "-c", "user.email=test@example.invalid", "-c", "commit.gpgsign=false", *arguments]
    return subprocess.run(command, capture_output=True, text=True, check=True).stdout


class Parse(unittest.TestCase):
    def test_modified_file_lists_added_and_changed_lines_only(self):
        self.assertEqual(changed_lines.parse(MODIFIED), {"src/a.py": {4, 5, 11}})

    def test_new_file_is_checked_whole(self):
        self.assertEqual(changed_lines.parse(NEW), {"src/b.py": None})

    def test_pure_rename_has_no_changed_lines(self):
        self.assertEqual(changed_lines.parse(RENAMED), {"new/c.py": set()})

    def test_rename_with_change_lists_the_changed_line_under_the_new_path(self):
        self.assertEqual(changed_lines.parse(RENAMED_CHANGED), {"new/d.py": {2}})


class Touches(unittest.TestCase):
    changed = {"src/a.py": {4, 5, 11}, "src/b.py": None, "new/c.py": set()}

    def test_function_rule_spanning_a_changed_line_is_kept(self):
        self.assertTrue(changed_lines.touches(finding("structure.complexity", 1, 6), self.changed))

    def test_function_rule_outside_changed_lines_is_dropped(self):
        self.assertFalse(changed_lines.touches(finding("structure.complexity", 30, 40), self.changed))

    def test_comment_rule_on_renamed_file_is_dropped(self):
        self.assertFalse(changed_lines.touches(finding("comments.function-missing", 3, 9, "new/c.py"), self.changed))

    def test_new_file_keeps_every_finding(self):
        self.assertTrue(changed_lines.touches(finding("hollow.no-assertion", 50, 0, "src/b.py"), self.changed))

    def test_other_rules_are_never_dropped(self):
        self.assertTrue(changed_lines.touches(finding("secrets.token", 30), self.changed))

    def test_file_outside_the_diff_keeps_findings(self):
        self.assertTrue(changed_lines.touches(finding("structure.complexity", 1, 2, "src/z.py"), self.changed))


class Narrow(unittest.TestCase):
    def test_step_failed_only_by_dropped_findings_passes(self):
        result = AreaResult("rules-length", "długość", FAIL, 0.1, ["x"], [finding("structure.complexity", 30, 40)])
        narrowed = changed_lines.narrow([result], {"src/a.py": {4}})
        self.assertEqual((narrowed[0].status, narrowed[0].findings), (OK, []))
        self.assertIn("pominięto 1 ustaleń", narrowed[0].detail[-1])

    def test_step_with_a_kept_finding_still_fails(self):
        result = AreaResult("rules-length", "długość", FAIL, 0.1, ["x"], [finding("structure.complexity", 30, 40), finding("structure.complexity", 1, 6)])
        narrowed = changed_lines.narrow([result], {"src/a.py": {4}})
        self.assertEqual((narrowed[0].status, len(narrowed[0].findings)), (FAIL, 1))

    def test_unchanged_step_is_returned_as_is(self):
        result = AreaResult("secrets", "sekrety", FAIL, 0.1, ["x"], [finding("secrets.token", 30)])
        self.assertIs(changed_lines.narrow([result], {"src/a.py": {4}})[0], result)


class StagedRun(unittest.TestCase):
    def complexity(self, root):
        """Funkcja zwraca wiersze ustaleń `structure.complexity` przebiegu programu git-test w zakresie staged."""
        report = engine.run(root, scope="staged", areas=["rules-length"])
        return [item.line for result in report.results for item in result.findings if item.rule == "structure.complexity"]

    def test_rename_hides_old_debt_and_a_change_inside_the_function_reports_it(self):
        with tempfile.TemporaryDirectory() as root:
            git(root, "init", "-q", "-b", "main")
            os.makedirs(os.path.join(root, "old"))
            with open(os.path.join(root, "old", "pick.py"), "w", encoding="utf-8") as stream:
                stream.write(COMPLEX)
            git(root, "add", "-A")
            git(root, "commit", "-q", "-m", "chore: add module")
            git(root, "mv", "old", "new")
            self.assertEqual(self.complexity(root), [])
            path = os.path.join(root, "new", "pick.py")
            with open(path, "w", encoding="utf-8") as stream:
                stream.write(COMPLEX.replace("return -1", "return -2"))
            git(root, "add", "-A")
            self.assertEqual(self.complexity(root), [4])


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
