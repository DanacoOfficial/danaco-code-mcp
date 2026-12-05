# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git/tests/test_temporary_directory.py
# Responsibility:   Control test that tool calls made by the git tests write their state under the temporary directory of the test and not under TMPDIR of the run.
# Dependencies:     services/git/tests/git_helpers.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Test kontrolny izolacji katalogu tymczasowego: wywołanie narzędzia serwera zapisuje dziennik aktywności i wyniki w katalogu `danaco-tools` pod `TMPDIR` testu,
a katalog tymczasowy uruchamiającego pozostaje bez wpisów `danaco-tools` i `danaco-tools-results`."""
from __future__ import annotations

import os
import tempfile
import unittest

from git_helpers import RepoCase

STATE_NAMES = ("danaco-tools", "danaco-tools-results")


def leaked(directory: str) -> list[str]:
    """Funkcja zwraca wpisy stanu serwera w katalogu tymczasowym."""
    return sorted(name for name in os.listdir(directory) if name in STATE_NAMES)


class TemporaryDirectoryTests(RepoCase):
    def test_tool_calls_leave_the_run_temporary_directory_without_server_state(self) -> None:
        outside = tempfile.gettempdir()
        before = leaked(outside)
        self.call("GitStatus")
        self.call("GitDiff")
        self.assertEqual(leaked(outside), before)
        self.assertEqual(os.environ["TMPDIR"], self.scratch)
        self.assertTrue(os.path.isdir(os.path.join(self.scratch, "danaco-tools")))

    def test_the_test_directory_is_removed_after_the_test(self) -> None:
        self.call("GitStatus")
        scratch = self.scratch
        self.doCleanups()
        self.assertFalse(os.path.exists(scratch))


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
