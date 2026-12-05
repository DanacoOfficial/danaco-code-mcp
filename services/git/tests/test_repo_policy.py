# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git/tests/test_repo_policy.py
# Responsibility:   Testy warstwy repozytorium (wywołania git, ścieżki, rewizje) i polityki zapisów w repozytorium.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy warstwy repozytorium (wywołania git, ścieżki, rewizje) i polityki zapisów w repozytorium."""
from __future__ import annotations

import os
import subprocess
import unittest
from unittest import mock

import git_helpers as helpers
from danaco_git import policy, repo


class RepoTests(helpers.RepoCase):
    def test_resolve_from_subdirectory_and_file(self) -> None:
        self.assertEqual(repo.resolve(os.path.join(self.root, "src")), self.root)
        self.assertEqual(repo.resolve(os.path.join(self.root, "src", "b.py")), self.root)

    def test_resolve_default_is_working_directory(self) -> None:
        with mock.patch("os.getcwd", return_value=self.root):
            self.assertEqual(repo.resolve(None), self.root)

    def test_resolve_errors(self) -> None:
        outside = os.path.join(os.path.dirname(self.root), "plain")
        os.makedirs(outside)
        with self.assertRaises(repo.GitError) as caught:
            repo.resolve(outside)
        self.assertEqual(caught.exception.code, "not_found")
        with self.assertRaises(repo.GitError) as caught:
            repo.resolve(os.path.join(outside, "missing", "file.txt"))
        self.assertEqual(caught.exception.code, "not_found")

    def test_resolve_denied_by_policy(self) -> None:
        with mock.patch("danaco_core.mcp_guard.check_path", side_effect=repo.mcp_guard.PolicyDenied()):
            with self.assertRaises(repo.GitError) as caught:
                repo.resolve(self.root)
        self.assertEqual(caught.exception.code, "protected_path")
        calls = {"n": 0}

        def second_denied(op: str, path: str, **kwargs: object) -> str:
            calls["n"] += 1
            if calls["n"] == 2:
                raise repo.mcp_guard.PolicyDenied()
            return path

        with mock.patch("danaco_core.mcp_guard.check_path", second_denied):
            with self.assertRaises(repo.GitError):
                repo.resolve(self.root)

    def test_relative_paths(self) -> None:
        self.assertEqual(repo.relative_paths(self.root, ["a.txt", os.path.join(self.root, "src/b.py")]), ["a.txt", "src/b.py"])
        self.assertEqual(repo.relative_paths(self.root, None), [])
        with self.assertRaises(repo.GitError):
            repo.relative_paths(self.root, ["../outside.txt"])
        with mock.patch("danaco_core.mcp_guard.check_path", side_effect=repo.mcp_guard.PolicyDenied()):
            with self.assertRaises(repo.GitError) as caught:
                repo.relative_paths(self.root, ["a.txt"])
        self.assertEqual(caught.exception.code, "protected_path")

    def test_revision_validation(self) -> None:
        for good in ("HEAD", "HEAD~1", "main..work", "v1.0", "abc123", "HEAD@{1}", "origin/main"):
            self.assertEqual(repo.revision(good), good)
        for bad in ("", "--output=x", "-p", "a b", "a;b", "$(x)", "a\nb"):
            with self.subTest(bad=bad), self.assertRaises(repo.GitError):
                repo.revision(bad)

    def test_branch_name(self) -> None:
        self.assertEqual(repo.branch_name(self.root, "feat/x"), "feat/x")
        for bad in ("", "-x", "a..b", "a b", "x.lock"):
            with self.subTest(bad=bad), self.assertRaises(repo.GitError):
                repo.branch_name(self.root, bad)

    def test_current_branch(self) -> None:
        self.assertEqual(repo.current_branch(self.root), "work")

    def test_run_failure_message_masked_and_cut(self) -> None:
        with self.assertRaises(repo.GitError) as caught:
            repo.run(self.root, ["rev-parse", "--verify", "nie-ma-takiej"])
        self.assertEqual(caught.exception.code, "invalid_argument")
        self.assertEqual(repo.run(self.root, ["rev-parse", "--verify", "nie-ma-takiej"], allow_failure=True), "")

    def test_run_timeout_and_missing_binary(self) -> None:
        process = mock.MagicMock(pid=2**22 + 1)
        process.communicate.side_effect = [subprocess.TimeoutExpired("git", 1), ("", "")]
        with mock.patch("subprocess.Popen", return_value=process), mock.patch("os.killpg") as killed:
            with self.assertRaises(repo.GitError) as caught:
                repo.run(self.root, ["status"])
        self.assertEqual(caught.exception.code, "timeout")
        killed.assert_called_once()
        with mock.patch("subprocess.Popen", side_effect=FileNotFoundError(2, "No such file")):
            with self.assertRaises(repo.GitError) as caught:
                repo.run(self.root, ["status"])
        self.assertEqual(caught.exception.code, "not_found")

    def test_environment_and_timeout_setting(self) -> None:
        env = repo.environment(readonly=True)
        self.assertEqual((env["GIT_TERMINAL_PROMPT"], env["GIT_OPTIONAL_LOCKS"], env["GIT_EDITOR"]), ("0", "0", "true"))
        self.assertNotIn("GIT_OPTIONAL_LOCKS", repo.environment(readonly=False))
        with mock.patch.dict(os.environ, {repo.TIMEOUT_VARIABLE: "5"}):
            self.assertEqual(repo.timeout_seconds(), 5)
        self.assertEqual(repo.timeout_seconds(), repo.DEFAULT_TIMEOUT_S)


