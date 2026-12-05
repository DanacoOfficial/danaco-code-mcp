# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git/tests/test_git_tools.py
# Responsibility:   Testy narzędzi Git* przez serwer programu.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy narzędzi Git* przez serwer programu: wyniki, błędy i zdarzenia podglądu operatora."""
from __future__ import annotations

import os
from unittest import mock

import git_helpers as helpers
from danaco_core import naming
from danaco_git import policy, program, tools


class ProgramTests(helpers.unittest.TestCase):
    def test_declaration(self) -> None:
        info = program.program()
        self.assertEqual((info.key, info.title), ("git", "Danaco Git"))
        self.assertEqual(info.tool_names(), ["GitStatus", "GitDiff", "GitLog", "GitShow", "GitBranch", "GitCommit", "GitRepositoryCreate", "ProjectVerify"])
        self.assertEqual(naming.check({"git": info.tool_names()}), [])

    def test_descriptions_follow_style(self) -> None:
        for spec in program.program().server._tools().values():
            self.assertIn("# Instrukcje", spec.description)
            self.assertIn("NIE należy używać", spec.description)
            self.assertIn("Przykład:", spec.description)

    def test_instructions_mention_footer(self) -> None:
        self.assertIn(policy.FOOTER, tools.instructions())


class StatusToolTests(helpers.RepoCase):
    def test_status_and_preview(self) -> None:
        helpers.write(self.root, "a.txt", "changed\n")
        helpers.write(self.root, "u.txt", "u\n")
        result = self.call("GitStatus")
        text = self.text(result)
        self.assertIn("gałąź work", text)
        self.assertIn("nieindeksowane (1): modified a.txt", text)
        event = self.events("GitStatus")[0]
        self.assertEqual((event["kind"], event["family"], event["state"]), ("git", "Git", "ok"))
        self.assertEqual((event["branch"], event["changes"]), ("work", 2))
        self.assertEqual(event["summary"], "work: 2 zmian")

    def test_status_json_fields(self) -> None:
        data = self.data(self.call("GitStatus", format="json", untracked="no"))
        self.assertTrue(data["clean"])

    def test_not_a_repository(self) -> None:
        result = self.call("GitStatus", repo=os.path.dirname(self.root))
        self.assertTrue(result["isError"])
        self.assertIn("not_found", self.text(result))

    def test_invalid_arguments(self) -> None:
        self.assertTrue(self.call("GitStatus", untracked="everything")["isError"])
        self.assertTrue(self.call("GitStatus", limit=0)["isError"])

    def test_protected_repo_path(self) -> None:
        with mock.patch("danaco_core.mcp_guard.check_path", side_effect=tools.repo.mcp_guard.PolicyDenied()):
            result = self.call("GitStatus")
        self.assertIn("protected_path", self.text(result))


class DiffToolTests(helpers.RepoCase):
    def test_diff_stores_reference(self) -> None:
        helpers.write(self.root, "a.txt", "one\nthree\n")
        result = self.call("GitDiff")
        self.assertIn("+three", self.text(result))
        event = self.events("GitDiff")[0]
        self.assertTrue(os.path.isfile(event["diff_ref"]))
        with open(event["diff_ref"], encoding="utf-8") as handle:
            self.assertIn("+three", handle.read())
        self.assertEqual((event["added"], event["removed"], event["files"], event["mode"]), (1, 1, 1, "worktree"))

    def test_empty_diff(self) -> None:
        self.assertIn("Brak różnic", self.text(self.call("GitDiff")))
        self.assertNotIn("diff_ref", self.events("GitDiff")[0])

    def test_staged_range_stat_and_paths(self) -> None:
        helpers.write(self.root, "a.txt", "one\nthree\n")
        helpers.git(self.root, "add", "a.txt")
        self.assertIn("+three", self.text(self.call("GitDiff", staged=True, paths=["a.txt"])))
        self.assertIn("1 file changed", self.text(self.call("GitDiff", staged=True, stat=True)))
        helpers.git(self.root, "commit", "-q", "-m", "fix(core): edit")
        self.assertIn("+three", self.text(self.call("GitDiff", base="HEAD~1", target="HEAD", context=1)))

    def test_errors(self) -> None:
        self.assertTrue(self.call("GitDiff", target="HEAD")["isError"])
        self.assertTrue(self.call("GitDiff", paths="a.txt")["isError"])
        self.assertTrue(self.call("GitDiff", paths=["../x"])["isError"])

    def test_long_diff_is_cut_with_file_reference(self) -> None:
        helpers.write(self.root, "big.txt", "".join(f"line {index}\n" for index in range(5000)))
        helpers.git(self.root, "add", "big.txt")
        text = self.text(self.call("GitDiff", staged=True))
        self.assertIn("plik=", text)
        self.assertLess(len(text), 12000)


