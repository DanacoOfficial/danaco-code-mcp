# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git/tests/test_read_operations.py
# Responsibility:   Testy operacji odczytu.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy operacji odczytu: stan, historia, rewizja i diff na repozytorium tymczasowym."""
from __future__ import annotations

import os
import tempfile

import git_helpers as helpers
from danaco_git import history, repo, status


class StatusParsingTests(helpers.unittest.TestCase):
    def test_branch_lines(self) -> None:
        info = status.parse_branch("## main...origin/main [ahead 2, behind 1]")
        self.assertEqual((info["branch"], info["upstream"], info["ahead"], info["behind"]), ("main", "origin/main", 2, 1))
        self.assertEqual(status.parse_branch("## feat/x")["branch"], "feat/x")
        self.assertTrue(status.parse_branch("## No commits yet on main")["initial"])
        self.assertTrue(status.parse_branch("## HEAD (no branch)")["detached"])
        self.assertEqual(status.parse_branch("## main...origin/main [gone]")["ahead"], 0)
        self.assertEqual(status.parse_branch("")["branch"], "")

    def test_entries(self) -> None:
        info, entries = status.parse_entries("## main\0 M a.txt\0R  new.txt\0old.txt\0?? u.txt\0x\0")
        self.assertEqual(info["branch"], "main")
        self.assertEqual([(e["code"], e["path"], e["from"]) for e in entries],
                         [(" M", "a.txt", ""), ("R ", "new.txt", "old.txt"), ("??", "u.txt", "")])
        info, entries = status.parse_entries("")
        self.assertEqual((info["branch"], entries), ("", []))
        _, entries = status.parse_entries("## main\0R  new.txt\0")
        self.assertEqual(entries[0]["from"], "")


class StatusTests(helpers.RepoCase):
    def test_clean(self) -> None:
        state = status.read(self.root)
        self.assertTrue(state["clean"])
        self.assertEqual((state["branch"], state["changes"]), ("work", 0))
        self.assertIn("brak zmian", status.render(state, 10))

    def test_groups(self) -> None:
        helpers.write(self.root, "a.txt", "one\nchanged\n")
        helpers.write(self.root, "new.txt", "n\n")
        helpers.git(self.root, "add", "new.txt")
        helpers.git(self.root, "mv", "src/b.py", "src/c.py")
        helpers.write(self.root, "untracked/x.txt", "u\n")
        state = status.read(self.root)
        self.assertEqual([item["path"] for item in state["unstaged"]], ["a.txt"])
        self.assertEqual({(item["status"], item["path"]) for item in state["staged"]}, {("added", "new.txt"), ("renamed", "src/c.py")})
        self.assertEqual(state["untracked"], ["untracked/"])
        self.assertEqual(status.read(self.root, "all")["untracked"], ["untracked/x.txt"])
        self.assertEqual(status.read(self.root, "no")["untracked"], [])
        self.assertEqual(state["changes"], 4)
        text = status.render(state, 1)
        self.assertIn("indeksowane (2)", text)
        self.assertIn("(+1)", text)

    def test_conflict_and_upstream(self) -> None:
        helpers.git(self.root, "switch", "-q", "-c", "other")
        helpers.write(self.root, "a.txt", "other\ntwo\n")
        helpers.git(self.root, "commit", "-q", "-am", "fix(core): other")
        helpers.git(self.root, "switch", "-q", "work")
        helpers.write(self.root, "a.txt", "work\ntwo\n")
        helpers.git(self.root, "commit", "-q", "-am", "fix(core): work")
        helpers.git(self.root, "merge", "other", check=False)
        state = status.read(self.root)
        self.assertEqual(state["conflicts"], ["a.txt"])
        self.assertIn("konflikty (1)", status.render(state, 5))

    def test_detached_and_initial(self) -> None:
        helpers.git(self.root, "checkout", "-q", "--detach")
        state = status.read(self.root)
        self.assertTrue(state["detached"])
        self.assertIn("HEAD odłączony", status.render(state, 5))
        fresh = os.path.join(os.path.dirname(self.root), "fresh")
        os.makedirs(fresh)
        helpers.git(fresh, "init", "-q", "-b", "main")
        initial = status.read(fresh)
        self.assertTrue(initial["initial"])
        self.assertIn("brak rewizji", status.render(initial, 5))

    def test_upstream_tracking(self) -> None:
        remote = tempfile.mkdtemp(dir=os.path.dirname(self.root))
        helpers.git(remote, "init", "-q", "--bare", "-b", "work")
        helpers.git(self.root, "remote", "add", "origin", remote)
        helpers.git(self.root, "push", "-q", "-u", "origin", "work")
        helpers.write(self.root, "a.txt", "ahead\n")
        helpers.git(self.root, "commit", "-q", "-am", "fix(core): ahead")
        state = status.read(self.root)
        self.assertEqual((state["upstream"], state["ahead"], state["behind"]), ("origin/work", 1, 0))
        self.assertIn("przód 1", status.render(state, 5))


