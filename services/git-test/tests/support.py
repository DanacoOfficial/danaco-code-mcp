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
"""Pomoce testów biblioteki: tymczasowe repozytorium git, ustawienia z własnym katalogiem roboczym i tymczasowy katalog dzienników przebiegów."""
from __future__ import annotations

import atexit
import base64
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.realpath(__file__))
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "src"))

from danaco_git_test.cache import remove_tree  # noqa: E402
from danaco_git_test.settings import Settings  # noqa: E402

# Dzienniki przebiegów testów trafiają do katalogu tymczasowego procesu testów, a nie do katalogu stanu konta; katalog znika po zakończeniu procesów.
if not os.environ.get("DANACO_CODE_MCP_GIT_TEST_RUNS_DIR"):
    RUNS_DIRECTORY = tempfile.mkdtemp(prefix="git-test-runs-")
    os.environ["DANACO_CODE_MCP_GIT_TEST_RUNS_DIR"] = RUNS_DIRECTORY
    atexit.register(shutil.rmtree, RUNS_DIRECTORY, True)
# Trwała pamięć podręczna kompilacji testów leży w katalogu tymczasowym procesu testów, a nie w katalogu projektu ani w $XDG_CACHE_HOME.
if not os.environ.get("DANACO_CODE_MCP_GIT_TEST_CACHE_DIR"):
    CACHE_DIRECTORY = tempfile.mkdtemp(prefix="git-test-cache-")
    os.environ["DANACO_CODE_MCP_GIT_TEST_CACHE_DIR"] = CACHE_DIRECTORY
    atexit.register(remove_tree, CACHE_DIRECTORY)


def programs_run_result(code: int = 0, stdout: str = "", stderr: str = "", files: dict[str, bytes] | None = None, truncated: bool = False) -> dict:
    """Funkcja zwraca odpowiedź narzędzia ProgramsRun w tej postaci, w jakiej buduje ją serwer: tekst z sekcjami stdout i stderr oraz obiekt `structuredContent`; pliki wynikowe jako wiersze stdout."""
    marks = "".join(f"\n@@danaco-file {base64.b64encode(path.encode()).decode()} {base64.b64encode(content).decode()}" for path, content in (files or {}).items())
    parts = [f"Zadanie 20261208-120000-abcdef na host-programow (lokalnie): kod wyjścia {code}, czas 0.1 s."]
    parts += [f"--- {label} ---\n{text}" for label, text in (("stdout", stdout + marks), ("stderr", stderr)) if text.strip()]
    parts.append("Wyniki: 0 plików, 0.0 MB w /tmp/wyniki")
    text = "\n\n".join(parts)
    data = {"type": "success" if code == 0 else "error", "message": text, "exitCode": code, "durationMs": 100, "truncated": truncated, "files": []}
    return {"content": [{"type": "text", "text": text}], "structuredContent": data, "isError": code != 0}


def write_tool(folder: str, name: str, output: str, code: int) -> str:
    """Funkcja zapisuje w katalogu skrypt programu zastępczego, który dopisuje argumenty do dziennika, wypisuje zapisany wynik i kończy się zapisanym kodem; zwraca ścieżkę dziennika."""
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, f"{name}.out"), "w", encoding="utf-8") as stream:
        stream.write(output)
    script = os.path.join(folder, name)
    with open(script, "w", encoding="utf-8") as stream:
        stream.write(f'#!/bin/sh\necho "$@" >> "$(dirname "$0")/{name}.log"\ncat "$(dirname "$0")/{name}.out"\nexit {code}\n')
    os.chmod(script, os.stat(script).st_mode | 0o100)
    return os.path.join(folder, f"{name}.log")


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
