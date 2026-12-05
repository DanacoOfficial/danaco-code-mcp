# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/cron/tests/test_cron_tools.py
# Responsibility:   Testy narzędzi CronCreate, CronList, CronDelete przez serwer programu oraz deklaracji programu.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy narzędzi CronCreate, CronList, CronDelete przez serwer programu oraz deklaracji programu."""
from __future__ import annotations

import json
import os
import unittest
from unittest import mock

import cron_helpers as helpers
from danaco_core import naming
from danaco_cron import program, scheduler, store, tools


class ProgramTests(unittest.TestCase):
    def test_declaration(self) -> None:
        info = program.program()
        self.assertEqual((info.key, info.title), ("cron", "Danaco Cron"))
        self.assertEqual(info.tool_names(), ["CronCreate", "CronList", "CronDelete"])
        self.assertEqual(naming.check({"cron": info.tool_names()}), [])

    def test_descriptions_follow_style(self) -> None:
        for spec in program.program().server._tools().values():
            self.assertIn("# Instrukcje", spec.description)
            self.assertIn("NIE należy używać", spec.description)
            self.assertIn("Przykład:", spec.description)

    def test_command_text_outputs_are_masked(self) -> None:
        specs = program.program().server._tools()
        self.assertTrue(specs["CronCreate"].mask_output)
        self.assertTrue(specs["CronList"].mask_output)

    def test_instructions(self) -> None:
        self.assertIn("CronCreate", tools.instructions())

    def test_setup_starts_scheduler(self) -> None:
        with mock.patch.object(scheduler, "start") as start, mock.patch.object(store, "directory"):
            tools.register_state()
        start.assert_called_once()


class ToolCallTests(helpers.SessionCase):
    def test_create_list_delete_roundtrip(self) -> None:
        created = self.call("CronCreate", schedule="every 10m", message="sprawdź kompilację", max_runs=3, name="build")
        self.assertFalse(created.get("isError"))
        self.assertIn("cron-1", self.text(created))
        listed = self.call("CronList", format="json")
        data = json.loads(self.text(listed).split("\n", 1)[1])
        self.assertEqual(data["count"], 1)
        self.assertEqual(data["jobs"][0]["max_runs"], 3)
        deleted = self.call("CronDelete", id="cron-1")
        self.assertIn("cron-1", self.text(deleted))
        self.assertIn("Brak zadań", self.text(self.call("CronList")))

    def test_preview_task_events(self) -> None:
        self.call("CronCreate", schedule="0 8 * * mon", command="true", confirm_command=True)
        self.call("CronDelete", id="cron-1")
        events = self.events("task")
        self.assertEqual([(e["tool"], e["state"]) for e in events], [("CronCreate", "ok"), ("CronDelete", "stopped")])
        self.assertEqual(events[0]["target"], "cron-1")

    def test_errors(self) -> None:
        for name, arguments, code in (("CronCreate", {"schedule": "bad", "message": "x"}, "invalid_argument"),
                                      ("CronCreate", {"schedule": "every 1m"}, "invalid_argument"),
                                      ("CronDelete", {"id": "cron-77"}, "not_found"),
                                      ("CronList", {"state": "unknown"}, "invalid_argument")):
            with self.subTest(name=name, arguments=arguments):
                result = self.call(name, **arguments)
                self.assertTrue(result["isError"])
                self.assertIn(code, json.dumps(result, ensure_ascii=False))

    def test_limit_error(self) -> None:
        with mock.patch.dict(os.environ, {store.MAX_JOBS_VARIABLE: "1"}):
            self.call("CronCreate", schedule="every 1m", message="a")
            result = self.call("CronCreate", schedule="every 1m", message="b")
        self.assertTrue(result["isError"])
        self.assertIn("limit", json.dumps(result))

    def test_cwd_denied(self) -> None:
        with mock.patch("danaco_core.mcp_guard.check_path", side_effect=tools.jobs.mcp_guard.PolicyDenied()):
            result = self.call("CronCreate", schedule="every 1m", command="ls", cwd="/x", confirm_command=True)
        self.assertTrue(result["isError"])
        self.assertIn("protected_path", json.dumps(result))

    def test_tools_list_schema(self) -> None:
        names = [tool["name"] for tool in self.server.tools_list()]
        self.assertEqual(names, ["CronCreate", "CronList", "CronDelete"])


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