class HistoryTests(helpers.RepoCase):
    def setUp(self) -> None:
        super().setUp()
        for index in range(3):
            helpers.write(self.root, "a.txt", f"v{index}\n")
            helpers.git(self.root, "commit", "-q", "-am", f"fix(core): change {index}")

    def test_log_and_pagination(self) -> None:
        first = history.log(self.root, max_count=2)
        self.assertEqual([c["subject"] for c in first["commits"]], ["fix(core): change 2", "fix(core): change 1"])
        self.assertEqual(first["next_skip"], 2)
        rest = history.log(self.root, max_count=2, skip=2)
        self.assertEqual([c["subject"] for c in rest["commits"]], ["fix(core): change 0", "feat(core): initial"])
        self.assertIsNone(rest["next_skip"])
        self.assertIn("…następne od skip=2", history.render_log(first))

    def test_log_filters(self) -> None:
        self.assertEqual(history.log(self.root, grep="change 1")["count"], 1)
        self.assertEqual(history.log(self.root, author="Test User")["count"], 4)
        self.assertEqual(history.log(self.root, author="nikt")["count"], 0)
        self.assertEqual(history.log(self.root, paths=["src/b.py"])["count"], 1)
        self.assertEqual(history.log(self.root, since="2000-01-01", until="tomorrow")["count"], 4)
        self.assertEqual(history.log(self.root, revision_range="HEAD~2..HEAD")["count"], 2)
        self.assertEqual(history.render_log({"commits": [], "next_skip": None}), "Brak rewizji.")

    def test_log_refs_rendered(self) -> None:
        helpers.git(self.root, "-c", "tag.gpgsign=false", "tag", "v1")
        self.assertIn("v1", history.render_log(history.log(self.root, max_count=1)))

    def test_log_of_empty_repository(self) -> None:
        fresh = os.path.join(os.path.dirname(self.root), "fresh")
        os.makedirs(fresh)
        helpers.git(fresh, "init", "-q", "-b", "main")
        self.assertEqual(history.log(fresh)["commits"], [])

    def test_log_error_propagates(self) -> None:
        with self.assertRaises(repo.GitError):
            history.log(self.root, revision_range="nie-ma-takiej")

    def test_show(self) -> None:
        result = history.show(self.root)
        self.assertEqual(result["subject"], "fix(core): change 2")
        self.assertEqual((result["file_count"], result["added"], result["removed"]), (1, 1, 1))
        self.assertIn("+v2", result["patch"])
        stat = history.show(self.root, rev="HEAD~1", stat=True)
        self.assertIn("a.txt", stat["patch"])
        self.assertEqual(history.show(self.root, rev="HEAD~3", paths=["src/b.py"])["file_count"], 1)
        with self.assertRaises(repo.GitError):
            history.show(self.root, rev="--output=x")

    def test_show_body(self) -> None:
        helpers.write(self.root, "a.txt", "body\n")
        helpers.git(self.root, "commit", "-q", "-am", "fix(core): with body\n\nLong explanation.")
        self.assertEqual(history.show(self.root)["body"], "Long explanation.")


class DiffTests(helpers.RepoCase):
    def test_worktree_staged_and_empty(self) -> None:
        self.assertTrue(history.diff(self.root)["empty"])
        helpers.write(self.root, "a.txt", "one\nthree\n")
        result = history.diff(self.root)
        self.assertEqual((result["mode"], result["file_count"], result["added"], result["removed"]), ("worktree", 1, 1, 1))
        self.assertIn("+three", result["patch"])
        self.assertTrue(history.diff(self.root, staged=True)["empty"])
        helpers.git(self.root, "add", "a.txt")
        self.assertEqual(history.diff(self.root, staged=True)["mode"], "staged")
        self.assertTrue(history.diff(self.root)["empty"])

    def test_range_stat_paths_context(self) -> None:
        helpers.write(self.root, "a.txt", "one\nthree\n")
        helpers.git(self.root, "commit", "-q", "-am", "fix(core): edit")
        result = history.diff(self.root, base="HEAD~1", target="HEAD")
        self.assertEqual(result["mode"], "range")
        self.assertIn("+three", result["patch"])
        stat = history.diff(self.root, base="HEAD~1", stat=True)
        self.assertIn("1 file changed", stat["patch"])
        self.assertTrue(history.diff(self.root, base="HEAD~1", target="HEAD", paths=["src/b.py"])["empty"])
        self.assertNotIn("\n one", history.diff(self.root, base="HEAD~1", target="HEAD", context=0)["patch"])

    def test_binary_file_counts(self) -> None:
        with open(os.path.join(self.root, "bin.dat"), "wb") as handle:
            handle.write(bytes(range(256)) * 4)
        helpers.git(self.root, "add", "bin.dat")
        result = history.diff(self.root, staged=True)
        self.assertTrue(result["files"][0]["binary"])
        self.assertEqual(result["added"], 0)

    def test_invalid_combinations(self) -> None:
        with self.assertRaises(repo.GitError):
            history.diff(self.root, target="HEAD")
        with self.assertRaises(repo.GitError):
            history.diff(self.root, staged=True, base="HEAD~0", target="HEAD")
        with self.assertRaises(repo.GitError):
            history.diff(self.root, base="-p")


if __name__ == "__main__":
    helpers.unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
