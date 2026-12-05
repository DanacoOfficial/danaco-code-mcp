# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           packages/core/tests/test_core_v1.py
# Responsibility:   core v1.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""core v1: reguły nazw, serwer zagregowany (routing tools/call, tools/list, kontrola kolizji) i kanał podglądu."""
from __future__ import annotations

import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from danaco_core import mcp_core, naming, preview, registry


class NamingTests(unittest.TestCase):
    def test_build_name(self) -> None:
        self.assertEqual(naming.build_name("Agent Start"), "AgentStart")
        self.assertEqual(naming.build_name("Programs 3d"), "Programs3d")
        self.assertEqual(naming.build_name("Read"), "Read")

    def test_rules(self) -> None:
        self.assertEqual(naming.problems("Bash"), [])
        self.assertEqual(naming.problems("VmWindowsExec"), [])
        self.assertEqual(naming.problems("Programs3d"), [])
        self.assertTrue(naming.problems("danaco_shell"))
        self.assertTrue(naming.problems("Shell"))
        self.assertTrue(naming.problems("ProgramsDanaco"))
        self.assertTrue(naming.problems("Searcher"))

    def test_collision(self) -> None:
        found = naming.check({"a": ["Read"], "b": ["Read"]})
        self.assertTrue(any("kolizja" in item for item in found))
        with self.assertRaises(naming.NamingError):
            naming.require({"a": ["Read"], "b": ["Read"]})

    def test_legacy_short_keeps_common_fields(self) -> None:
        self.assertEqual(mcp_core.short_name("Bash"), "shell")
        self.assertEqual(mcp_core.short_name("danaco_read"), "read")
        self.assertEqual(mcp_core.short_name("SearchContent"), "grep")


def _spec(name: str, reply: str) -> mcp_core.ToolSpec:
    return mcp_core.ToolSpec(name=name, handler=lambda arg, ctx: mcp_core.ToolResult(text=reply), title=name, description=f"{name}.",
                             properties={})


class AggregateTests(unittest.TestCase):
    def setUp(self) -> None:
        self.saved = list(registry._PROGRAMS)
        registry._PROGRAMS.clear()
        self.messages: list[dict] = []
        emit = self.messages.append
        one = mcp_core.Server("one", "1", lambda: {"Read": _spec("Read", "z-one")}, "Instrukcja one.", emit=emit)
        two = mcp_core.Server("two", "1", lambda: {"Bash": _spec("Bash", "z-two")}, "Instrukcja two.", emit=emit)
        registry.register(registry.ProgramInfo("one", "Program One", one))
        registry.register(registry.ProgramInfo("two", "Program Two", two))
        self.server = registry.AggregateServer("9", "Wstęp.")
        self.server._emit = emit

    def tearDown(self) -> None:
        registry._PROGRAMS[:] = self.saved

    def test_tools_list_merges_programs(self) -> None:
        names = [tool["name"] for tool in self.server.tools_list()]
        self.assertEqual(names, ["Read", "Bash"])

    def test_call_routed_to_owner(self) -> None:
        self.server.handle({"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": "Bash", "arguments": {}}}, sync=True)
        reply = [m for m in self.messages if m.get("id") == 7][0]
        self.assertIn("z-two", json.dumps(reply, ensure_ascii=False))

    def test_initialize_merges_instructions(self) -> None:
        self.server.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        result = [m for m in self.messages if m.get("id") == 1][0]["result"]
        self.assertEqual(result["serverInfo"]["name"], "Danaco")
        self.assertIn("## Program Two", result["instructions"])

    def test_collision_refused_at_start_and_skipped_at_runtime(self) -> None:
        three = mcp_core.Server("three", "1", lambda: {"Read": _spec("Read", "x"), "Shell": _spec("Shell", "x")}, "")
        registry.register(registry.ProgramInfo("three", "Three", three))
        with self.assertRaises(naming.NamingError):
            self.server.check_names()
        self.assertEqual([tool["name"] for tool in self.server.tools_list()], ["Read", "Bash"])
        self.server.handle({"jsonrpc": "2.0", "id": 9, "method": "tools/call", "params": {"name": "Read", "arguments": {}}}, sync=True)
        self.assertIn("z-one", json.dumps([m for m in self.messages if m.get("id") == 9][0], ensure_ascii=False))

    def test_cancel_notification_suppresses_response(self) -> None:
        from danaco_core import mcp_notify
        mcp_notify.register_call(21)
        self.server.handle({"jsonrpc": "2.0", "method": "notifications/cancelled", "params": {"requestId": 21}})
        self.assertTrue(mcp_notify.response_suppressed(21))
        self.server.respond(21, {"content": []})
        self.assertEqual([m for m in self.messages if m.get("id") == 21], [])
        mcp_notify.unregister_call(21)
        self.assertFalse(mcp_notify.response_suppressed(21))

    def test_handler_error_does_not_end_server(self) -> None:
        with mock.patch.object(registry.AggregateServer, "_dispatch", side_effect=RuntimeError("awaria")):
            self.server.handle({"jsonrpc": "2.0", "id": 11, "method": "tools/list"})
        reply = [m for m in self.messages if m.get("id") == 11][0]
        self.assertEqual(reply["error"]["code"], -32603)

    def test_disabled_program_removed(self) -> None:
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_TWO_ENABLED": "0"}):
            self.assertEqual([t["name"] for t in self.server.tools_list()], ["Read"])


