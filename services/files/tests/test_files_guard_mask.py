# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/files/tests/test_files_guard_mask.py
# Responsibility:   Maskowanie wyników narzędzi jest niezależne od przełącznika obszaru `DANACO_CODE_MCP_CORE_ENABLED`.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Maskowanie wyników narzędzi jest niezależne od przełącznika obszaru `DANACO_CODE_MCP_CORE_ENABLED`: wyłącza je wyłącznie
`DANACO_CODE_MCP_CORE_MASK_RESULTS=0` (`Read`, `SearchContent`, `Bash`). Przełącznik obszaru CORE nadal wyłącza dziennik aktywności."""
from __future__ import annotations

import os
import sys
import unittest
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from unittest import mock


from danaco_core import mcp_core as core
import test_files_mcp as files_base

VALUE = "abcdefghijklmnopqrstuvwxyz123456"
LINE = f"TOKEN={VALUE}\n"
MARKER = "[ZAMASKOWANO"
HEAD = "DANACO_CODE_MCP_CORE_ENABLED"
SWITCH = "DANACO_CODE_MCP_CORE_MASK_RESULTS"


@contextmanager
def variables(**values: str | None) -> Iterator[None]:
    """Środowisko z podanymi zmiennymi; wartość `None` usuwa zmienną."""
    with mock.patch.dict(os.environ):
        for name, value in values.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value
        yield


#: Trzy ustawienia opisane krotką: (opis, zmienne, czy wartość ma pozostać widoczna).
SCENARIOS = (
    ("przełącznik CORE=0 nie wyłącza filtra", {HEAD: "0", SWITCH: None}, False),
    ("MASK_RESULTS=0 wyłącza filtr", {HEAD: "0", SWITCH: "0"}, True),
    ("MASK_RESULTS=0 wyłącza filtr przy włączonym przełączniku CORE", {HEAD: None, SWITCH: "0"}, True),
    ("ustawienia domyślne maskują", {HEAD: None, SWITCH: None}, False),
    ("MASK_RESULTS=1 maskuje", {HEAD: "0", SWITCH: "1"}, False),
    ("nieczytelna wartość MASK_RESULTS zostawia maskowanie", {HEAD: None, SWITCH: "może"}, False),
)


class ReadMaskIndependentTests(files_base.FilesCase):
    def test_read_follows_only_the_mask_switch(self):
        path = self.put("settings.cfg", LINE)
        for description, values, visible in SCENARIOS:
            with self.subTest(description), variables(**values):
                text = self.body("Read", {"file_path": path})
                self.assertEqual(VALUE in text, visible, text)
                self.assertEqual(MARKER in text, not visible, text)

    @unittest.skipUnless(files_base.HAVE_RG, "rg niedostępny")
    def test_grep_follows_only_the_mask_switch(self):
        self.put("settings.cfg", LINE)
        arguments = {"pattern": "TOKEN", "path": str(self.work), "output_mode": "content"}
        for description, values, visible in SCENARIOS:
            with self.subTest(description), variables(**values):
                text = core.strip_mark(self.ok("SearchContent", arguments)["content"][0]["text"])
                self.assertEqual(VALUE in text, visible, text)
                self.assertEqual(MARKER in text, not visible, text)


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
