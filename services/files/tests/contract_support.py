# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/files/tests/contract_support.py
# Responsibility:   Reguły kontraktu opisu i schematu jednego narzędzia MCP (port `ContractMixin` z testu kontraktu źródła).
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Reguły kontraktu opisu i schematu jednego narzędzia MCP (port `ContractMixin` z testu kontraktu źródła).

Nazwa narzędzia po zbudowaniu musi spełniać reguły nazewnictwa z taksonomii nazw (`danaco_core.naming`), a pełna nazwa `mcp__Danaco__<Narzędzie>`
zawiera wyłącznie znaki `[a-zA-Z0-9_-]` i najwyżej 64 znaki.
"""
from __future__ import annotations

import re
import unittest

from danaco_core import mcp_core as core
from danaco_core import naming

SENTENCE = re.compile(r"^[A-ZĄĆĘŁŃÓŚŹŻ].*[.)]$")


class ContractMixin(unittest.TestCase):
    """Reguły kontraktu jednego narzędzia; `legacy` zwalnia z reguł nowszych."""

    def check_tool(self, server: str, tool: dict, legacy: bool) -> None:
        name = tool["name"]
        self.assertRegex(f"mcp__{server}__{name}", r"^[a-zA-Z0-9_-]{1,64}$")
        self.assertRegex(name, r"^[A-Z][A-Za-z0-9]*$", name)
        self.assertTrue(naming.family(name) or name in naming.BARE, name)
        description = tool["description"]
        self.assertLessEqual(len(description), core.DESCRIPTION_MAX_CHARS, name)
        self.assertLessEqual(len(description.split("\n", 1)[0]), 160, name)
        self.assertIn("# Instrukcje", description, name)
        self.assertRegex(description, r"NIE|NIGDY", name)
        self.assertTrue(tool["title"], name)
        self.assertIn("readOnlyHint", tool["annotations"], name)
        schema = tool["inputSchema"]
        self.assertEqual(schema["type"], "object")
        self.assertIs(schema["additionalProperties"], False, name)
        for field, definition in schema["properties"].items():
            where = f"{name}.{field}"
            self.assertTrue(definition.get("description"), where)
            self.assertRegex(definition["description"], SENTENCE, where)
            if not legacy:
                self.assertIn(definition.get("type"), ("string", "integer", "number", "boolean", "array", "object"), where)
                if field not in schema.get("required", []):
                    self.assertIn("Domyślnie", definition["description"], where)
            else:
                self.assertNotEqual(definition.get("type"), "object", where)
            if field in core.COMMON_FIELDS or field == "result_format":
                self.assertLessEqual(len(definition["description"]), 80, where)
        for field in schema.get("required", []):
            self.assertIn(field, schema["properties"], f"{name}: wymagane pole {field} bez definicji")
        output = tool.get("outputSchema")
        if output:
            self.assertEqual(output["type"], "object", name)
            if not legacy:
                self.assertEqual(output["required"], ["ok"], name)
                self.assertTrue({"ok", "meta", "digest", "saved_to", "unchanged", "etag", "next_cursor", "error"} <= set(output["properties"]))
        if not legacy:
            self.assertEqual(len(re.findall(r"^# Instrukcje", description, re.MULTILINE)), 1, name)

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
