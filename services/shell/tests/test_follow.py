# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/shell/tests/test_follow.py
# Responsibility:   Czekanie wywołania na koniec zadania (DANACO_CODE_MCP_SHELL_FOLLOW=1, wartość domyślna serwera).
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Czekanie wywołania na koniec zadania (DANACO_CODE_MCP_SHELL_FOLLOW=1, wartość domyślna serwera): polecenie dłuższe niż 3 s
i polecenie z background=true kończą wywołanie dopiero z wynikiem końcowym, a powłoka sesji jest zwolniona po 3 s."""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
for entry in ("packages/core/src", "services/shell/src"):
    sys.path.insert(0, str(ROOT / entry))

from danaco_shell import tools  # noqa: E402

SLOW = 'perl -e "select(undef,undef,undef,5)"; echo zakonczone'


class FollowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp = tempfile.mkdtemp(prefix="follow-")
        cls.env = mock.patch.dict(os.environ, {"DANACO_CODE_MCP_SHELL_JOBS_DIR": os.path.join(cls.tmp, "jobs"),
                                               "DANACO_SESSION": cls.tmp, "CLAUDE_CODE_SESSION_ID": "follow-0000",
                                               "DANACO_CODE_MCP_SHELL_FOLLOW": "1"})
        cls.env.start()
        cls.messages: list[dict] = []
        tools.SERVER._emit = cls.messages.append
        tools.register_resources()
        cls.counter = 900
        cls.lock = threading.Lock()

    @classmethod
    def tearDownClass(cls) -> None:
        for pool in tools._POOLS.values():
            pool.close_all()
        tools._POOLS.clear()
        tools._MANAGERS.clear()
        cls.env.stop()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def call(self, name: str, arguments: dict) -> tuple[bool, str]:
        with self.lock:
            type(self).counter += 1
            request_id = self.counter
        tools.SERVER.handle({"jsonrpc": "2.0", "id": request_id, "method": "tools/call",
                             "params": {"name": name, "arguments": arguments}}, sync=True)
        reply = [m for m in list(self.messages) if m.get("id") == request_id][-1]
        result = reply.get("result") or {}
        return bool(result.get("isError")), "\n".join(b.get("text", "") for b in result.get("content", []) if b.get("type") == "text")

    def test_long_command_returns_final_result(self) -> None:
        started = time.monotonic()
        failed, text = self.call("Bash", {"command": SLOW})
        self.assertGreaterEqual(time.monotonic() - started, 4.5)
        self.assertFalse(failed, text)
        self.assertIn("zakonczone", text)
        self.assertIn("działało w tle", text)
        self.assertNotIn("BG job-", text)

    def test_session_shell_is_free_after_three_seconds(self) -> None:
        outcome: list = []
        thread = threading.Thread(target=lambda: outcome.append(self.call("Bash", {"command": SLOW, "shell": "wolna"})))
        thread.start()
        time.sleep(3.6)
        started = time.monotonic()
        failed, text = self.call("Bash", {"command": "echo druga", "shell": "wolna"})
        self.assertLess(time.monotonic() - started, 2.0)
        self.assertFalse(failed, text)
        self.assertIn("druga", text)
        thread.join(15)
        self.assertIn("zakonczone", outcome[0][1])

    def test_background_true_returns_final_result(self) -> None:
        failed, text = self.call("Bash", {"command": 'perl -e "select(undef,undef,undef,1)"; echo z-tla', "background": True})
        self.assertFalse(failed, text)
        self.assertIn("z-tla", text)


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
