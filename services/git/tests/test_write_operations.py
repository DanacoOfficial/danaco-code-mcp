# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git/tests/test_write_operations.py
# Responsibility:   Testy operacji zapisu.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy operacji zapisu: gałęzie i rewizje pod polityką zapisów w repozytorium."""
from __future__ import annotations

import os
import stat

import git_helpers as helpers
from danaco_git import policy, repo, writes


class BranchTests(helpers.RepoCase):
    def test_list(self) -> None:
        branches = writes.list_branches(self.root)
        self.assertEqual([(b["name"], b["current"]) for b in branches], [("work", True)])
        self.assertEqual(branches[0]["subject"], "feat(core): initial")

    def test_create_switch(self) -> None:
        result = writes.create_branch(self.root, "feat/new")
        self.assertEqual((result["name"], result["current"]), ("feat/new", "work"))
        self.assertEqual(writes.switch_branch(self.root, "feat/new")["current"], "feat/new")
        created = writes.create_branch(self.root, "feat/third", "work", switch=True)
        self.assertEqual(created["current"], "feat/third")
        self.assertEqual({b["name"] for b in writes.list_branches(self.root)}, {"work", "feat/new", "feat/third"})

    def test_errors(self) -> None:
        for call in (lambda: writes.create_branch(self.root, "work"), lambda: writes.create_branch(self.root, "bad name"),
                     lambda: writes.create_branch(self.root, "x", "-bad"), lambda: writes.switch_branch(self.root, "absent")):
            with self.assertRaises(repo.GitError):
                call()

    def test_upstream_listing(self) -> None:
        remote = os.path.join(os.path.dirname(self.root), "remote.git")
        helpers.git(os.path.dirname(self.root), "init", "-q", "--bare", "-b", "work", remote)
        helpers.git(self.root, "remote", "add", "origin", remote)
        helpers.git(self.root, "push", "-q", "-u", "origin", "work")
        self.assertEqual(writes.list_branches(self.root)[0]["upstream"], "origin/work")


