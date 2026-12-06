# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/vm/tests/test_vm_run_abort.py
# Responsibility:   Checks that run_vm stops the danaco-vm command when the abort condition reports a reason.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Narzędzia Vm: warunek `abort` funkcji `run_vm` przerywa polecenie `danaco-vm` (całą grupę procesów) i zwraca kod `ABORTED`."""
import os
import stat
import tempfile
import time
import unittest
from unittest import mock

from danaco_vm import pools

FAKE_CLIENT = """#!/bin/bash
# Próbny klient zapisuje plik co 0,1 s, aż zostanie zatrzymany.
target="${@: -1}"
echo start
while true; do head -c 100 /dev/zero >> "$target/wynik.bin"; sleep 0.1; done
"""


class RunAbortTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        bin_dir = os.path.join(self.tmp.name, "bin")
        os.mkdir(bin_dir)
        client = os.path.join(bin_dir, "danaco-vm")
        with open(client, "w", encoding="utf-8") as stream:
            stream.write(FAKE_CLIENT)
        os.chmod(client, stat.S_IRWXU)
        self.target = os.path.join(self.tmp.name, "out")
        os.mkdir(self.target)
        self.env = mock.patch.dict(os.environ, {"PATH": bin_dir + os.pathsep + os.environ.get("PATH", "")})
        self.env.start()

    def tearDown(self) -> None:
        self.env.stop()
        self.tmp.cleanup()

    def size(self) -> int:
        path = os.path.join(self.target, "wynik.bin")
        return os.path.getsize(path) if os.path.exists(path) else 0

    def test_abort_reason_stops_the_command_and_is_reported(self) -> None:
        began = time.monotonic()
        code, out = pools.run_vm("linux", {"job": "test"}, ["pobierz", "out", "--do", self.target], 60,
                                 abort=lambda: "limit przekroczony" if self.size() > 500 else "")
        self.assertEqual(code, pools.ABORTED)
        self.assertTrue(out.rstrip().endswith("limit przekroczony"), out)
        self.assertIn("start", out)
        self.assertLess(time.monotonic() - began, 20)
        stopped_at = self.size()
        time.sleep(0.5)
        self.assertEqual(self.size(), stopped_at)

    def test_timeout_is_reported_with_code_124(self) -> None:
        code, out = pools.run_vm("linux", {"job": "test"}, ["pobierz", "out", "--do", self.target], 1, abort=lambda: "")
        self.assertEqual(code, 124)
        self.assertIn("Przekroczono limit czasu klienta (1 s).", out)


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
