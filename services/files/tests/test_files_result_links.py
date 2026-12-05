# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/files/tests/test_files_result_links.py
# Responsibility:   Testy bloków `resource_link` w wyniku narzędzia (PW-03).
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy bloków `resource_link` w wyniku narzędzia (PW-03): odnośniki rdzenia (nadwyżka, `save_to`), `ToolResult.links`, serwery krotkowe,
zmienne `DANACO_CODE_MCP_CORE_RESULT_LINKS` i `DANACO_CODE_MCP_CORE_RESULT_LINKS_MAX`, kolejność bloków oraz zasada adresów `danaco://`.

Adresy `danaco://` są emitowane tylko do zasobów zarejestrowanych w procesie (`mcp_resources.is_registered`); moduł zasobów (PW-04)
nie jest częścią tego testu, więc rejestr zastępuje moduł próbny wstawiony do `sys.modules`.
"""
from __future__ import annotations

import os
import re
import sys
import types
import unittest
from pathlib import Path
from unittest import mock


from danaco_core import cache
from danaco_core import mcp_core as core
import test_files_mcp as files_tests
import test_mcp_core as fixtures

BIG = "\n".join(f"wiersz {i:04d} " + "x" * 30 for i in range(1, 3001))
OVERFLOW_PATH = re.compile(r"plik=(\S+?)\]")


def served(*prefixes: str):
    """Zwraca moduł rejestru zasobów obsługujący adresy z podanymi przedrostkami (zamiast `mcp_resources`)."""
    return mock.patch.dict(sys.modules, {"mcp_resources": types.SimpleNamespace(is_registered=lambda uri: uri.startswith(prefixes))})


def links_of(result: dict) -> list[dict]:
    return [block for block in result["content"] if block["type"] == "resource_link"]


def without_paths(text: str) -> str:
    return OVERFLOW_PATH.sub("plik=X]", text)


class LinkCase(files_tests.FilesCase):
    """Klasa uruchamia serwer plików na rdzeniu z małym sufitem wyniku; pliki próbne w katalogu roboczym."""

    def setUp(self) -> None:
        super().setUp()
        patch = mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_RESULT_MAX_CHARS": "500"})
        patch.start()
        self.addCleanup(patch.stop)
        self.big = self.put("big.txt", BIG)


class OverflowLinkTests(LinkCase):
    def test_read_overflow_ends_with_resource_link_after_text(self):
        with served("danaco://overflow/"):
            result = self.result("Read", {"file_path": self.big})
        text = core.strip_mark(result["content"][0]["text"])
        self.assertEqual(result["content"][0]["type"], "text")
        # `Read` ucina wynik sam (wiersz `…[+N L, offset=…]`), a pełną treść zapisuje w pliku podanym w danych (`overflow_file`).
        self.assertRegex(text.split("\n")[-1], r"^…\[\+\d+L, (?:offset=\d+|plik=.+)\]$")
        last = result["content"][-1]
        self.assertEqual(last["type"], "resource_link")
        self.assertTrue(last["uri"].startswith("danaco://overflow/"), last["uri"])
        self.assertEqual(last["name"], Path(result["structuredContent"]["overflow_file"]).name)
        self.assertEqual(last["mimeType"], "text/plain")
        self.assertRegex(last["description"], r"^nadwyżka wyniku \(\d+ wierszy\)$")
        self.assertEqual(list(last), ["type", "uri", "name", "mimeType", "description"])
        self.assertNotIn("links", result["structuredContent"])
        self.assertNotIn("links", str(result["structuredContent"]))

    def test_core_cut_line_with_file_gets_matching_link(self):
        """Test sprawdza ucięcie w rdzeniu (`finalize_text`): wiersz `…[+N L, plik=…]` w tekście i odnośnik do tego samego pliku."""
        server = core.Server("danaco-test-mcp", "9.9", lambda: fixtures.sample_tools(), "Instrukcje próbne.", area="FILES",
                                         emit=self.out.append)
        self.server = server
        with served("danaco://overflow/"):
            result = self.result("danaco_read", {"file_path": "big"})
        text = core.strip_mark(result["content"][0]["text"])
        self.assertRegex(text.split("\n")[-1], r"^…\[\+\d+L, plik=.+\]$")
        last = result["content"][-1]
        self.assertEqual(last["type"], "resource_link")
        self.assertEqual(last["name"], Path(OVERFLOW_PATH.search(text).group(1)).name)
        self.assertEqual(last["uri"], "danaco://overflow/" + last["name"])
        self.assertEqual(last["description"], "nadwyżka wyniku (3001 wierszy)")  # Plik zawiera też wiersz oznaczenia.

    def test_without_registered_resources_links_are_file_uris(self):
        with mock.patch.dict(sys.modules, {"mcp_resources": types.SimpleNamespace(is_registered=lambda uri: False)}):
            registry_off = links_of(self.result("Read", {"file_path": self.big}))
        absent = links_of(self.result("Read", {"file_path": self.big}))
        for blocks in (registry_off, absent):
            self.assertTrue(blocks)
            self.assertTrue(all(block["uri"].startswith("file:///") for block in blocks))
            self.assertEqual(blocks[-1]["uri"], Path(blocks[-1]["uri"][len("file://"):]).as_uri())

    def test_links_disabled_leave_text_and_blocks_unchanged(self):
        with served("danaco://overflow/"):
            enabled = self.result("Read", {"file_path": self.big})
            with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_RESULT_LINKS": "0"}):
                disabled = self.result("Read", {"file_path": self.big})
        self.assertTrue(links_of(enabled))
        self.assertEqual(links_of(disabled), [])
        self.assertEqual([b["type"] for b in disabled["content"]], ["text"])
        self.assertEqual(without_paths(enabled["content"][0]["text"]), without_paths(disabled["content"][0]["text"]))
        self.assertEqual(enabled["content"][0]["text"].count("\n"), disabled["content"][0]["text"].count("\n"))

    def test_error_response_has_no_links(self):
        result = self.result("Read", {"file_path": str(self.work / "missing.txt")})
        self.assertTrue(result["isError"])
        self.assertEqual(links_of(result), [])

    def test_unreadable_values_of_variables_fall_back_to_defaults(self):
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_RESULT_LINKS": "?", "DANACO_CODE_MCP_CORE_RESULT_LINKS_MAX": "dużo"}):
            self.assertTrue(links_of(self.result("Read", {"file_path": self.big})))


class SaveToLinkTests(LinkCase):
    def test_relative_save_to_is_session_resource(self):
        self.put("a.txt", "x")
        with served("danaco://session/"):
            result = self.ok("SearchFile", {"pattern": "*.txt", "path": str(self.work), "save_to": "list.txt"})
        saved = self.root / "out" / files_tests.SESSION / "files" / "list.txt"
        link = links_of(result)[-1]
        self.assertEqual(link["uri"], "danaco://session/files/list.txt")
        self.assertEqual(link["name"], "list.txt")
        self.assertRegex(link["description"], r"^zapis save_to \(\d+ B\)$")
        self.assertTrue(saved.is_file())
        self.assertEqual(result["content"][0]["type"], "text")
        self.assertNotIn("links", result["structuredContent"])

    def test_relative_save_to_without_registry_is_file_uri(self):
        self.put("a.txt", "x")
        result = self.ok("SearchFile", {"pattern": "*.txt", "path": str(self.work), "save_to": "list.txt"})
        self.assertEqual(links_of(result)[-1]["uri"], (self.root / "out" / files_tests.SESSION / "files" / "list.txt").as_uri())

    def test_absolute_save_to_in_roots_is_file_uri(self):
        self.put("a.txt", "x")
        target = self.root / "abs"
        with served("danaco://session/", "danaco://overflow/"), mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_SAVE_TO_ROOTS": str(target)}):
            result = self.ok("SearchFile", {"pattern": "*.txt", "path": str(self.work), "save_to": str(target / "list.txt")})
        self.assertEqual(links_of(result)[-1]["uri"], (target / "list.txt").as_uri())

    def test_collision_suffix_is_part_of_the_link(self):
        self.put("a.txt", "x")
        with served("danaco://session/"):
            self.ok("SearchFile", {"pattern": "*.txt", "path": str(self.work), "save_to": "dup.txt"})
            result = self.ok("SearchFile", {"pattern": "*.txt", "path": str(self.work), "save_to": "dup.txt"})
        self.assertEqual(links_of(result)[-1]["uri"], "danaco://session/files/dup-2.txt")

    def test_max_one_keeps_core_overflow_link_first(self):
        arguments = {"file_path": self.big, "save_to": "large.txt"}
        with served("danaco://session/", "danaco://overflow/"):
            both = links_of(self.ok("Read", arguments))
            with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_RESULT_LINKS_MAX": "1"}):
                one = links_of(self.ok("Read", {**arguments, "save_to": "large2.txt"}))
        self.assertGreaterEqual(len(both), 2)
        self.assertTrue(both[0]["uri"].startswith("danaco://overflow/"))
        self.assertTrue(both[-1]["uri"].startswith("danaco://session/files/large"))
        self.assertEqual(len(one), 1)
        self.assertTrue(one[0]["uri"].startswith("danaco://overflow/"))


class BlockOrderTests(files_tests.FilesCase):
    def test_image_block_precedes_links(self):
        path = self.put("obraz.png", files_tests.png_bytes())
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_FILES_READ_IMAGE_MODE": "block"}), served("danaco://session/"):
            result = self.ok("Read", {"file_path": path, "save_to": ""})
            plain = self.ok("Read", {"file_path": path})
        self.assertEqual([b["type"] for b in plain["content"]], ["text", "image", "resource_link"])  # Odnośnik wskazuje plik źródłowy obrazu.
        self.assertEqual([b["type"] for b in result["content"]][:2], ["text", "image"])


def tool_set(links: list[dict] | None = None, count: int = 0):
    """Zwraca narzędzia próbne: `ToolSpec` z odnośnikami własnymi oraz narzędzia krotkowe (tekst, tekst z danymi)."""

    def spec_handler(arg, ctx):
        result = core.ToolResult(data={"n": 1}, text="treść", blocks=[{"type": "image", "data": "AA==", "mimeType": "image/png"}],
                                 etag=cache.etag("treść") if arg.get("etag") else "")
        for item in links or []:
            result.add_link(item["uri"], item.get("description", ""))
        for number in range(count):
            result.add_link(f"/tmp/result-{number}.json", f"plik {number}")
        if arg.get("fail"):
            raise core.ToolError("not_found", "brak")
        return result

    def pair(arg):
        return "tekst krotki", {"ok": True, "links": [core.link_item("/tmp/krotka.csv", "wyjście zadania")]}

    def plain(arg):
        core.add_call_link("/tmp/zwykly.txt", "plik zwykły")
        return "tekst zwykły"

    def boom(arg):
        core.add_call_link("/tmp/boom.txt", "plik")
        return "błąd narzędzia", {"ok": False, "links": [core.link_item("/tmp/boom.txt", "plik")]}

    def big(arg):
        return core.deliver("\n".join(f"wiersz {i}" for i in range(2000)), "krotka")

    schema = core.schema({"etag": {"type": "boolean", "description": "Etag. Domyślnie nie."}, "fail": {"type": "boolean", "description": "Błąd. Domyślnie nie."}})
    return {
        "danaco_links": core.ToolSpec("danaco_links", spec_handler, "Odnośniki", "Zwraca odnośniki.", schema["properties"], [], {}, {}, "read",
                                    common=["verbosity", "unchanged_since"]),
        "danaco_pair": (pair, "Para", "Para.", core.schema({}), {}, None),
        "danaco_plain": (plain, "Zwykły", "Zwykły.", core.schema({}), {}, None),
        "danaco_boom": (boom, "Błąd", "Błąd.", core.schema({}), {}, None),
        "danaco_big": (big, "Duży", "Duży.", core.schema({}), {}, None),
    }


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
