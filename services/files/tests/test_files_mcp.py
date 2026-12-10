# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/files/tests/test_files_mcp.py
# Responsibility:   Testy programu Files.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy programu Files: ładowanie i kontrakt narzędzi, `Read`, `SearchFile`, `SearchContent`, `Stat`,
rejestr odczytów, obrona ścieżek chronionych (w tym `..` i dowiązania symboliczne), obrazy i PDF oraz czysty wynik.

Serwer działa w procesie testu na rdzeniu `mcp_core` (odpowiedzi trafiają do listy) oraz jako podproces stdio.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock


from danaco_files import ops
from danaco_files import read_tools as tools
from danaco_files import state
from danaco_core import mcp_core as core
from danaco_core import mcp_call_state
from danaco_core import mcp_settings
from danaco_core import mcp_environment
from danaco_files import program as files_program
import test_files_read_tools as read_tests
import test_mcp_core as fixtures
import contract_support as contract

ROOT = Path(__file__).resolve().parents[3]
ENTRYPOINT = ROOT / "services" / "server" / "src" / "mcp_server.py"

READ_TOOLS = {"Read", "SearchFile", "SearchContent", "Stat"}
HAVE_RG = bool(ops.find_program("rg"))
png_bytes = read_tests.png_bytes
SECRET = "SECRET-CONTENT-OF-KEY"
SESSION = "sess-files"
ETAG_LINE = re.compile(r"\A@ etag=[0-9a-f]+(\n|\Z)")


def strip_etag(text: str) -> str:
    """Treść wyniku bez pierwszego wiersza `@ etag=…`, który narzędzia odczytu dodają w trybie domyślnym."""
    return ETAG_LINE.sub("", text, count=1)


class ContractChecker(contract.ContractMixin, unittest.TestCase):
    """Klasa stosuje reguły kontraktu narzędzia (test_tool_contract) do definicji z tego serwera."""

    def runTest(self) -> None:
        """Metoda jest wymagana przez unittest.TestCase przy tworzeniu instancji bez nazwy metody."""


class FilesCase(fixtures.ServerCase):
    """Serwer plików na rdzeniu; katalog roboczy testu to `self.work`."""

    def setUp(self) -> None:
        super().setUp()
        extra = mock.patch.dict(os.environ, {"DANACO_CODE_MCP_FILES_STATE_DIR": str(self.root / "state"), "CLAUDE_CODE_SESSION_ID": SESSION})
        extra.start()
        self.addCleanup(extra.stop)
        self.server = core.Server("Danaco", "test", tools.tool_specs, "instructions", area="FILES", emit=self.out.append)
        self.work = self.root / "work"
        self.work.mkdir()

    def put(self, name: str, data: bytes | str) -> str:
        path = self.work / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data if isinstance(data, bytes) else data.encode("utf-8"))
        return str(path)

    def ok(self, name: str, arguments: dict) -> dict:
        result = self.result(name, arguments)
        self.assertFalse(result["isError"], core.strip_mark(result["content"][0]["text"]))
        return result

    def body(self, name: str, arguments: dict) -> str:
        return strip_etag(core.strip_mark(self.ok(name, arguments)["content"][0]["text"]))

    def error_code(self, name: str, arguments: dict) -> str:
        result = self.result(name, arguments)
        self.assertTrue(result["isError"], core.strip_mark(result["content"][0]["text"]))
        return result["structuredContent"]["error"]["code"]

    def relative(self, text: str) -> str:
        return text.replace(f"{self.work}/", "")


class LoaderAndContractTests(unittest.TestCase):
    def setUp(self) -> None:
        patch = mock.patch.object(mcp_settings, "READ_TOOL", mcp_settings.READ_TOOL)
        patch.start()
        self.addCleanup(patch.stop)

    def test_program_is_registered_and_exposes_all_tools(self):
        info = files_program.program()
        self.assertEqual(info.key, "files")
        files_program._LOADED = None
        self.assertEqual(set(files_program.load_tools()), READ_TOOLS | {"Write", "Edit", "NotebookEdit"})
        self.assertEqual(set(info.tool_names()), READ_TOOLS | {"Write", "Edit", "NotebookEdit"})

    def test_duplicate_tool_name_in_two_modules_is_rejected(self):
        files_program._LOADED = None
        with mock.patch.object(files_program, "TOOL_MODULES", (files_program.read_tools, files_program.read_tools)):
            with self.assertRaises(RuntimeError):
                files_program.load_tools()
        files_program._LOADED = None

    def test_read_hint_names_the_built_tool(self):
        files_program.program()
        with mock.patch.dict(os.environ):
            for name in mcp_environment.env_names("DANACO_CODE_MCP_CORE_READ_TOOL"):
                os.environ.pop(name, None)
            self.assertEqual(core.read_tool_hint(), "mcp__Danaco__Read")

    def test_tool_definitions_follow_contract_on_every_schema_level(self):
        checker = ContractChecker()
        for level in ("basic", "standard", "full"):
            for spec in tools.tool_specs().values():
                with self.subTest(level=level, tool=spec.name):
                    checker.check_tool("Danaco", spec.definition(level), False)

    def test_builtin_field_names_are_kept(self):
        specs = tools.tool_specs()
        read = specs["Read"].definition("full")["inputSchema"]
        self.assertTrue({"file_path", "offset", "limit", "ranges", "tail", "around", "paths", "syntax", "max_chars"} <= set(read["properties"]))
        grep = specs["SearchContent"].definition("full")["inputSchema"]["properties"]
        self.assertTrue({"pattern", "path", "glob", "type", "output_mode", "-A", "-B", "-C", "-i", "-n", "multiline", "head_limit", "offset"} <= set(grep))
        glob = specs["SearchFile"].definition("full")["inputSchema"]
        self.assertEqual(glob["required"], ["pattern"])
        self.assertTrue({"pattern", "path"} <= set(glob["properties"]))
        for spec in specs.values():
            self.assertTrue(spec.definition()["annotations"]["readOnlyHint"])

    def test_basic_level_hides_extension_fields(self):
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_SCHEMA_LEVEL": "basic"}):
            properties = tools.tool_specs()["Read"].definition()["inputSchema"]["properties"]
        self.assertEqual(set(properties) - {"verbosity"}, {"file_path", "offset", "limit"})

    def test_process_speaks_protocol_over_stdio(self):
        requests = [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
                    {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
                    {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                     "params": {"name": "Stat", "arguments": {"paths": [str(ROOT / "deploy" / "servers.tsv")]}}}]
        environment = {name: value for name, value in os.environ.items() if not name.startswith(("DANACO_CODE_MCP_", "DANACO_CODE_MCP_"))}
        done = subprocess.run([sys.executable, str(ENTRYPOINT)], input="\n".join(json.dumps(m) for m in requests) + "\n",
                              text=True, capture_output=True, env=environment, timeout=60, check=True)
        replies = {json.loads(line)["id"]: json.loads(line) for line in done.stdout.splitlines()}
        self.assertEqual(replies[1]["result"]["serverInfo"]["name"], "Danaco")
        self.assertLessEqual(READ_TOOLS, {t["name"] for t in replies[2]["result"]["tools"]})
        self.assertIn("servers.tsv", core.strip_mark(replies[3]["result"]["content"][0]["text"]))


class ProcessImageTests(unittest.TestCase):
    def test_image_block_is_delivered_by_the_real_server_process(self):
        with tempfile.TemporaryDirectory() as directory:
            image = Path(directory) / "a.png"
            image.write_bytes(png_bytes(5, 3))
            request = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "Read", "arguments": {"file_path": str(image)}}}
            environment = {name: value for name, value in os.environ.items() if not name.startswith(("DANACO_CODE_MCP_", "DANACO_CODE_MCP_"))}
            environment.update(TMPDIR=directory)
            done = subprocess.run([sys.executable, str(ENTRYPOINT)], input=json.dumps(request) + "\n", text=True,
                                  capture_output=True, env=environment, timeout=60, check=True)
        content = json.loads(done.stdout.splitlines()[0])["result"]["content"]
        self.assertEqual([block["type"] for block in content], ["text", "image", "resource_link"])  # Odnośnik file:// wskazuje plik źródłowy obrazu.
        self.assertEqual(base64.b64decode(content[1]["data"]), png_bytes(5, 3))


