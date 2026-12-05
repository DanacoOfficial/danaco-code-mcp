# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           tests/integration/test_deploy_optional_fragments.py
# Responsibility:   Fragmenty opcjonalne poprawek konfiguracji we wdrożeniu.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Fragmenty opcjonalne poprawek konfiguracji we wdrożeniu: brak wpisu wyłączonego przez Danaco Official nie blokuje wdrożenia."""
from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
OLD = '"matcher": "^Bash$",'
NEW = '"matcher": "^(Bash|mcp__Danaco__Bash)$",'


def load_deploy():
    spec = importlib.util.spec_from_file_location("deploy_optional_under_test", ROOT / "deploy" / "danaco_code_mcp_deploy.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class OptionalFragmentTests(unittest.TestCase):
    def setUp(self) -> None:
        self.deploy = load_deploy()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.settings = Path(self.tmp.name) / "managed-settings.json"
        self.other = Path(self.tmp.name) / "hooks-registry.json"

    def run_patches(self, optional: bool) -> tuple[list[str], list[tuple[Path, str, str]]]:
        patches = ((self.settings, OLD, NEW, 3), (self.other, OLD, NEW, 3))
        fragments = frozenset({(self.settings, OLD)}) if optional else frozenset()
        missing: list[str] = []
        with mock.patch.object(self.deploy, "CONFIG_PATCHES", patches), mock.patch.object(self.deploy, "OPTIONAL_FRAGMENTS", fragments):
            changes = self.deploy.config_patches(missing)
        return missing, changes

    def test_absent_optional_fragment_before_and_after(self) -> None:
        """Przed poprawką brak wpisu (hook wyłączony) blokował wdrożenie; teraz nie blokuje, a zwykły fragment nadal blokuje."""
        self.settings.write_text('{"hooks": []}\n', encoding="utf-8")
        self.other.write_text(f"{OLD}\n{OLD}\n{OLD}\n", encoding="utf-8")
        missing, _ = self.run_patches(optional=False)
        self.assertEqual(len(missing), 1)
        self.assertIn("managed-settings.json", missing[0])
        missing, changes = self.run_patches(optional=True)
        self.assertEqual(missing, [])
        self.assertEqual([path for path, _before, _after in changes], [self.other])

    def test_present_optional_fragment_is_still_patched(self) -> None:
        self.settings.write_text(f"{OLD}\n", encoding="utf-8")
        self.other.write_text(f"{OLD}\n{OLD}\n{OLD}\n", encoding="utf-8")
        missing, changes = self.run_patches(optional=True)
        self.assertEqual(missing, [])
        patched = {path: after for path, _before, after in changes}
        self.assertEqual(patched[self.settings], f"{NEW}\n")

    def test_missing_ordinary_fragment_still_blocks(self) -> None:
        self.settings.write_text(f"{OLD}\n", encoding="utf-8")
        self.other.write_text('{"hooks": []}\n', encoding="utf-8")
        missing, _ = self.run_patches(optional=True)
        self.assertEqual(len(missing), 1)
        self.assertIn("hooks-registry.json", missing[0])

    def test_the_two_fragments_from_the_deployment_check_are_optional(self) -> None:
        names = {fragment for _path, fragment in self.deploy.OPTIONAL_FRAGMENTS}
        self.assertEqual(names, {OLD, '"matcher": "^mcp__.*danaco-programs-mcp__(danaco_programs_describe|danaco_vm_catalog)$"'})
        for path, fragment in self.deploy.OPTIONAL_FRAGMENTS:
            self.assertTrue(any(patch[0] == path and patch[1] == fragment for patch in self.deploy.CONFIG_PATCHES))


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
