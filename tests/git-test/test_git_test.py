# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           tests/git-test/test_git_test.py
# Responsibility:   Tests of tools/git-test/git-test.py: choice of the danaco_git_test package, passing of arguments and exit codes, repository root, missing package.
# Dependencies:     tools/git-test/git-test.py, python3, sh
# Author:           Danaco Official
# Version:          2.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy skryptu `tools/git-test/git-test.py`: skrypt nie zawiera kontroli, tylko wybiera pakiet danaco_git_test (katalog repozytorium albo polecenie na PATH),
przekazuje argumenty i kod wyjścia oraz dopisuje korzeń repozytorium. Każdy przypadek działa na kopii skryptu w katalogu tymczasowym z pakietem mock
albo poleceniem mock i z PATH ograniczonym do katalogu poleceń mock, więc wynik nie zależy od pakietu zainstalowanego na hoście."""
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.realpath(__file__))
SCRIPT = os.path.realpath(os.path.join(HERE, "..", "..", "tools", "git-test", "git-test.py"))
FAKE_CLI = "def main(argv):\n    print('pakiet ' + ' '.join(argv))\n    return 7\n"
FAKE_COMMAND = "#!/bin/sh\necho \"polecenie $*\"\nexit 3\n"


class ScriptLayout(unittest.TestCase):
    """Klasa ScriptLayout buduje tymczasowe repozytorium z kopią skryptu i katalog PATH z poleceniami mock."""

    def setUp(self) -> None:
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        base = os.path.realpath(self.directory.name)
        self.root = os.path.join(base, "repository")
        self.bin = os.path.join(base, "bin")
        os.makedirs(os.path.join(self.root, "tools", "git-test"))
        os.makedirs(self.bin)
        self.script = os.path.join(self.root, "tools", "git-test", "git-test.py")
        shutil.copyfile(SCRIPT, self.script)

    def fake_package(self) -> None:
        """Tworzy w repozytorium pakiet mock danaco_git_test, którego polecenie wypisuje argumenty i kończy się kodem 7."""
        package = os.path.join(self.root, "services", "git-test", "src", "danaco_git_test")
        os.makedirs(package)
        for name, text in (("__init__.py", ""), ("cli.py", FAKE_CLI)):
            with open(os.path.join(package, name), "w", encoding="utf-8") as stream:
                stream.write(text)

    def fake_command(self) -> None:
        """Tworzy polecenie mock danaco-git-test na PATH, które wypisuje argumenty i kończy się kodem 3."""
        path = os.path.join(self.bin, "danaco-git-test")
        with open(path, "w", encoding="utf-8") as stream:
            stream.write(FAKE_COMMAND)
        os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR)

    def run_script(self, *arguments: str) -> subprocess.CompletedProcess:
        """Uruchamia kopię skryptu tak jak hak (python3 -I) z katalogu spoza repozytorium i z PATH zawierającym tylko katalog poleceń mock."""
        environment = {"PATH": self.bin, "HOME": self.directory.name, "LANG": "C.UTF-8", "GIT_DIR": "/nonexistent"}
        return subprocess.run([sys.executable, "-I", self.script, *arguments], cwd=self.directory.name, capture_output=True, text=True, env=environment, check=False)


class PackageChoiceTests(ScriptLayout):
    def test_package_of_the_repository_runs_with_the_root_of_the_script(self) -> None:
        self.fake_package()
        done = self.run_script("--level", "full")
        self.assertEqual((done.returncode, done.stdout.strip()), (7, f"pakiet --root {self.root} --level full"))

    def test_repository_package_wins_over_the_command_on_path(self) -> None:
        self.fake_package()
        self.fake_command()
        self.assertEqual(self.run_script("--level", "pre-commit").returncode, 7)

    def test_command_on_path_runs_when_the_repository_has_no_package(self) -> None:
        self.fake_command()
        done = self.run_script("--level", "pre-push", "--only", "static,tests")
        self.assertEqual((done.returncode, done.stdout.strip()), (3, f"polecenie --root {self.root} --level pre-push --only static,tests"))

    def test_missing_package_gives_exit_code_2_with_the_places_checked(self) -> None:
        done = self.run_script("--level", "full")
        self.assertEqual(done.returncode, 2)
        self.assertIn("brak pakietu danaco_git_test", done.stderr)
        self.assertIn(os.path.join(self.root, "services", "git-test", "src"), done.stderr)
        self.assertEqual(done.stdout, "")


class RootTests(ScriptLayout):
    def setUp(self) -> None:
        super().setUp()
        self.fake_package()

    def test_explicit_root_and_path_are_passed_unchanged(self) -> None:
        for arguments in (("--root", "/repository/x"), ("--path", "/repository/x"), ("--root=/repository/x",), ("--path=/repository/x",)):
            with self.subTest(arguments=arguments):
                done = self.run_script(*arguments, "--level", "full")
                self.assertEqual(done.stdout.strip(), "pakiet " + " ".join((*arguments, "--level", "full")))

    def test_hook_variables_and_the_current_directory_do_not_change_the_root(self) -> None:
        done = self.run_script()
        self.assertEqual(done.stdout.strip(), f"pakiet --root {self.root}")

    def test_script_contains_no_checks_of_its_own(self) -> None:
        with open(SCRIPT, encoding="utf-8") as stream:
            text = stream.read()
        self.assertLess(len(text.splitlines()), 120)
        for forbidden in ("gitleaks", "vulture", "pytest", "configurability", "check-project-standard"):
            self.assertNotIn(forbidden, text)
        self.assertEqual(sorted(name for name in os.listdir(os.path.dirname(SCRIPT)) if name != "__pycache__"), ["README.md", "git-test.py"])


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
