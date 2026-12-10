# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/tests/test_engine.py
# Responsibility:   Tests of the engine: scopes, check and fix modes, area selection, statuses of missing programs, configuration and the registry.
# Dependencies:     danaco_git_test/engine.py, danaco_git_test/registry.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy biblioteki na tymczasowych repozytoriach git: zakresy staged i full, tryby check i fix (idempotentne poprawki, check nie zmienia plików), wybór obszarów, błąd braku programu,
konfiguracja, rejestr i wykrywanie wtyczek."""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest

import support
from danaco_git_test import Area, Finding, engine, registry
from danaco_git_test.providers import LocalProvider, ProgramMissing, ProviderChain
from danaco_git_test.registry import RegistryError, register


@register
class FixableArea(Area):
    """Obszar próbny: zgłasza słowo FIXME w pliku i w trybie fix zamienia je na DONE."""

    id = "probe-fixable"
    title = "obszar próbny z poprawką"
    scopes = ("staged", "full")
    fixable = True

    def analyze(self, ctx):
        found = []
        for name in ctx.select(".txt"):
            text = ctx.read(name)
            for number, line in enumerate(text.splitlines(), 1):
                column = line.find("FIXME")
                if column >= 0:
                    found.append(Finding("probe.fixme", name, number, column + 1, "znacznik FIXME", "DONE", fix_applied=ctx.fix))
            if ctx.fix and "FIXME" in text:
                with open(ctx.path(name), "w", encoding="utf-8") as stream:
                    stream.write(text.replace("FIXME", "DONE"))
        return found


@register
class NeedsProgram(Area):
    """Obszar próbny wymagający programu, którego nie ma w żadnym źródle."""

    id = "probe-program"
    title = "obszar próbny z programem"
    scopes = ("release",)

    def analyze(self, ctx):
        ctx.run_program("program-that-does-not-exist-zz", [])
        return []


@register
class EnvironmentOnly(Area):
    """Obszar próbny zgłasza wyłącznie ustalenie środowiskowe (brak zależności projektu)."""

    id = "probe-environment"
    title = "obszar próbny środowiskowy"
    scopes = ("release",)

    def analyze(self, ctx):
        return [Finding("environment.missing-dependency", "pkg.json", 1, 1, "brak zainstalowanych zależności projektu")]


class EngineTests(support.Repository):
    def digest(self):
        result = {}
        for directory, names, files in os.walk(self.root):
            names[:] = [name for name in names if name != ".git"]
            for name in files:
                with open(os.path.join(directory, name), "rb") as stream:
                    result[os.path.join(directory, name)] = hashlib.sha256(stream.read()).hexdigest()
        return result

    def run_engine(self, **keywords):
        return engine.run(self.root, settings=self.settings, providers=ProviderChain(LocalProvider([]), None), **keywords)

    def test_full_scope_reports_the_exact_place_and_check_changes_no_file(self):
        self.write("a.txt", "ok\nzrobić FIXME tutaj\n")
        before = self.digest()
        report = self.run_engine(areas=["probe-fixable"])
        item = report.results[0].findings[0]
        self.assertEqual((report.passed, item.rule, item.path, item.line, item.column, item.fix_applied), (False, "probe.fixme", "a.txt", 2, 8, False))
        self.assertEqual(self.digest(), before)

    def test_fix_mode_applies_the_fix_is_idempotent_and_marks_the_findings(self):
        self.write("a.txt", "FIXME\n")
        first = self.run_engine(areas=["probe-fixable"], mode="fix")
        self.assertEqual((first.passed, first.results[0].status, first.results[0].findings[0].fix_applied, self.read("a.txt")), (True, "ok", True, "DONE\n"))
        self.assertIn("poprawionych automatycznie 1, do poprawy ręcznej 0", first.summary())
        after = self.digest()
        again = self.run_engine(areas=["probe-fixable"], mode="fix")
        self.assertEqual((again.passed, again.results[0].findings, self.digest()), (True, [], after))

    def test_staged_scope_checks_only_the_index(self):
        self.write("old.txt", "FIXME\n")
        subprocess_run = __import__("subprocess").run
        subprocess_run(["git", "-C", self.root, "-c", "user.email=a@b.c", "-c", "user.name=T", "-c", "commit.gpgsign=false", "commit", "-q", "-m", "x"], check=True)
        self.write("new.txt", "FIXME\n")
        paths = [item.path for item in self.run_engine(areas=["probe-fixable"], scope="staged").results[0].findings]
        self.assertEqual(paths, ["new.txt"])

    def git(self, *arguments: str) -> None:
        """Uruchamia git w repozytorium testu z tożsamością autora próbnego i bez podpisu commitów."""
        identity = ["-c", "user.email=a@b.c", "-c", "user.name=T", "-c", "commit.gpgsign=false"]
        subprocess.run(["git", "-C", self.root, *identity, *arguments], check=True, capture_output=True)

    def test_staged_scope_during_a_merge_checks_only_files_that_differ_from_both_parents(self):
        """Zatwierdzenie scalenia sprawdza plik zmieniony po obu stronach, a pomija pliki przeniesione bez zmian z jednej strony."""
        self.write("shared.txt", "jeden\ndwa\ntrzy\ncztery\n")
        self.git("commit", "-q", "-m", "start")
        self.git("branch", "-q", "-M", "main")
        self.git("checkout", "-q", "-b", "feature")
        self.write("feature.txt", "FIXME gałąź\n")
        self.write("shared.txt", "jeden\ndwa\ntrzy\nFIXME gałąź\n")
        self.git("commit", "-q", "-m", "feature")
        self.git("checkout", "-q", "main")
        self.write("incoming.txt", "FIXME main\n")
        self.write("shared.txt", "FIXME main\ndwa\ntrzy\ncztery\n")
        self.git("commit", "-q", "-m", "main")
        self.git("checkout", "-q", "feature")
        self.git("merge", "-q", "--no-commit", "--no-ff", "main")
        self.assertEqual(engine.staged_files(self.root), ["shared.txt"])
        paths = {item.path for item in self.run_engine(areas=["probe-fixable"], scope="staged").results[0].findings}
        self.assertEqual(paths, {"shared.txt"})

    def test_missing_program_is_an_explicit_error_with_an_instruction_not_a_skip(self):
        report = self.run_engine(areas=["probe-program"], scope="release")
        result = report.results[0]
        self.assertEqual((result.status, report.passed), ("missing", False))
        self.assertIn("DANACO_CODE_MCP_GIT_TEST_PROGRAMS_DIR", result.detail[0])

    def test_environment_findings_make_the_area_unchecked_never_passed(self):
        report = self.run_engine(areas=["probe-environment"], scope="release")
        self.assertEqual((report.results[0].status, report.passed, report.to_dict()["findings_total"]), ("missing", False, 0))

    def test_scope_selects_areas_and_unknown_names_scopes_and_modes_are_errors(self):
        ids = lambda scope: [area.id for area in registry.select(None, scope)]  # noqa: E731
        self.assertIn("probe-fixable", ids("full"))
        self.assertNotIn("probe-program", ids("full"))
        self.assertIn("probe-program", ids("release"))
        for call in (lambda: registry.select(["no-such-area"], "full"), lambda: registry.select(None, "weekly"), lambda: self.run_engine(mode="rewrite"), lambda: self.run_engine(scope="weekly")):
            with self.assertRaises((RegistryError, engine.GitTestError)):
                call()

    def test_configuration_of_the_area_comes_from_the_repository_file_and_invalid_json_is_an_error(self):
        self.write(".github/git-test.json", json.dumps({"areas": {"probe-fixable": {"limit": 3}}}))
        self.assertEqual(engine.load_config(self.root)["areas"]["probe-fixable"]["limit"], 3)
        self.write(".github/git-test.json", "{oops")
        with self.assertRaises(engine.GitTestError):
            engine.load_config(self.root)

    def test_outside_a_repository_is_an_error(self):
        with tempfile.TemporaryDirectory() as directory, self.assertRaises(engine.GitTestError):
            engine.repository_root(directory)

    def test_json_report_has_the_documented_fields(self):
        self.write("a.txt", "FIXME\n")
        data = self.run_engine(areas=["probe-fixable"]).to_dict()
        item = data["results"][0]["findings"][0]
        self.assertEqual({key: item[key] for key in ("rule", "path", "line", "column", "message", "expected", "fix_applied")},
                         {"rule": "probe.fixme", "path": "a.txt", "line": 1, "column": 1, "message": "znacznik FIXME", "expected": "DONE", "fix_applied": False})
        self.assertEqual((data["findings_total"], data["by_rule"], data["passed"]), (1, {"probe.fixme": 1}, False))


class RegistryTests(unittest.TestCase):
    def test_duplicate_identifier_from_another_class_and_invalid_declarations_are_rejected(self):
        class Twin(Area):
            id, title = "probe-fixable", "inny"

        class NoId(Area):
            title = "bez id"

        class BadScope(Area):
            id, title, scopes = "probe-bad", "zły zakres", ("weekly",)

        for cls in (Twin, NoId, BadScope):
            with self.assertRaises(RegistryError):
                register(cls)

    def test_builtin_areas_are_discovered_and_a_missing_plugin_module_is_an_error(self):
        registry.discover()
        self.assertIn("conflicts", registry.areas())
        with self.assertRaises(RegistryError):
            registry.discover(["no_such_plugin_module_zz"])


class MissingTests(unittest.TestCase):
    def test_program_missing_message_names_the_program_and_both_sources(self):
        text = str(ProgramMissing("squawk", ["PATH", "zdalny"]))
        self.assertTrue(all(part in text for part in ("squawk", "PATH", "zdalny", "DANACO_CODE_MCP_GIT_TEST_REMOTE_URL")))


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
