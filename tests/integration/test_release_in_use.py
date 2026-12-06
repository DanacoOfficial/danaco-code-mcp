# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           tests/integration/test_release_in_use.py
# Responsibility:   Ochrona wydań.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Ochrona wydań: proces serwera trzyma deskryptor katalogu wydania, a wdrożenie (`releases_in_use`) widzi to wydanie w /proc."""
from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
INITIALIZE = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}) + "\n"


def load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # Klasy dataclass modułu wymagają wpisu modułu w sys.modules.
    spec.loader.exec_module(module)
    return module


def release_detected(entrypoint: Path) -> bool:
    """Uruchamia `entrypoint` jako serwer z katalogu wydania przez dowiązanie i sprawdza `releases_in_use` po odpowiedzi na initialize."""
    deploy = load("deploy_under_test", ROOT / "deploy" / "releases.py")
    with tempfile.TemporaryDirectory() as base:
        release = Path(base) / "danaco-code-mcp-releases" / "20990101-000000-test"
        (release / "services" / "server" / "src").mkdir(parents=True)
        shutil.copy(entrypoint, release / "services" / "server" / "src" / "mcp_server.py")
        os.symlink(ROOT / "packages", release / "packages")
        os.symlink(ROOT / "services" / "shell", release / "services" / "shell")
        link = Path(base) / "danaco-code-mcp"
        os.symlink(release, link)
        process = subprocess.Popen([sys.executable, str(link / "services" / "server" / "src" / "mcp_server.py")], stdin=subprocess.PIPE,
                                   stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        try:
            process.stdin.write(INITIALIZE)
            process.stdin.flush()
            process.stdout.readline()  # Odpowiedź na initialize: serwer wystartował.
            return release.name in deploy.releases_in_use(release.parent)
        finally:
            process.stdin.close()
            process.wait(timeout=20)
            process.stdout.close()


class ReleaseInUseTests(unittest.TestCase):
    def test_server_process_marks_its_release_in_use(self) -> None:
        self.assertTrue(release_detected(ROOT / "services" / "server" / "src" / "mcp_server.py"))


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
