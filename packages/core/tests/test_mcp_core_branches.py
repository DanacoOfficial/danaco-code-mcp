# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           packages/core/tests/test_mcp_core_branches.py
# Responsibility:   Gałęzie rdzenia `mcp_core` pomijane przez pozostałe testy.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Gałęzie rdzenia `mcp_core` pomijane przez pozostałe testy: ustawienia, przelew do pliku, wybór pól zagnieżdżonych, wynik
w postaciach skróconych, błędne argumenty, zapis odpowiedzi ze znakami zastępczymi i pętla `serve` w procesie testu."""
from __future__ import annotations

import io
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from typing import ClassVar
from unittest import mock

MCP = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(MCP))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from danaco_core import mcp_core as core
from danaco_core import mcp_overflow
from danaco_core import mcp_environment
import test_mcp_core as base


def spec_with(handler, name: str = "danaco_probe") -> core.ToolSpec:
    return core.ToolSpec(name, handler, "Próba", "Opis próbny.", {"file_path": {"type": "string", "description": "Ścieżka. Domyślnie brak."}}, [],
                         {}, {"count": {"type": "integer"}, "usage": {"type": "object"}}, "read")


class SettingAndArgumentTests(unittest.TestCase):
    def test_unreadable_boolean_value_falls_back_to_the_default_and_is_logged(self):
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_FLAG": "maybe", "DANACO_CODE_MCP_CORE_AUDIT_FILE": os.devnull}), \
                mock.patch.object(core.mcp_guard, "audit") as audit:
            self.assertIs(core.setting("CORE", "FLAG", None, True, "bool"), True)
        audit.assert_called_once_with({"event": "setting_invalid", "variable": "DANACO_CODE_MCP_CORE_FLAG", "kind": "bool"})

    def test_integer_argument_accepts_digit_strings_with_sign_and_spaces(self):
        self.assertEqual(core.integer_argument({"n": " 7 "}, "n", 1, 0, 10), 7)
        self.assertEqual(core.integer_argument({"n": "-3"}, "n", 1, -5, 10), -3)
        with self.assertRaises(core.ArgumentError):
            core.integer_argument({"n": "7x"}, "n", 1, 0, 10)


class OverflowBranchTests(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        patcher = mock.patch.dict(os.environ, {"TMPDIR": directory.name})
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_old_overflow_files_are_removed_and_foreign_files_are_skipped(self):
        directory = core.overflow_dir()
        old = directory / "old-result.txt"
        old.write_text("stare", encoding="utf-8")
        long_ago = time.time() - core.OVERFLOW_KEEP_S - 60
        os.utime(old, (long_ago, long_ago))
        core.store_overflow("fresh", "nowe")
        self.assertFalse(old.exists())
        with mock.patch("pathlib.Path.stat", side_effect=OSError("cudzy plik")):
            core._prune_overflow(directory)  # Nie rzuca.

    def test_store_overflow_returns_empty_text_when_no_file_can_be_created(self):
        with mock.patch.object(core.os, "open", side_effect=FileExistsError):
            self.assertEqual(core.store_overflow("x", "tekst"), "")
        with mock.patch.object(mcp_overflow, "overflow_dir", side_effect=OSError("brak miejsca")):
            self.assertEqual(core.store_overflow("x", "tekst"), "")

    def test_deliver_reports_that_the_remainder_was_not_saved(self):
        with mock.patch.object(mcp_overflow, "store_overflow", return_value=""):
            text = core.deliver("\n".join(["wiersz"] * 3000), "t")
        self.assertTrue(text.endswith("pełnej treści nie zapisano]"))


class FieldSelectionTests(unittest.TestCase):
    ENV: ClassVar[dict] = {"ok": True, "usage": {"cpu": 1, "mem": {"rss": 2, "peak": 3}}, "count": 5, "error": {"code": "x"}, "next_cursor": "n", "saved_to": "p"}
    ALLOWED: ClassVar[dict] = {"usage": {}, "count": {}, "absent": {}, "ok": {}}

    def test_dotted_paths_are_copied_into_nested_objects(self):
        result = core.select_fields(self.ENV, ["usage.cpu", "usage.mem.rss"], self.ALLOWED)
        self.assertEqual(result["usage"], {"cpu": 1, "mem": {"rss": 2}})
        self.assertEqual((result["error"], result["next_cursor"], result["saved_to"]), ({"code": "x"}, "n", "p"))

    def test_missing_values_are_skipped_and_unknown_names_are_refused(self):
        result = core.select_fields(self.ENV, ["absent", "usage.nothing", "count"], self.ALLOWED)
        self.assertEqual(set(result) - {"ok", "error", "next_cursor", "saved_to"}, {"count"})
        with self.assertRaises(core.ToolError) as caught:
            core.select_fields(self.ENV, ["bogus"], self.ALLOWED)
        self.assertEqual(caught.exception.code, "invalid_argument")


class ServerBranchTests(base.ServerCase):
    def serve_with(self, tools: dict, **options) -> core.Server:
        return core.Server("s", "1", lambda: tools, "i", emit=self.out.append, **options)

    def test_handler_results_of_other_shapes_are_wrapped(self):
        seen = []

        def text_handler(arg, ctx):
            seen.append(ctx.content_cache is ctx.server.content_cache and ctx.snapshots is ctx.server.snapshots)
            return "samo tekst"

        self.server = self.serve_with({"danaco_a": spec_with(text_handler, "danaco_a"), "danaco_b": spec_with(lambda arg, ctx: {"count": 2}, "danaco_b"),
                                       "danaco_c": spec_with(lambda arg, ctx: None, "danaco_c")})
        self.assertEqual(self.text("danaco_a"), "samo tekst")
        self.assertEqual(seen, [True])
        self.assertEqual(self.result("danaco_b")["structuredContent"]["count"], 2)
        self.assertFalse(self.result("danaco_c")["isError"])

    def test_predictable_system_failures_get_codes_from_the_closed_list(self):
        failures = [("permission", PermissionError(13, "Permission denied", "/x/y")), ("limit", OSError(28, "No space left on device", "/x/y")),
                    ("limit", OSError(30, "Read-only file system")), ("invalid_argument", RecursionError("maximum recursion depth exceeded"))]
        for expected, failure in failures:
            def raising(arg, ctx, failure=failure):
                raise failure

            self.server = self.serve_with({"danaco_probe": spec_with(raising)})
            with self.subTest(expected=expected, failure=repr(failure)):
                result = self.result("danaco_probe")
                error = result["structuredContent"]["error"]
                self.assertEqual(error["code"], expected)
                self.assertNotIn("/x/y", core.strip_mark(result["content"][0]["text"]))
                self.assertIn(error["code"], core.ERROR_CODES)

        def other(arg, ctx):
            raise OSError(5, "Input/output error")

        self.server = self.serve_with({"danaco_probe": spec_with(other)})
        self.assertEqual(self.result("danaco_probe")["structuredContent"]["error"]["code"], "internal")

    def test_unknown_server_option_is_refused(self):
        with self.assertRaises(TypeError):
            core.Server("s", "1", dict, "i", bogus=1)  # type: ignore[call-arg]

    def test_legacy_tool_with_output_schema_and_lint_findings(self):
        legacy = {"danaco_l": (lambda arg: "wiersz ze spacją \n", "L", "Opis.", core.schema({}), {}, {"type": "object"})}
        self.server = self.serve_with(legacy, lint_tools=("danaco_l",))
        self.assertEqual(self.server.tools_list()[0]["outputSchema"], {"type": "object"})
        self.assertEqual(self.text("danaco_l"), "wiersz ze spacją \n")
        events = [json.loads(line) for line in Path(os.environ["DANACO_CODE_MCP_CORE_AUDIT_FILE"]).read_text(encoding="utf-8").splitlines()]
        self.assertTrue(any(e.get("event") == "lint" and "spacje końcowe" in e["violations"] for e in events))

    def test_invalid_common_fields_and_non_object_arguments_are_argument_errors(self):
        self.assertEqual(self.result("danaco_read", {"file_path": "ok", "note": 5})["structuredContent"]["error"]["code"], "invalid_argument")
        for key in ("unchanged_since", "cursor", "save_to"):
            with self.subTest(key=key):
                self.assertEqual(self.result("danaco_read", {"file_path": "ok", key: 5})["structuredContent"]["error"]["code"], "invalid_argument")
        self.out.clear()
        self.server.call_tool(1, "danaco_read", [1])
        self.assertEqual(self.out[0]["result"]["structuredContent"]["error"]["code"], "invalid_argument")
        self.assertEqual(core.strip_mark(self.out[0]["result"]["content"][0]["text"]), "ERR invalid_argument: Argumenty narzędzia muszą być obiektem JSON.")

    def test_savings_estimate_can_be_switched_off(self):
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_META": "full", "DANACO_CODE_MCP_CORE_SCHEMA_LEVEL": "full"}):
            self.assertIn("saved_tokens_est", self.result("danaco_read", {"file_path": "ok"})["structuredContent"]["meta"])
            with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_SAVINGS_STATS": "0"}):
                self.assertNotIn("saved_tokens_est", self.result("danaco_read", {"file_path": "ok"})["structuredContent"]["meta"])

    def test_params_that_are_not_an_object_get_an_error_in_process(self):
        self.out.clear()
        self.server.handle({"jsonrpc": "2.0", "id": 3, "method": "ping", "params": "x"}, sync=True)
        self.assertEqual(self.out[0]["error"]["code"], -32602)

    def test_response_with_lone_surrogates_is_written_as_valid_json(self):
        server = core.Server("s", "1", dict, "i")
        buffer = io.StringIO()
        with mock.patch.object(sys, "stdout", buffer):
            server.respond(4, {"text": "bad\udcff"})
        message = json.loads(buffer.getvalue())
        self.assertEqual(message["result"]["text"], "bad\udcff")


class ParallelCallLimitTests(base.ServerCase):
    def test_calls_above_the_parallel_limit_are_refused_with_a_hint(self):
        release = threading.Event()
        started = threading.Event()

        def slow(arg):
            started.set()
            release.wait(10)
            return "gotowe"

        server = core.Server("s", "1", lambda: {"danaco_slow": (slow, "Wolne", "Opis.", core.schema({}), {}, None)}, "i", emit=self.out.append)
        call = {"jsonrpc": "2.0", "method": "tools/call", "params": {"name": "danaco_slow", "arguments": {}}}
        try:
            with mock.patch.object(core, "MAX_PARALLEL_CALLS", 1):
                server.handle({**call, "id": 1})
                self.assertTrue(started.wait(5))
                server.handle({**call, "id": 2})
                refused = next(m for m in self.out if m["id"] == 2)["result"]
                self.assertTrue(refused["isError"])
                self.assertEqual(core.strip_mark(refused["content"][0]["text"]), "ERR limit: Zbyt wiele równoległych wywołań (1).\nhint: Należy poczekać na zakończenie poprzednich.")
        finally:
            release.set()
            for thread in list(core.TOOL_THREADS):
                thread.join(5)
            core.TOOL_THREADS[:] = [t for t in core.TOOL_THREADS if t.is_alive()]
        self.assertEqual(next(m for m in self.out if m["id"] == 1)["result"]["content"][0]["text"].partition("\n")[2], "gotowe")


class ServeLoopTests(unittest.TestCase):
    def run_loop(self, lines: list[str]) -> list[dict]:
        server = core.Server("s", "1", dict, "i")
        out = io.StringIO()
        with mock.patch.object(sys, "stdin", io.StringIO("\n".join(lines) + "\n")), mock.patch.object(sys, "stdout", out), \
                mock.patch.object(mcp_environment, "restart_with_allowed_environment"):
            server.serve()
        return [json.loads(line) for line in out.getvalue().splitlines()]

    def test_blank_lines_bad_json_batches_and_non_objects(self):
        replies = self.run_loop(["", "nie-json", "123", json.dumps([{"jsonrpc": "2.0", "id": 1, "method": "ping"}, 7]),
                                 json.dumps({"jsonrpc": "2.0", "id": 2, "method": "ping"})])
        by_id = {reply.get("id"): reply for reply in replies}
        self.assertEqual(by_id[1]["result"], {})
        self.assertEqual(by_id[2]["result"], {})
        self.assertEqual(sorted(reply["error"]["code"] for reply in replies if "error" in reply), [-32700, -32600, -32600])

    def test_hung_call_ends_the_process_after_the_grace_period(self):
        release = threading.Event()
        thread = threading.Thread(target=release.wait, daemon=True)
        thread.start()
        core.TOOL_THREADS.append(thread)
        try:
            with mock.patch.object(core, "SHUTDOWN_GRACE_S", 0.05), mock.patch.object(core.os, "_exit") as exit_call:
                core.Server._finish_calls()
            exit_call.assert_called_once_with(0)
        finally:
            release.set()
            thread.join(1)
            core.TOOL_THREADS[:] = [t for t in core.TOOL_THREADS if t is not thread]


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
