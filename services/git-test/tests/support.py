# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/tests/support.py
# Responsibility:   Helpers of the engine tests: temporary git repositories and settings.
# Dependencies:     danaco_git_test
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Pomoce testów silnika: tymczasowe repozytorium git i ustawienia z własnym katalogiem roboczym."""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.realpath(__file__))
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "src"))

from danaco_git_test.settings import Settings  # noqa: E402


class Repository(unittest.TestCase):
    """Klasa Repository jest bazą testów: tworzy tymczasowe repozytorium git i ustawienia z własnym katalogiem roboczym."""

    def setUp(self) -> None:
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = os.path.realpath(os.path.join(self.directory.name, "repository"))
        os.makedirs(self.root)
        subprocess.run(["git", "-C", self.root, "init", "-q"], check=True)
        self.settings = Settings(workdir=self.directory.name)

    def write(self, name: str, text: str, add: bool = True) -> str:
        """Zapisuje plik w repozytorium i dodaje go do indeksu."""
        path = os.path.join(self.root, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as stream:
            stream.write(text)
        if add:
            subprocess.run(["git", "-C", self.root, "add", "-A"], check=True)
        return path

    def read(self, name: str) -> str:
        """Czyta plik repozytorium."""
        with open(os.path.join(self.root, name), encoding="utf-8") as stream:
            return stream.read()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
