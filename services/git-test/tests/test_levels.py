# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/tests/test_levels.py
# Responsibility:   Tests of the hook levels and options of danaco-git-test: scopes staged and changed, result modes, stage aliases, base, timeouts and commit status.
# Dependencies:     danaco_git_test/cli.py, danaco_git_test/engine.py, danaco_git_test/status.py, git
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy poziomów haków i opcji polecenia danaco-git-test na tymczasowych repozytoriach git: zakres staged sprawdza indeks, zakres changed zmiany
względem gałęzi bazowej, tryb report nie blokuje, brak programu blokuje tylko zakresy full i release w trybie block, a status commita wymaga pełnego poziomu."""
import argparse
import contextlib
import io
import json
import os
import stat
import subprocess
import tempfile
import unittest
from unittest import mock

import support
from danaco_git_test import VERSION, cli, engine, settings, status
from danaco_git_test.finding import FAIL, MISSING, OK, AreaResult
from danaco_git_test.report import Report

GIT_IDENTITY = ["-c", "user.name=Test", "-c", "user.email=test@example.invalid", "-c", "commit.gpgsign=false"]


class LevelCase(support.Repository):
    """Klasa LevelCase dodaje wywołanie polecenia i commit w repozytorium testu."""

    def call(self, *arguments: str, env: dict | None = None) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        environment = {"DANACO_CODE_MCP_GIT_TEST_WORKDIR": self.directory.name, **(env or {})}
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), mock.patch.dict(os.environ, environment):
            code = cli.main(["--root", self.root, *arguments])
        return code, out.getvalue(), err.getvalue()

    def commit(self, message: str = "feat(core): add file\n\nSigned-off-by: Test <test@example.invalid>") -> None:
        subprocess.run(["git", "-C", self.root, *GIT_IDENTITY, "commit", "-q", "--allow-empty", "-m", message], check=True)

    def branch(self, name: str) -> None:
        subprocess.run(["git", "-C", self.root, "checkout", "-q", "-b", name], check=True)


class ScopeTests(LevelCase):
    def test_pre_commit_level_checks_only_the_index(self) -> None:
        self.write("a.py", "x = 1 \n")
        self.write("b.py", "y = 2 \n", add=False)
        code, out, _ = self.call("--level", "pre-commit", "--only", "whitespace")
        self.assertEqual(code, 1)
        self.assertIn("[whitespace.diff-check] a.py:1", out)
        self.assertNotIn("b.py", out)
        self.assertIn("wynik: niezaliczona (poziom pre-commit, zakres staged", out)

    def test_pre_push_level_checks_changes_against_the_base_and_full_checks_everything(self) -> None:
        self.write("old.py", "x = 1 \n")
        self.commit()
        subprocess.run(["git", "-C", self.root, "branch", "-q", "-M", "main"], check=True)
        self.branch("feature")
        self.write("new.py", "y = 2 \n")
        self.commit()
        code, out, _ = self.call("--level", "pre-push", "--only", "whitespace", "--base", "main")
        self.assertEqual(code, 1)
        self.assertIn("new.py:1", out)
        self.assertNotIn("old.py", out)
        _, out, _ = self.call("--level", "full", "--only", "whitespace", "--base", "main")
        self.assertIn("old.py:1", out)
        self.assertIn("new.py:1", out)

    def test_unknown_base_of_the_changed_scope_is_an_error(self) -> None:
        self.write("a.py", "x = 1\n")
        self.commit()
        code, _, err = self.call("--level", "pre-push", "--base", "no-such-branch")
        self.assertEqual(code, 2)
        self.assertIn("no-such-branch", err)

    def test_level_and_scope_exclude_each_other(self) -> None:
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            cli.build_parser().parse_args(["--level", "full", "--scope", "staged"])


class ResultModeTests(LevelCase):
    def setUp(self) -> None:
        super().setUp()
        self.write("b.py", "<<<<<<< HEAD\nx\n=======\ny\n>>>>>>> t\n")

    def test_report_mode_from_configuration_never_fails(self) -> None:
        self.write(".github/git-test.json", json.dumps({"mode": "report"}))
        code, out, _ = self.call("--level", "full", "--only", "conflicts", "--json")
        data = json.loads(out)
        self.assertEqual((code, data["passed"], data["result_mode"], data["level"]), (0, False, "report", "full"))

    def test_block_mode_option_overrides_the_configuration(self) -> None:
        self.write(".github/git-test.json", json.dumps({"mode": "report"}))
        self.assertEqual(self.call("--level", "full", "--only", "conflicts", "--mode", "block")[0], 1)

    def test_block_is_the_default_without_configuration_and_wrong_mode_is_an_error(self) -> None:
        self.assertEqual(self.call("--level", "full", "--only", "conflicts")[0], 1)
        self.write(".github/git-test.json", json.dumps({"mode": "loose"}))
        self.assertEqual(self.call("--level", "full", "--only", "conflicts")[0], 2)

    def test_missing_program_fails_only_in_block_mode_of_full_scopes(self) -> None:
        report = Report(self.root, "full", "check", [AreaResult("x", "x", MISSING), AreaResult("y", "y", OK)], 0.0)
        self.assertTrue(report.succeeded(strict_missing=False))
        self.assertFalse(report.succeeded(strict_missing=True))
        self.assertFalse(Report(self.root, "full", "check", [AreaResult("x", "x", FAIL)], 0.0).succeeded(strict_missing=False))
        self.write("pyproject.toml", "[project]\nname = 'x'\n")
        self.commit()
        subprocess.run(["git", "-C", self.root, "branch", "-q", "-M", "main"], check=True)
        no_programs = {"PATH": "/usr/bin:/bin", "DANACO_CODE_MCP_GIT_TEST_PROGRAMS_DIR": ""}
        self.assertEqual(self.call("--level", "pre-push", "--only", "changed-tests", "--base", "main", env=no_programs)[0], 0)
        self.assertEqual(self.call("--level", "full", "--only", "quality", "--base", "main", env=no_programs)[0], 1)


class OptionTests(LevelCase):
    def test_stage_numbers_and_names_select_areas_of_the_level(self) -> None:
        code, out, _ = self.call("--level", "full", "--only", "5", "--json")
        self.assertEqual((code, [item["area"] for item in json.loads(out)["results"]]), (0, ["config"]))
        code, out, _ = self.call("--level", "pre-commit", "--only", "tests", "--json")
        self.assertEqual((code, json.loads(out)["results"]), (0, []))

    def test_unknown_stage_is_an_error(self) -> None:
        self.assertEqual(self.call("--level", "full", "--only", "no-such-stage")[0], 2)

    def test_level_without_only_runs_the_stages_of_the_level(self) -> None:
        parser = cli.build_parser()
        pre_commit = cli.selected_areas(parser.parse_args(["--level", "pre-commit"]), "staged")
        self.assertIn("conflicts", pre_commit)
        self.assertIn("hollow", pre_commit)
        self.assertIn("standard", pre_commit)
        for excluded in ("headers", "names", "tests", "mutation", "ecosystems"):
            self.assertNotIn(excluded, pre_commit)
        self.assertIsNone(cli.selected_areas(parser.parse_args(["--scope", "staged"]), "staged"))
        for level, stages in cli.LEVEL_STAGES.items():
            with self.subTest(level=level):
                self.assertTrue(set(cli.expand(stages, prefer_stages=True)) <= set(cli.registry.areas()))

    def test_fix_option_and_mode_select_the_work_mode(self) -> None:
        parser = cli.build_parser()
        self.assertEqual(cli.work_mode(parser.parse_args(["--fix"])), "fix")
        self.assertEqual(cli.work_mode(parser.parse_args(["--mode", "fix"])), "fix")
        self.assertEqual(cli.work_mode(parser.parse_args(["--mode", "block"])), "check")
        self.assertEqual(cli.result_mode(parser.parse_args(["--mode", "fix"]), {"mode": "report"}), "report")

    def test_base_comes_from_option_then_variable_then_configuration(self) -> None:
        current = settings.Settings()
        with_option = argparse.Namespace(base="option")
        without = argparse.Namespace(base="")
        self.assertEqual(cli.base_branch(with_option, {"base": "file"}, current), "option")
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_GIT_TEST_BASE": "variable"}):
            self.assertEqual(cli.base_branch(without, {"base": "file"}, settings.Settings.from_environment()), "variable")
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("DANACO_CODE_MCP_GIT_TEST_BASE", None)
            self.assertEqual(cli.base_branch(without, {"base": "file"}, current), "file")
            self.assertEqual(cli.base_branch(without, {}, current), "origin/main")

    def test_step_timeout_comes_from_variable_then_configuration(self) -> None:
        current = settings.Settings(step_timeout=900)
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("DANACO_CODE_MCP_GIT_TEST_STEP_TIMEOUT", None)
            self.assertEqual(cli.step_timeout({"step_timeout": 1800}, current), 1800)
            self.assertEqual(cli.step_timeout({}, current), 900)
            with self.assertRaises(engine.GitTestError):
                cli.step_timeout({"step_timeout": "długo"}, current)
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_GIT_TEST_STEP_TIMEOUT": "60"}):
            self.assertEqual(cli.step_timeout({"step_timeout": 1800}, settings.Settings(step_timeout=60)), 60)

    def test_mutation_scope_sets_the_area_override_only_for_the_run(self) -> None:
        seen = {}

        def fake_run(path, **keywords):
            seen["scope"] = os.environ.get("DANACO_CODE_MCP_GIT_TEST_AREA_MUTATION_MUTATION_SCOPE")
            return Report(path, keywords["scope"], keywords["mode"], [], 0.0)

        with mock.patch.object(engine, "run", side_effect=fake_run):
            self.assertEqual(self.call("--level", "full", "--mutation-scope", "all")[0], 0)
        self.assertEqual(seen["scope"], "all")
        self.assertIsNone(os.environ.get("DANACO_CODE_MCP_GIT_TEST_AREA_MUTATION_MUTATION_SCOPE"))

    def test_version_and_list_of_stage_aliases(self) -> None:
        out = io.StringIO()
        with contextlib.redirect_stdout(out), self.assertRaises(SystemExit):
            cli.main(["--version"])
        self.assertIn(f"danaco-git-test {VERSION}", out.getvalue())
        _, out_text, _ = self.call("--list-areas")
        self.assertIn("etap static\tconflicts,whitespace,commits,dead-code", out_text)


class StatusTests(LevelCase):
    def setUp(self) -> None:
        super().setUp()
        self.bin = tempfile.mkdtemp(dir=self.directory.name)
        self.body = os.path.join(self.directory.name, "body.json")
        gh = os.path.join(self.bin, "gh")
        with open(gh, "w", encoding="utf-8") as stream:
            stream.write(f"#!/bin/sh\necho \"$*\" > {self.body}.args\ncat > {self.body}\n")
        os.chmod(gh, os.stat(gh).st_mode | stat.S_IXUSR)
        self.write("a.py", "x = 1\n")
        self.commit()
        subprocess.run(["git", "-C", self.root, "remote", "add", "origin", "git@github.com:AcmeOrg/acme.git"], check=True)

    def test_post_status_requires_a_full_level_without_narrowing(self) -> None:
        self.assertEqual(self.call("--level", "pre-commit", "--post-status")[0], 2)
        self.assertEqual(self.call("--level", "full", "--only", "conflicts", "--post-status")[0], 2)

    def test_full_level_reports_the_status_of_head_through_gh(self) -> None:
        self.assertEqual(self.call("--level", "full", "--areas", "conflicts", env={"PATH": self.bin + os.pathsep + os.environ.get("PATH", "")})[0], 0)
        with mock.patch.dict(os.environ, {"PATH": self.bin + os.pathsep + os.environ.get("PATH", "")}):
            message = status.post_status(self.root, "success", "full: " + "x" * 300, "https://example.invalid/r")
        self.assertIn("AcmeOrg/acme", message)
        with open(self.body, encoding="utf-8") as stream:
            body = json.load(stream)
        self.assertEqual((body["state"], body["context"], len(body["description"]), body["target_url"]), ("success", "danaco/git-test", 140, "https://example.invalid/r"))
        with open(self.body + ".args", encoding="utf-8") as stream:
            self.assertIn("repos/AcmeOrg/acme/statuses/", stream.read())

    def test_dirty_tree_and_foreign_remote_are_refused(self) -> None:
        self.write("b.py", "y = 2\n", add=False)
        with self.assertRaises(status.StatusError):
            status.post_status(self.root, "success", "full", "")
        self.assertEqual(status.repository_slug("https://github.com/AcmeOrg/acme.git"), "AcmeOrg/acme")
        self.assertEqual(status.repository_slug("https://gitlab.example.invalid/a/b.git"), "")


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