class ReadTextTests(FilesCase):
    def test_numbered_lines_clean_text_and_structured_header(self):
        path = self.put("a.txt", "first\nsecond\nthird\n")
        result = self.ok("Read", {"file_path": path})
        self.assertEqual(strip_etag(core.strip_mark(result["content"][0]["text"])), "1\tfirst\n2\tsecond\n3\tthird")
        self.assertEqual(core.strip_mark(result["content"][0]["text"]).split("\n")[0], f"@ etag={result['structuredContent']['etag']}")
        data = result["structuredContent"]
        self.assertEqual((data["lines"], data["encoding"], data["eol"], data["byte_order_mark"], data["next_offset"]), (3, "utf-8", "lf", False, 0))
        self.assertEqual(data["sha256"], hashlib.sha256(b"first\nsecond\nthird\n").hexdigest())
        for forbidden in ("sha256", "mtime", "utf-8", "elapsed"):
            self.assertNotIn(forbidden, core.strip_mark(result["content"][0]["text"]))
        self.assertEqual(core.lint_text(core.strip_mark(result["content"][0]["text"])), [])

    def test_every_read_is_registered_for_the_session(self):
        path = self.put("a.txt", "x\ny\n")
        self.assertIsNone(state.get_read(SESSION, path))
        self.ok("Read", {"file_path": path, "offset": 2, "limit": 1})
        entry = state.get_read(SESSION, path)
        self.assertEqual(entry["sha256"], hashlib.sha256(b"x\ny\n").hexdigest())
        self.assertAlmostEqual(entry["mtime"], os.stat(path).st_mtime, places=3)
        self.assertTrue(entry["partial"])
        self.ok("Read", {"file_path": path})
        self.assertFalse(state.get_read(SESSION, path)["partial"])

    def test_default_limit_and_next_offset_paging(self):
        path = self.put("big.txt", "".join(f"w{i}\n" for i in range(1, 51)))
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_FILES_READ_MAX_LINES": "20"}):
            result = self.ok("Read", {"file_path": path})
        text = strip_etag(core.strip_mark(result["content"][0]["text"]))
        self.assertTrue(text.startswith("1\tw1\n"))
        self.assertEqual(text.split("\n")[-1], "…[+30L, offset=21]")
        self.assertEqual(result["structuredContent"]["next_offset"], 21)
        explicit = self.body("Read", {"file_path": path, "offset": 21, "limit": 5})
        self.assertEqual(explicit, "21\tw21\n22\tw22\n23\tw23\n24\tw24\n25\tw25")

    def test_char_budget_cuts_on_line_boundary_and_stores_overflow_file(self):
        path = self.put("long.txt", "".join(f"line number {i:04d} " + "x" * 40 + "\n" for i in range(1, 400)))
        result = self.ok("Read", {"file_path": path, "max_chars": 1000})
        text = core.strip_mark(result["content"][0]["text"])
        self.assertLessEqual(len(text), 1000)
        lines = text.split("\n")
        self.assertRegex(lines[-1], r"^…\[\+\d+L, offset=\d+\]$")
        next_offset = int(lines[-1].rsplit("=", 1)[1].rstrip("]"))
        self.assertEqual(result["structuredContent"]["next_offset"], next_offset)
        self.assertTrue(lines[-2].startswith(f"{next_offset - 1}\t"))
        overflow = Path(result["structuredContent"]["overflow_file"])
        self.assertEqual(overflow.stat().st_mode & 0o777, 0o600)
        self.assertIn("line number 0399", overflow.read_text(encoding="utf-8"))

    def test_ranges_tail_around_and_symbol(self):
        path = self.put("src.py", "import os\n\nclass A:\n    def f(self):\n        return 1\n\ndef g():\n    return 2\n")
        self.assertEqual(self.body("Read", {"file_path": path, "ranges": [[1, 1], [7, 8]]}), "1\timport os\n7\tdef g():\n8\t    return 2")
        self.assertEqual(self.body("Read", {"file_path": path, "tail": 2}), "7\tdef g():\n8\t    return 2")
        self.assertEqual(self.body("Read", {"file_path": path, "around": {"pattern": "return 2", "context": 1}}), "7\tdef g():\n8\t    return 2")
        self.assertEqual(self.body("Read", {"file_path": path, "symbol": "A.f"}), "4\t    def f(self):\n5\t        return 1")
        self.assertEqual(self.error_code("Read", {"file_path": path, "symbol": "absent_symbol"}), "no_match")
        self.assertEqual(self.error_code("Read", {"file_path": path, "tail": 2, "ranges": [[1, 2]]}), "invalid_argument")
        self.assertEqual(self.error_code("Read", {"file_path": path, "around": {"pattern": "no-such-text"}}), "no_match")

    def test_outline_header_only_json_path_and_numbers_off(self):
        python_file = self.put("m.py", "class K:\n    def a(self): pass\n\ndef b(): pass\n")
        outline = self.body("Read", {"file_path": python_file, "syntax": "outline"})
        self.assertEqual(outline.split("\n"), ["1-2\tclass K", "2\t  def a(self)", "4\tdef b()"])
        header = self.body("Read", {"file_path": python_file, "header_only": True})
        self.assertRegex(header, r"^kind=text size=\d+ mtime=\S+ encoding=utf-8 eol=lf lines=4 sha256=[0-9a-f]{8}$")
        json_file = self.put("d.json", json.dumps({"a": {"b": [{"c": 1}, {"c": 2}]}, "k": "v"}))
        self.assertEqual(self.body("Read", {"file_path": json_file, "json_path": "a.b[1]"}), '{\n  "c": 2\n}')
        self.assertIn('"a": "{…1}"', self.body("Read", {"file_path": json_file, "json_depth": 1}))
        self.assertEqual(self.error_code("Read", {"file_path": json_file, "json_path": "a.x"}), "no_match")
        self.assertEqual(self.body("Read", {"file_path": python_file, "numbers": False, "limit": 1}), "class K:")

    def test_outline_first_applies_only_to_plain_reads_above_threshold(self):
        path = self.put("c.py", "".join(f"def f{i}(): pass\n" for i in range(30)))
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_FILES_READ_OUTLINE_THRESHOLD": "10"}):
            self.assertEqual(self.body("Read", {"file_path": path}).split("\n")[0], "1\tdef f0()")
            self.assertEqual(self.body("Read", {"file_path": path, "limit": 1}), "1\tdef f0(): pass")
        self.assertEqual(self.body("Read", {"file_path": path, "outline_first": True}).split("\n")[0], "1\tdef f0()")
        self.assertEqual(self.body("Read", {"file_path": path, "limit": 2}), "1\tdef f0(): pass\n2\tdef f1(): pass")

    def test_batch_groups_known_hashes_and_per_file_errors(self):
        first, second = self.put("a.txt", "AAA\n"), self.put("b.txt", "BBB\n")
        absent = str(self.work / "missing-file.txt")
        sha_first = hashlib.sha256(b"AAA\n").hexdigest()
        result = self.ok("Read", {"file_path": first, "paths": [second, absent], "known": {first: sha_first[:10]}})
        lines = strip_etag(core.strip_mark(result["content"][0]["text"])).split("\n")
        self.assertEqual(lines[:5], [first, f"  = {sha_first[:8]}", second, "  1\tBBB", absent])
        self.assertTrue(lines[5].startswith("  ERR not_found: "))
        self.assertEqual(result["structuredContent"]["files_read"], 2)
        self.assertEqual(state.get_read(SESSION, first)["sha256"], sha_first)

    def test_batch_is_limited_to_twenty_files(self):
        paths = [self.put(f"f{i}.txt", "x") for i in range(21)]
        self.assertEqual(self.error_code("Read", {"file_path": paths[0], "paths": paths[1:]}), "invalid_argument")

    def test_diff_since_returns_only_changes(self):
        path = self.put("d.txt", "a\nb\nc\n")
        self.ok("Read", {"file_path": path})
        sha = hashlib.sha256(b"a\nb\nc\n").hexdigest()
        self.assertEqual(self.body("Read", {"file_path": path, "diff_since": sha[:8]}), f"= {sha[:8]}")
        Path(path).write_text("a\nB\nc\n", encoding="utf-8")
        diff = self.body("Read", {"file_path": path, "diff_since": "last"}).split("\n")
        self.assertIn("-b", diff)
        self.assertIn("+B", diff)
        self.assertNotIn("1\ta", diff)
        text = self.body("Read", {"file_path": self.put("o.txt", "x\n"), "diff_since": "last"})
        self.assertIn("warn: brak migawki", text)
        self.assertIn("1\tx", text)

    def test_unchanged_since_returns_equals_line_and_no_content(self):
        path = self.put("u.txt", "content\n")
        etag = self.ok("Read", {"file_path": path})["structuredContent"]["etag"]
        again = self.ok("Read", {"file_path": path, "unchanged_since": etag})
        self.assertEqual(core.strip_mark(again["content"][0]["text"]), f"= {etag}")
        self.assertTrue(again["structuredContent"]["unchanged"])
        Path(path).write_text("changed\n", encoding="utf-8")
        self.assertEqual(self.body("Read", {"file_path": path, "unchanged_since": etag}), "1\tchanged")
        self.assertEqual(state.get_read(SESSION, path)["sha256"], hashlib.sha256(b"changed\n").hexdigest())

    def test_encodings_byte_order_mark_crlf_and_explicit_encoding(self):
        crlf = self.ok("Read", {"file_path": self.put("c.txt", b"\xef\xbb\xbfone\r\ntwo\r\n")})
        self.assertEqual(strip_etag(core.strip_mark(crlf["content"][0]["text"])), "1\tone\n2\ttwo")
        self.assertEqual((crlf["structuredContent"]["byte_order_mark"], crlf["structuredContent"]["eol"]), (True, "crlf"))
        cp1250 = self.ok("Read", {"file_path": self.put("p.txt", "zażółć gęślą\n".encode("cp1250"))})
        self.assertEqual(strip_etag(core.strip_mark(cp1250["content"][0]["text"])), "1\tzażółć gęślą")
        self.assertEqual(cp1250["structuredContent"]["encoding"], "cp1250")
        iso = self.put("i.txt", "zażółć\n".encode("iso-8859-2"))
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_SCHEMA_LEVEL": "full"}):
            self.assertEqual(self.body("Read", {"file_path": iso, "encoding": "iso-8859-2"}), "1\tzażółć")
            self.assertEqual(self.error_code("Read", {"file_path": iso, "encoding": "no-such-codec"}), "invalid_argument")
        utf16 = self.ok("Read", {"file_path": self.put("u.txt", "zażółć\n".encode("utf-16"))})
        self.assertEqual(strip_etag(core.strip_mark(utf16["content"][0]["text"])), "1\tzażółć")
        self.assertEqual(utf16["structuredContent"]["encoding"], "utf-16le")

    def test_long_lines_are_truncated_with_marker(self):
        path = self.put("l.txt", "a" * 6000 + "\nshort\n")
        self.assertEqual(self.body("Read", {"file_path": path, "limit": 1}), "1\t" + "a" * 4000 + "…[+2000 zn.]")
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_SCHEMA_LEVEL": "full"}):
            self.assertEqual(self.body("Read", {"file_path": path, "limit": 1, "max_columns": 50}), "1\t" + "a" * 50 + "…[+5950 zn.]")

    def test_empty_file_offset_past_end_directory_and_missing_path(self):
        self.assertEqual(self.body("Read", {"file_path": self.put("e.txt", "")}), "0L")
        self.assertEqual(self.error_code("Read", {"file_path": self.put("s.txt", "a\nb\n"), "offset": 9}), "invalid_argument")
        self.assertEqual(self.error_code("Read", {"file_path": str(self.work)}), "invalid_argument")
        self.assertEqual(self.error_code("Read", {"file_path": str(self.work / "missing-file.txt")}), "not_found")

    def test_binary_file_is_reported_without_dumping_bytes(self):
        binary = self.put("b.bin", b"\x00\x01\x02\x03BINARY-BYTES" + bytes(range(256)))
        result = self.result("Read", {"file_path": binary})
        text = core.strip_mark(result["content"][0]["text"])
        self.assertEqual(result["structuredContent"]["error"]["code"], "binary")
        self.assertNotIn("BINARY-BYTES", text)
        self.assertNotIn("\x00", text)
        self.assertIsNone(state.get_read(SESSION, binary))

    def test_notebook_shown_as_cells_without_output_dump(self):
        notebook = json.dumps({"cells": [{"cell_type": "code", "source": "print(1)", "outputs": [{"output_type": "stream", "text": "HUGE-OUTPUT"}]}]})
        text = self.body("Read", {"file_path": self.put("n.ipynb", notebook)})
        self.assertEqual(text, "[komórka 0 code]\nprint(1)\n[wyjść: 1 (stream)]")

    def test_file_above_size_limit_is_refused_with_hint(self):
        path = self.put("h.txt", "x" * 100)
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_FILES_READ_FULL_MAX_BYTES": "50"}):
            self.assertEqual(self.error_code("Read", {"file_path": path}), "too_large")
            self.assertRegex(self.body("Read", {"file_path": path, "header_only": True}), r"^kind=text size=100 ")

    def test_missing_arguments_and_unknown_field(self):
        self.assertEqual(self.error_code("Read", {"offset": 1}), "invalid_argument")
        result = self.result("Read", {"file_path": "/x", "unknown_field": 1})
        self.assertTrue(result["isError"])
        self.assertIn("unknown_field", core.strip_mark(result["content"][0]["text"]))


