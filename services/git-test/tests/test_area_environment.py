# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/tests/test_area_environment.py
# Responsibility:   Tests that every threshold and path of an area can be set with a DANACO_CODE_MCP_GIT_TEST_AREA_<ID>_<KEY> variable that overrides the repository configuration.
# Dependencies:     services/git-test/src/danaco_git_test/settings.py, services/git-test/src/danaco_git_test/area.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy nadpisań progów i ścieżek obszaru zmiennymi `DANACO_CODE_MCP_GIT_TEST_AREA_<ID>_<KLUCZ>`: wartość JSON albo napis, pierwszeństwo przed `.github/git-test.json`."""
import os
import unittest
from unittest import mock

import support  # noqa: F401
from danaco_git_test import settings
from danaco_git_test.area import AreaContext
from danaco_git_test.providers import ProviderChain, LocalProvider
from danaco_git_test.settings import Settings

PREFIX = "DANACO_CODE_MCP_GIT_TEST_AREA_RULES_LENGTH_"


class AreaEnvironment(unittest.TestCase):
    def test_values_are_json_or_text_and_keys_are_lower_case(self):
        found = settings.area_environment("rules-length", {PREFIX + "MAX_COMPLEXITY": "12", PREFIX + "IGNORE": '["a", "b"]', PREFIX + "NAME": "tekst", PREFIX + "ENABLED": "true"})
        self.assertEqual(found, {"max_complexity": 12, "ignore": ["a", "b"], "name": "tekst", "enabled": True})

    def test_other_areas_and_other_prefixes_are_ignored(self):
        found = settings.area_environment("rules-length", {"DANACO_CODE_MCP_GIT_TEST_AREA_TESTS_TEST_TIMEOUT": "900", "DANACO_CODE_MCP_GIT_TEST_STEP_TIMEOUT": "60", "PATH": "/usr/bin"})
        self.assertEqual(found, {})

    def test_a_variable_without_a_key_is_ignored(self):
        self.assertEqual(settings.area_environment("rules-length", {PREFIX: "1"}), {})

    def test_area_config_prefers_the_variable_over_the_repository_file(self):
        context = AreaContext("/repo", "full", "check", [], {"areas": {"rules-length": {"max_complexity": 5, "keep": 1}}}, Settings(), ProviderChain(LocalProvider()), "/work")
        with mock.patch.dict(os.environ, {PREFIX + "MAX_COMPLEXITY": "20"}):
            self.assertEqual(context.area_config("rules-length"), {"max_complexity": 20, "keep": 1})
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop(PREFIX + "MAX_COMPLEXITY", None)
            self.assertEqual(context.area_config("rules-length"), {"max_complexity": 5, "keep": 1})

    def test_the_description_lists_the_variable_pattern(self):
        self.assertTrue(any(row[0].startswith("AREA_") for row in settings.DESCRIPTION))


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