class LogShowToolTests(helpers.RepoCase):
    def test_log(self) -> None:
        helpers.write(self.root, "a.txt", "x\n")
        helpers.git(self.root, "commit", "-q", "-am", "fix(core): second")
        data = self.data(self.call("GitLog", format="json", max_count=1))
        self.assertEqual((data["count"], data["next_skip"]), (1, 1))
        self.assertIn("fix(core): second", self.text(self.call("GitLog")))
        self.assertEqual(self.events("GitLog")[0]["summary"], "historia: 1 rewizji")

    def test_log_errors(self) -> None:
        self.assertTrue(self.call("GitLog", range="--all")["isError"])
        self.assertTrue(self.call("GitLog", max_count=0)["isError"])

    def test_show_with_reference(self) -> None:
        text = self.text(self.call("GitShow"))
        self.assertIn("feat(core): initial", text)
        self.assertIn("+print(1)", text)
        event = self.events("GitShow")[0]
        self.assertTrue(os.path.isfile(event["diff_ref"]))
        self.assertEqual(event["files"], 2)

    def test_show_stat_and_path(self) -> None:
        self.assertIn("src/b.py", self.text(self.call("GitShow", stat=True, paths=["src/b.py"])))
        self.assertTrue(self.call("GitShow", rev="nie-ma-takiej")["isError"])

    def test_show_without_patch(self) -> None:
        helpers.git(self.root, "commit", "-q", "--allow-empty", "-m", "chore: empty")
        self.assertFalse(self.call("GitShow").get("isError"))
        self.assertNotIn("diff_ref", self.events("GitShow")[-1])


class BranchCommitToolTests(helpers.RepoCase):
    def test_branch_flow(self) -> None:
        listed = self.call("GitBranch")
        self.assertIn("* work", self.text(listed))
        created = self.call("GitBranch", action="create", name="feat/tools", switch=True)
        self.assertIn("bieżąca gałąź: feat/tools", self.text(created))
        self.call("GitBranch", action="switch", name="work")
        self.assertEqual(self.events("GitBranch")[-1]["branch"], "work")
        self.assertTrue(self.call("GitBranch", action="create")["isError"])
        self.assertTrue(self.call("GitBranch", action="delete", name="feat/tools")["isError"])
        self.assertTrue(self.call("GitBranch", action="switch", name="absent")["isError"])

    def test_commit_tool(self) -> None:
        helpers.write(self.root, "a.txt", "changed\n")
        result = self.call("GitCommit", message="fix(core): via tool", files=["a.txt"])
        self.assertFalse(result.get("isError"))
        self.assertIn("work", self.text(result))
        event = self.events("GitCommit")[0]
        self.assertTrue(os.path.isfile(event["diff_ref"]))
        self.assertIn(policy.FOOTER, helpers.git(self.root, "log", "-1", "--format=%B"))
        nothing_left = self.call("GitCommit", message="fix(core): nothing", all=True)
        self.assertTrue(nothing_left["isError"])
        self.assertIn("no_match", self.text(nothing_left))

    def test_commit_tool_all_and_quiet(self) -> None:
        helpers.write(self.root, "n.txt", "n\n")
        result = self.call("GitCommit", message="feat(core): all", all=True, verbosity="quiet")
        self.assertIn("OK", self.text(result))

    def test_commit_tool_errors(self) -> None:
        helpers.write(self.root, "a.txt", "changed\n")
        for arguments in ({"message": "fix(core): x"}, {"message": "zły", "files": ["a.txt"]}, {"message": "fix(core): x", "files": "a.txt"},
                          {"message": "fix(core): x", "files": [""]}, {"files": ["a.txt"]}):
            with self.subTest(arguments=arguments):
                self.assertTrue(self.call("GitCommit", **arguments)["isError"])
        helpers.git(self.root, "switch", "-q", "-c", "master")
        denied = self.call("GitCommit", message="fix(core): x", files=["a.txt"])
        self.assertIn("permission", self.text(denied))


if __name__ == "__main__":
    helpers.unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