class ResourceListingTests(unittest.TestCase):
    def test_small_providers_listed_before_large(self) -> None:
        from danaco_core import mcp_resources
        saved = list(mcp_resources._PROVIDERS)
        try:
            mcp_resources._PROVIDERS.clear()
            big = [{"uri": f"danaco://big/{n}", "name": str(n)} for n in range(mcp_resources.LIST_LIMIT + 10)]
            mcp_resources.register(mcp_resources.Provider("danaco://big/{n}", "big", "duży", "text/plain", lambda: big,
                                                          lambda uri, params: ("", "text/plain")))
            mcp_resources.register(mcp_resources.Provider("danaco://session/status", "status", "stan", "text/plain",
                                                          lambda: [{"uri": "danaco://session/status", "name": "status"}],
                                                          lambda uri, params: ("", "text/plain")))
            uris = [item["uri"] for item in mcp_resources.list_resources()]
            self.assertEqual(uris[0], "danaco://session/status")
            self.assertEqual(len(uris), mcp_resources.LIST_LIMIT)
        finally:
            mcp_resources._PROVIDERS[:] = saved


class SessionDirectoryTests(unittest.TestCase):
    def test_unwritable_session_dir_is_not_used(self) -> None:
        from danaco_core import mcp_environment
        with tempfile.TemporaryDirectory() as root:
            session = os.path.join(root, "2026-11-08-abcdef12")
            os.mkdir(session)
            with mock.patch.dict(os.environ, {"DANACO_SESSION": session}):
                self.assertEqual(mcp_environment.writable_session_dir(), session)
                self.assertTrue(mcp_environment.owns_session_dir("abcdef12-0000"))
                self.assertFalse(mcp_environment.owns_session_dir("99999999-0000"))
                os.chmod(session, 0o555)
                try:
                    self.assertEqual(mcp_environment.writable_session_dir(), "")
                    self.assertNotEqual(preview.directory(), os.path.join(session, "preview"))
                finally:
                    os.chmod(session, 0o755)

    def test_background_call_leaves_running_list_after_job_end(self) -> None:
        from danaco_core import session_summary
        scan = session_summary._fresh_scan()
        session_summary._absorb(scan, {"status": "running", "corr": "b0142f58", "ref": "job-1", "tool": "Bash"})
        session_summary._absorb(scan, {"status": "ok", "corr": "job-1", "ref": "job-1", "tool": "Jobs"})
        self.assertEqual(scan["open"], {})


