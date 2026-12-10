# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/tests/test_repository_areas.py
# Responsibility:   Tests of the areas of the whole repository: whitespace, commits, dead code, shell tests, quality, tests touched by a change, property tests.
# Dependencies:     danaco_git_test/areas/repository.py, danaco_git_test/engine.py, git, sh
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy obszarów całego repozytorium na tymczasowych repozytoriach git; programy zewnętrzne (vulture, pytest, danaco-quality-check) zastępują polecenia mock
z katalogu dostawcy lokalnego, więc wynik nie zależy od programów hosta."""
import os
import shutil
import stat
import subprocess
import tempfile
import unittest

import support
from danaco_git_test import engine
from danaco_git_test.areas import repository
from danaco_git_test.providers import LocalProvider, ProviderChain

ROOT = os.path.realpath(os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "..", ".."))
GIT_IDENTITY = ["-c", "user.name=Test", "-c", "user.email=test@example.invalid", "-c", "commit.gpgsign=false"]


class AreaCase(support.Repository):
    """Klasa AreaCase dodaje katalog poleceń mock, commit i przebieg wybranych obszarów."""

    def setUp(self) -> None:
        super().setUp()
        programs = tempfile.TemporaryDirectory()  # Katalog poleceń mock leży poza katalogiem projektu, bo ich zapisy nie są wynikami testów projektu.
        self.addCleanup(programs.cleanup)
        self.bin = os.path.realpath(programs.name)

    def program(self, name: str, script: str) -> None:
        """Tworzy polecenie mock `name` w katalogu dostawcy lokalnego."""
        path = os.path.join(self.bin, name)
        with open(path, "w", encoding="utf-8") as stream:
            stream.write("#!/bin/sh\n" + script)
        os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR)

    def commit(self, message: str) -> None:
        subprocess.run(["git", "-C", self.root, *GIT_IDENTITY, "commit", "-q", "--allow-empty", "-m", message], check=True)

    def run_areas(self, *areas: str, scope: str = "full"):
        return engine.run(self.root, scope=scope, areas=list(areas), settings=self.settings, providers=ProviderChain(LocalProvider([self.bin])))

    def findings(self, *areas: str, scope: str = "full") -> list:
        return [item for result in self.run_areas(*areas, scope=scope).results for item in result.findings]


class WhitespaceTests(AreaCase):
    def test_whole_tree_is_checked_and_corpora_are_skipped(self) -> None:
        self.write("app/a.py", "x = 1\t\n")
        self.write("app/corpus/b.py", "y = 2 \n")
        self.commit("feat(app): add files")
        found = self.findings("whitespace")
        self.assertEqual([(item.rule, item.path, item.line) for item in found], [("whitespace.diff-check", "app/a.py", 1)])


class CommitsTests(AreaCase):
    def setUp(self) -> None:
        super().setUp()
        os.makedirs(os.path.join(self.root, "tools", "ci"))
        shutil.copy(os.path.join(ROOT, "tools", "ci", "check-commits.sh"), os.path.join(self.root, "tools", "ci", "check-commits.sh"))
        self.commit("chore(repo): start\n\nSigned-off-by: Test <test@example.invalid>")
        subprocess.run(["git", "-C", self.root, "branch", "-q", "-M", "main"], check=True)
        subprocess.run(["git", "-C", self.root, "checkout", "-q", "-b", "feature"], check=True)
        self.settings = type(self.settings)(workdir=self.directory.name, base="main")

    def test_commit_without_convention_and_sign_off_is_reported_with_its_hash(self) -> None:
        self.commit("poprawki")
        sha = subprocess.run(["git", "-C", self.root, "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
        found = self.findings("commits")
        self.assertEqual({item.rule for item in found}, {"commits.convention"})
        self.assertEqual(len(found), 2)
        self.assertTrue(all(sha[:12] in item.message for item in found))

    def test_correct_commits_and_repository_without_the_script_pass(self) -> None:
        self.commit("fix(app): correct value\n\nSigned-off-by: Test <test@example.invalid>")
        self.assertEqual(self.findings("commits"), [])
        os.remove(os.path.join(self.root, "tools", "ci", "check-commits.sh"))
        self.commit("poprawki")
        self.assertEqual(self.findings("commits"), [])


class DeadCodeTests(AreaCase):
    def test_vulture_runs_in_python_components_and_places_are_relative_to_the_repository(self) -> None:
        self.write("pkg/pyproject.toml", "[project]\nname = 'pkg'\n")
        self.write("pkg/a.py", "def f():\n    return 1\n")
        self.write("node_modules/x/pyproject.toml", "")
        self.program("vulture", "echo \"$PWD|$*\" > \"$0.args\"\necho \"a.py:1: unused function 'f' (60% confidence)\"\n")
        found = self.findings("dead-code")
        self.assertEqual([(item.rule, item.path, item.line) for item in found], [("dead-code.unused", "pkg/a.py", 1)])
        with open(os.path.join(self.bin, "vulture.args"), encoding="utf-8") as stream:
            self.assertEqual(stream.read().strip(), os.path.join(self.root, "pkg") + "|. --min-confidence 80")

    def test_staged_scope_checks_only_changed_python_files(self) -> None:
        self.write("pyproject.toml", "[project]\nname = 'x'\n")
        self.program("vulture", "echo \"$*\" > \"$0.args\"\n")
        self.write("a.py", "x = 1\n")
        self.findings("dead-code", scope="staged")
        with open(os.path.join(self.bin, "vulture.args"), encoding="utf-8") as stream:
            self.assertEqual(stream.read().strip(), "a.py --min-confidence 80")

    def test_components_come_from_manifests_or_configuration(self) -> None:
        files = ["pyproject.toml", "web/package.json", "vendor/x/go.mod", "svc/go.mod"]
        self.assertEqual(repository.find_components(files, {}), [{"path": ".", "stack": "python"}, {"path": "svc", "stack": "go"}, {"path": "web", "stack": "node"}])
        self.assertEqual(repository.find_components(files, {"components": [{"path": "a", "stack": "rust"}]}), [{"path": "a", "stack": "rust"}])


class ProgramAreaTests(AreaCase):
    def test_shell_tests_report_the_exit_code_and_the_end_of_the_output(self) -> None:
        self.write("tests/run-all.sh", "echo 'BŁĄD tests/x/test-a.sh' >&2\nexit 1\n")
        found = self.findings("shell-tests")
        self.assertEqual([(item.rule, item.path) for item in found], [("tests.shell-failed", "tests/run-all.sh")])
        self.assertIn("BŁĄD tests/x/test-a.sh", found[0].message)
        self.write("tests/run-all.sh", "exit 0\n")
        self.assertEqual(self.findings("shell-tests"), [])

    def test_shell_tests_report_each_failed_step_of_the_steps_file(self) -> None:
        self.write("tests/unit/test-a.sh", "exit 1\n")
        steps = ['{"step": "jednostkowe", "status": "ok", "seconds": 1.5}', '{"step": "test-a", "status": "fail", "seconds": 2, "path": "tests/unit/test-a.sh", "line": 7, "detail": "oczekiwano 3"}',
                 '{"step": "spoza", "status": "error", "path": "/tmp/x.sh", "line": 4}', 'niepoprawny wiersz', '{"step": "pominięty", "status": "skip"}']
        self.write("tests/run-all.sh", "".join(f"printf '%s\\n' '{line}' >> \"$DANACO_CODE_MCP_GIT_TEST_SHELL_STEPS_FILE\"\n" for line in steps) + "exit 1\n")
        found = self.findings("shell-tests")
        self.assertEqual([(item.rule, item.path, item.line) for item in found], [("tests.shell-failed", "tests/unit/test-a.sh", 7), ("tests.shell-failed", "tests/run-all.sh", 1)])
        self.assertEqual(found[0].message, "krok test-a testów powłoki nie przeszedł po 2 s: oczekiwano 3")
        self.assertIn("krok spoza", found[1].message)

    def test_shell_tests_without_failed_steps_fall_back_to_the_exit_code(self) -> None:
        self.write("tests/run-all.sh", "printf '%s\\n' '{\"step\": \"a\", \"status\": \"ok\"}' >> \"$DANACO_CODE_MCP_GIT_TEST_SHELL_STEPS_FILE\"\necho koniec >&2\nexit 3\n")
        found = self.findings("shell-tests")
        self.assertEqual([(item.path, item.line) for item in found], [("tests/run-all.sh", 1)])
        self.assertIn("kodem 3", found[0].message)

    def test_quality_verdict_comes_from_the_program(self) -> None:
        self.assertEqual(repository.quality_findings(0, '{"ok": true}', "", "quality"), [])
        verdict = '{"ok": false, "reasons": ["pokrycie 80 < 100"], "languages": [{"language": "python", "steps": [{"name": "mutmut", "ok": false, "description": "2 mutanty"}]}]}'
        found = repository.quality_findings(1, verdict, "", "quality")
        self.assertEqual([item.message for item in found], ["przyczyna: pokrycie 80 < 100", "python:mutmut: 2 mutanty"])
        self.assertEqual([item.rule for item in repository.quality_findings(2, "nie JSON", "błąd", "quality")], ["quality.failed", "quality.failed"])

    def test_quality_passes_the_thresholds_of_the_configuration(self) -> None:
        self.write(".github/git-test.json", '{"quality": {"coverage": 95, "mutation": 80}}')
        self.program("danaco-quality-check", "echo \"$*\" > \"$0.args\"\necho '{\"ok\": true}'\n")
        self.assertEqual(self.findings("quality"), [])
        with open(os.path.join(self.bin, "danaco-quality-check.args"), encoding="utf-8") as stream:
            self.assertEqual(stream.read().strip(), "--quality --json --base origin/main --coverage-min 95 --mutation-score-min 80")

    def test_tests_touched_by_a_change_use_the_base_branch(self) -> None:
        self.write("a.py", "x = 1\n")
        self.commit("feat(app): start")
        subprocess.run(["git", "-C", self.root, "branch", "-q", "-M", "main"], check=True)
        self.settings = type(self.settings)(workdir=self.directory.name, base="main")
        self.program("danaco-quality-check", "echo \"$*\" > \"$0.args\"\necho 'test_a FAILED'\nexit 1\n")
        found = self.findings("changed-tests", scope="changed")
        self.assertEqual([item.rule for item in found], ["tests.changed-failed"])
        self.assertIn("test_a FAILED", found[0].message)
        with open(os.path.join(self.bin, "danaco-quality-check.args"), encoding="utf-8") as stream:
            self.assertEqual(stream.read().strip(), "--base main")

    def test_property_tests_skip_without_tests_and_fail_with_the_place(self) -> None:
        self.write("pyproject.toml", "[project]\nname = 'x'\n")
        self.program("pytest", "exit 5\n")
        results = [result for result in self.run_areas("property-tests").results if result.area == "property-tests"]
        self.assertEqual([(result.name, result.status) for result in results], [("testy właściwości i kontraktowe", "skipped")])
        self.program("pytest", "echo 'tests/test_p.py::test_x FAILED'\nexit 1\n")
        results = [result for result in self.run_areas("property-tests").results if result.area == "property-tests"]
        self.assertEqual([(result.name, result.status) for result in results], [("testy właściwości .", "fail")])
        self.assertIn("tests/test_p.py::test_x FAILED", results[0].detail)

    def test_schemathesis_without_the_address_of_the_application_is_skipped(self) -> None:
        self.write(".github/git-test.json", '{"contract": {"openapi": "openapi.yaml", "base_url_variable": "ACME_TEST_BASE_URL"}}')
        results = [result for result in self.run_areas("property-tests").results if result.area == "property-tests"]
        self.assertEqual([(result.name, result.status) for result in results], [("Schemathesis", "skipped")])


SIGNED = "\n\nSigned-off-by: Test <test@example.invalid>"
#: Test test_rule_corpus.py liczy tabele przykładów reguł obszarów repozytorium; każda reguła ma co najmniej pięć przykładów błędnych i trzy poprawne.
WHITESPACE_BUGS = [("a.py", "x = 1 \n", 1), ("b.md", "Tytuł\n\ttekst\t\n", 2), ("c.sh", "#!/bin/sh\n \techo x\n", 2), ("d.txt", "a\nb\n\n", 3), ("e.yaml", "k: v  \nl: w\n", 1)]
WHITESPACE_OKS = [("a.py", "x = 1\n"), ("b.md", "Tytuł\n\n\ttekst\n"), ("c.sh", "#!/bin/sh\n\techo x\n")]
COMMITS_BUGS = ["poprawki", "Fix: correct value" + SIGNED, "feat(app): " + "x" * 80 + SIGNED, "feat(app): add value", "feature(app): add value" + SIGNED]
COMMITS_OKS = ["fix(app): correct value" + SIGNED, "docs: describe the area" + SIGNED, "feat(core)!: change the interface" + SIGNED]
DEAD_CODE_BUGS = [("a.py:3: unused import 'os' (90% confidence)", "a.py", 3), ("b.py:10: unreachable code after 'return' (100% confidence)", "b.py", 10),
                  ("c.py:2: unused variable 'value' (100% confidence)", "c.py", 2), ("d.py:7: unsatisfiable 'if' condition (100% confidence)", "d.py", 7),
                  ("e.py:4: unsatisfiable 'while' condition (100% confidence)", "e.py", 4)]
DEAD_CODE_OKS = ["", "corpus/x/a.py:1: unused import 'os' (90% confidence)", "vulture: brak plików do sprawdzenia"]
SHELL_BUGS = ["exit 1\n", "false\n", "echo 'BŁĄD' >&2\nexit 2\n", "set -e\nfalse\necho dalej\n", "test 1 -eq 2\n"]
SHELL_OKS = ["exit 0\n", "true\n", "echo zaliczone\n"]
QUALITY_BUGS = [
    ("quality.threshold", 1, '{"ok": false, "reasons": ["pokrycie 80 < 100"]}'), ("quality.threshold", 1, '{"ok": false, "reasons": ["mutacje 70 < 90"]}'),
    ("quality.threshold", 1, '{"ok": false, "reasons": ["testy-wydmuszki: 2"]}'), ("quality.threshold", 0, '{"ok": false, "reasons": ["pokrycie 99 < 100"]}'),
    ("quality.threshold", 2, '{"ok": true, "reasons": ["przerwano"]}'),
    ("quality.step", 1, '{"ok": false, "languages": [{"language": "python", "steps": [{"name": "pytest", "ok": false, "description": "2 testy"}]}]}'),
    ("quality.step", 1, '{"ok": false, "languages": [{"language": "go", "steps": [{"name": "go-mutesting", "ok": false}]}]}'),
    ("quality.step", 1, '{"ok": false, "languages": [{"language": "rust", "steps": [{"name": "cargo-mutants", "ok": false, "description": "1 mutant"}]}]}'),
    ("quality.step", 1, '{"ok": false, "languages": [{"steps": [{"ok": false}]}]}'),
    ("quality.step", 1, '{"ok": false, "languages": [{"language": "typescript", "steps": [{"name": "vitest", "ok": true}, {"name": "jsmutate", "ok": false}]}]}'),
    ("quality.failed", 2, "Traceback (most recent call last)"), ("quality.failed", 1, "nie JSON"), ("quality.failed", 1, '{"ok": false}'),
    ("quality.failed", 3, "[]"), ("quality.failed", 0, '{"ok": false}'),
]
QUALITY_OKS = [(0, '{"ok": true}'), (0, ""), (0, '{"ok": true, "reasons": []}')]
CHANGED_TESTS_BUGS = ["exit 1\n", "echo 'test_a FAILED'\nexit 1\n", "exit 2\n", "echo 'błąd' >&2\nexit 3\n", "exit 124\n"]
CHANGED_TESTS_OKS = ["exit 0\n", "echo zaliczone\n", "true\n"]
PROPERTY_BUGS = ["exit 1\n", "echo 'tests/test_p.py::test_x FAILED'\nexit 1\n", "exit 2\n", "exit 3\n", "exit 4\n"]
PROPERTY_OKS = ["exit 0\n", "exit 5\n", "echo '3 deselected'\nexit 1\n"]


class RuleExampleTests(AreaCase):
    """Klasa RuleExampleTests sprawdza tabele przykładów: każdy przykład błędny daje ustalenie reguły w miejscu, każdy poprawny nie daje żadnego."""

    def fresh(self, name: str) -> str:
        """Tworzy osobne repozytorium git przykładu w katalogu testu i zwraca jego korzeń."""
        root = os.path.join(self.directory.name, name, "repository")
        os.makedirs(root)
        subprocess.run(["git", "-C", root, "init", "-q"], check=True)
        return root

    def put(self, root: str, name: str, text: str) -> None:
        path = os.path.join(root, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as stream:
            stream.write(text)
        subprocess.run(["git", "-C", root, "add", "-A"], check=True)

    def area_findings(self, root: str, area: str, scope: str = "full", base: str = "origin/main") -> list:
        settings = type(self.settings)(workdir=self.directory.name, base=base)
        report = engine.run(root, scope=scope, areas=[area], settings=settings, providers=ProviderChain(LocalProvider([self.bin])))
        return [item for result in report.results for item in result.findings if item.area == area or result.area == area]

    def test_whitespace_examples(self) -> None:
        for number, (name, text, line) in enumerate(WHITESPACE_BUGS):
            with self.subTest(bug=name):
                root = self.fresh(f"whitespace-bug-{number}")
                self.put(root, name, text)
                self.assertEqual([(item.rule, item.path, item.line) for item in self.area_findings(root, "whitespace", "staged")], [("whitespace.diff-check", name, line)])
        for number, (name, text) in enumerate(WHITESPACE_OKS):
            with self.subTest(ok=name):
                root = self.fresh(f"whitespace-ok-{number}")
                self.put(root, name, text)
                self.assertEqual(self.area_findings(root, "whitespace", "staged"), [])

    def commit_example(self, label: str, message: str) -> tuple[str, list]:
        root = self.fresh(label)
        self.put(root, "tools/ci/check-commits.sh", read_script())
        subprocess.run(["git", "-C", root, *GIT_IDENTITY, "commit", "-q", "-m", "chore(repo): start" + SIGNED], check=True)
        subprocess.run(["git", "-C", root, "branch", "-q", "-M", "main"], check=True)
        subprocess.run(["git", "-C", root, "checkout", "-q", "-b", "feature"], check=True)
        subprocess.run(["git", "-C", root, *GIT_IDENTITY, "commit", "-q", "--allow-empty", "-m", message], check=True)
        sha = subprocess.run(["git", "-C", root, "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
        return sha, self.area_findings(root, "commits", base="main")

    def test_commit_examples(self) -> None:
        for number, message in enumerate(COMMITS_BUGS):
            with self.subTest(bug=message[:30]):
                sha, found = self.commit_example(f"commits-bug-{number}", message)
                self.assertTrue(found)
                self.assertTrue(all(item.rule == "commits.convention" and sha[:12] in item.message for item in found), [item.message for item in found])
        for number, message in enumerate(COMMITS_OKS):
            with self.subTest(ok=message[:30]):
                self.assertEqual(self.commit_example(f"commits-ok-{number}", message)[1], [])

    def test_dead_code_examples(self) -> None:
        for number, (output, path, line) in enumerate(DEAD_CODE_BUGS):
            with self.subTest(bug=output):
                root = self.fresh(f"dead-bug-{number}")
                self.put(root, "pyproject.toml", "[project]\nname = 'x'\n")
                self.program("vulture", f"printf '%s\\n' \"{output}\"\n")
                self.assertEqual([(item.rule, item.path, item.line) for item in self.area_findings(root, "dead-code")], [("dead-code.unused", path, line)])
        for number, output in enumerate(DEAD_CODE_OKS):
            with self.subTest(ok=output):
                root = self.fresh(f"dead-ok-{number}")
                self.put(root, "pyproject.toml", "[project]\nname = 'x'\n")
                self.program("vulture", f"printf '%s\\n' \"{output}\"\n")
                self.assertEqual(self.area_findings(root, "dead-code"), [])

    def test_shell_test_examples(self) -> None:
        for kind, scripts, expected in (("bug", SHELL_BUGS, ["tests.shell-failed"]), ("ok", SHELL_OKS, [])):
            for number, script in enumerate(scripts):
                with self.subTest(kind=kind, script=script):
                    root = self.fresh(f"shell-{kind}-{number}")
                    self.put(root, "tests/run-all.sh", script)
                    self.assertEqual([item.rule for item in self.area_findings(root, "shell-tests")], expected)

    def test_quality_examples(self) -> None:
        for rule, code, output in QUALITY_BUGS:
            with self.subTest(bug=output):
                found = repository.quality_findings(code, output, "", "quality")
                self.assertTrue(found)
                self.assertEqual({item.rule for item in found}, {rule})
        for code, output in QUALITY_OKS:
            with self.subTest(ok=output):
                self.assertEqual(repository.quality_findings(code, output, "", "quality"), [])

    def test_changed_tests_examples(self) -> None:
        for kind, scripts, expected in (("bug", CHANGED_TESTS_BUGS, ["tests.changed-failed"]), ("ok", CHANGED_TESTS_OKS, [])):
            for number, script in enumerate(scripts):
                with self.subTest(kind=kind, script=script):
                    root = self.fresh(f"changed-{kind}-{number}")
                    self.put(root, "a.py", "x = 1\n")
                    subprocess.run(["git", "-C", root, *GIT_IDENTITY, "commit", "-q", "-m", "feat(app): start"], check=True)
                    subprocess.run(["git", "-C", root, "branch", "-q", "-M", "main"], check=True)
                    self.program("danaco-quality-check", script)
                    self.assertEqual([item.rule for item in self.area_findings(root, "changed-tests", "changed", "main")], expected)

    def test_property_test_examples(self) -> None:
        for kind, scripts, expected in (("bug", PROPERTY_BUGS, ["tests.property-failed"]), ("ok", PROPERTY_OKS, [])):
            for number, script in enumerate(scripts):
                with self.subTest(kind=kind, script=script):
                    root = self.fresh(f"property-{kind}-{number}")
                    self.put(root, "pyproject.toml", "[project]\nname = 'x'\n")
                    self.program("pytest", script)
                    self.assertEqual([item.rule for item in self.area_findings(root, "property-tests")], expected)


def read_script() -> str:
    """Zwraca treść skryptu kontroli commitów tego repozytorium."""
    with open(os.path.join(ROOT, "tools", "ci", "check-commits.sh"), encoding="utf-8") as stream:
        return stream.read()


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