class ProtectedPathTests(FilesCase):
    """Luka sekretów: odmowa w narzędziu bez ujawnienia treści dla ścieżki bezpośredniej, `..` i dowiązania."""

    def setUp(self) -> None:
        super().setUp()
        self.secret = self.put(".sekrety/key.txt", SECRET)
        self.ssh = self.put(".ssh/id_rsa", f"-----BEGIN OPENSSH PRIVATE KEY-----\n{SECRET}\n-----END OPENSSH PRIVATE KEY-----\n")
        self.gnupg = self.put(".gnupg/pubring.kbx", SECRET)
        self.link_dir = self.work / "link-dir"
        self.link_dir.symlink_to(self.work / ".sekrety")
        self.link_file = self.work / "link.txt"
        self.link_file.symlink_to(self.secret)
        self.public = self.put("public.txt", "public content\n")

    def assert_denied(self, name: str, arguments: dict) -> None:
        result = self.result(name, arguments)
        self.assertTrue(result["isError"], f"{name} {arguments}: {result['content'][0]['text']}")
        self.assertEqual(result["structuredContent"]["error"]["code"], "protected_path")
        serialized = json.dumps(result, ensure_ascii=False)
        self.assertNotIn(SECRET, serialized)
        self.assertNotIn("PRIVATE KEY", serialized)

    def test_read_denies_direct_dotdot_and_symlink_paths(self):
        for path in (self.secret, self.ssh, self.gnupg, str(self.work / "x" / ".." / ".sekrety" / "key.txt"), str(self.link_dir / "key.txt"),
                     str(self.link_file)):
            with self.subTest(path=path):
                self.assert_denied("Read", {"file_path": path})
        self.assertEqual(self.body("Read", {"file_path": self.public}), "1\tpublic content")

    def test_read_registers_nothing_for_denied_paths(self):
        self.result("Read", {"file_path": self.secret})
        self.assertIsNone(state.get_read(SESSION, self.secret))

    def test_batch_read_denies_only_protected_entries(self):
        result = self.ok("Read", {"file_path": self.public, "paths": [self.secret]})
        text = core.strip_mark(result["content"][0]["text"])
        self.assertIn("public content", text)
        self.assertIn("ERR protected_path", text)
        self.assertNotIn(SECRET, text)
        self.assertEqual(result["structuredContent"]["files_read"], 1)

    def test_protected_error_does_not_reveal_existence(self):
        existing = core.strip_mark(self.result("Read", {"file_path": self.secret})["content"][0]["text"])
        absent = core.strip_mark(self.result("Read", {"file_path": str(self.work / ".sekrety" / "missing.txt")})["content"][0]["text"])
        self.assertEqual(existing, absent)

    def test_glob_denies_protected_root_and_hides_protected_entries(self):
        self.assert_denied("SearchFile", {"pattern": "*", "path": str(self.work / ".sekrety")})
        self.assert_denied("SearchFile", {"pattern": "*", "path": str(self.link_dir)})
        result = self.ok("SearchFile", {"pattern": "**/*", "path": str(self.work), "include_hidden": True})
        text = core.strip_mark(result["content"][0]["text"])
        self.assertIn(self.public, text)
        for hidden in ("key.txt", "id_rsa", "pubring.kbx"):
            self.assertNotIn(hidden, text)
        self.assertGreaterEqual(result["structuredContent"]["hidden_by_policy"], 1)

    @unittest.skipUnless(HAVE_RG, "rg niedostępny")
    def test_grep_denies_protected_roots_and_excludes_protected_hits(self):
        for path in (self.secret, str(self.work / ".sekrety"), self.ssh, str(self.link_dir), str(self.link_file)):
            with self.subTest(path=path):
                self.assert_denied("SearchContent", {"pattern": "SECRET", "path": path, "output_mode": "content"})
        self.put("public2.txt", f"{SECRET}-public\n")
        text = self.body("SearchContent", {"pattern": "SECRET", "path": str(self.work), "output_mode": "content"})
        self.assertIn("public2.txt", text)
        for hidden in (".sekrety", ".ssh", ".gnupg", "id_rsa", "key.txt"):
            self.assertNotIn(hidden, text)
        self.assert_denied("SearchContent", {"pattern": "SECRET", "paths": [self.secret, self.public]})

    @unittest.skipUnless(HAVE_RG, "rg niedostępny")
    def test_grep_result_filter_works_when_command_exclusion_is_missing(self):
        self.put("public3.txt", "SECRET-in-public\n")
        with mock.patch("danaco_core.mcp_guard.exclusion_globs", return_value=[]):
            text = self.body("SearchContent", {"pattern": "SECRET", "path": str(self.work), "output_mode": "content"})
        self.assertIn("public3.txt", text)
        self.assertNotIn("key.txt", text)

    def test_stat_reports_protected_without_metadata(self):
        result = self.ok("Stat", {"paths": [self.public, self.secret, str(self.link_file)]})
        lines = core.strip_mark(result["content"][0]["text"]).split("\n")
        self.assertTrue(lines[0].startswith(self.public + "\tf\t"))
        self.assertEqual(lines[1], f"{self.secret}\tprotected")
        self.assertEqual(lines[2], f"{self.link_file}\tprotected")
        self.assertEqual(result["structuredContent"]["hidden_by_policy"], 2)
        self.assert_denied("Stat", {"paths": [self.secret]})

    def test_extra_protected_paths_from_environment(self):
        other = self.put("private/data.txt", "private\n")
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_FILES_PATHS_PROTECTED": str(self.work / "private")}):
            self.assert_denied("Read", {"file_path": other})
            self.assertNotIn("data.txt", self.body("SearchFile", {"pattern": "**/*", "path": str(self.work)}))

    def test_denied_attempts_are_audited_without_content(self):
        self.result("Read", {"file_path": self.secret})
        audit = Path(os.environ["DANACO_CODE_MCP_CORE_AUDIT_FILE"]).read_text(encoding="utf-8")
        self.assertIn('"decision":"deny"', audit)
        self.assertNotIn(SECRET, audit)
        self.assertNotIn(self.secret, audit)


