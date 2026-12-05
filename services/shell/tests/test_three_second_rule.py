# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/shell/tests/test_three_second_rule.py
# Responsibility:   Reguła trzech sekund (taksonomia nazw, sekcja „Program Danaco Shell”).
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Reguła trzech sekund (taksonomia nazw, sekcja „Program Danaco Shell”): pierwszy plan Bash i PowerShell najwyżej 3 s, przejście w tło bez przerywania, `timeout_s` jako limit
zadania w tle, zakaz poleceń czekających na pierwszym planie, `wait_s` w Jobs i Monitor najwyżej 3 s, opisy narzędzi."""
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

from danaco_shell import monitor, tools  # noqa: E402

SLOW = 'perl -e "select(undef,undef,undef,6)"'


class WaitingCommandPatternTests(unittest.TestCase):
    def blocked(self, command: str) -> bool:
        return tools.WAITING_COMMAND.search(command) is not None

    def test_waiting_commands_are_detected(self) -> None:
        for command in ("sleep 1", "echo a && sleep 2", "cd /tmp; wait", "sudo sleep 1", "( sleep 1 )", "x=$(sleep 1)",
                        "watch ls", "tail -f plik.log", "tail -n 5 -F plik.log", "tail --follow plik", "read -t 5 linia",
                        "usleep 100", "Start-Sleep -Seconds 2", "nohup sleep 3"):
            self.assertTrue(self.blocked(command), command)

    def test_ordinary_commands_are_allowed(self) -> None:
        for command in ("echo sleep", "grep -r wait src", "tail -n 20 plik.log", "read linia", "ls -la", "python3 -m pytest -q",
                        "git log --oneline", "printf 'wait\\n'", "sleeper --help"):
            self.assertFalse(self.blocked(command), command)

    def test_constants(self) -> None:
        self.assertEqual(tools.FOREGROUND_S, 3)
        self.assertEqual(tools.WAIT_MAX_S, 3)
        self.assertEqual(monitor.WAIT_MAX_S, 3)


class ThreeSecondRuleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp = tempfile.mkdtemp(prefix="three-second-")
        cls.env = mock.patch.dict(os.environ, {"DANACO_CODE_MCP_SHELL_JOBS_DIR": os.path.join(cls.tmp, "jobs"),
                                               "DANACO_SESSION": cls.tmp, "CLAUDE_CODE_SESSION_ID": "threesec-0000",
                                               "DANACO_CODE_MCP_SHELL_JOBS_WAIT_MAX_S": "120"})
        cls.env.start()
        cls.messages: list[dict] = []
        tools.SERVER._emit = cls.messages.append
        tools.register_resources()
        cls.counter = 500

    @classmethod
    def tearDownClass(cls) -> None:
        for job in tools.manager().running_background():
            tools.manager().stop(job, "KILL", 0)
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

    def job_id(self, text: str) -> str:
        for word in text.replace("\n", " ").split():
            if word.startswith("job-"):
                return word.rstrip(".,;:)")
        self.fail(f"brak identyfikatora zadania w: {text}")

    def test_short_command_finishes_on_foreground(self) -> None:
        failed, text, _ = self.call("Bash", {"command": "echo szybko"})
        self.assertFalse(failed, text)
        self.assertIn("szybko", text)
        self.assertNotIn("BG ", text)

    def test_long_command_goes_to_background_after_three_seconds(self) -> None:
        started = time.monotonic()
        failed, text, _ = self.call("Bash", {"command": SLOW, "timeout_s": 600})
        elapsed = time.monotonic() - started
        self.assertFalse(failed, text)
        self.assertLess(elapsed, 5.5)
        self.assertGreaterEqual(elapsed, 2.9)
        self.assertIn("BG job-", text)
        self.assertIn("po 3s", text)
        job = tools.manager().get(self.job_id(text))
        self.assertFalse(job.finished)  # przejście w tło nie przerywa polecenia

    def test_timeout_s_limits_background_job_of_session_shell(self) -> None:
        failed, text, _ = self.call("Bash", {"command": 'perl -e "select(undef,undef,undef,30)"', "timeout_s": 4,
                                             "shell": "limit"})
        self.assertFalse(failed, text)
        job = tools.manager().get(self.job_id(text))
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            tools.manager().refresh(job)
            if job.finished:
                break
            time.sleep(0.2)
        self.assertTrue(job.finished, "zadanie nie zostało zatrzymane po upływie timeout_s")

    def test_waiting_command_is_rejected_on_foreground(self) -> None:
        for command in ("sleep 1", "echo a; wait", "tail -f /dev/null"):
            started = time.monotonic()
            failed, text, _ = self.call("Bash", {"command": command})
            self.assertTrue(failed, command)
            self.assertIn("zakazane na pierwszym planie", text)
            self.assertLess(time.monotonic() - started, 1.0)

    def test_waiting_command_is_allowed_in_background(self) -> None:
        failed, text, _ = self.call("Bash", {"command": "sleep 1", "background": True})
        self.assertFalse(failed, text)
        self.assertIn("job-", text)

    def test_jobs_wait_is_capped_at_three_seconds(self) -> None:
        self.assertEqual(tools.wait_ceiling(), 3)  # zmienna 120 nie podnosi sufitu
        failed, text, _ = self.call("Bash", {"command": 'perl -e "select(undef,undef,undef,20)"', "background": True})
        job_id = self.job_id(text)
        started = time.monotonic()
        failed, text, _ = self.call("Jobs", {"action": "status", "job_id": job_id, "wait_s": 3})
        self.assertLess(time.monotonic() - started, 4.5, text)

    def test_monitor_rejects_wait_over_three_seconds(self) -> None:
        failed, text, _ = self.call("Monitor", {"wait_s": 10})
        self.assertTrue(failed, text)

    def test_descriptions_state_the_rule(self) -> None:
        listed = {tool["name"]: tool for tool in tools.SERVER.tools_list()}
        for name in ("Bash", "PowerShell"):
            description = listed[name]["description"]
            self.assertIn("3 s", description, name)
            self.assertNotIn("600 s", description, name)
            self.assertNotIn("120 s", description, name)
        self.assertEqual(listed["Jobs"]["inputSchema"]["properties"]["wait_s"]["maximum"], 3)
        self.assertEqual(listed["Monitor"]["inputSchema"]["properties"]["wait_s"]["maximum"], 3)


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