class PolicyTests(unittest.TestCase):
    def test_protected_branches(self) -> None:
        self.assertTrue(policy.is_protected_branch("main"))
        self.assertTrue(policy.is_protected_branch("release/1.2"))
        self.assertFalse(policy.is_protected_branch("feat/e3"))
        with mock.patch.dict(os.environ, {policy.PROTECTED_VARIABLE: "prod"}):
            self.assertFalse(policy.is_protected_branch("main"))
            self.assertTrue(policy.is_protected_branch("prod"))
        with mock.patch.dict(os.environ, {policy.PROTECTED_VARIABLE: ""}):
            self.assertFalse(policy.is_protected_branch("main"))
            policy.check_branch("main")
        with self.assertRaises(repo.GitError) as caught:
            policy.check_branch("master")
        self.assertEqual(caught.exception.code, "permission")

    def test_sensitive_files(self) -> None:
        for name in (".env", "config/.env.production", "key.pem", "id_rsa", "deploy/id_ed25519", "secrets.yaml", "x.kdbx"):
            self.assertTrue(policy.is_sensitive(name), name)
        for name in (".env.example", "id_rsa.pub", "src/app.py", "README.md", "certs.example"):
            self.assertFalse(policy.is_sensitive(name), name)
        with self.assertRaises(repo.GitError) as caught:
            policy.check_files(["a.py", ".env"])
        self.assertEqual(caught.exception.code, "permission")
        policy.check_files(["a.py"])

    def test_message_convention(self) -> None:
        self.assertEqual(policy.check_message("  feat(cron): dodaj harmonogram  "), "feat(cron): dodaj harmonogram")
        policy.check_message("fix!: zmiana łamiąca\n\nTreść.")
        policy.check_message("chore: porządki")
        for bad in ("", "   ", "dodaj coś", "feat(cron) brak dwukropka", "feat:brak spacji", "feature: x"):
            with self.subTest(bad=bad), self.assertRaises(repo.GitError):
                policy.check_message(bad)
        with mock.patch.dict(os.environ, {policy.CONVENTION_VARIABLE: "0"}):
            self.assertEqual(policy.check_message("dowolny opis"), "dowolny opis")
            with self.assertRaises(repo.GitError):
                policy.check_message("")

    def test_footer(self) -> None:
        self.assertEqual(policy.ensure_footer("feat(x): a"), f"feat(x): a\n\n{policy.FOOTER}\n")
        self.assertEqual(policy.ensure_footer("feat(x): a\n\nTreść"), f"feat(x): a\n\nTreść\n\n{policy.FOOTER}\n")
        with_trailer = "feat(x): a\n\nRefs: E3-1"
        self.assertEqual(policy.ensure_footer(with_trailer), f"{with_trailer}\n{policy.FOOTER}\n")
        already = f"feat(x): a\n\n{policy.FOOTER}"
        self.assertEqual(policy.ensure_footer(already), already + "\n")
        self.assertEqual(policy.ensure_footer(policy.ensure_footer("feat(x): a")).count(policy.FOOTER), 1)


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
