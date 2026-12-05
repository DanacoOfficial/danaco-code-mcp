# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/shell/tests/test_bash_limits.py
# Responsibility:   Bash.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Bash: limity zasobów polecenia pierwszego planu (max_mem_mb, max_cpu_s, nice) w podpowłoce; stan sesji bez zmian."""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
for entry in ("packages/core/src", "services/shell/src"):
    sys.path.insert(0, str(ROOT / entry))

from danaco_shell import session as shell_session  # noqa: E402
from danaco_shell import tools  # noqa: E402


class LimitPrefixTests(unittest.TestCase):
    def test_prefix_contains_requested_limits_only(self) -> None:
        self.assertEqual(shell_session.limit_prefix({}), "")
        prefix = shell_session.limit_prefix({"max_mem_mb": 64, "max_cpu_s": 2, "nice": 5})
        self.assertIn("ulimit -S -v 65536", prefix)
        self.assertIn("ulimit -S -t 2", prefix)
        self.assertIn("renice -n 5", prefix)


class ForegroundLimitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp = tempfile.mkdtemp(prefix="bash-limits-")
        cls.env = mock.patch.dict(os.environ, {"DANACO_CODE_MCP_SHELL_JOBS_DIR": os.path.join(cls.tmp, "jobs"),
                                               "DANACO_SESSION": cls.tmp, "CLAUDE_CODE_SESSION_ID": "bashlimits-0000",
                                               "DANACO_CODE_MCP_CORE_SCHEMA_LEVEL": "full"})
        cls.env.start()
        cls.messages: list[dict] = []
        tools.SERVER._emit = cls.messages.append
        cls.counter = 500

    @classmethod
    def tearDownClass(cls) -> None:
        for pool in tools._POOLS.values():
            pool.close_all()
        tools._POOLS.clear()
        tools._MANAGERS.clear()
        cls.env.stop()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def call(self, arguments: dict) -> tuple[bool, str]:
        type(self).counter += 1
        tools.SERVER.handle({"jsonrpc": "2.0", "id": self.counter, "method": "tools/call",
                             "params": {"name": "Bash", "arguments": arguments}}, sync=True)
        reply = [m for m in self.messages if m.get("id") == self.counter][-1]["result"]
        return bool(reply.get("isError")), "\n".join(b.get("text", "") for b in reply["content"] if b.get("type") == "text")

    def test_memory_limit_applies_and_session_survives(self) -> None:
        self.call({"command": "export KEEP=1"})
        failed, text = self.call({"command": f"{sys.executable} -c 'x = bytearray(400 * 1024 * 1024)'", "max_mem_mb": 200})
        self.assertTrue(failed, text)
        self.assertIn("MemoryError", text)
        failed, text = self.call({"command": "echo keep=$KEEP"})
        self.assertFalse(failed, text)
        self.assertIn("keep=1", text)

    def test_nice_applies_in_subshell_only(self) -> None:
        failed, text = self.call({"command": "nice", "nice": 7})
        self.assertFalse(failed, text)
        self.assertIn("7", text.splitlines()[-1])
        failed, text = self.call({"command": "nice"})
        self.assertIn("0", text.splitlines()[-1])

    def test_limited_command_does_not_change_session_state(self) -> None:
        self.call({"command": "cd /tmp"})
        self.call({"command": "cd / && export LIMITED=1", "max_cpu_s": 5})
        failed, text = self.call({"command": "pwd; echo limited=${LIMITED:-none}"})
        self.assertIn("/tmp", text)
        self.assertIn("limited=none", text)


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
