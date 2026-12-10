# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/tests/test_machine_warm.py
# Responsibility:   Tests of the warm memory command against a substitute client of the machine broker.
# Dependencies:     services/git-test/src/danaco_git_test/machine_warm.py, services/git-test/src/danaco_git_test/machines.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy polecenia warm: żądanie brokera dla każdej platformy planu (strefa, projekt, commit i katalog źródłowy), kod wyjścia 1 po błędzie jednej strefy bez
przerwania pozostałych, odrzucenie nieznanej rewizji i nieznanej platformy."""
from __future__ import annotations

import contextlib
import io
import os
import subprocess
import sys
import unittest

sys.dont_write_bytecode = True
import support  # noqa: E402
from danaco_git_test import machine_warm, machines  # noqa: E402


class SubstituteClient:
    """Klasa SubstituteClient zapisuje żądania i odpowiada wynikiem albo błędem brokera dla wskazanych stref."""

    requests: list[dict] = []
    failing: set[str] = set()

    def __init__(self, path: str, task: str, timeout: float) -> None:
        """Zapamiętuje argumenty klienta; gniazdo nie jest otwierane."""
        self.task = task

    def request(self, header: dict) -> str:
        """Zapisuje żądanie; strefa z wykazu `failing` kończy się BrokerError."""
        SubstituteClient.requests.append(header)
        if header["strefa"] in SubstituteClient.failing:
            raise machines.BrokerError("strefa zajęta")
        return f"warstwa {header['project']}/{header['commit'][:7]}"


class MachineWarm(support.Repository):
    def setUp(self) -> None:
        super().setUp()
        SubstituteClient.requests, SubstituteClient.failing = [], set()
        self.write("a.py", "x = 1\n")
        subprocess.run(["git", "-C", self.root, "-c", "user.name=t", "-c", "user.email=t@localhost", "-c", "commit.gpgsign=false", "commit", "-q", "-m", "first"], check=True)

    def commit(self) -> str:
        """Zwraca skrót commita HEAD repozytorium próbnego."""
        return machine_warm.commit_of(self.root, "HEAD")

    def test_every_platform_of_the_plan_gets_one_warm_request(self) -> None:
        outcome = machine_warm.warm_machines(self.root, self.commit(), {"platforms": ["linux", "windows-x64"]}, SubstituteClient)
        self.assertEqual([name for name, _ in outcome], ["linux", "windows-x64"])
        self.assertEqual([item["strefa"] for item in SubstituteClient.requests], ["linux", "windows"])
        first = SubstituteClient.requests[0]
        self.assertEqual((first["op"], first["dzialanie"], first["commit"], first["source"]), ("test-kit", "warm", self.commit(), os.path.realpath(self.root)))

    def test_failure_of_one_zone_does_not_stop_the_others(self) -> None:
        SubstituteClient.failing = {"linux"}
        outcome = machine_warm.warm_machines(self.root, self.commit(), {"platforms": ["linux", "windows-x64"]}, SubstituteClient)
        self.assertTrue(outcome[0][1].startswith("błąd:"))
        self.assertFalse(outcome[1][1].startswith("błąd:"))

    def test_unknown_revision_and_platform_are_rejected(self) -> None:
        with self.assertRaises(machine_warm.engine.GitTestError):
            machine_warm.commit_of(self.root, "no-such-revision")
        with self.assertRaises(ValueError):
            machine_warm.warm_machines(self.root, self.commit(), {"platforms": ["beos"]}, SubstituteClient)

    def test_main_returns_one_after_a_failed_zone_and_zero_otherwise(self) -> None:
        with mock_client(), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(machine_warm.main(["--path", self.root]), 0)
        self.assertIn("linux: warstwa", out.getvalue())
        SubstituteClient.failing = {"linux"}
        with mock_client(), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(machine_warm.main(["--path", self.root]), 1)


def mock_client():
    """Zwraca menedżer kontekstu podmieniający klienta brokera w module warm."""
    from unittest import mock
    return mock.patch.object(machines, "BrokerClient", SubstituteClient)


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