class PreviewTests(unittest.TestCase):
    def test_emit_and_render(self) -> None:
        with tempfile.TemporaryDirectory() as session, mock.patch.dict(os.environ, {"DANACO_SESSION": session}):
            diff = preview.store_diff("/tmp/a.py", "--- a\n+++ b\n@@\n-x\n+y\n")
            self.assertTrue(os.path.isfile(diff))
            preview.emit("change", "Edit", target="/tmp/a.py", summary="+1 -1", diff_ref=diff)
            preview.emit("process", "Bash", state="running", target="sleep 5", job="job-1")
            preview.emit("process", "Bash", state="ok", target="sleep 5", job="job-1", exit_code=0)
            self.assertEqual(len(preview.latest("process")), 1)
            self.assertEqual(preview.latest("process")[0]["state"], "ok")
            text = preview.render_markdown()
            self.assertIn("Zmiany plików", text)
            self.assertIn("[diff]", text)
            with open(os.path.join(session, "preview", "events.jsonl"), encoding="utf-8") as handle:
                self.assertEqual(len(handle.readlines()), 3)

    def test_surrogate_names_do_not_break(self) -> None:
        with tempfile.TemporaryDirectory() as session, mock.patch.dict(os.environ, {"DANACO_SESSION": session}):
            event = preview.emit("search", "SearchFile", target="/tmp/z\udcff.txt", hits={"count": 1, "first": ["/tmp/z\udcff.txt"]})
            self.assertIsNotNone(event)
            self.assertEqual(len(preview.latest("search")), 1)

    def test_digest_uses_build_names(self) -> None:
        from danaco_core import activity
        self.assertEqual(activity.digest_for("Bash", {}), activity.digest_for("danaco_shell", {}))

    def test_credentials_masked_on_disk(self) -> None:
        with tempfile.TemporaryDirectory() as session, mock.patch.dict(os.environ, {"DANACO_SESSION": session}):
            preview.emit("web", "Fetch", target="https://x.example/api?access_token=ghp_abcdefghijklmnopqrstuvwxyz0123456789")
            diff = preview.store_diff("/tmp/.env", "--- a\n+++ b\n+API_KEY=sk-live-0123456789abcdefghijklmnop\n")
            on_disk = open(os.path.join(session, "preview", "web.json"), encoding="utf-8").read()
            self.assertNotIn("ghp_abcdefghijklmnopqrstuvwxyz0123456789", on_disk)
            self.assertNotIn("sk-live-0123456789abcdefghijklmnop", open(diff, encoding="utf-8").read())
            self.assertEqual(os.stat(diff).st_mode & 0o777, 0o600)

    def test_store_diff_failure_returns_empty(self) -> None:
        with tempfile.TemporaryDirectory() as session, mock.patch.dict(os.environ, {"DANACO_SESSION": session}):
            open(os.path.join(session, "preview"), "w").close()  # Plik stoi w miejscu katalogu podglądu.
            self.assertEqual(preview.store_diff("/tmp/a", "+x\n"), "")
            self.assertEqual(preview.store_diff("/tmp/" + "n" * 300, "+x\n"), "")
            self.assertIsNone(preview.emit("change", "Edit", target="/tmp/a"))

    def test_long_target_name_is_shortened(self) -> None:
        with tempfile.TemporaryDirectory() as session, mock.patch.dict(os.environ, {"DANACO_SESSION": session}):
            path = preview.store_diff("/tmp/" + "n" * 300, "+x\n")
            self.assertTrue(os.path.isfile(path))

    def test_prune_diffs_keeps_limit(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            for n in range(12):
                with open(os.path.join(folder, f"{n:02d}.diff"), "w") as handle:
                    handle.write("x")
                os.utime(os.path.join(folder, f"{n:02d}.diff"), (n, n))
            self.assertEqual(preview.prune_diffs(folder, max_files=5), 7)
            self.assertEqual(sorted(os.listdir(folder)), [f"{n:02d}.diff" for n in range(7, 12)])

    def test_unknown_kind_ignored(self) -> None:
        self.assertIsNone(preview.emit("nonsense", "Bash"))


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
