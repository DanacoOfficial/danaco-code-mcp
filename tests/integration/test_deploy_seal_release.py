# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           tests/integration/test_deploy_seal_release.py
# Responsibility:   Prawa wydania.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Prawa wydania: `seal_release` zdejmuje ACL i setgid oraz ustawia 0755 katalogom i plikom wykonywalnym, a 0644 pozostałym plikom."""
from __future__ import annotations

import importlib.util
import os
import shutil
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def load_deploy():
    spec = importlib.util.spec_from_file_location("deploy_seal_under_test", ROOT / "deploy" / "danaco_code_mcp_deploy.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def has_acl(path: Path) -> bool:
    try:
        return any(name in os.listxattr(path) for name in ("system.posix_acl_access", "system.posix_acl_default"))
    except OSError:
        return False


class SealReleaseTests(unittest.TestCase):
    def setUp(self) -> None:
        self.deploy = load_deploy()
        self.base = Path(tempfile.mkdtemp())
        self.release = self.base / "20990101-000000-test"
        (self.release / "core" / "package").mkdir(parents=True)
        (self.release / "core" / "package" / "module.py").write_text("X = 1\n", encoding="utf-8")
        (self.release / "build").mkdir()
        (self.release / "build" / "server.py").write_text("print(1)\n", encoding="utf-8")
        for directory in (self.release, self.release / "core", self.release / "core" / "package", self.release / "build"):
            os.chmod(directory, 0o2775)
        os.chmod(self.release / "core" / "package" / "module.py", 0o664)
        os.chmod(self.release / "build" / "server.py", 0o775)
        self.acl = shutil.which("setfacl") is not None and subprocess.run(
            ["setfacl", "-R", "-m", f"g:{os.getgid()}:rwx", "-m", f"d:g:{os.getgid()}:rwx", str(self.release)],
            capture_output=True, check=False).returncode == 0

    def tearDown(self) -> None:
        shutil.rmtree(self.base, ignore_errors=True)

    def test_modes_without_group_write_and_setgid(self) -> None:
        self.deploy.seal_release(self.release)
        modes = {path.relative_to(self.release).as_posix(): stat.S_IMODE(path.stat().st_mode)
                 for path in [self.release, *self.release.rglob("*")]}
        self.assertEqual(modes, {".": 0o755, "core": 0o755, "core/package": 0o755, "core/package/module.py": 0o644,
                                 "build": 0o755, "build/server.py": 0o755})

    def test_acl_removed(self) -> None:
        if not self.acl:
            self.skipTest("system plików bez ACL albo brak setfacl")
        self.assertTrue(has_acl(self.release / "core" / "package" / "module.py"))
        self.deploy.seal_release(self.release)
        self.assertEqual([path for path in [self.release, *self.release.rglob("*")] if has_acl(path)], [])


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
