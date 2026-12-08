# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/tests/test_settings.py
# Responsibility:   Tests of the settings read from DANACO_CODE_MCP_GIT_TEST_* variables.
# Dependencies:     danaco_git_test/settings.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy ustawień: wartości domyślne, typy, walidacja adresu i pliku tokenu, brak ścieżek hosta w kodzie."""
import os
import re
import unittest
import unittest.mock

import support  # noqa: F401
from danaco_git_test import settings
from danaco_git_test.settings import PREFIX, Settings, SettingsError


class SettingsTests(unittest.TestCase):
    def test_defaults_without_variables(self):
        value = Settings.from_environment({})
        self.assertEqual((value.programs_dir, value.remote_url, value.remote_tool, value.step_timeout, value.plugins, value.base), ((), "", "ProgramsRun", 900, (), "origin/main"))

    def test_variables_are_parsed_with_types(self):
        env = {PREFIX + "PROGRAMS_DIR": os.pathsep.join(["/a", "/b"]), PREFIX + "PLUGINS": "x.y, z", PREFIX + "STEP_TIMEOUT": "30", PREFIX + "REMOTE_URL": "https://mcp.example.org/mcp",
               PREFIX + "REMOTE_TOKEN_FILE": "/run/token", PREFIX + "REMOTE_TOOL": "Run"}
        value = Settings.from_environment(env)
        self.assertEqual((value.programs_dir, value.plugins, value.step_timeout, value.remote_tool), (("/a", "/b"), ("x.y", "z"), 30, "Run"))

    def test_invalid_values_name_the_variable(self):
        cases = (({PREFIX + "STEP_TIMEOUT": "abc"}, "STEP_TIMEOUT"), ({PREFIX + "STEP_TIMEOUT": "1"}, "STEP_TIMEOUT"), ({PREFIX + "REMOTE_URL": "http://x"}, "https://"),
                 ({PREFIX + "REMOTE_URL": "https://x"}, "REMOTE_TOKEN_FILE"), ({PREFIX + "REMOTE_URL": "https://x", PREFIX + "REMOTE_TOKEN_FILE": "rel"}, "bezwzględn"))
        for env, text in cases:
            with self.assertRaises(SettingsError) as raised:
                Settings.from_environment(env)
            self.assertIn(text, str(raised.exception))

    def test_every_documented_variable_is_read_by_the_code(self):
        package = os.path.dirname(settings.__file__)
        with open(settings.__file__, encoding="utf-8") as stream:
            code = stream.read().split("DESCRIPTION")[0]
        for directory, _, names in os.walk(package):
            if "corpus" in os.path.relpath(directory, package).split(os.sep):
                continue
            for name in names:
                path = os.path.join(directory, name)
                if name.endswith(".py") and path != settings.__file__:
                    with open(path, encoding="utf-8") as stream:
                        code += stream.read()

        def mentioned(name: str) -> bool:
            """Nazwa jest czytana, gdy kod zawiera pełną nazwę, sam przyrostek albo stałą grupy z dalszą częścią nazwy (także małymi literami)."""
            if "<" in name:  # Rodzina nazw: obszary budują nazwę z AREA_PREFIX, pozostałe rodziny ze stałej przedrostka grupy.
                return "AREA_PREFIX" in code if name.startswith("AREA_") else f'"{PREFIX}{name.split("<", 1)[0]}"' in code
            if f'"{PREFIX}{name}"' in code or f'"{name}"' in code:
                return True
            group, _, rest = name.partition("_")
            return f'"{PREFIX}{group}_"' in code and (f'"{rest}"' in code or f'"{rest.lower()}"' in code)

        for name, _, _ in settings.DESCRIPTION:
            self.assertTrue(mentioned(name), name)

    def test_known_name_covers_the_list_and_the_families(self):
        self.assertTrue(settings.known_name(PREFIX + "PROGRAMS_DIR"))
        self.assertTrue(settings.known_name(PREFIX + "HEADERS_ALLOW_DATE"))
        self.assertTrue(settings.known_name(PREFIX + "AREA_RULES_LENGTH_MAX_COMPLEXITY"))
        self.assertTrue(settings.known_name(PREFIX + "PROPERTIES_MAX_EXAMPLES"))
        self.assertFalse(settings.known_name(PREFIX + "PROPERTIES_"))
        self.assertFalse(settings.known_name(PREFIX + "NIE_MA"))
        self.assertFalse(settings.known_name("DANACO_CODE_MCP_CORE_ETAG_LEN"))

    def test_override_restores_the_previous_environment(self):
        with unittest.mock.patch.dict(os.environ, {"DANACO_GIT_TEST_PROBE_SET": "a"}, clear=False):
            os.environ.pop("DANACO_GIT_TEST_PROBE_UNSET", None)
            with settings.override({"DANACO_GIT_TEST_PROBE_SET": "b", "DANACO_GIT_TEST_PROBE_UNSET": "c"}):
                self.assertEqual((settings.read("DANACO_GIT_TEST_PROBE_SET"), settings.read("DANACO_GIT_TEST_PROBE_UNSET")), ("b", "c"))
            self.assertEqual(settings.read("DANACO_GIT_TEST_PROBE_SET"), "a")
            self.assertIsNone(settings.read("DANACO_GIT_TEST_PROBE_UNSET"))

    def test_child_environment_drops_git_variables_except_the_index(self):
        with unittest.mock.patch.dict(os.environ, {"GIT_DIR": "/x", "GIT_INDEX_FILE": "/i"}, clear=False):
            child = settings.child_environment()
        self.assertNotIn("GIT_DIR", child)
        self.assertEqual(child["GIT_INDEX_FILE"], "/i")

    def test_the_engine_code_has_no_host_paths(self):
        package = os.path.dirname(settings.__file__)
        pattern = re.compile(r"/danaco-nexus|/danaco-users|/etc/danaco|/home/[a-z]")
        for directory, _, names in os.walk(package):
            for name in names:
                if name.endswith(".py"):
                    with open(os.path.join(directory, name), encoding="utf-8") as stream:
                        self.assertIsNone(pattern.search(stream.read()), os.path.join(directory, name))


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
