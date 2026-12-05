# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/programs/tests/test_programs_subcategories.py
# Responsibility:   Podkategorie katalogu.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Podkategorie katalogu: kategoria z podziałem zwraca wykaz podkategorii (i programy spoza podziału), pole `subcategory` zwraca
programy podkategorii, nieznana podkategoria daje błąd argumentów."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import programs_support as support
from programs_support import Client, write_json


class SubcategoryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        catalog = support.build_catalog(self.root)
        self.env = support.base_environment(self.root, catalog)
        write_json(self.root / "subcategories.json", {"data": [
            {"key": "data-json", "tool": "DanacoDataJson", "description": "Przetwarzanie danych JSON.", "programs": ["jq"]}]})
        self.client = Client(self.env)

    def tearDown(self) -> None:
        self.client.close()
        self.tmp.cleanup()

    def text(self, arguments: dict) -> str:
        result = self.client.call("ProgramsData", arguments)["result"]
        return "\n".join(block["text"] for block in result["content"] if block["type"] == "text")

    def test_category_lists_subcategories_and_programs_outside_them(self) -> None:
        text = self.text({})
        self.assertIn("- DanacoDataJson: Przetwarzanie danych JSON.", text)
        self.assertIn("Programy spoza podkategorii", text)
        self.assertNotIn("- jq:", text)

    def test_subcategory_returns_its_programs(self) -> None:
        text = self.text({"subcategory": "data-json"})
        self.assertIn("Podkategoria DanacoDataJson (1)", text)
        self.assertIn("- jq:", text)
        self.assertNotIn("csvx", text)
        self.assertEqual(text, self.text({"subcategory": "DanacoDataJson"}))

    def test_unknown_subcategory_is_an_argument_error(self) -> None:
        result = self.client.call("ProgramsData", {"subcategory": "brak"})["result"]
        self.assertTrue(result["isError"])


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