class GlobToolTests(FilesCase):
    def build(self) -> None:
        for name, age in (("a.py", 300), ("src/b.py", 200), ("src/c.py", 100), ("src/d.txt", 50), ("z/e.py", 10)):
            path = self.put(name, name)
            stamp = time.time() - age
            os.utime(path, (stamp, stamp))

    def names(self, **arguments) -> list[str]:
        text = self.body("SearchFile", {"path": str(self.work), **arguments})
        return [os.path.relpath(path, self.work) for path in text.split("\n") if not path.startswith("…[")]

    def test_sorted_newest_first_clean_lines_and_counts(self):
        self.build()
        result = self.ok("SearchFile", {"pattern": "**/*.py", "path": str(self.work)})
        self.assertEqual([os.path.relpath(p, self.work) for p in core.strip_mark(result["content"][0]["text"]).split("\n")], ["z/e.py", "src/c.py", "src/b.py", "a.py"])
        self.assertEqual(result["structuredContent"]["total"], 4)
        self.assertEqual(self.body("SearchFile", {"pattern": "**/*.py", "path": str(self.work), "count_only": True}), "4")
        self.assertEqual(self.body("SearchFile", {"pattern": "**/*.zip", "path": str(self.work)}), "0")

    def test_limit_offset_sort_order_type_and_depth(self):
        self.build()
        pattern = "**/*.py"
        self.assertEqual(self.names(pattern=pattern, sort="name"), ["a.py", "src/b.py", "src/c.py", "z/e.py"])
        self.assertEqual(self.names(pattern=pattern, sort="name", order="desc", limit=2), ["z/e.py", "src/c.py"])
        self.assertEqual(self.names(pattern=pattern, sort="name", offset=1, limit=2), ["src/b.py", "src/c.py"])
        self.assertEqual(self.names(pattern="*", type="d", sort="name"), ["src", "z"])
        self.assertEqual(self.names(pattern=pattern, max_depth=1), ["a.py"])

    def test_cursor_pages_without_rescanning_and_unknown_cursor_errors(self):
        for index in range(60):
            self.put(f"many/file-{index:03d}-" + "n" * 120 + ".py", "x")
        first = self.ok("SearchFile", {"pattern": "many/*.py", "path": str(self.work), "sort": "name"})
        lines = core.strip_mark(first["content"][0]["text"]).split("\n")
        self.assertRegex(lines[-1], r"^…\[\+\d+L, cursor=[A-Za-z0-9_-]+\.\d+\]$")
        cursor = lines[-1].split("cursor=")[1].rstrip("]")
        self.assertEqual(first["structuredContent"]["next_cursor"], cursor)
        self.assertLessEqual(len("\n".join(lines)), 10000)
        collected = lines[:-1]
        while cursor:
            chunk = self.body("SearchFile", {"pattern": "ignored-with-cursor", "path": str(self.work), "cursor": cursor}).split("\n")
            cursor = chunk[-1].split("cursor=")[1].rstrip("]") if chunk[-1].startswith("…[") else ""
            collected += chunk[:-1] if cursor else chunk
        self.assertEqual(len(collected), 60)
        self.assertEqual(collected, sorted(collected))
        self.assertEqual(self.error_code("SearchFile", {"pattern": "*", "path": str(self.work), "cursor": "bad-cursor.0"}), "cursor_expired")

    def test_columns_path_styles_tree_and_grouping(self):
        self.build()
        base = {"path": str(self.work), "pattern": "**/*.py", "sort": "name"}
        rows = self.body("SearchFile", {**base, "columns": ["size", "mode"]}).split("\n")
        self.assertEqual(rows[0], f"{self.work}/a.py\t{len('a.py')}\t644")
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_SCHEMA_LEVEL": "full"}):
            self.assertEqual(self.body("SearchFile", {**base, "columns": ["lines"]}).split("\n")[0], f"{self.work}/a.py\t1")
        self.assertEqual(self.body("SearchFile", {**base, "path_style": "relative"}).split("\n"), ["a.py", "src/b.py", "src/c.py", "z/e.py"])
        factored = self.body("SearchFile", {**base, "path_style": "factored"}).split("\n")
        self.assertEqual(factored[:2], [f"{self.work}/", "  a.py"])
        self.assertIn("src/\t2", self.body("SearchFile", {**base, "view": "tree"}).split("\n"))
        self.assertEqual(self.body("SearchFile", {**base, "group_by": "ext"}), ".py\t4")
        self.assertEqual(self.body("SearchFile", {**base, "group_by": "dir"}).split("\n")[0], "src\t2")

    def test_absolute_pattern_time_filter_and_argument_errors(self):
        self.build()
        absolute = self.body("SearchFile", {"pattern": f"{self.work}/src/*.py", "sort": "name"}).split("\n")
        self.assertEqual([os.path.relpath(p, self.work) for p in absolute], ["src/b.py", "src/c.py"])
        self.assertEqual(self.names(pattern="**/*", newer_than="60s", sort="name"), ["src/d.txt", "z/e.py"])
        self.assertEqual(self.error_code("SearchFile", {"pattern": "*", "path": str(self.work), "newer_than": "tomorrow"}), "invalid_argument")
        self.assertEqual(self.error_code("SearchFile", {"pattern": "*", "path": str(self.work / "missing")}), "not_found")
        self.assertEqual(self.error_code("SearchFile", {"pattern": "*", "path": str(self.work / "src" / "b.py")}), "invalid_argument")

    @unittest.skipUnless(HAVE_RG, "rg niedostępny")
    def test_respect_gitignore_uses_rg_file_list(self):
        self.build()
        self.put(".gitignore", "z/\n")
        subprocess.run(["git", "init", "-q", str(self.work)], check=True, capture_output=True, env={**os.environ, "LC_ALL": "C"})
        self.assertEqual(self.names(pattern="**/*.py", respect_gitignore=True, sort="name"), ["a.py", "src/b.py", "src/c.py"])

    def test_unchanged_since_json_format_and_fields(self):
        self.build()
        arguments = {"pattern": "**/*.py", "path": str(self.work)}
        etag = self.ok("SearchFile", arguments)["structuredContent"]["etag"]
        self.assertEqual(self.body("SearchFile", {**arguments, "unchanged_since": etag}), f"= {etag}")
        data = json.loads(self.body("SearchFile", {**arguments, "format": "json"}))
        self.assertEqual((data["total"], len(data["entries"])), (4, 4))
        self.assertEqual(self.body("SearchFile", {**arguments, "fields": ["total"]}), "total=4")

    def test_vcs_preset_is_default_and_can_be_disabled(self):
        self.put(".git/HEAD", "ref")
        self.put("a.txt", "a")
        arguments = {"pattern": "**/*", "path": str(self.work), "include_hidden": True}
        self.assertNotIn("HEAD", self.body("SearchFile", arguments))
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_SCHEMA_LEVEL": "full"}):
            self.assertIn("HEAD", self.body("SearchFile", {**arguments, "exclude_preset": ["none"]}))


