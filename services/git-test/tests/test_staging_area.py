#!/usr/bin/env python3
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/tests/test_staging_area.py
# Responsibility:   Corpus of the staging area: not staged elements, staged commit different from the tested one and failing smoke tests.
# Dependencies:     services/git-test/src/danaco_git_test/areas/staging.py, services/git-test/tests/support.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Korpus obszaru `staging`: repozytorium z `deploy/release.conf` i skryptem stanu `deploy/releases.py`, który wypisuje plik `status.txt` (zastępnik serwera wydań). W tabelach
znaczniki `R7`, `R10` i `R40` oznaczają wydanie z testowanego commita (skrót 7, 10 i 40 znaków), a `P7` i `P40` wydanie z jego poprzednika."""
import os
import subprocess
import unittest

import support
from danaco_git_test.area import AreaContext
from danaco_git_test.areas.staging import Staging
from danaco_git_test.providers import LocalProvider, ProviderChain

STATUS_SCRIPT = "import os, sys\nsys.stdout.write(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'status.txt')).read())\n"
FAILING_TEST = "def test_smoke():\n    assert 1 == 2\n"
PASSING_TEST = "def test_smoke():\n    assert 1 == 1\n"
NOT_STAGED_BUGS = ((["a"], ""), (["a"], "a: staging=- production=-"), (["a", "b"], "a: staging=R7 production=-"), (["a"], "b: staging=R7 production=-"),
                   (["a", "b"], "a: staging=R7 production=R7\nb: staging=- production=R7"))
NOT_STAGED_OKS = ((["a"], "a: staging=R7 production=-"), (["a", "b"], "a: staging=R7 production=-\nb: staging=R40 production=-"), (["a"], "a: staging=R7 production=R7"))
MISMATCH_BUGS = ((["a"], "a: staging=P7 production=-"), (["a"], "a: staging=P40 production=-"), (["a"], "a: staging=20261208-120000-0000000 production=-"),
                 (["a", "b"], "a: staging=R7 production=-\nb: staging=P7 production=-"), (["a"], "a: staging=latest production=-"))
MISMATCH_OKS = ((["a"], "a: staging=R7 production=-"), (["a"], "a: staging=R40 production=-"), (["a"], "a: staging=R10 production=-"))
SMOKE_BUGS = (({"tests/smoke/run.sh": "exit 1\n"}), ({"tests/smoke/run.sh": "exit 2\n"}), ({"tests/smoke/test_a.py": FAILING_TEST}),
              ({"tests/smoke/run.sh": "echo boom >&2\nexit 127\n"}), ({"tests/smoke/test_b.py": "def broken(:\n"}))
SMOKE_OKS = (({"tests/smoke/run.sh": "exit 0\n"}), ({"tests/smoke/test_a.py": PASSING_TEST}), ({}))


class StagingCorpus(support.Repository):
    """Klasa StagingCorpus uruchamia obszar staging na repozytorium z zastępnikiem serwera wydań."""

    def commit(self) -> str:
        """Metoda zatwierdza zmiany repozytorium i zwraca skrót commita."""
        subprocess.run(["git", "-C", self.root, "-c", "user.name=t", "-c", "user.email=t@example.org", "commit", "-q", "-m", "x"], check=True)
        return subprocess.run(["git", "-C", self.root, "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()

    def analyze(self, elements: list[str], status: str, extra: dict | None = None, script: str = STATUS_SCRIPT) -> list:
        """Metoda buduje repozytorium z elementami i plikami dodatkowymi i zwraca ustalenia obszaru; znaczniki wydań w stanie zamienia na skróty commitów."""
        self.write("deploy/release.conf", "[release]\nkeep = 5\n\n" + "".join(f"[element:{name}]\nparts = x\n\n" for name in elements))
        self.write("deploy/releases.py", script)
        self.write("first.txt", "1\n")
        parent = self.commit()
        self.write("second.txt", "2\n")
        for name, text in (extra or {}).items():
            self.write(name, text)
        head = self.commit()
        replaced = {"R7": head[:7], "R10": head[:10], "R40": head, "P7": parent[:7], "P40": parent}
        for token, commit in replaced.items():
            status = status.replace(f"={token} ", f"=20261208-120000-{commit} ").replace(f"={token}\n", f"=20261208-120000-{commit}\n")
        self.write("deploy/status.txt", status + "\n", add=False)
        files = subprocess.run(["git", "-C", self.root, "ls-files"], capture_output=True, text=True, check=True).stdout.split()
        context = AreaContext(self.root, "release", "check", files, {}, self.settings, ProviderChain(LocalProvider()), self.directory.name, all_files=files)
        return Staging().analyze(context)

    def rules(self, found: list, rule: str) -> list:
        """Metoda zwraca ustalenia jednej reguły."""
        return [item for item in found if item.rule == rule]

    def test_element_without_a_staged_release_is_reported(self) -> None:
        for elements, status in NOT_STAGED_BUGS:
            found = self.rules(self.analyze(elements, status), "staging.not-staged")
            self.assertTrue(found and all(item.path == "deploy/release.conf" and item.line >= 1 and item.expected for item in found), (elements, status))
            self.setUp()

    def test_staged_elements_are_not_reported(self) -> None:
        for elements, status in NOT_STAGED_OKS:
            self.assertEqual([], self.rules(self.analyze(elements, status), "staging.not-staged"), (elements, status))
            self.setUp()

    def test_release_of_another_commit_is_reported(self) -> None:
        for elements, status in MISMATCH_BUGS:
            found = self.rules(self.analyze(elements, status), "staging.commit-mismatch")
            self.assertTrue(found and all(item.expected for item in found), (elements, status))
            self.setUp()

    def test_release_of_the_tested_commit_is_not_reported(self) -> None:
        for elements, status in MISMATCH_OKS:
            self.assertEqual([], self.rules(self.analyze(elements, status), "staging.commit-mismatch"), (elements, status))
            self.setUp()

    def test_failing_smoke_tests_are_reported(self) -> None:
        for extra in SMOKE_BUGS:
            found = self.rules(self.analyze(["a"], "a: staging=R7 production=-", extra), "staging.smoke-failed")
            self.assertTrue(found and found[0].path == "tests/smoke" and found[0].expected, extra)
            self.setUp()

    def test_passing_or_missing_smoke_tests_are_not_reported(self) -> None:
        for extra in SMOKE_OKS:
            self.assertEqual([], self.rules(self.analyze(["a"], "a: staging=R7 production=-", extra), "staging.smoke-failed"), extra)
            self.setUp()

    def test_status_command_failure_is_unavailable_not_a_pass(self) -> None:
        found = self.analyze(["a"], "", script="import sys\nsys.exit(3)\n")
        self.assertEqual(["environment.staging-unavailable"], [item.rule for item in found])

    def test_repository_without_release_recipe_has_nothing_to_check(self) -> None:
        self.write("first.txt", "1\n")
        self.commit()
        context = AreaContext(self.root, "release", "check", ["first.txt"], {}, self.settings, ProviderChain(LocalProvider()), self.directory.name, all_files=["first.txt"])
        self.assertEqual([], Staging().analyze(context))
        self.assertFalse(os.path.exists(os.path.join(self.root, "deploy")))


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
