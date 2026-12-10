# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           shell.tests.test_nurt
# Responsibility:   Tests of the Nurt tool: request envelope, durations, concurrent calls and cancellation on a real nurt serve process.
# Dependencies:     unittest, threading, tempfile; test_shell_mcp, danaco_core.mcp_core, danaco_shell.nurt, danaco_shell.tools; the nurt program.
# Author:           Danaco Official
# Version:          see the release version of danaco-code-mcp
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy narzędzia Nurt: koperta żądania i czas bez programu nurt oraz wywołania przez `Server.handle` na prawdziwym procesie `nurt serve`.

Testy z procesem są pomijane, gdy na hoście nie ma programu nurt. Katalog `HOME` procesu leży w katalogu tymczasowym testu, a konfiguracja
konta testu nadaje dziennikowi własną nazwę katalogu (`journal.dir_name`), więc stan i dziennik Nurt są osobne dla każdego testu i nie
mieszają się z dziennikiem konta. Katalogi dziennika wskazane w `volumes.json` testu są usuwane po teście.
"""
from __future__ import annotations

import json
import os
import secrets
import shutil
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))

import test_shell_mcp as base  # noqa: E402
from danaco_core import mcp_core as core  # noqa: E402
from danaco_shell import nurt as shell_nurt  # noqa: E402
from danaco_shell import nurt_process  # noqa: E402
from danaco_shell import tools as shell  # noqa: E402


class RequestTests(unittest.TestCase):
    def test_program_goes_to_the_top_level_and_options_to_options(self):
        request = shell_nurt.build_request({"program": 'list "/srv"', "limit": 5, "preview": True, "verbosity": "quiet"}, "sesja-1")
        self.assertEqual(request, {"nurt": "1.0", "program": 'list "/srv"',
                                   "options": {"preview": True, "limit": 5, "session": "sesja-1"}})

    def test_verbosity_of_the_call_reaches_nurt_in_its_own_levels(self):
        quiet = shell_nurt.build_request({"program": 'list "/srv"'}, "", "quiet")
        detailed = shell_nurt.build_request({"program": 'list "/srv"'}, "", "verbose")
        normal = shell_nurt.build_request({"program": 'list "/srv"'}, "", "normal")
        self.assertEqual(quiet["options"], {"verbosity": "quiet"})
        self.assertEqual(detailed["options"], {"verbosity": "detailed"})
        self.assertNotIn("options", normal)

    def test_approval_is_passed_also_when_it_is_withheld(self):
        granted = shell_nurt.build_request({"program": 'remove "/var/app/a"', "approve": True}, "")
        withheld = shell_nurt.build_request({"program": 'remove "/var/app/a"', "approve": False}, "")
        self.assertEqual(granted["options"], {"approve": True})
        self.assertEqual(withheld["options"], {"approve": False})

    def test_exactly_one_input_is_required(self):
        for arguments in ({}, {"program": "undo", "accept": "c1"}, {"program": ""}):
            with self.assertRaises(core.ToolError) as raised:
                shell_nurt.build_request(arguments, "")
            self.assertEqual(raised.exception.code, "invalid_argument")

    def test_options_follow_the_names_of_the_definition_and_skip_the_host_fields(self):
        names = ("preview", "format", "fields", "privilege", "as_user", "session", "save_to")
        arguments = {"program": 'list "/srv"', "format": "json", "fields": ["path"], "privilege": "elevated", "as_user": "www",
                     "session": "obca", "save_to": "/var/app/wynik.txt", "unknown": 1}
        request = shell_nurt.build_request(arguments, "sesja-1", "normal", names)
        self.assertEqual(request["options"], {"format": "json", "fields": ["path"], "privilege": "elevated", "as_user": "www",
                                              "session": "sesja-1"})

    def test_syntax_tree_is_passed_as_an_object(self):
        tree = {"nurt": "1.0", "program": {"statements": []}}
        self.assertEqual(shell_nurt.build_request({"ast": tree}, "")["ast"], tree)
        with self.assertRaises(core.ToolError):
            shell_nurt.build_request({"ast": "list"}, "")

    def test_definition_without_the_program_falls_back_to_the_short_description(self):
        with mock.patch.object(shell_nurt, "nurt_binary", return_value=""):
            spec = shell_nurt.tool_spec()
            self.assertEqual(shell_nurt.option_names(), shell_nurt.OPTIONS)
        self.assertEqual(spec.description, shell_nurt.NURT_TEXT)
        self.assertEqual(spec.properties, shell_nurt.NURT_PROPERTIES)

    def test_definition_with_a_failing_schema_command_falls_back(self):
        shell_nurt._DEFINITION = None
        with mock.patch.object(shell_nurt.subprocess, "run", side_effect=OSError("brak")), \
                mock.patch.object(shell_nurt, "nurt_binary", return_value=sys.executable):
            self.assertIsNone(shell_nurt.nurt_definition())
        shell_nurt._DEFINITION = None

    def test_durations_follow_the_notation_of_nurt(self):
        self.assertEqual(shell_nurt.duration_s("90s"), 90)
        self.assertEqual(shell_nurt.duration_s("1h30m"), 5400)
        self.assertEqual(shell_nurt.duration_s("250ms"), 0.25)
        self.assertEqual(shell_nurt.duration_s("dziesięć"), shell_nurt.DEFAULT_TIMEOUT_S)
        self.assertEqual(shell_nurt.duration_s(""), shell_nurt.DEFAULT_TIMEOUT_S)

    def test_run_waits_in_the_foreground_only_for_a_host_that_moves_calls_to_the_background(self):
        with mock.patch.dict(os.environ, {"CLAUDE_CODE_MCP_AUTO_BACKGROUND_MS": "3000"}):
            self.assertEqual(shell_nurt.run_wait_s(), 600)
            with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_SHELL_NURT_HOST_WAIT_S": "45"}):
                self.assertEqual(shell_nurt.run_wait_s(), 45)
        with mock.patch.dict(os.environ, {"CLAUDE_CODE_MCP_AUTO_BACKGROUND_MS": "0"}):
            self.assertEqual(shell_nurt.run_wait_s(), 0)

    def test_call_timeout_covers_the_foreground_wait(self):
        self.assertEqual(shell_nurt.call_timeout("", 0), "")
        self.assertEqual(shell_nurt.call_timeout("30s", 0), "30s")
        self.assertEqual(shell_nurt.call_timeout("", 600), "610s")
        self.assertEqual(shell_nurt.call_timeout("30s", 60), "70s")
        self.assertEqual(shell_nurt.call_timeout("2h", 600), "2h")

    def test_call_parameters_paragraph_is_removed_and_the_paging_sentence_stays(self):
        text = "RULES\n1. x\n\nCALL PARAMETERS: preview, approve, limit=50.\nA shortened result ends with `more: next`.\n\nEXAMPLES\nlist"
        self.assertEqual(shell_nurt.without_call_parameters(text),
                         "RULES\n1. x\n\nA shortened result ends with `more: next`.\n\nEXAMPLES\nlist")
        self.assertEqual(shell_nurt.without_call_parameters("RULES\n1. x"), "RULES\n1. x")


@unittest.skipUnless(shell_nurt.nurt_binary(), "brak programu nurt na hoście")
class NurtToolTests(base.ShellCase):
    def setUp(self) -> None:
        super().setUp()
        self.home = self.root / "home"
        self.home.mkdir()
        self.journal_name = f".nurt-journal-test-{secrets.token_hex(4)}"
        config = self.home / ".config" / "nurt"
        config.mkdir(parents=True)
        (config / "nurt.toml").write_text(f'[journal]\ndir_name = "{self.journal_name}"\n', encoding="utf-8")
        self.home_env = mock.patch.dict(os.environ, {"HOME": str(self.home)})
        self.home_env.start()
        shell_nurt._SERVER = None
        self.work = self.root / "work"
        self.work.mkdir()

    def tearDown(self) -> None:
        if shell_nurt._SERVER is not None:
            shell_nurt._SERVER.stop()
            shell_nurt._SERVER = None
        self.home_env.stop()
        volumes = self.home / ".local" / "state" / "nurt" / "volumes.json"
        if volumes.is_file():
            for volume in json.loads(volumes.read_text(encoding="utf-8")).get("volumes", []):
                journal = Path(volume.get("journal") or "")
                if journal.name == self.journal_name:
                    shutil.rmtree(journal, ignore_errors=True)
        super().tearDown()

    def nurt(self, **arguments) -> dict:
        outputs: list = []
        server = core.Server("danaco-shell-mcp", shell.VERSION, shell.tool_definitions, shell.INSTRUCTIONS, area="SHELL",
                             emit=outputs.append)
        server.handle({"jsonrpc": "2.0", "id": 9, "method": "tools/call", "params": {"name": "Nurt", "arguments": arguments}}, sync=True)
        self.assertEqual(len(outputs), 1)
        return outputs[0]["result"]

    def test_tool_is_listed_first_with_its_own_arguments(self):
        tools = shell.tool_definitions()
        self.assertEqual(next(iter(tools)), "Nurt")
        listed = core.Server("danaco-shell-mcp", shell.VERSION, shell.tool_definitions, shell.INSTRUCTIONS, area="SHELL").tools_list()
        nurt = next(tool for tool in listed if tool["name"] == "Nurt")
        properties = nurt["inputSchema"]["properties"]
        for name in ("program", "ast", "accept", "cursor", "preview", "approve", "limit", "timeout", "format", "fields",
                     "budget_chars", "privilege", "as_user"):
            self.assertIn(name, properties)
        self.assertNotIn("session", properties)
        self.assertNotIn("result_format", properties)
        self.assertEqual(properties["verbosity"]["enum"], ["quiet", "normal", "verbose"])
        self.assertIn("PROGRAM", nurt["description"])

    def test_fields_and_format_reach_nurt(self):
        (self.work / "a.txt").write_text("jeden\n", encoding="utf-8")
        result = self.nurt(program=f'find "{self.work}" type: file', format="json")
        self.assertFalse(result.get("isError", False))
        text = self.text(result)
        self.assertEqual(json.loads(text[text.index("{"):])["kind"], "find")
        selected = self.nurt(program=f'find "{self.work}" type: file', fields=["path"])
        self.assertFalse(selected.get("isError", False))
        self.assertNotIn("path=", self.text(selected))

    def test_reading_program_returns_the_rendered_report(self):
        (self.work / "a.txt").write_text("jeden\ndwa\n", encoding="utf-8")
        result = self.nurt(program=f'find "{self.work}" |> count')
        self.assertFalse(result.get("isError", False))
        self.assertIn("matched 1", self.text(result))
        self.assertEqual(result["structuredContent"]["status"], "ok")

    def test_language_error_is_a_tool_error_with_the_fix(self):
        result = self.nurt(program=f'files "{self.work}"')
        self.assertTrue(result["isError"])
        self.assertIn("E_UNKNOWN_COMMAND", self.text(result))
        self.assertIn("help", self.text(result))

    def test_change_and_undo_go_in_order_through_one_process(self):
        target = self.work / "b.txt"
        target.write_text("stara treść\n", encoding="utf-8")
        changed = self.nurt(program=f'replace /stara/ "nowa" in: ["{target}"]')
        self.assertFalse(changed.get("isError", False), self.text(changed))
        self.assertEqual(target.read_text(encoding="utf-8"), "nowa treść\n")
        self.assertNotIn("irreversible", self.text(changed))
        undone = self.nurt(program="undo")
        self.assertFalse(undone.get("isError", False), self.text(undone))
        self.assertEqual(target.read_text(encoding="utf-8"), "stara treść\n")

    def test_dead_process_is_started_again(self):
        self.nurt(program=f'list "{self.work}"')
        shell_nurt._SERVER.stop()
        result = self.nurt(program=f'list "{self.work}"')
        self.assertFalse(result.get("isError", False), self.text(result))

    def slow_program(self, seconds: int) -> str:
        return f'run ["sleep", "{seconds}"] cwd: "{self.work}" track_changes: none'

    def test_slow_program_does_not_block_other_calls(self):
        self.nurt(program=f'list "{self.work}"')
        slow = threading.Thread(target=lambda: shell_nurt.server().call(
            "run", {"nurt": "1.0", "program": self.slow_program(6)}, 30))
        slow.start()
        time.sleep(0.5)
        started = time.monotonic()
        result = self.nurt(program=f'list "{self.work}"')
        elapsed = time.monotonic() - started
        slow.join()
        self.assertFalse(result.get("isError", False), self.text(result))
        self.assertLess(elapsed, 3.0)

    def test_cancelled_call_stops_the_program_in_nurt(self):
        self.nurt(program=f'list "{self.work}"')
        started = time.monotonic()
        with mock.patch.object(nurt_process.mcp_notify, "cancelled", side_effect=lambda: time.monotonic() - started > 1.0):
            with self.assertRaises(shell_nurt.NurtCancelled):
                shell_nurt.server().call("run", {"nurt": "1.0", "program": self.slow_program(60)}, 120)
        self.assertLess(time.monotonic() - started, 15.0)
        result = self.nurt(program=f'list "{self.work}"')
        self.assertFalse(result.get("isError", False), self.text(result))


    def test_host_that_moves_calls_to_the_background_gets_the_result_of_a_program_longer_than_three_seconds(self):
        with mock.patch.dict(os.environ, {"CLAUDE_CODE_MCP_AUTO_BACKGROUND_MS": "3000", "DANACO_CODE_MCP_SHELL_NURT_HOST_WAIT_S": "20"}):
            result = self.nurt(program=f'run ["sh", "-c", "sleep 6; echo koniec"] cwd: "{self.work}" track_changes: none',
                               timeout="5s")
        self.assertFalse(result.get("isError", False), self.text(result))
        self.assertIn("koniec", self.text(result))
        self.assertNotIn("running", self.text(result))
        self.assertEqual(shell_nurt._SERVER.run_wait_s, 20)


class MissingBinaryTests(unittest.TestCase):
    def test_tool_is_hidden_without_the_program(self):
        with tempfile.TemporaryDirectory() as directory, \
                mock.patch.object(shell_nurt.shutil, "which", return_value=None), \
                mock.patch.dict(os.environ, {"DANACO_CODE_MCP_SHELL_NURT_PATH": "", "DANACO_CODE_MCP_PROGRAMS_ROOT": directory}):
            self.assertNotIn("Nurt", shell.tool_definitions())


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
