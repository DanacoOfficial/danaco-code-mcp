# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           packages/core/tests/test_public_api.py
# Responsibility:   Checks the public API of core v1 (danaco_core.API_V1).
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Kontrakt core v1: każda nazwa z `API_V1` istnieje w module, a pakiet nie zależy od modułów programów."""
from __future__ import annotations

import importlib
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import danaco_core

PROGRAM_MODULES = {"files_ops", "files_state", "shell_jobs", "tasks_store", "tasks_views", "report_tool", "status_tool",
                   "agent_registry", "web_http", "web_render", "programs_run", "programs_prompts"}


class PublicApiTests(unittest.TestCase):
    def test_every_public_name_exists(self) -> None:
        for module_name, names in danaco_core.API_V1.items():
            module = importlib.import_module(f"danaco_core.{module_name}")
            for name in names:
                with self.subTest(module=module_name, name=name):
                    self.assertTrue(hasattr(module, name))

    def test_version(self) -> None:
        self.assertEqual(danaco_core.CORE_VERSION, "1")

    def test_core_does_not_import_program_modules_eagerly(self) -> None:
        for module_name in danaco_core.API_V1:
            importlib.import_module(f"danaco_core.{module_name}")
        self.assertEqual(PROGRAM_MODULES & set(sys.modules), set())

    def test_no_bare_core_module_imports(self) -> None:
        sources = Path(danaco_core.__file__).parent.glob("*.py")
        bare = ("import mcp_", "import activity", "import cache", "import results_output", "import session_summary")
        for source in sources:
            for number, line in enumerate(source.read_text(encoding="utf-8").splitlines(), 1):
                with self.subTest(file=source.name, line=number):
                    self.assertFalse(line.strip().startswith(bare), line)


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
