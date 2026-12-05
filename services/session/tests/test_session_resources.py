# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/session/tests/test_session_resources.py
# Responsibility:   Zasoby i powiadomienia programu Session.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Zasoby i powiadomienia programu Session: `updated` dla `danaco://session/report.md` po zapisie raportu, odczyt zasobu raportu,
render Markdown zasobu `danaco://session/status` (moduł `status_renderer`) oraz kopie raportu w katalogu `$DANACO_SESSION`."""
from __future__ import annotations

import sys
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "packages" / "core" / "src"), str(ROOT / "services" / "session" / "src"), str(Path(__file__).resolve().parent)]

import stdio_support as base  # noqa: E402

REPORT, STATUS = "danaco://session/report.md", "danaco://session/status"
WINDOW_S = 1.0


class SessionResourceCase(base.StdioCase):
    @staticmethod
    def read(server: base.Stdio, uri: str) -> dict:
        return server.request("resources/read", {"uri": uri})

    def subscribe(self, server: base.Stdio, *uris: str) -> None:
        for uri in uris:
            self.assertEqual(server.request("resources/subscribe", {"uri": uri})["result"], {})


class ReportNotificationTests(SessionResourceCase):
    def test_report_add_notifies_report_resource(self):
        """`Report action=add` (REPORT_AUTOSAVE=1) wysyła `updated` dla `danaco://session/report.md`."""
        server = self.start(DANACO_CODE_MCP_CORE_REPORT_AUTOSAVE="1")
        self.subscribe(server, REPORT)
        result = server.call("Report", {"action": "add", "items": [{"kind": "done", "text": "Testy przechodzą"}]})
        self.assertFalse(result["isError"], result)
        self.assertTrue(server.wait_update(REPORT, WINDOW_S))

    def test_report_render_autosave_notifies_and_resource_reads_autosaved_file(self):
        server = self.start(DANACO_CODE_MCP_CORE_REPORT_AUTOSAVE="1")
        server.call("Report", {"action": "add", "items": [{"kind": "done", "text": "Wpis do raportu"}]})
        self.subscribe(server, REPORT)
        time.sleep(0.6)
        result = server.call("Report", {"action": "render"})
        self.assertFalse(result["isError"], result)
        self.assertTrue(server.wait_update(REPORT, WINDOW_S))
        self.assertIn("Wpis do raportu", self.read(server, REPORT)["result"]["contents"][0]["text"])

    def test_report_add_does_not_notify_without_autosave(self):
        server = self.start(DANACO_CODE_MCP_CORE_REPORT_AUTOSAVE="0")
        self.subscribe(server, REPORT)
        server.call("Report", {"action": "add", "items": [{"kind": "done", "text": "Bez autozapisu"}]})
        time.sleep(0.4)
        self.assertEqual(server.updates(REPORT), [])


class StatusResourceTests(SessionResourceCase):
    def test_status_resource_is_rendered_markdown_by_the_declared_renderer(self):
        """Zasób `danaco://session/status` to render Markdown pulpitu sesji (nie JSON w bloku kodu)."""
        server = self.start()
        content = self.read(server, STATUS)["result"]["contents"][0]
        self.assertEqual(content["mimeType"], "text/markdown")
        self.assertTrue(content["text"].startswith("### Zadania"), content["text"])
        self.assertNotIn("```json", content["text"])

    def test_status_resource_is_listed(self):
        server = self.start()
        listing = [item["uri"] for item in server.request("resources/list")["result"]["resources"]]
        self.assertIn(STATUS, listing)


class SessionDirectoryReportTests(SessionResourceCase):
    def test_render_writes_report_also_to_danaco_session_directory(self):
        server = self.start()
        server.call("Report", {"action": "add", "items": [{"kind": "done", "text": "Wpis w katalogu sesji"}]})
        result = server.call("Report", {"action": "render"})
        self.assertFalse(result["isError"], result)
        copy = Path(self.tmp) / "report.md"
        primary = self.session_dir / "reports" / "report.md"
        self.assertTrue(primary.is_file())
        self.assertEqual(copy.read_text(encoding="utf-8"), primary.read_text(encoding="utf-8"))
        self.assertIn("Wpis w katalogu sesji", copy.read_text(encoding="utf-8"))

    def test_export_md_writes_copy_but_html_does_not(self):
        server = self.start()
        server.call("Report", {"action": "export", "export_format": "html"})
        self.assertFalse((Path(self.tmp) / "report.md").exists())
        server.call("Report", {"action": "export", "export_format": "md"})
        self.assertTrue((Path(self.tmp) / "report.md").is_file())


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
