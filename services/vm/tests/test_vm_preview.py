# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/vm/tests/test_vm_preview.py
# Responsibility:   Zdarzenia panelu maszyn podglądu operatora (rodzaj `vm`).
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Zdarzenia panelu maszyn podglądu operatora (rodzaj `vm`): start, stop, status, zrzut ekranu, arkusz i podgląd. Serwer Danaco
w osobnym procesie z mockiem `danaco-vm`; zdarzenia czytane z dziennika podglądu katalogu sesji."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import vm_support as support
from vm_support import Client


class VmPreviewTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        support.install_fake_vm(self.root)
        self.env = support.base_environment(self.root, self.root / "catalog")
        self.client = Client(self.env)

    def tearDown(self) -> None:
        self.client.close()
        self.tmp.cleanup()

    def events(self) -> list[dict]:
        return support.preview_events(self.root)

    def test_start_emits_running_then_ok_with_pool_job_target(self):
        self.client.call("VmLinuxStart", {"job": "sesja1"})
        running, finished = self.events()
        self.assertEqual((running["tool"], running["family"], running["state"], running["target"]), ("VmLinuxStart", "Vm", "running", "linux/sesja1"))
        self.assertEqual((finished["state"], finished["target"]), ("ok", "linux/sesja1"))
        self.assertIn("args: --zadanie sesja1 linux start", finished["summary"])

    def test_invalid_start_arguments_emit_nothing(self):
        answer = self.client.call("VmDesignStudioStart", {"job": "j"})
        self.assertTrue(answer["result"]["isError"])
        self.assertEqual(self.events(), [])

    def test_stop_emits_stopped(self):
        self.client.call("VmWindowsStop", {"job": "j"})
        (event,) = self.events()
        self.assertEqual((event["tool"], event["state"], event["target"]), ("VmWindowsStop", "stopped", "windows/j"))

    def test_status_emits_ok_and_failure_emits_error(self):
        self.client.call("VmAndroidStatus", {"job": "j"})
        failing = Client(dict(self.env, PATH="/usr/bin:/bin"))
        try:
            failing.call("VmLinuxStatus", {"job": "j"})
        finally:
            failing.close()
        ok, error = self.events()
        self.assertEqual((ok["tool"], ok["state"]), ("VmAndroidStatus", "ok"))
        self.assertEqual((error["tool"], error["state"]), ("VmLinuxStatus", "error"))
        self.assertIn("kod wyjścia: 127", error["summary"])

    def test_screenshot_event_carries_png_path(self):
        target = self.root / "screen.png"
        self.client.call("VmWindowsScreenshot", {"job": "j", "path": str(target)})
        (event,) = self.events()
        self.assertEqual((event["tool"], event["state"], event["screenshot"]), ("VmWindowsScreenshot", "ok", str(target)))

    def test_sheet_event_carries_target(self):
        self.client.call("VmDesignStudioSheet", {"job": "j", "target": str(self.root / "sheet")})
        (event,) = self.events()
        self.assertEqual((event["tool"], event["state"], event["sheet"]), ("VmDesignStudioSheet", "ok", str(self.root / "sheet")))

    def test_preview_event_carries_url(self):
        self.client.call("VmDesignStudioPreview", {"job": "j"})
        (event,) = self.events()
        self.assertEqual((event["tool"], event["url"]), ("VmDesignStudioPreview", "http://127.0.0.1:6080/vnc.html"))

    def test_other_operations_emit_nothing(self):
        for name, arguments in (("VmLinuxExec", {"job": "j", "command": "ls"}), ("VmLinuxUpload", {"job": "j", "source_dir": "/tmp"}),
                                ("VmLinuxGet", {"job": "j", "paths": ["a"], "target_dir": "/tmp"}), ("VmLinuxInfo", {})):
            self.client.call(name, arguments)
        self.assertEqual(self.events(), [])

    def test_latest_file_lists_events_newest_first(self):
        self.client.call("VmLinuxStatus", {"job": "j1"})
        self.client.call("VmLinuxStop", {"job": "j2"})
        latest = json.loads((self.root / "preview" / "vm.json").read_text(encoding="utf-8"))
        self.assertEqual([item["tool"] for item in latest], ["VmLinuxStop", "VmLinuxStatus"])

    def test_preview_disabled_by_variable_writes_nothing(self):
        disabled = Client(dict(self.env, DANACO_CODE_MCP_CORE_PREVIEW_ENABLED="0"))
        try:
            disabled.call("VmLinuxStatus", {"job": "j"})
        finally:
            disabled.close()
        self.assertEqual(self.events(), [])


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