class CommitTests(helpers.RepoCase):
    def last_message(self) -> str:
        return helpers.git(self.root, "log", "-1", "--format=%B")

    def test_commit_selected_files_only(self) -> None:
        helpers.write(self.root, "a.txt", "one\nchanged\n")
        helpers.write(self.root, "src/b.py", "print(2)\n")
        helpers.write(self.root, "new.txt", "n\n")
        result = writes.commit(self.root, "fix(core): selected", ["a.txt", "new.txt"])
        self.assertEqual((result["branch"], result["file_count"], result["subject"]), ("work", 2, "fix(core): selected"))
        self.assertIn(policy.FOOTER, self.last_message())
        self.assertIn("+changed", result["patch"])
        self.assertEqual(helpers.git(self.root, "status", "--porcelain").strip(), "M src/b.py")

    def test_commit_keeps_other_staged_changes(self) -> None:
        helpers.write(self.root, "src/b.py", "print(2)\n")
        helpers.git(self.root, "add", "src/b.py")
        helpers.write(self.root, "a.txt", "one\nchanged\n")
        writes.commit(self.root, "fix(core): only a", ["a.txt"])
        self.assertEqual(helpers.git(self.root, "status", "--porcelain").strip(), "M  src/b.py")

    def test_commit_deleted_file(self) -> None:
        os.remove(os.path.join(self.root, "a.txt"))
        result = writes.commit(self.root, "fix(core): remove a", ["a.txt"])
        self.assertEqual(result["file_count"], 1)
        self.assertEqual(helpers.git(self.root, "ls-files").split(), ["src/b.py"])

    def test_commit_all(self) -> None:
        helpers.write(self.root, "a.txt", "x\n")
        helpers.write(self.root, "dir/new.txt", "n\n")
        result = writes.commit(self.root, "feat(core): everything", everything=True)
        self.assertEqual(result["file_count"], 2)
        self.assertEqual(helpers.git(self.root, "status", "--porcelain").strip(), "")

    def test_footer_not_duplicated(self) -> None:
        helpers.write(self.root, "a.txt", "x\n")
        writes.commit(self.root, f"fix(core): x\n\nRefs: E3\n{policy.FOOTER}", ["a.txt"])
        self.assertEqual(self.last_message().count("Co-Authored-By"), 1)

    def test_requires_exactly_one_scope(self) -> None:
        for files, everything in ((None, False), (["a.txt"], True), ([], False)):
            with self.assertRaises(repo.GitError) as caught:
                writes.commit(self.root, "fix(core): x", files, everything)
            self.assertEqual(caught.exception.code, "invalid_argument")

    def test_no_changes(self) -> None:
        with self.assertRaises(repo.GitError) as caught:
            writes.commit(self.root, "fix(core): none", ["a.txt"])
        self.assertEqual(caught.exception.code, "no_match")
        with self.assertRaises(repo.GitError):
            writes.commit(self.root, "fix(core): none", everything=True)

    def test_bad_message_leaves_index_untouched(self) -> None:
        helpers.write(self.root, "a.txt", "x\n")
        with self.assertRaises(repo.GitError):
            writes.commit(self.root, "bez konwencji", ["a.txt"])
        self.assertEqual(helpers.git(self.root, "diff", "--cached", "--name-only").strip(), "")

    def test_protected_branch_refused(self) -> None:
        helpers.git(self.root, "switch", "-q", "-c", "main")
        helpers.write(self.root, "a.txt", "x\n")
        with self.assertRaises(repo.GitError) as caught:
            writes.commit(self.root, "fix(core): x", ["a.txt"])
        self.assertEqual(caught.exception.code, "permission")
        self.assertEqual(helpers.git(self.root, "diff", "--cached", "--name-only").strip(), "")

    def test_sensitive_file_refused(self) -> None:
        helpers.write(self.root, ".env", "TOKEN=1\n")
        with self.assertRaises(repo.GitError) as caught:
            writes.commit(self.root, "fix(core): x", [".env"])
        self.assertIn(caught.exception.code, ("permission", "protected_path"))
        helpers.write(self.root, "deploy.p12", "binary\n")
        with self.assertRaises(repo.GitError):
            writes.commit(self.root, "fix(core): x", everything=True)
        self.assertEqual(helpers.git(self.root, "diff", "--cached", "--name-only").strip(), "")

    def test_file_outside_repository_refused(self) -> None:
        with self.assertRaises(repo.GitError):
            writes.commit(self.root, "fix(core): x", ["../outside.txt"])

    def test_hook_failure_is_not_bypassed(self) -> None:
        hook = helpers.write(self.root, ".git/hooks/pre-commit", "#!/bin/sh\necho blocked >&2\nexit 1\n")
        os.chmod(hook, os.stat(hook).st_mode | stat.S_IXUSR)
        helpers.write(self.root, "a.txt", "x\n")
        before = helpers.git(self.root, "rev-parse", "HEAD")
        with self.assertRaises(repo.GitError) as caught:
            writes.commit(self.root, "fix(core): x", ["a.txt"])
        self.assertIn("blocked", caught.exception.message)
        self.assertEqual(helpers.git(self.root, "rev-parse", "HEAD"), before)

    def test_detached_head_is_refused(self) -> None:
        helpers.git(self.root, "checkout", "-q", "--detach")
        helpers.write(self.root, "a.txt", "x\n")
        before = helpers.git(self.root, "rev-parse", "HEAD")
        with self.assertRaises(writes.repo.GitError) as caught:
            writes.commit(self.root, "fix(core): detached", ["a.txt"])
        self.assertEqual(caught.exception.code, "permission")
        self.assertEqual(helpers.git(self.root, "rev-parse", "HEAD"), before)


if __name__ == "__main__":
    helpers.unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