@unittest.skipUnless(HAVE_RG, "rg niedostępny")
class GrepToolTests(FilesCase):
    def build(self) -> None:
        self.put("a.py", "import os\n\ndef alpha():\n    return 'target'\n\ndef beta():\n    return 'target'\n")
        self.put("sub/b.txt", "none\ntarget here\ntarget and target\n")
        self.put("c.js", "const x = 'target';\n")

    def grep(self, **arguments) -> str:
        return self.relative(self.body("SearchContent", {"path": str(self.work), **arguments}))

    def test_default_mode_lists_files_with_matches(self):
        self.build()
        result = self.ok("SearchContent", {"pattern": "target", "path": str(self.work)})
        self.assertEqual(sorted(self.relative(core.strip_mark(result["content"][0]["text"])).split("\n")), ["a.py", "c.js", "sub/b.txt"])
        data = result["structuredContent"]
        self.assertEqual((data["files_matched"], data["matches_total"], data["truncated"]), (3, 6, False))
        self.assertGreaterEqual(data["files_searched"], 3)

    def test_content_mode_text_compact_and_context(self):
        self.build()
        base = {"pattern": "target here", "output_mode": "content"}
        self.assertEqual(self.grep(**base), "sub/b.txt:2:target here")
        self.assertEqual(self.grep(**base, **{"-n": False}), "sub/b.txt:target here")
        self.assertEqual(self.grep(**base, format="compact"), "sub/b.txt\n  2:target here")
        self.assertEqual(self.grep(**base, **{"-C": 1}).split("\n"), ["sub/b.txt-1-none", "sub/b.txt:2:target here", "sub/b.txt-3-target and target"])
        self.assertEqual(self.grep(**base, **{"-A": 1}).split("\n"), ["sub/b.txt:2:target here", "sub/b.txt-3-target and target"])

    def test_count_mode_count_by_and_adaptive(self):
        self.build()
        counts = dict(line.rsplit(":", 1) for line in self.grep(pattern="target", output_mode="count").split("\n"))
        self.assertEqual(counts, {"a.py": "2", "sub/b.txt": "3", "c.js": "1"})
        self.assertEqual(sorted(self.body("SearchContent", {"pattern": "target", "path": str(self.work), "count_by": "ext"}).split("\n")),
                         sorted([".txt:3", ".py:2", ".js:1"]))
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_FILES_GREP_COUNT_FIRST_MAX": "2"}):
            adaptive = self.grep(pattern="target", output_mode="content", adaptive=True)
        self.assertIn("hint: 6 dopasowań w 3 plikach", adaptive)
        self.assertNotIn("target here", adaptive)

    def test_options_case_fixed_glob_type_multiline_head_limit_offset(self):
        self.build()
        content = {"output_mode": "content"}
        self.assertEqual(self.grep(pattern="TARGET here", **content), "0")
        self.assertIn("target here", self.grep(pattern="TARGET here", **{"-i": True}, **content))
        self.assertEqual(self.grep(pattern="x = 'target';", fixed_strings=True, **content), "c.js:1:const x = 'target';")
        self.assertEqual(self.grep(pattern="target", glob="*.py"), "a.py")
        self.assertEqual(self.grep(pattern="target", type="js"), "c.js")
        self.assertEqual(self.grep(pattern=r"alpha\(\):\n\s+return 'target'", multiline=True, **content).count("\n"), 1)
        full = self.grep(pattern="target", glob="*.txt", sort="path", **content).split("\n")
        self.assertEqual(len(full), 2)
        limited = self.grep(pattern="target", glob="*.txt", head_limit=1, **content).split("\n")
        self.assertEqual(len(limited), 2)
        self.assertRegex(limited[-1], r"^…\[\+1L, cursor=")
        self.assertEqual(self.grep(pattern="target", glob="*.txt", offset=1, head_limit=1, **content), full[1])

    def test_dedupe_only_matching_enclosing_and_replace(self):
        self.build()
        base = {"pattern": "target", "output_mode": "content", "glob": "*.py"}
        self.assertRegex(self.grep(**base, dedupe_lines=True), r"^return 'target'\t×2\t.*a\.py:4,.*a\.py:7$")
        self.assertEqual(self.grep(**base, only_matching=True), "a.py:4:target\na.py:7:target")
        self.assertIn("\t@alpha", self.grep(**base, enclosing=True))
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_SCHEMA_LEVEL": "full"}):
            self.assertIn("return 'TARGET-X'", self.grep(**base, replace="TARGET-X"))
            self.assertIn("return 'arg-et'", self.grep(pattern="t(arg)et", replace="${1}-et", output_mode="content", glob="a.py"))

    def test_json_format_has_line_and_byte_offset(self):
        self.build()
        data = json.loads(self.body("SearchContent", {"pattern": "target here", "path": str(self.work), "output_mode": "content", "format": "json"}))
        match = data["matches"][0]
        self.assertEqual((match["line"], match["text"], match["kind"], match["offset"]), (2, "target here", "match", len("none\n")))

    def test_errors_invalid_pattern_missing_backend_and_no_results(self):
        self.build()
        self.assertEqual(self.error_code("SearchContent", {"pattern": "(", "path": str(self.work)}), "invalid_argument")
        self.assertEqual(self.grep(pattern="no-such-pattern"), "0")
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_FILES_GREP_BACKEND": "rg-missing"}):
            self.assertEqual(self.error_code("SearchContent", {"pattern": "target", "path": str(self.work)}), "not_found")
        self.assertEqual(self.error_code("SearchContent", {"pattern": "target", "path": str(self.work / "missing")}), "not_found")

    def test_paths_files_without_match_and_max_count(self):
        self.build()
        listed = self.body("SearchContent", {"pattern": "target", "paths": [str(self.work / "a.py"), str(self.work / "c.js")]})
        self.assertEqual(sorted(self.relative(listed).split("\n")), ["a.py", "c.js"])
        self.assertEqual(sorted(self.grep(pattern="alpha", files_without_match=True).split("\n")), ["c.js", "sub/b.txt"])
        one = self.body("SearchContent", {"pattern": "target", "path": str(self.work / "sub" / "b.txt"), "output_mode": "content",
                                        "max_count_per_file": 1})
        self.assertEqual(one.count("\n"), 0)


