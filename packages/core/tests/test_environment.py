# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           packages/core/tests/test_environment.py
# Responsibility:   Testy mcp_environment.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy mcp_environment: trzy formy zmiennych, forma historyczna DCC_*, resolver DANACO_SESSION (sesje główne i podagenci)."""
from __future__ import annotations

import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from danaco_core import mcp_environment as env

BASE = {"HOME": "", "CLAUDE_CONFIG_DIR": "", "USER": ""}
UUID_MAIN = "6fc95fa1-8cb7-4cfa-ad5b-443d23f90686"
UUID_SUB = "9c91a0cd-83b1-4cbc-8aa3-2e3e11bda38e"


class VariableFormTests(unittest.TestCase):
    def test_names_in_priority_order(self) -> None:
        self.assertEqual(env.env_names("DCC_TOOLS_CORE_ETAG_LEN"), [
            "DANACO_TOOLS_CORE_ETAG_LEN", "DANACO_CODE_CLI_TOOLS_CORE_ETAG_LEN", "DANACO_ETAG_LEN", "DCC_TOOLS_CORE_ETAG_LEN"])
        self.assertEqual(env.env_names("DANACO_TOOLS_CORE_ETAG_LEN"), env.env_names("DCC_TOOLS_CORE_ETAG_LEN"))
        self.assertEqual(env.env_names("DANACO_CODE_CLI_TOOLS_CORE_ENABLED")[:2], [
            "DANACO_CODE_CLI_TOOLS_CORE_ENABLED", "DANACO_TOOLS_CORE_ENABLED"])

    def test_unprefixed_name_is_unchanged(self) -> None:
        self.assertEqual(env.env_names("MAX_MCP_OUTPUT_TOKENS"), ["MAX_MCP_OUTPUT_TOKENS"])

    def test_each_form_is_read(self) -> None:
        for name in ("DANACO_TOOLS_CORE_ETAG_LEN", "DANACO_TOOLS_CORE_ETAG_LEN", "DANACO_ETAG_LEN", "DCC_TOOLS_CORE_ETAG_LEN"):
            with self.subTest(name=name), mock.patch.dict(os.environ, {name: "17"}, clear=True):
                self.assertEqual(env.env_get("DCC_TOOLS_CORE_ETAG_LEN"), "17")
                self.assertEqual(env.env_int("DANACO_TOOLS_CORE_ETAG_LEN", 5), 17)

    def test_precedence_and_default(self) -> None:
        both = {"DCC_TOOLS_CORE_ETAG_LEN": "1", "DANACO_ETAG_LEN": "2", "DANACO_CODE_CLI_TOOLS_CORE_ETAG_LEN": "3",
                "DANACO_TOOLS_CORE_ETAG_LEN": "4"}
        with mock.patch.dict(os.environ, both, clear=True):
            self.assertEqual(env.env_get("DCC_TOOLS_CORE_ETAG_LEN"), "4")
            del os.environ["DANACO_TOOLS_CORE_ETAG_LEN"]
            self.assertEqual(env.env_get("DCC_TOOLS_CORE_ETAG_LEN"), "3")
            del os.environ["DANACO_CODE_CLI_TOOLS_CORE_ETAG_LEN"]
            self.assertEqual(env.env_get("DCC_TOOLS_CORE_ETAG_LEN"), "2")
            del os.environ["DANACO_ETAG_LEN"]
            self.assertEqual(env.env_get("DCC_TOOLS_CORE_ETAG_LEN"), "1")
            del os.environ["DCC_TOOLS_CORE_ETAG_LEN"]
            self.assertIsNone(env.env_get("DCC_TOOLS_CORE_ETAG_LEN"))
            self.assertEqual(env.env_int("DCC_TOOLS_CORE_ETAG_LEN", 9), 9)

    def test_invalid_integer_uses_default(self) -> None:
        with mock.patch.dict(os.environ, {"DANACO_TOOLS_CORE_ETAG_LEN": "x"}, clear=True):
            self.assertEqual(env.env_int("DCC_TOOLS_CORE_ETAG_LEN", 9), 9)

    def test_all_forms_pass_server_filter(self) -> None:
        source = {"DANACO_TOOLS_CORE_X": "1", "DANACO_TOOLS_CORE_X": "1", "DANACO_X": "1", "DCC_TOOLS_CORE_X": "1", "OTHER": "1"}
        self.assertEqual(set(env.server_environment(source)), {k for k in source if k != "OTHER"})

    def test_core_enabled_in_every_form(self) -> None:
        for name in ("DANACO_CODE_CLI_TOOLS_CORE_ENABLED", "DANACO_TOOLS_CORE_ENABLED", "DCC_TOOLS_CORE_ENABLED"):
            with self.subTest(name=name), mock.patch.dict(os.environ, {name: "0"}, clear=True):
                self.assertFalse(env.core_enabled())
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertTrue(env.core_enabled())

    def test_credential_segments_in_new_family_prefix(self) -> None:
        self.assertFalse(env.is_credential_name("DANACO_TOOLS_CORE_BUDGET_TOKENS"))
        self.assertTrue(env.is_credential_name("DANACO_TOOLS_CORE_API_KEY"))
        self.assertFalse(env.is_credential_name("MAX_MCP_OUTPUT_TOKENS"))


class SessionResolverTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.account = self.root / "account"
        (self.account / "config").mkdir(parents=True)
        self.main = self.account / "sessions" / "srv" / "2026-11-06-6fc95fa1"
        self.sub = self.main / "subagents" / "2026-11-06-9c91a0cd"
        self.sub.mkdir(parents=True)
        patcher = mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": str(self.account / "config"), "HOME": str(self.root / "home"), "USER": ""}, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_main_session_by_id8(self) -> None:
        os.environ["CLAUDE_CODE_SESSION_ID"] = UUID_MAIN
        self.assertEqual(env.resolve_session_dir(), str(self.main))

    def test_subagent_session_by_id8(self) -> None:
        os.environ["CLAUDE_CODE_SESSION_ID"] = UUID_SUB
        self.assertEqual(env.resolve_session_dir(), str(self.sub))

    def test_nested_subagent_layouts(self) -> None:
        nested = self.sub / "subagents" / "2026-11-06-abcdef12"
        nested.mkdir(parents=True)
        shallow = self.account / "sessions" / "2026-11-06-0badc0de"
        shallow.mkdir(parents=True)
        for session, expected in (("abcdef12-0000-4000-8000-000000000000", nested), ("0badc0de-0000-4000-8000-000000000000", shallow)):
            with self.subTest(session=session), mock.patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ID": session}):
                self.assertEqual(env.resolve_session_dir(), str(expected))

    def test_existing_variable_wins_when_directory_exists(self) -> None:
        os.environ.update({"CLAUDE_CODE_SESSION_ID": UUID_SUB, "DANACO_SESSION": str(self.main)})
        self.assertEqual(env.resolve_session_dir(), str(self.main))

    def test_stale_variable_is_recomputed(self) -> None:
        os.environ.update({"CLAUDE_CODE_SESSION_ID": UUID_SUB, "DANACO_SESSION": str(self.root / "missing")})
        self.assertEqual(env.resolve_session_dir(), str(self.sub))

    def test_newest_directory_wins(self) -> None:
        other = self.account / "sessions" / "srv2" / "2026-11-07-9c91a0cd"
        other.mkdir(parents=True)
        os.utime(self.sub, (time.time() - 1000, time.time() - 1000))
        os.environ["CLAUDE_CODE_SESSION_ID"] = UUID_SUB
        self.assertEqual(env.resolve_session_dir(), str(other))

    def test_ensure_session_env_sets_variable(self) -> None:
        os.environ["CLAUDE_CODE_SESSION_ID"] = UUID_SUB
        self.assertEqual(env.ensure_session_env(), str(self.sub))
        self.assertEqual(os.environ["DANACO_SESSION"], str(self.sub))

    def test_ensure_session_directory_for_subagent(self) -> None:
        os.environ["DANACO_CODE_CLI_SESSION_ID"] = UUID_SUB
        self.assertEqual(env.ensure_session_directory(), str(self.sub))
        self.assertEqual(os.environ["DANACO_SESSION"], str(self.sub))

    def test_no_session_id_gives_empty(self) -> None:
        self.assertEqual(env.resolve_session_dir(), "")
        self.assertEqual(env.ensure_session_env(), "")
        self.assertEqual(env.ensure_session_directory(), "")
        self.assertNotIn("DANACO_SESSION", os.environ)

    def test_unknown_id8_gives_empty(self) -> None:
        os.environ["CLAUDE_CODE_SESSION_ID"] = "deadbeef-0000-4000-8000-000000000000"
        self.assertEqual(env.resolve_session_dir(), "")


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
