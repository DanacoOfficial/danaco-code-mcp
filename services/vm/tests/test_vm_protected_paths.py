# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/vm/tests/test_vm_protected_paths.py
# Responsibility:   Narzędzia Vm.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Narzędzia Vm: ścieżki po stronie serwera (Upload, Get, Render, Sheet, Screenshot) przechodzą politykę ścieżek chronionych."""
import os
import tempfile
import unittest
from unittest import mock

from danaco_vm import pools


class ProtectedPathTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.secret = os.path.join(self.tmp.name, "secret")
        os.mkdir(self.secret)
        self.env = mock.patch.dict(os.environ, {"DANACO_CODE_MCP_FILES_PATHS_PROTECTED": self.secret})
        self.env.start()
        self.run_vm = mock.patch.object(pools, "run_vm", return_value=(0, "ok"))
        self.called = self.run_vm.start()

    def tearDown(self) -> None:
        self.run_vm.stop()
        self.env.stop()
        self.tmp.cleanup()

    def assert_refused(self, handler, pool: str, arg: dict, field: str) -> None:
        with self.assertRaises(pools.ArgumentError) as caught:
            handler(pool, arg)
        self.assertIn(f"Pole {field}: ścieżka chroniona", str(caught.exception))
        self.called.assert_not_called()

    def test_upload_from_protected_directory_is_refused(self) -> None:
        self.assert_refused(pools.tool_upload, "linux", {"source_dir": self.secret}, "source_dir")

    def test_get_into_protected_directory_is_refused(self) -> None:
        self.assert_refused(pools.tool_get, "linux", {"paths": ["a.txt"], "target_dir": self.secret}, "target_dir")

    def test_render_fetch_sheet_and_screenshot_into_protected_paths_are_refused(self) -> None:
        self.assert_refused(pools.tool_render, "design-studio", {"fetch_id": "r1", "target_dir": self.secret}, "target_dir")
        self.assert_refused(pools.tool_sheet, "design-studio", {"target": os.path.join(self.secret, "a.png")}, "target")
        self.assert_refused(pools.tool_screenshot, "linux", {"path": os.path.join(self.secret, "a.png")}, "path")

    def test_allowed_paths_reach_the_client(self) -> None:
        allowed = os.path.join(self.tmp.name, "out")
        os.mkdir(allowed)
        pools.tool_get("linux", {"paths": ["a.txt"], "target_dir": allowed})
        pools.tool_upload("linux", {"source_dir": allowed})
        self.assertEqual(self.called.call_count, 2)

    def operation(self) -> list:
        """Funkcja zwraca listę operacji, którą ostatnie wywołanie przekazało klientowi maszyny."""
        return self.called.call_args.args[2]

    def test_symbolic_link_is_passed_as_the_checked_real_path(self) -> None:
        real = os.path.join(self.tmp.name, "real")
        os.mkdir(real)
        link = os.path.join(self.tmp.name, "link")
        os.symlink(real, link)
        pools.tool_get("linux", {"paths": ["a.txt"], "target_dir": link})
        self.assertEqual(self.operation()[-1], os.path.realpath(real))
        pools.tool_upload("linux", {"source_dir": link})
        self.assertEqual(self.operation()[1], os.path.realpath(real))

    def test_dot_dot_is_resolved_before_use(self) -> None:
        allowed = os.path.join(self.tmp.name, "out")
        os.mkdir(allowed)
        pools.tool_get("linux", {"paths": ["a.txt"], "target_dir": os.path.join(self.secret, "..", "out")})
        self.assertEqual(self.operation()[-1], os.path.realpath(allowed))

    def test_link_into_protected_directory_is_refused(self) -> None:
        link = os.path.join(self.tmp.name, "to-secret")
        os.symlink(self.secret, link)
        self.assert_refused(pools.tool_get, "linux", {"paths": ["a.txt"], "target_dir": link}, "target_dir")


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
