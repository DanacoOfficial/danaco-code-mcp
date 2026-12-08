#!/usr/bin/env python3
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/tests/test_rules_template_tools.py
# Responsibility:   Test of the selection of source files of the length rules: copies of tool scripts in the repository template are skipped.
# Dependencies:     services/git-test/src/danaco_git_test/techniques/rules_code.py, services/git-test/tests/support.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Kopia skryptu z `tools/` we wzorcu repozytorium ma te same wyjątki co oryginał, więc reguły długości jej nie sprawdzają."""
import unittest

import support  # noqa: F401  (ustawia ścieżkę pakietu)
from danaco_git_test.techniques import rules_code

TEMPLATE_COPY = "services/git/src/danaco_git/templates/repository/tools/standard/check-project-standard.py"


class TemplateToolSelection(unittest.TestCase):
    """Klasa TemplateToolSelection sprawdza wybór plików kodu dla reguł długości."""

    def test_template_copies_of_tool_scripts_are_not_selected(self) -> None:
        self.assertEqual(["src/a.py"], rules_code.source_files(["src/a.py", TEMPLATE_COPY]))

    def test_other_template_sources_are_still_selected(self) -> None:
        other = "services/git/src/danaco_git/templates/repository/test-suite/standard/test_a.py"
        self.assertEqual([other], rules_code.source_files([other]))


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
