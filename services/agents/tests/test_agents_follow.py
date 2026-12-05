# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/agents/tests/test_agents_follow.py
# Responsibility:   AgentStart otwarty do końca tury agenta.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""AgentStart otwarty do końca tury agenta: wynik końcowy w odpowiedzi, przełącznik DANACO_CODE_MCP_AGENTS_FOLLOW, anulowanie
zatrzymuje agenta."""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
for entry in ("packages/core/src", "services/agents/src"):
    sys.path.insert(0, str(ROOT / entry))

from danaco_agents import program  # noqa: E402


class FollowedStartTests(unittest.TestCase):
    def setUp(self) -> None:
        self.states = iter(["working", "working", "finished"])
        self.stopped: list[dict] = []
        self.start = lambda arg: "podagent: #7 | stan: pracuje"
        self.result = lambda arg: (f"wynik tury, stan {arg['number']}", {"state": next(self.states)})
        self.stop = lambda arg: self.stopped.append(arg) or "zatrzymany"

    def test_waits_until_the_turn_ends(self) -> None:
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_AGENTS_FOLLOW": "1"}):
            text = program.followed_start(self.start, self.result, self.stop)({"task": "x" * 30})
        self.assertIn("podagent: #7", text)
        self.assertIn("--- wynik agenta #7 ---", text)

    def test_switch_off_returns_the_start_result(self) -> None:
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_AGENTS_FOLLOW": "0"}):
            self.assertEqual(program.followed_start(self.start, self.result, self.stop)({}), "podagent: #7 | stan: pracuje")

    def test_cancel_stops_the_agent(self) -> None:
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_AGENTS_FOLLOW": "1"}), \
                mock.patch.object(program.mcp_notify, "cancelled", return_value=True):
            text = program.followed_start(self.start, self.result, self.stop)({})
        self.assertEqual(self.stopped, [{"number": 7}])
        self.assertIn("zatrzymany", text)


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