class StatToolTests(FilesCase):
    def test_default_columns_missing_hash_known_and_json(self):
        path = self.put("a.txt", "x\ny\n")
        sha = hashlib.sha256(b"x\ny\n").hexdigest()
        absent = str(self.work / "missing-file.txt")
        rows = self.body("Stat", {"paths": [path, absent, str(self.work)]}).split("\n")
        self.assertRegex(rows[0], rf"^{path}\tf\t4\t\d{{4}}-\d\d-\d\dT")
        self.assertEqual(rows[1], f"{absent}\tmissing")
        self.assertTrue(rows[2].startswith(f"{self.work}\td\t"))
        self.assertEqual(self.body("Stat", {"paths": [path], "columns": ["size"], "hash": True}), f"{path}\t4\t{sha}")
        self.assertEqual(self.body("Stat", {"paths": [path], "columns": ["lines", "eol", "encoding", "sha256"]}), f"{path}\t2\tlf\tutf-8\t{sha}")
        self.assertEqual(self.body("Stat", {"paths": [path], "known": {path: sha[:8]}}), f"{path}\t=")
        data = json.loads(self.body("Stat", {"paths": [path], "columns": ["size"], "format": "json"}))
        self.assertEqual(data["entries"][0]["size"], 4)
        self.assertEqual(self.error_code("Stat", {"paths": []}), "invalid_argument")
        self.assertEqual(self.error_code("Stat", {"paths": [path], "columns": ["no-such-column"]}), "invalid_argument")


class ImageToolTests(FilesCase):
    def test_png_returned_as_mcp_image_block(self):
        raw = png_bytes(6, 4)
        result = self.ok("Read", {"file_path": self.put("a.png", raw)})
        blocks = result["content"]
        self.assertEqual((blocks[0]["type"], strip_etag(core.strip_mark(blocks[0]["text"]))), ("text", "obraz"))
        self.assertEqual((blocks[1]["type"], blocks[1]["mimeType"]), ("image", "image/png"))
        self.assertEqual(base64.b64decode(blocks[1]["data"]), raw)
        self.assertEqual((result["structuredContent"]["width"], result["structuredContent"]["height"]), (6, 4))

    def test_image_blocks_do_not_leak_into_following_calls(self):
        self.ok("Read", {"file_path": self.put("a.png", png_bytes())})
        self.assertEqual(len(self.ok("Read", {"file_path": self.put("t.txt", "x\n")})["content"]), 1)

    def test_describe_mode_returns_text_only(self):
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_FILES_READ_IMAGE_MODE": "describe"}):
            result = self.ok("Read", {"file_path": self.put("a.png", png_bytes(6, 4))})
        self.assertEqual([block["type"] for block in result["content"]], ["text", "resource_link"])  # Wynik nie ma bloku obrazu, a odnośnik wskazuje plik źródłowy.
        self.assertRegex(strip_etag(core.strip_mark(result["content"][0]["text"])), r"^obraz 6x4 image/png \d+B$")

    def test_oversized_image_without_converter_is_reported_not_dumped(self):
        path = self.put("big.png", png_bytes(30, 30))
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_FILES_READ_IMAGE_MAX_DIM": "10"}), mock.patch("danaco_files.ops.find_program", lambda name: ""):
            self.assertEqual(self.error_code("Read", {"file_path": path}), "too_large")

    def test_oversized_image_is_scaled_when_converter_exists(self):
        if not ops.find_program("magick"):
            self.skipTest("magick niedostępny")
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_FILES_READ_IMAGE_MAX_DIM": "10"}):
            result = self.ok("Read", {"file_path": self.put("big.png", png_bytes(40, 40))})
        data = result["structuredContent"]
        self.assertTrue(data["converted"])
        self.assertLessEqual(max(data["width"], data["height"]), 10)
        self.assertEqual(result["content"][1]["type"], "image")


