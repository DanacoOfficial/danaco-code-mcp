# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/verify/tests/test_settings.py
# Responsibility:   Tests of the settings read from DANACO_CODE_MCP_VERIFY_* variables.
# Dependencies:     danaco_verify/settings.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy ustawień: wartości domyślne, typy, walidacja adresu i pliku tokenu, brak ścieżek hosta w kodzie."""
import os
import re
import unittest

import support  # noqa: F401
from danaco_verify import settings
from danaco_verify.settings import PREFIX, Settings, SettingsError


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
        with open(settings.__file__, encoding="utf-8") as stream:
            code = stream.read().split("DESCRIPTION")[0]
        for name, _, _ in settings.DESCRIPTION:
            needle = "AREA_PREFIX" if "<" in name else f'"{name}"'  # Wzorzec zmiennych obszarów jest budowany z AREA_PREFIX.
            self.assertIn(needle, code, name)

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
