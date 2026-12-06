# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           tests/integration/test_deploy_seal_release.py
# Responsibility:   Prawa wydania.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Prawa wydania: `releases.seal` zdejmuje ACL i setgid oraz ustawia 0555 katalogom i plikom wykonywalnym, a 0444 pozostałym plikom (wydanie tylko do odczytu)."""
from __future__ import annotations

import importlib.util
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def load_deploy():
    spec = importlib.util.spec_from_file_location("deploy_seal_under_test", ROOT / "deploy" / "releases.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # Klasy dataclass modułu wymagają wpisu modułu w sys.modules.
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
        self.deploy.remove_release(self.base)

    def test_modes_without_group_write_and_setgid(self) -> None:
        self.deploy.seal(self.release)
        modes = {path.relative_to(self.release).as_posix(): stat.S_IMODE(path.stat().st_mode)
                 for path in [self.release, *self.release.rglob("*")]}
        self.assertEqual(modes, {".": 0o555, "core": 0o555, "core/package": 0o555, "core/package/module.py": 0o444,
                                 "build": 0o555, "build/server.py": 0o555})

    def test_acl_removed(self) -> None:
        if not self.acl:
            self.skipTest("system plików bez ACL albo brak setfacl")
        self.assertTrue(has_acl(self.release / "core" / "package" / "module.py"))
        self.deploy.seal(self.release)
        self.assertEqual([path for path in [self.release, *self.release.rglob("*")] if has_acl(path)], [])


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