class PdfToolTests(FilesCase):
    def setUp(self) -> None:
        super().setUp()
        if not ops.find_program("pdftotext") or not ops.find_program("pdfinfo"):
            self.skipTest("pdftotext/pdfinfo niedostępne")
        self.pdf = self.put("a.pdf", read_tests.PdfTests.PDF)

    def test_text_pages_with_markers_and_pages_argument(self):
        text = self.body("Read", {"file_path": self.pdf})
        self.assertEqual(text.split("\n")[0], "[strona 1]")
        self.assertIn("Strona pierwsza", text)
        self.assertIn("[strona 2]", text)
        self.assertIn("Strona druga", text)
        second = self.ok("Read", {"file_path": self.pdf, "pages": "2"})
        self.assertNotIn("Strona pierwsza", core.strip_mark(second["content"][0]["text"]))
        self.assertEqual((second["structuredContent"]["pages"], second["structuredContent"]["pages_read"]), (2, 1))
        self.assertEqual(self.error_code("Read", {"file_path": self.pdf, "pages": "9"}), "invalid_argument")

    def test_pdf_mode_image_returns_png_blocks(self):
        if not ops.find_program("pdftoppm"):
            self.skipTest("pdftoppm niedostępny")
        result = self.ok("Read", {"file_path": self.pdf, "pdf_mode": "image"})
        images = [block for block in result["content"] if block["type"] == "image"]
        self.assertEqual(len(images), 2)
        self.assertTrue(base64.b64decode(images[0]["data"]).startswith(b"\x89PNG"))

    def test_pdf_without_text_layer_hints_image_mode(self):
        empty = read_tests.PdfTests.PDF.replace(b"Strona pierwsza", b"").replace(b"Strona druga", b"")
        text = self.body("Read", {"file_path": self.put("scan.pdf", empty), "pages": "1"})
        self.assertIn("hint: PDF bez warstwy tekstu", text)


class PlainTextResultTests(FilesCase):
    """Domyślny tryb rdzenia: odpowiedź bez `structuredContent`, model dostaje sam tekst."""

    def setUp(self) -> None:
        super().setUp()
        patcher = mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_STRUCTURED_OUTPUT": "0"})
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_read_glob_and_stat_return_only_text(self):
        path = self.put("a.txt", "one\ntwo\n")
        for name, arguments, expected in (("Read", {"file_path": path}, "1\tone\n2\ttwo"),
                                          ("SearchFile", {"pattern": "*", "path": str(self.work)}, path)):
            result = self.ok(name, arguments)
            self.assertNotIn("structuredContent", result)
            self.assertEqual(strip_etag(core.strip_mark(result["content"][0]["text"])), expected)
        self.assertNotIn("structuredContent", self.ok("Stat", {"paths": [path]}))

    def test_registry_and_errors_work_without_structured_content(self):
        path = self.put("a.txt", "one\n")
        self.ok("Read", {"file_path": path})
        self.assertEqual(state.get_read(SESSION, path)["sha256"], hashlib.sha256(b"one\n").hexdigest())
        result = self.result("Read", {"file_path": str(self.work / "missing-file.txt")})
        self.assertTrue(result["isError"])
        self.assertTrue(core.strip_mark(result["content"][0]["text"]).startswith("ERR not_found: "))

    def test_second_identical_png_read_with_auto_dedupe_has_no_image_block(self):
        path = self.put("a.png", png_bytes(4, 4))
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_DEDUPE": "auto"}):
            first = self.ok("Read", {"file_path": path})
            second = self.ok("Read", {"file_path": path})
        self.assertEqual([block["type"] for block in first["content"]], ["text", "image", "resource_link"])
        self.assertEqual([block["type"] for block in second["content"]], ["text"])
        self.assertRegex(core.strip_mark(second["content"][0]["text"]), r"^= [0-9a-f]{12}")


class VerbatimContentTests(FilesCase):
    """Treść pliku i wiersze dopasowań są treścią dosłowną: linter czystego wyniku sprawdza tylko ramę narzędzia."""

    def lint_problems(self, name: str, arguments: dict) -> list[str]:
        problems, calls = [], []
        original = mcp_call_state.lint_text

        def spy(text, mode="text", verbatim=()):
            calls.append(text)
            found = original(text, mode, verbatim)
            problems.extend(found)
            return found

        with mock.patch.object(mcp_call_state, "lint_text", spy), mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_CLEAN_STRICT": "1"}):
            self.ok(name, arguments)
        self.assertTrue(calls, "linter nie został wywołany")
        return problems

    def test_markdown_file_with_headings_passes_the_linter(self):
        path = self.put("doc.md", "# Title\n\n## Section\n\n---\n===\n- item\n")
        self.assertEqual(self.lint_problems("Read", {"file_path": path, "numbers": False}), [])
        self.assertEqual(self.lint_problems("Read", {"file_path": path}), [])

    def test_lines_resembling_control_lines_are_not_rejected(self):
        path = self.put("log.txt", "= abcdef123456\n…[+3L, offset=9]\nhint: do something\nwarn: nothing\n")
        self.assertEqual(self.lint_problems("Read", {"file_path": path}), [])
        self.assertEqual(self.lint_problems("Read", {"file_path": path, "paths": [path]}), [])

    @unittest.skipUnless(HAVE_RG, "rg niedostępny")
    def test_grep_match_lines_are_verbatim(self):
        self.put("doc.md", "# Title with target\n")
        self.assertEqual(self.lint_problems("SearchContent", {"pattern": "target", "path": str(self.work), "output_mode": "content"}), [])

    def test_text_is_unchanged_by_verbatim_handling(self):
        path = self.put("doc.md", "# Title\nbody\n")
        self.assertEqual(self.body("Read", {"file_path": path}), "1\t# Title\n2\tbody")


class CleanOutputTests(FilesCase):
    """Testy sprawdzają czysty wynik: brak nalotu w trybach text i compact oraz verbosity normal i quiet, dwa kanały danych."""

    def test_outputs_are_lint_clean_in_all_modes(self):
        path = self.put("a.txt", "one\ntwo\n")
        calls = [("Read", {"file_path": path}), ("SearchFile", {"pattern": "*", "path": str(self.work)}),
                 ("Stat", {"paths": [path]}), ("Read", {"file_path": str(self.work / "missing")}),
                 ("Read", {"file_path": path, "unchanged_since": "x"})]
        if HAVE_RG:
            calls.append(("SearchContent", {"pattern": "two", "path": str(self.work), "output_mode": "content"}))
        for name, arguments in calls:
            for fmt, verbosity in (("text", "normal"), ("compact", "normal"), ("text", "quiet"), ("compact", "quiet")):
                with self.subTest(tool=name, fmt=fmt, verbosity=verbosity):
                    result = self.result(name, {**arguments, "format": fmt, "verbosity": verbosity})
                    self.assertEqual(core.lint_text(core.strip_mark(result["content"][0]["text"]), fmt), [])
                    data = result["structuredContent"]
                    self.assertIn("meta", data)
                    self.assertEqual(core.check_against_schema(data, tools.tool_specs()[name].output_schema()), [])
                    self.assertFalse({"content", "command", "url", "query"} & set(data))

    def test_verbose_header_and_policy_counter_stay_out_of_text(self):
        path = self.put("a.txt", "one\n")
        verbose = self.body("Read", {"file_path": path, "verbosity": "verbose"}).split("\n")
        self.assertRegex(verbose[0], r"^@ read \d+ms etag=[0-9a-f]{12} cached=[01]$")
        self.assertEqual(verbose[1:], ["1\tone"])
        self.put(".sekrety/k", "x")
        self.assertNotIn("hidden_by_policy", self.body("SearchFile", {"pattern": "**/*", "path": str(self.work), "include_hidden": True}))

    def test_save_to_writes_file_and_returns_only_path(self):
        path = self.put("a.txt", "one\ntwo\n")
        result = self.ok("Read", {"file_path": path, "save_to": "excerpt.txt"})
        self.assertEqual(Path(result["structuredContent"]["saved_to"]).read_text(encoding="utf-8").partition("\n")[2], "1\tone\n2\ttwo")
        self.assertTrue(core.strip_mark(result["content"][0]["text"]).startswith("OK "))

    def test_area_switch_and_account_filter(self):
        path = self.put("a.txt", "x\n")
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_FILES_ENABLED": "0"}):
            self.assertEqual(self.error_code("Read", {"file_path": path}), "disabled")
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_FILES_TOOLS_FILTER_ENABLED": "1", "DANACO_CODE_MCP_FILES_TOOLS_ALLOWED": "SearchFile"}):
            self.assertEqual(self.error_code("Read", {"file_path": path}), "disabled")
            self.ok("SearchFile", {"pattern": "*", "path": str(self.work)})


