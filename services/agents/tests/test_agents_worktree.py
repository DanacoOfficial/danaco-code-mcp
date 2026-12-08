# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/agents/tests/test_agents_worktree.py
# Responsibility:   Położenie drzew roboczych agentów w katalogu projektu.
# Dependencies:     git
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Położenie drzew roboczych agentów: `repository/worktree` projektu przy klonie w `repository/main`, w pozostałych przypadkach $TMPDIR."""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
for entry in ("packages/core/src", "services/agents/src"):
    sys.path.insert(0, str(ROOT / entry))

from danaco_agents import workspace  # noqa: E402


def run_git(directory: str, *arguments: str) -> None:
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *arguments], cwd=directory, check=True, capture_output=True)


def make_clone(directory: str) -> None:
    os.makedirs(directory)
    run_git(directory, "init", "--quiet", "--initial-branch", "main")
    run_git(directory, "commit", "--quiet", "--allow-empty", "-m", "initial")


class WorktreeRootTests(unittest.TestCase):
    def test_clone_in_repository_main_uses_repository_worktree(self) -> None:
        with tempfile.TemporaryDirectory() as project:
            clone = os.path.join(project, "repository", "main")
            make_clone(clone)
            self.assertEqual(workspace.worktree_root(clone), os.path.realpath(os.path.join(project, "repository", "worktree")))

    def test_created_worktree_lies_in_repository_worktree(self) -> None:
        with tempfile.TemporaryDirectory() as project:
            clone = os.path.join(project, "repository", "main")
            make_clone(clone)
            tree = workspace.create_worktree(clone, "12345678-abcd", 1, "executor")
            self.assertTrue(os.path.isdir(tree["path"]))
            self.assertTrue(os.path.realpath(tree["path"]).startswith(os.path.realpath(os.path.join(project, "repository", "worktree")) + os.sep))

    def test_other_layouts_use_the_temporary_directory(self) -> None:
        with tempfile.TemporaryDirectory() as project:
            clone = os.path.join(project, "repository")
            make_clone(clone)
            self.assertEqual(workspace.worktree_root(clone), workspace.temp_dir())


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
