# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/shell/tests/test_cancel.py
# Responsibility:   Anulowanie wywołań (notifications/cancelled).
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Anulowanie wywołań (notifications/cancelled): Bash i PowerShell zatrzymują proces i nie wysyłają odpowiedzi, Jobs i Monitor
przerywają oczekiwanie; ostrzeżenie o limicie JOBS_MAX przy przejściu w tło."""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
for entry in ("packages/core/src", "services/shell/src"):
    sys.path.insert(0, str(ROOT / entry))

from danaco_core import mcp_notify  # noqa: E402
from danaco_shell import tools  # noqa: E402


class CancelTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.mkdtemp(prefix="bash-cancel-")
        self.env = mock.patch.dict(os.environ, {"DANACO_CODE_MCP_SHELL_JOBS_DIR": os.path.join(self.tmp, "jobs"),
                                                "DANACO_SESSION": self.tmp, "CLAUDE_CODE_SESSION_ID": "bashcancel-0000",
                                                "DANACO_CODE_CLI_SESSION_ID": ""})
        self.env.start()
        self.messages: list[dict] = []
        tools.SERVER._emit = self.messages.append

    def tearDown(self) -> None:
        for pool in tools._POOLS.values():
            pool.close_all()
        tools._POOLS.clear()
        tools._MANAGERS.clear()
        self.env.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def start(self, request_id: int, name: str, arguments: dict) -> None:
        tools.SERVER.handle({"jsonrpc": "2.0", "id": request_id, "method": "tools/call", "params": {"name": name, "arguments": arguments}})

    def cancel(self, request_id: int) -> None:
        tools.SERVER.handle({"jsonrpc": "2.0", "method": "notifications/cancelled", "params": {"requestId": request_id}})

    def replies(self, request_id: int) -> list[dict]:
        return [m for m in self.messages if m.get("id") == request_id]

    def wait_until(self, predicate, timeout: float = 15.0) -> bool:
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if predicate():
                return True
            time.sleep(0.05)
        return False

    def job_dirs(self) -> list[Path]:
        return sorted(Path(self.tmp, "jobs").rglob("job-*"))

    def test_cancelled_bash_is_stopped_and_gets_no_response(self) -> None:
        marker = Path(self.tmp, "marker")
        self.start(41, "Bash", {"command": f"perl -e 'select(undef,undef,undef,20)'; touch {marker}"})
        self.assertTrue(self.wait_until(lambda: any((d / "pgid").exists() for d in self.job_dirs())))
        self.cancel(41)
        self.assertTrue(self.wait_until(lambda: any((d / "result.json").exists() for d in self.job_dirs())))
        time.sleep(0.5)
        self.assertEqual(self.replies(41), [])
        self.assertFalse(marker.exists())
        self.assertFalse(mcp_notify.response_suppressed(41))  # Rejestr jest czyszczony po zakończeniu wywołania.

    def test_session_survives_cancel(self) -> None:
        tools.SERVER.handle({"jsonrpc": "2.0", "id": 50, "method": "tools/call",
                             "params": {"name": "Bash", "arguments": {"command": "export KEEP=1"}}}, sync=True)
        self.start(51, "Bash", {"command": "perl -e 'select(undef,undef,undef,20)'"})
        self.assertTrue(self.wait_until(lambda: len(self.job_dirs()) >= 2 and (self.job_dirs()[-1] / "pgid").exists()))
        self.cancel(51)
        self.assertTrue(self.wait_until(lambda: (self.job_dirs()[-1] / "result.json").exists()))
        tools.SERVER.handle({"jsonrpc": "2.0", "id": 52, "method": "tools/call",
                             "params": {"name": "Bash", "arguments": {"command": "echo keep=$KEEP"}}}, sync=True)
        text = "".join(b.get("text", "") for b in self.replies(52)[0]["result"]["content"])
        self.assertIn("keep=1", text)

    def test_cancel_interrupts_jobs_wait(self) -> None:
        tools.SERVER.handle({"jsonrpc": "2.0", "id": 60, "method": "tools/call",
                             "params": {"name": "Bash", "arguments": {"command": "perl -e 'select(undef,undef,undef,20)'", "background": True}}}, sync=True)
        started = time.monotonic()
        self.start(61, "Jobs", {"action": "status", "wait_s": 3})  # Reguła trzech sekund ogranicza wait_s do 3 s.
        time.sleep(0.5)
        self.cancel(61)
        self.assertTrue(self.wait_until(lambda: not [t for t in tools.core.TOOL_THREADS if t.is_alive()], 10))
        self.assertLess(time.monotonic() - started, 2.9)  # Anulowanie przerwało oczekiwanie przed upływem 3 s.
        self.assertEqual(self.replies(61), [])

    def test_unknown_request_cancel_is_ignored(self) -> None:
        self.assertFalse(mcp_notify.cancel(999999))

    def test_handoff_over_limit_warns(self) -> None:
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_SHELL_JOBS_MAX": "1"}):
            tools.SERVER.handle({"jsonrpc": "2.0", "id": 70, "method": "tools/call",
                                 "params": {"name": "Bash", "arguments": {"command": "perl -e 'select(undef,undef,undef,20)'", "background": True}}}, sync=True)
            tools.SERVER.handle({"jsonrpc": "2.0", "id": 71, "method": "tools/call",
                                 "params": {"name": "Bash", "arguments": {"command": "perl -e 'select(undef,undef,undef,20)'"}}}, sync=True)
        text = "".join(b.get("text", "") for b in self.replies(71)[0]["result"]["content"])
        self.assertIn("BG job-", text)
        self.assertIn("przy limicie 1", text)


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