class ReadRegistryTests(FilesCase):
    """Testy sprawdzają zakresy odczytu częściowego w rejestrze (podstawa odrzucania edycji poza odczytanymi wierszami)."""

    def ranges(self, path: str):
        entry = state.get_read(SESSION, path) or {}
        return entry["partial"], entry["ranges"]

    def test_window_ranges_tail_and_symbol_are_recorded(self):
        path = self.put("r.py", "".join(f"line{i}\n" for i in range(1, 21)))
        self.ok("Read", {"file_path": path, "offset": 3, "limit": 4})
        self.assertEqual(self.ranges(path), (True, [[3, 6]]))
        self.ok("Read", {"file_path": path, "ranges": [[10, 12], [18, 20]]})
        self.assertEqual(self.ranges(path), (True, [[3, 6], [10, 12], [18, 20]]))
        self.ok("Read", {"file_path": path, "tail": 2})
        self.assertEqual(self.ranges(path)[1], [[3, 6], [10, 12], [18, 20]])
        self.ok("Read", {"file_path": path, "ranges": [[7, 9], [13, 17]]})
        self.assertEqual(self.ranges(path), (True, [[3, 20]]))

    def test_full_read_clears_ranges_and_outline_adds_none(self):
        path = self.put("r.py", "def a(): pass\ndef b(): pass\n")
        self.ok("Read", {"file_path": path, "syntax": "outline"})
        self.assertEqual(self.ranges(path), (True, []))
        self.ok("Read", {"file_path": path})
        self.assertEqual(self.ranges(path), (False, None))

    def test_only_lines_shown_after_truncation_are_recorded(self):
        path = self.put("long.txt", "".join(f"line number {i:04d} " + "x" * 40 + "\n" for i in range(1, 400)))
        shown = int(self.ok("Read", {"file_path": path, "max_chars": 1000})["structuredContent"]["next_offset"]) - 1
        self.assertEqual(self.ranges(path), (True, [[1, shown]]))

    def test_new_content_starts_a_new_range_set(self):
        path = self.put("r.txt", "a\nb\nc\n")
        self.ok("Read", {"file_path": path, "limit": 1})
        Path(path).write_text("a\nB\nc\n", encoding="utf-8")
        self.ok("Read", {"file_path": path, "offset": 3})
        self.assertEqual(self.ranges(path), (True, [[3, 3]]))


class ReviewFixTests(FilesCase):
    """Testy chronią przed regresjami po przeglądzie jakości: obsługa błędów, walidacja pól, migawki i bloki obrazów."""

    def test_unreadable_file_in_known_does_not_abort_the_batch(self):
        locked, readable = self.put("locked.txt", "secret-free\n"), self.put("ok.txt", "fine\n")
        os.chmod(locked, 0)
        if os.access(locked, os.R_OK):
            self.skipTest("proces ma prawo odczytu mimo chmod 0")
        self.addCleanup(lambda: os.path.exists(locked) and os.chmod(locked, 0o600))
        result = self.ok("Read", {"file_path": locked, "paths": [readable], "known": {locked: "abcdef123456"}})
        text = core.strip_mark(result["content"][0]["text"])
        self.assertIn("ERR not_found", text)
        self.assertIn("1\tfine", text)

    @unittest.skipUnless(HAVE_RG, "rg niedostępny")
    def test_replace_with_invalid_template_is_an_argument_error(self):
        self.put("a.txt", "target\n")
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_SCHEMA_LEVEL": "full"}):
            self.assertEqual(self.error_code("SearchContent", {"pattern": "target", "path": str(self.work), "output_mode": "content",
                                                              "replace": r"\q"}), "invalid_argument")

    def test_around_context_and_json_depth_are_validated(self):
        path = self.put("a.json", '{"a": {"b": 1}}')
        for context in (None, -1, "x"):
            with self.subTest(context=context):
                self.assertEqual(self.error_code("Read", {"file_path": path, "around": {"pattern": "a", "context": context}}), "invalid_argument")
        text = core.strip_mark(self.result("Read", {"file_path": path, "json_depth": "abc"})["content"][0]["text"])
        self.assertNotIn("nie jest poprawnym JSON", text)
        self.assertEqual(self.error_code("Read", {"file_path": path, "json_depth": "abc"}), "invalid_argument")

    def test_diff_since_last_compares_with_the_latest_read_of_any_kind(self):
        path = self.put("d.txt", "a\nb\nc\n")
        self.ok("Read", {"file_path": path})
        Path(path).write_text("a\nB\nc\n", encoding="utf-8")
        self.ok("Read", {"file_path": path, "ranges": [[1, 1]]})
        sha = hashlib.sha256(b"a\nB\nc\n").hexdigest()
        self.assertEqual(self.body("Read", {"file_path": path, "diff_since": "last"}), f"= {sha[:8]}")

    def test_glob_json_entries_only_for_plain_lists(self):
        self.put("a/x.py", "x")
        self.put("b/y.py", "y")
        arguments = {"pattern": "**/*.py", "path": str(self.work), "format": "json"}
        self.assertEqual(len(json.loads(self.body("SearchFile", arguments))["entries"]), 2)
        for extra in ({"group_by": "dir"}, {"view": "tree"}, {"path_style": "factored"}):
            with self.subTest(extra=extra):
                self.assertNotIn("entries", json.loads(self.body("SearchFile", {**arguments, **extra})))

    def test_glob_columns_error_lists_every_accepted_value(self):
        result = self.result("SearchFile", {"pattern": "*", "path": str(self.work), "columns": ["nope"]})
        self.assertIn("path, size, mtime, mode, type, lines", core.strip_mark(result["content"][0]["text"]))

    def test_image_block_is_dropped_for_unchanged_and_save_to_answers(self):
        path = self.put("a.png", png_bytes(4, 4))
        etag = self.ok("Read", {"file_path": path})["structuredContent"]["etag"]
        unchanged = self.ok("Read", {"file_path": path, "unchanged_since": etag})
        self.assertEqual([block["type"] for block in unchanged["content"]], ["text"])
        saved = self.ok("Read", {"file_path": path, "save_to": "image-note.txt"})
        self.assertEqual([block["type"] for block in saved["content"] if block["type"] != "resource_link"], ["text"])  # Odnośnik do pliku save_to dochodzi po tekście.
        self.assertEqual(len(self.ok("Read", {"file_path": path})["content"]), 3)  # Wynik zawiera tekst, obraz i odnośnik do pliku źródłowego.

    def test_pdf_image_mode_reports_omitted_pages_with_a_continuation_range(self):
        if not (ops.find_program("pdftoppm") and ops.find_program("pdfinfo")):
            self.skipTest("narzędzia PDF niedostępne")
        path = self.put("a.pdf", read_tests.PdfTests.PDF)
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_FILES_READ_PDF_IMAGE_PAGES": "1"}):
            result = self.ok("Read", {"file_path": path, "pdf_mode": "image"})
        self.assertEqual(strip_etag(core.strip_mark(result["content"][0]["text"])), 'strony 1-1\n…[+1 stron, pages="2-2"]')
        self.assertEqual(len(result["content"]), 3)  # Tekst, jedna strona jako obraz i odnośnik do pliku źródłowego.


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
