# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/web/tests/test_web_preview.py
# Responsibility:   Testy zdarzeń podglądu operatora narzędzia Fetch (`preview.emit("web", "Fetch", …)`) na lokalnym serwerze HTTP.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy zdarzeń podglądu operatora narzędzia Fetch (`preview.emit("web", "Fetch", …)`) na lokalnym serwerze HTTP."""
from __future__ import annotations

import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import web_fixtures as fixtures  # noqa: E402
from danaco_core import preview  # noqa: E402
from danaco_web import fetch  # noqa: E402
from test_web_mcp import WebServerCase  # noqa: E402


class FetchPreviewTests(WebServerCase):
    def setUp(self):
        super().setUp()
        self.session = self.root / "session"
        self.session.mkdir()
        os.environ["DANACO_SESSION"] = str(self.session)

    def events(self) -> list:
        journal = self.session / "preview" / "events.jsonl"
        return [json.loads(line) for line in journal.read_text(encoding="utf-8").splitlines()] if journal.exists() else []

    def test_event_after_successful_fetch(self):
        self.fetch("/article")
        (event,) = self.events()
        self.assertEqual((event["kind"], event["tool"], event["state"], event["target"], event["status"]),
                         ("web", "Fetch", "ok", self.base + "/article", 200))
        self.assertEqual(event["bytes"], len(fixtures.ARTICLE.encode("utf-8")))
        self.assertEqual(event["summary"], f"HTTP 200 · text/html · {event['bytes']} B")
        self.assertEqual(event["family"], "Fetch")

    def test_event_for_headers_format_and_head_method(self):
        self.fetch("/article", result_format="headers")
        self.fetch("/article", method="HEAD")
        events = self.events()
        self.assertEqual([event["tool"] for event in events], ["Fetch", "Fetch"])
        self.assertEqual([event["status"] for event in events], [200, 200])

    def test_event_after_http_error_carries_status_and_error_state(self):
        result = self.fetch("/status/404")
        self.assertTrue(result["isError"])
        (event,) = self.events()
        self.assertEqual((event["state"], event["status"], event["target"]), ("error", 404, self.base + "/status/404"))
        self.assertTrue(event["summary"].startswith("HTTP 404"))

    def test_event_after_blocked_address_has_no_status(self):
        os.environ["DANACO_CODE_MCP_WEB_LOCAL_ALLOWED"] = "0"
        self.assertTrue(self.fetch("/article")["isError"])
        (event,) = self.events()
        self.assertEqual((event["state"], event["target"]), ("error", self.base + "/article"))
        self.assertNotIn("status", event)
        self.assertNotIn("bytes", event)

    def test_cached_fetch_emits_again(self):
        self.fetch("/etag")
        self.fetch("/etag")
        self.assertEqual(len(self.events()), 2)

    def test_batch_emits_one_event_per_address(self):
        os.environ["DANACO_CODE_MCP_WEB_FETCH_BATCH"] = "1"
        os.environ["DANACO_CODE_MCP_CORE_SCHEMA_LEVEL"] = "full"
        self.fetch("/article", urls=[self.base + "/json", self.base + "/status/404"])
        events = self.events()
        self.assertEqual(sorted(event["target"] for event in events),
                         sorted([self.base + "/article", self.base + "/json", self.base + "/status/404"]))
        self.assertEqual(sorted(event["status"] for event in events), [200, 200, 404])

    def test_disabled_preview_writes_nothing(self):
        os.environ["DANACO_CODE_MCP_CORE_PREVIEW_ENABLED"] = "0"
        self.assertFalse(self.fetch("/article")["isError"])
        self.assertEqual(self.events(), [])

    def test_preview_failure_does_not_break_the_tool(self):
        with mock.patch.object(preview, "_append", side_effect=OSError("brak miejsca")):
            self.assertFalse(self.fetch("/article")["isError"])

    def test_preview_does_not_change_the_model_result(self):
        with_preview = self.text(self.fetch("/article"))
        os.environ["DANACO_CODE_MCP_CORE_PREVIEW_ENABLED"] = "0"
        self.assertEqual(self.text(self.fetch("/article", cache="bypass")), with_preview)

    def test_emit_call_matches_the_contract(self):
        with mock.patch.object(fetch.preview, "emit") as emit:
            self.fetch("/article")
        emit.assert_called_once()
        args, kwargs = emit.call_args
        self.assertEqual(args, ("web", "Fetch"))
        self.assertEqual((kwargs["target"], kwargs["status"], kwargs["state"]), (self.base + "/article", 200, "ok"))
        self.assertGreater(kwargs["bytes"], 0)


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
