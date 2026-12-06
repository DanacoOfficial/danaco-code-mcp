# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           tests/integration/test_gate_exit_codes.py
# Responsibility:   Checks that tools/gate.sh judges every stage by the exit code of the program and not by the text of the report.
# Dependencies:     tools/gate.sh
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Test bramki: etap, którego program kończy się kodem różnym od zera, oblewa bramkę także wtedy, gdy ostatni wiersz raportu wygląda na sukces."""
from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GATE = ROOT / "tools" / "gate.sh"
PASSING_TEST = "def test_passes():\n    assert True\n"
# Plik conftest zmienia kod wyjścia sesji po zakończeniu testów: raport kończy się wierszem „1 passed”, a kod wyjścia pytest wynosi 3.
WRONG_EXIT = "def pytest_sessionfinish(session, exitstatus):\n    session.exitstatus = 3\n"


def run_gate(target: Path) -> subprocess.CompletedProcess:
    """Funkcja uruchamia bramkę dla jednego celu i zwraca wynik procesu."""
    return subprocess.run(["bash", str(GATE), str(target)], cwd=ROOT, capture_output=True, text=True, timeout=600, check=False)


class GateExitCodeTests(unittest.TestCase):
    def test_nonzero_pytest_exit_fails_the_gate_despite_a_passing_summary(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory)
            (target / "test_sample.py").write_text(PASSING_TEST, encoding="utf-8")
            (target / "conftest.py").write_text(WRONG_EXIT, encoding="utf-8")
            done = run_gate(target)
        self.assertNotEqual(done.returncode, 0, done.stdout)
        self.assertIn("NIEPOWODZENIE (kod pytest 3)", done.stdout)
        self.assertIn("passed", done.stdout)

    def test_passing_target_keeps_the_gate_green(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory)
            (target / "test_sample.py").write_text(PASSING_TEST, encoding="utf-8")
            done = run_gate(target)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertNotIn("NIEPOWODZENIE", done.stdout)


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
