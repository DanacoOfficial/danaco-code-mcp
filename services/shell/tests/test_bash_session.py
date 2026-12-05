# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/shell/tests/test_bash_session.py
# Responsibility:   Bash.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Bash: trwała sesja (cwd, zmienne, funkcje, aliasy), exit i odtworzenie z migawki, przejście w tło po timeout, tło ze stanem sesji,
wykonanie jednorazowe (cwd), powłoki nazwane, Jobs shells, Monitor, PowerShell i zdarzenia podglądu."""
from __future__ import annotations

import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
for entry in ("packages/core/src", "services/shell/src"):
    sys.path.insert(0, str(ROOT / entry))

from danaco_shell import tools  # noqa: E402


class BashSessionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp = tempfile.mkdtemp(prefix="bash-session-")
        cls.env = mock.patch.dict(os.environ, {"DANACO_CODE_MCP_SHELL_JOBS_DIR": os.path.join(cls.tmp, "jobs"),
                                               "DANACO_SESSION": cls.tmp, "CLAUDE_CODE_SESSION_ID": "bashtest-0000"})
        cls.env.start()
        cls.messages: list[dict] = []
        tools.SERVER._emit = cls.messages.append
        tools.register_resources()
        cls.counter = 100

    @classmethod
    def tearDownClass(cls) -> None:
        for pool in tools._POOLS.values():
            pool.close_all()
        tools._POOLS.clear()
        tools._MANAGERS.clear()
        cls.env.stop()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def call(self, name: str, arguments: dict) -> tuple[bool, str, dict]:
        type(self).counter += 1
        request_id = self.counter
        tools.SERVER.handle({"jsonrpc": "2.0", "id": request_id, "method": "tools/call",
                             "params": {"name": name, "arguments": arguments}}, sync=True)
        reply = [m for m in self.messages if m.get("id") == request_id][-1]
        result = reply.get("result") or {}
        text = "\n".join(block.get("text", "") for block in result.get("content", []) if block.get("type") == "text")
        return bool(result.get("isError")), text, result.get("structuredContent") or {}

    def test_01_state_persists(self) -> None:
        failed, _, _ = self.call("Bash", {"command": "cd /tmp && export FOO=bar && x=42 && myf(){ echo fn:$1; } && "
                                                     "shopt -s expand_aliases && alias say='echo alias'"})
        self.assertFalse(failed)
        failed, text, data = self.call("Bash", {"command": "pwd; echo $FOO $x; myf ok; say hi"})
        self.assertFalse(failed, text)
        self.assertIn("/tmp", text)
        self.assertIn("bar 42", text)
        self.assertIn("fn:ok", text)
        self.assertIn("alias hi", text)

    def test_02_exit_restores_from_snapshot(self) -> None:
        failed, text, data = self.call("Bash", {"command": "echo out; echo err >&2; exit 3"})
        self.assertTrue(failed)
        self.assertIn("EXIT 3", text)
        failed, text, _ = self.call("Bash", {"command": "pwd; echo $FOO $x; myf back"})
        self.assertFalse(failed, text)
        self.assertIn("bar 42", text)
        self.assertIn("fn:back", text)
        self.assertIn("odtworzona z migawki", text)

    def test_03_timeout_moves_to_background(self) -> None:
        # Reguła trzech sekund: polecenie dłuższe niż 3 s przechodzi w tło bez przerywania (bez pola timeout_s).
        failed, text, data = self.call("Bash", {"command": "perl -e 'select(undef,undef,undef,4)'; echo slow-done"})
        self.assertFalse(failed, text)
        self.assertIn("BG job-", text)
        self.assertIn("po 3s", text)
        job_id = re.search(r"BG (job-\d+)", text).group(1)
        for _ in range(6):  # Wartość wait_s w Jobs jest ucinana do 3 s, więc czeka pętla wywołań.
            failed, text, _ = self.call("Jobs", {"action": "status", "job_id": job_id, "wait_s": 3})
            if not text.startswith("RUN"):
                break
        self.assertIn("DONE", text)
        failed, text, _ = self.call("Jobs", {"action": "output", "job_id": job_id})
        self.assertIn("slow-done", text)
        failed, text, _ = self.call("Bash", {"command": "echo still $FOO"})
        self.assertIn("still bar", text)

    def test_04_background_inherits_state(self) -> None:
        failed, text, data = self.call("Bash", {"command": "echo bg $FOO; myf bgfn; pwd", "run_in_background": True})
        self.assertFalse(failed, text)
        job_id = re.search(r"JOB (job-\d+)", text).group(1)
        failed, text, _ = self.call("Monitor", {"job_id": job_id, "wait_s": 3, "until": "exit"})
        self.assertIn("bg bar", text)
        self.assertIn("fn:bgfn", text)
        self.assertIn("DONE", text)

    def test_05_one_off_cwd_keeps_session(self) -> None:
        failed, text, _ = self.call("Bash", {"command": "pwd; cd /", "cwd": "/usr"})
        self.assertIn("/usr", text)
        failed, text, _ = self.call("Bash", {"command": "pwd"})
        self.assertIn("/tmp", text)

    def test_06_named_shells_and_restart(self) -> None:
        self.call("Bash", {"command": "export ONLY_B=1; cd /var", "shell": "second"})
        failed, text, _ = self.call("Bash", {"command": "echo ${ONLY_B:-none}; pwd"})
        self.assertIn("none", text)
        failed, text, _ = self.call("Bash", {"command": "echo ${ONLY_B:-none}; pwd", "shell": "second"})
        self.assertIn("1", text)
        self.assertIn("/var", text)
        failed, text, _ = self.call("Jobs", {"action": "shells"})
        self.assertIn("second", text)
        failed, text, _ = self.call("Bash", {"command": "echo ${ONLY_B:-none}", "shell": "second", "restart": True})
        self.assertIn("none", text)

    def test_07_timeout_in_milliseconds(self) -> None:
        failed, text, _ = self.call("Bash", {"command": "echo fast", "timeout": 5000})
        self.assertFalse(failed, text)
        self.assertIn("fast", text)

    def test_08_preview_process_events(self) -> None:
        events = Path(self.tmp, "preview", "process.json")
        self.assertTrue(events.is_file())
        items = json.loads(events.read_text(encoding="utf-8"))
        self.assertTrue(any(item["tool"] == "Bash" and item["state"] in ("ok", "error") for item in items))

    @unittest.skipUnless(tools.powershell_binary(), "brak pwsh na hoście")
    def test_09_powershell(self) -> None:
        failed, text, _ = self.call("PowerShell", {"command": "Write-Output (2+3)", "timeout_s": 60})
        self.assertFalse(failed, text)
        self.assertIn("5", text)


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
