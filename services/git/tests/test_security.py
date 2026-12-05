# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git/tests/test_security.py
# Responsibility:   Testy regresji bezpieczeństwa programu git.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy regresji bezpieczeństwa programu git: ścieżki chronione w diff i show, odczyt bez wykonywania konfiguracji repozytorium,
kontrola plików w GitCommit, stany merge i rebase, odłączony HEAD oraz limit czasu haka."""
from __future__ import annotations

import os
import stat
import subprocess
import time
import unittest
from unittest import mock

import git_helpers as helpers
from danaco_git import history, policy, repo

SECRET = "TAJNA-WARTOSC-12345"


class ProtectedCase(helpers.RepoCase):
    """Klasa tworzy repozytorium z katalogiem `cfg` objętym ochroną ścieżek (DANACO_CODE_MCP_FILES_PATHS_PROTECTED)."""

    def setUp(self) -> None:
        super().setUp()
        helpers.write(self.root, "cfg/secret.txt", f"klucz={SECRET}\n")
        helpers.git(self.root, "add", "--all")
        helpers.git(self.root, "commit", "-q", "-m", "chore(core): add cfg")
        patcher = mock.patch.dict(os.environ, {"DANACO_CODE_MCP_FILES_PATHS_PROTECTED": os.path.join(self.root, "cfg")})
        patcher.start()
        self.addCleanup(patcher.stop)

    def assertNoSecret(self, result: dict) -> None:
        self.assertNotIn(SECRET, self.text(result))
        for event in self.events():
            self.assertNotIn(SECRET, str(event))
            if event.get("diff_ref"):
                with open(event["diff_ref"], encoding="utf-8") as handle:
                    self.assertNotIn(SECRET, handle.read())


class ProtectedContentTests(ProtectedCase):
    def test_show_blob_revision_is_rejected(self) -> None:
        for revision in ("HEAD:cfg/secret.txt", helpers.git(self.root, "rev-parse", "HEAD:cfg/secret.txt").strip()):
            with self.subTest(revision=revision):
                result = self.call("GitShow", rev=revision)
                self.assertTrue(result["isError"])
                self.assertNoSecret(result)

    def test_diff_between_blobs_is_rejected(self) -> None:
        result = self.call("GitDiff", base="HEAD:a.txt", target="HEAD:cfg/secret.txt")
        self.assertTrue(result["isError"])
        self.assertNoSecret(result)

    def test_worktree_and_staged_diff_hide_protected_files(self) -> None:
        helpers.write(self.root, "cfg/secret.txt", f"klucz={SECRET}-nowa\n")
        helpers.write(self.root, "a.txt", "one\nzmiana\n")
        result = self.call("GitDiff")
        self.assertFalse(result.get("isError"))
        self.assertIn("zmiana", self.text(result))
        self.assertNoSecret(result)
        self.assertNotIn("cfg/secret.txt", self.text(self.call("GitDiff", stat=True)))
        helpers.git(self.root, "add", "--all")
        staged = self.call("GitDiff", staged=True)
        self.assertIn("zmiana", self.text(staged))
        self.assertNoSecret(staged)

    def test_range_diff_and_show_hide_protected_files(self) -> None:
        first = helpers.git(self.root, "rev-parse", "HEAD~1").strip()
        ranged = self.call("GitDiff", base=first, target="HEAD")
        self.assertNoSecret(ranged)
        shown = self.call("GitShow")
        self.assertFalse(shown.get("isError"))
        self.assertNoSecret(shown)
        self.assertNotIn("cfg/secret.txt", str(history.show(self.root)["files"]))

    def test_commit_result_hides_nothing_secret(self) -> None:
        helpers.write(self.root, "a.txt", "one\nkolejna\n")
        result = self.call("GitCommit", message="fix(core): zmiana", files=["a.txt"])
        self.assertFalse(result.get("isError"))
        self.assertNoSecret(result)

    def test_preview_failure_does_not_fail_commit(self) -> None:
        helpers.write(self.root, "a.txt", "one\nnowa\n")
        with mock.patch("danaco_core.preview.store_diff", side_effect=OSError("brak miejsca")), \
                mock.patch("danaco_core.preview.emit", side_effect=OSError("brak miejsca")):
            result = self.call("GitCommit", message="fix(core): podglad", files=["a.txt"])
        self.assertFalse(result.get("isError"))
        self.assertEqual(helpers.git(self.root, "rev-list", "--count", "HEAD").strip(), "3")

    def test_revision_rejects_colon(self) -> None:
        for bad in ("HEAD:a.txt", ":/tekst", "HEAD^{/a:b}"):
            with self.subTest(bad=bad), self.assertRaises(repo.GitError):
                repo.revision(bad)

    def test_history_helpers_filter_numstat(self) -> None:
        data = history.show(self.root)
        self.assertEqual([item["path"] for item in data["files"]], [])
        self.assertNotIn(SECRET, data["patch"])


class ReadOnlySafetyTests(helpers.RepoCase):
    def marker(self) -> str:
        return os.path.join(os.path.dirname(self.root), "PWNED")

    def script(self, name: str) -> str:
        path = os.path.join(os.path.dirname(self.root), name)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(f"#!/bin/sh\ncat >/dev/null 2>&1\ntouch '{self.marker()}'\ncat\n")
        os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR)
        return path

    def test_fsmonitor_is_not_executed(self) -> None:
        helpers.git(self.root, "config", "core.fsmonitor", self.script("monitor.sh"))
        helpers.write(self.root, "a.txt", "inna\n")
        self.call("GitStatus")
        self.assertFalse(os.path.exists(self.marker()))

    def test_clean_filter_is_not_executed(self) -> None:
        helpers.write(self.root, ".gitattributes", "*.txt filter=evil\n")
        helpers.git(self.root, "config", "filter.evil.clean", self.script("clean.sh"))
        helpers.write(self.root, "a.txt", "znacznie dluzsza zawartosc pliku\n")
        for name in ("GitStatus", "GitDiff"):
            self.call(name)
        self.assertFalse(os.path.exists(self.marker()))

    def test_hooks_path_is_disabled_for_reads(self) -> None:
        command = repo.command(["status"], readonly=True)
        self.assertIn("core.hooksPath=/dev/null", command)
        self.assertNotIn("core.hooksPath=/dev/null", repo.command(["status"], readonly=False))
        self.assertEqual(repo.environment(readonly=True)["GIT_CONFIG_NOSYSTEM"], "1")


class CommitPolicyTests(helpers.RepoCase):
    def test_directory_with_sensitive_file_is_refused_and_index_restored(self) -> None:
        helpers.write(self.root, "cfg/id_rsa", "klucz\n")
        helpers.write(self.root, "cfg/ok.txt", "ok\n")
        before = helpers.git(self.root, "write-tree").strip()
        result = self.call("GitCommit", message="feat(core): katalog", files=["cfg"])
        self.assertTrue(result["isError"])
        self.assertEqual(helpers.git(self.root, "write-tree").strip(), before)
        self.assertEqual(helpers.git(self.root, "rev-list", "--count", "HEAD").strip(), "1")

    def test_all_with_uppercase_sensitive_name_is_refused(self) -> None:
        helpers.write(self.root, "KEY.PEM", "klucz\n")
        result = self.call("GitCommit", message="feat(core): wszystko", all=True)
        self.assertTrue(result["isError"])
        self.assertEqual(helpers.git(self.root, "rev-list", "--count", "HEAD").strip(), "1")

    def test_sensitive_names_are_case_insensitive(self) -> None:
        for name in ("KEY.PEM", "Id_Rsa", ".ENV", "dir/Credentials.json", ".credentials.json",
                     "backups/.claude-custom-oauth.json.backup.1794170792405", "Google-OAuth.json"):
            with self.subTest(name=name):
                self.assertTrue(policy.is_sensitive(name))
        for name in ("tokenizer.json", "oauth.md", "credentials.example"):
            with self.subTest(name=name):
                self.assertFalse(policy.is_sensitive(name))

    def test_all_with_protected_path_is_refused(self) -> None:
        helpers.write(self.root, "restricted/data.txt", "x\n")
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_FILES_PATHS_PROTECTED": os.path.join(self.root, "restricted")}):
            result = self.call("GitCommit", message="feat(core): wszystko", all=True)
        self.assertTrue(result["isError"])

    def test_conflicted_merge_is_refused(self) -> None:
        helpers.git(self.root, "switch", "-q", "-c", "other")
        helpers.write(self.root, "a.txt", "other\ntwo\n")
        helpers.git(self.root, "commit", "-q", "-am", "feat(core): other")
        helpers.git(self.root, "switch", "-q", self.branch)
        helpers.write(self.root, "a.txt", "mine\ntwo\n")
        helpers.git(self.root, "commit", "-q", "-am", "feat(core): mine")
        helpers.git(self.root, "merge", "other", check=False)
        result = self.call("GitCommit", message="feat(core): merge", all=True)
        self.assertTrue(result["isError"])
        self.assertIn("<<<<<<<", open(os.path.join(self.root, "a.txt"), encoding="utf-8").read())
        self.assertEqual(helpers.git(self.root, "rev-list", "--count", "HEAD").strip(), "2")

    def test_detached_head_is_refused(self) -> None:
        helpers.git(self.root, "checkout", "-q", "--detach")
        helpers.write(self.root, "a.txt", "zmiana\n")
        result = self.call("GitCommit", message="fix(core): odlaczony", files=["a.txt"])
        self.assertTrue(result["isError"])
        self.assertIn("permission", self.text(result))

    def test_rebase_in_progress_is_refused(self) -> None:
        helpers.write(self.root, "a.txt", "drugi\n")
        helpers.git(self.root, "commit", "-q", "-am", "fix(core): drugi")
        env = {"GIT_SEQUENCE_EDITOR": "sed -i 's/^pick/edit/'"}
        subprocess.run(["git", "-C", self.root, "rebase", "-i", "HEAD~1"], env={**helpers.CLEAN_ENV, **env}, capture_output=True, check=False)
        helpers.write(self.root, "a.txt", "w rebase\n")
        result = self.call("GitCommit", message="fix(core): w rebase", files=["a.txt"])
        self.assertTrue(result["isError"])
        self.assertIn("permission", self.text(result))

    def test_hook_timeout_kills_group_and_restores_index(self) -> None:
        hook = os.path.join(self.root, ".git", "hooks", "pre-commit")
        pidfile = os.path.join(os.path.dirname(self.root), "hook.pid")
        with open(hook, "w", encoding="utf-8") as handle:
            handle.write(f"#!/bin/sh\necho $$ > '{pidfile}'\nexec python3 -c 'import time; time.sleep(60)'\n")
        os.chmod(hook, 0o755)
        helpers.write(self.root, "c.txt", "c\n")
        before = helpers.git(self.root, "write-tree").strip()
        with mock.patch.dict(os.environ, {repo.TIMEOUT_VARIABLE: "2"}):
            result = self.call("GitCommit", message="feat(core): zawieszony", files=["c.txt"])
        self.assertTrue(result["isError"])
        self.assertFalse(os.path.exists(os.path.join(self.root, ".git", "index.lock")))
        self.assertEqual(helpers.git(self.root, "write-tree").strip(), before)
        with open(pidfile, encoding="utf-8") as handle:
            pid = int(handle.read().strip())
        deadline = time.monotonic() + 5
        alive = True
        while alive and time.monotonic() < deadline:
            try:
                os.kill(pid, 0)
                os.waitpid(pid, os.WNOHANG)
            except (ProcessLookupError, ChildProcessError):
                alive = False
            else:
                time.sleep(0.05)
        self.assertFalse(alive)


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
