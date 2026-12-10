# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           packages/core/tests/test_mcp_detach.py
# Responsibility:   Reguła trzech sekund w rdzeniu.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Reguła trzech sekund w rdzeniu: wywołanie, które nie odpowiada w DANACO_CODE_MCP_CORE_DETACH_AFTER_S, przechodzi w tło (mcp_detach)."""
import os
import threading
import time
import unittest
from unittest import mock

from danaco_core import mcp_core as core
from danaco_core import mcp_detach, mcp_notify

SCHEMA = {"type": "object", "properties": {"sleep": {"type": "number"}}}


class FakeHandle:
    def __init__(self, job_id: str) -> None:
        self.job_id = job_id
        self.finished = threading.Event()
        self.text, self.failed = "", None

    def finish(self, text: str, failed: bool) -> None:
        self.text, self.failed = text, failed
        self.finished.set()


class DetachTests(unittest.TestCase):
    def setUp(self) -> None:
        self.sent: list[dict] = []
        self.handles: list[FakeHandle] = []
        self.cancels: list = []

        def slow(arg: dict) -> str:
            deadline = time.monotonic() + float(arg.get("sleep", 0))
            while time.monotonic() < deadline:
                if mcp_notify.cancelled():
                    return "anulowano"
                time.sleep(0.01)
            return "gotowe"

        tools = {"Slow": (slow, "Wolne", "Wolne narzędzie.", SCHEMA, {}, None),
                 "Exempt": (slow, "Wyłączone", "Narzędzie z własną regułą.", SCHEMA, {}, None)}
        self.server = core.Server("test", "1", lambda: tools, "", emit=self.sent.append)

        def starter(tool: str, request_id, cancel):
            handle = FakeHandle(f"job-{len(self.handles) + 1}")
            self.handles.append(handle)
            self.cancels.append(cancel)
            return handle

        mcp_detach.register(starter, exempt=("Exempt",))
        self.env = mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_DETACH_AFTER_S": "0.2"})
        self.env.start()

    def tearDown(self) -> None:
        self.env.stop()
        mcp_detach.register(None)
        mcp_detach._EXEMPT.discard("Exempt")  # noqa: SLF001 — sprzątanie stanu modułu po teście

    def call(self, request_id: int, tool: str, sleep: float) -> threading.Thread:
        mcp_notify.register_call(request_id)

        def run() -> None:
            mcp_notify.open_call(None, self.sent.append, request_id)
            try:
                self.server.call_tool(request_id, tool, {"sleep": sleep})
            finally:
                mcp_notify.close_call()

        thread = threading.Thread(target=run, daemon=True)
        thread.start()
        return thread

    def responses(self, request_id: int) -> list[dict]:
        return [m for m in self.sent if m.get("id") == request_id]

    def test_slow_call_returns_background_notice_and_result_goes_to_job(self) -> None:
        started = time.monotonic()
        thread = self.call(1, "Slow", 1.0)
        while not self.responses(1) and time.monotonic() - started < 2:
            time.sleep(0.01)
        elapsed = time.monotonic() - started
        self.assertLess(elapsed, 0.8)
        text = self.responses(1)[0]["result"]["content"][0]["text"]
        self.assertIn("BG job-1 po 0.2s", text)
        thread.join(3)
        self.assertTrue(self.handles[0].finished.is_set())
        self.assertIn("gotowe", self.handles[0].text)
        self.assertFalse(self.handles[0].failed)
        self.assertEqual(len(self.responses(1)), 1)  # Klient dostaje wyłącznie odpowiedź „w tle”.

    def test_fast_call_answers_normally(self) -> None:
        self.call(2, "Slow", 0).join(2)
        time.sleep(0.3)
        self.assertEqual(self.handles, [])
        self.assertEqual(len(self.responses(2)), 1)
        self.assertTrue(self.responses(2)[0]["result"]["content"][0]["text"].endswith("gotowe"))

    def test_exempt_tool_is_not_detached(self) -> None:
        self.call(3, "Exempt", 0.5).join(2)
        self.assertEqual(self.handles, [])
        self.assertTrue(self.responses(3)[0]["result"]["content"][0]["text"].endswith("gotowe"))

    def test_job_cancel_reaches_the_handler(self) -> None:
        thread = self.call(4, "Slow", 5.0)
        started = time.monotonic()
        while not self.handles and time.monotonic() - started < 2:
            time.sleep(0.01)
        self.cancels[0]()
        thread.join(2)
        self.assertFalse(thread.is_alive())
        self.assertIn("anulowano", self.handles[0].text)
        self.assertEqual(len(self.responses(4)), 1)

    def test_result_text_collects_text_blocks_and_errors(self) -> None:
        text, failed = mcp_detach.result_text({"content": [{"type": "text", "text": "a"}, {"type": "resource_link", "name": "plik",
                                                                                          "uri": "file:///x"}], "isError": True}, None)
        self.assertEqual(text, "a\n[plik] file:///x")
        self.assertTrue(failed)
        self.assertTrue(mcp_detach.result_text(None, {"code": -1, "message": "zły"})[1])


class HostBackgroundTests(unittest.TestCase):
    """Klient Code CLI, który sam przenosi wywołanie w tło, dostaje od serwera pełny wynik zamiast odpowiedzi „BG job-N”."""

    setUp = DetachTests.setUp
    tearDown = DetachTests.tearDown
    call = DetachTests.call
    responses = DetachTests.responses

    def host(self) -> mock._patch:
        """Zwraca łatkę środowiska klienta przenoszącego wywołania w tło po 0,2 s, bez zmiennej serwera."""
        environment = {name: value for name, value in os.environ.items() if name != "DANACO_CODE_MCP_CORE_DETACH_AFTER_S"}
        return mock.patch.dict(os.environ, {**environment, "CLAUDE_CODE_MCP_AUTO_BACKGROUND_MS": "200"}, clear=True)

    def test_slow_call_answers_with_the_full_result(self) -> None:
        with self.host():
            self.assertEqual(core.detach_after_s(), 0.0)
            self.call(1, "Slow", 0.5).join(3)
        self.assertEqual(self.handles, [])
        self.assertEqual(len(self.responses(1)), 1)
        self.assertTrue(self.responses(1)[0]["result"]["content"][0]["text"].endswith("gotowe"))

    def test_explicit_variable_keeps_the_server_rule(self) -> None:
        with self.host(), mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_DETACH_AFTER_S": "0.2"}):
            self.assertEqual(core.detach_after_s(), 0.2)

    def test_disabled_background_tasks_keep_the_server_rule(self) -> None:
        with self.host(), mock.patch.dict(os.environ, {"CLAUDE_CODE_DISABLE_BACKGROUND_TASKS": "1"}):
            self.assertEqual(core.host_background_s(), 0.0)
            self.assertEqual(core.detach_after_s(), 3.0)


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
