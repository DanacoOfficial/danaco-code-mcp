# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/files/tests/test_files_read_tools.py
# Responsibility:   Testy czystej logiki narzędzi odczytu plików.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy czystej logiki narzędzi odczytu plików: `ops`, `search`, `state`.

Żaden test w tym pliku nie importuje `mcp_core` ani `mcp_guard` — ochrona ścieżek jest wstrzykiwana jako funkcja, więc logika
działa i jest sprawdzana niezależnie od rdzenia. Testy integracji z serwerem: `test_files_mcp.py`.
"""
from __future__ import annotations

import hashlib
import json
import os
import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path
from typing import ClassVar
from unittest import mock


from danaco_files import ops
from danaco_files import search
from danaco_files import state


def png_bytes(width: int = 3, height: int = 2) -> bytes:
    def chunk(kind: bytes, data: bytes) -> bytes:
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)

    raw = b"".join(b"\x00" + b"\xff\x00\x00" * width for _ in range(height))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw)) + \
        chunk(b"IEND", b"")


class TempCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(os.path.realpath(self.tmp.name))
        patcher = mock.patch.dict(os.environ, {"DANACO_CODE_MCP_FILES_STATE_DIR": str(self.root / "state"), "TMPDIR": str(self.root)})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.tmp.cleanup)

    def write(self, name: str, data: bytes | str) -> str:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data if isinstance(data, bytes) else data.encode("utf-8"))
        return str(path)


class ScanAndDecodeTests(TempCase):
    def test_scan_counts_line_endings_sha_and_lines(self):
        for name, data, eol, lines in (("lf.txt", "a\nb\nc\n", "lf", 3), ("crlf.txt", "a\r\nb\r\n", "crlf", 2), ("cr.txt", "a\rb\r", "cr", 2),
                                       ("mixed.txt", "a\r\nb\nc", "mixed", 3), ("none.txt", "abc", "none", 1), ("empty.txt", "", "none", 0)):
            with self.subTest(name=name):
                scan = ops.scan_file(self.write(name, data))
                self.assertEqual((scan["eol"], scan["lines"]), (eol, lines))
                self.assertEqual(scan["sha256"], hashlib.sha256(data.encode()).hexdigest())

    def test_crlf_split_across_chunk_boundary_is_one_pair(self):
        with mock.patch.object(ops, "CHUNK", 4):
            scan = ops.scan_file(self.write("b.txt", "abc\r\ndef\r\n"))
        self.assertEqual((scan["crlf"], scan["lf"], scan["cr"]), (2, 0, 0))

    def test_decode_byte_order_mark_and_fallback_encodings(self):
        text, name, bom = ops.decode_bytes("zażółć".encode("utf-8-sig"))
        self.assertEqual((text, name, bom), ("zażółć", "utf-8", True))
        text, name, bom = ops.decode_bytes("zażółć".encode("utf-16"))
        self.assertEqual((text, name, bom), ("zażółć", "utf-16le", True))
        text, name, bom = ops.decode_bytes("zażółć".encode("cp1250"))
        self.assertEqual((text, name, bom), ("zażółć", "cp1250", False))
        text, name, _ = ops.decode_bytes("zażółć".encode("iso-8859-2"), "iso-8859-2")
        self.assertEqual((text, name), ("zażółć", "iso-8859-2"))
        with self.assertRaises(LookupError):
            ops.decode_bytes(b"x", "no-such-codec")

    def test_split_lines_handles_all_endings_and_trailing_newline(self):
        self.assertEqual(ops.split_lines("a\r\nb\rc\n"), ["a", "b", "c"])
        self.assertEqual(ops.split_lines(""), [])
        self.assertEqual(ops.split_lines("a\n\n"), ["a", ""])

    def test_classify_text_binary_image_pdf_notebook(self):
        self.assertEqual(ops.classify("a.txt", b"zwykly tekst\n")[0], "text")
        self.assertEqual(ops.classify("a.bin", b"\x00\x01\x02binarka")[0], "binary")
        self.assertEqual(ops.classify("a.zip", b"PK\x03\x04\x00\x00")[1], "archiwum ZIP lub dokument pakowany")
        self.assertEqual(ops.classify("a.png", png_bytes()), ("image", "image/png"))
        self.assertEqual(ops.classify("a.pdf", b"%PDF-1.4\n"), ("pdf", ""))
        self.assertEqual(ops.classify("a.ipynb", b'{"cells": []}'), ("notebook", ""))
        self.assertEqual(ops.classify("u16.txt", "tekst".encode("utf-16"))[0], "text")


class SelectionTests(unittest.TestCase):
    def test_ranges_validated_clamped_and_merged(self):
        self.assertEqual(ops.parse_ranges([[5, 10], [1, 3], [9, 20], [50, 60]], 15), [(1, 3), (5, 15)])
        for bad in ([], [[1]], [[0, 3]], [[5, 2]], [["a", "b"]], "x"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                ops.parse_ranges(bad, 10)

    def test_around_ranges_merge_neighbouring_matches(self):
        lines = [f"l{i}" for i in range(1, 21)]
        lines[4], lines[6] = "cel", "cel"
        spans, hits = ops.around_ranges(lines, "cel", 1)
        self.assertEqual((spans, hits), ([(4, 8)], 2))
        with self.assertRaises(ValueError):
            ops.around_ranges(lines, "(", 1)

    def test_fit_lines_keeps_at_least_one_line(self):
        self.assertEqual(ops.fit_lines(["aaaa", "bbbb", "cccc"], 9), 2)
        self.assertEqual(ops.fit_lines(["x" * 100], 10), 1)
        self.assertEqual(ops.fit_lines([], 10), 0)

    def test_parse_pages(self):
        self.assertEqual(ops.parse_pages("2,5-7", 10, 20), [2, 5, 6, 7])
        self.assertEqual(ops.parse_pages("8-30", 10, 20), [8, 9, 10])
        for bad in ("a", "0", "5-3", "11"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                ops.parse_pages(bad, 10, 20)
        with self.assertRaises(ValueError):
            ops.parse_pages("1-10", 10, 5)

    def test_truncate_line_marks_removed_characters(self):
        self.assertEqual(ops.truncate_line("a" * 30, 10), "a" * 10 + "…[+20 zn.]")
        self.assertEqual(ops.truncate_line("krótki", 10), "krótki")


PYTHON_SOURCE = '''import os


class Konto:
    """Opis."""

    def wplata(self, kwota: int) -> int:
        return kwota

    @staticmethod
    def nazwa() -> str:
        return "k"


async def pobierz(url, *, czas=3):
    return url
'''


class OutlineTests(TempCase):
    def test_python_outline_symbols_and_ranges(self):
        rows, method = ops.outline_for("x.py", PYTHON_SOURCE, PYTHON_SOURCE.split("\n"))
        self.assertEqual(method, "ast")
        text = ops.format_outline(rows)
        self.assertIn("4-12\tclass Konto", text[0])
        self.assertTrue(any("  def wplata(self, kwota: int)" in line for line in text))
        self.assertTrue(any(line.endswith("async def pobierz(url, *, czas=3)") for line in text))

    def test_find_symbol_python_qualified_plain_and_missing(self):
        lines = PYTHON_SOURCE.split("\n")
        self.assertEqual(ops.find_symbol("x.py", PYTHON_SOURCE, lines, "Konto.wplata"), (7, 8))
        self.assertEqual(ops.find_symbol("x.py", PYTHON_SOURCE, lines, "pobierz"), (15, 16))
        self.assertEqual(ops.find_symbol("x.py", PYTHON_SOURCE, lines, "nazwa")[0], 10)  # Dekorator wchodzi do zakresu.
        with self.assertRaises(LookupError) as caught:
            ops.find_symbol("x.py", PYTHON_SOURCE, lines, "wpl")
        self.assertIn("Konto.wplata", str(caught.exception))

    def test_markdown_json_csv_outlines(self):
        md = "# Tytuł\ntekst\n```\n# nie nagłówek\n```\n## Sekcja\n"
        rows, method = ops.outline_for("a.md", md, md.split("\n"))
        self.assertEqual([r[3] for r in rows], ["# Tytuł", "## Sekcja"])
        rows, method = ops.outline_for("a.json", '{"a": [1, 2], "b": {"c": 1}, "d": 3}', [])
        self.assertEqual((method, [r[3] for r in rows]), ("json", ["a: lista(2)", "b: obiekt(1)", "d: int"]))
        rows, method = ops.outline_for("a.csv", "x,y\n1,2\n3,4", ["x,y", "1,2", "3,4"])
        self.assertEqual(method, "csv")
        self.assertIn("kolumny(2): x, y", rows[0][3])

    def test_regex_outline_for_unknown_language(self):
        lines = ["function a() {", "  return 1;", "}", "class B {", "}", "const f = (x) => x;"]
        rows, method = ops.outline_for("/missing/dir/x.unknown", "\n".join(lines), lines)
        self.assertIn(method, ("ctags", "wzorce"))
        self.assertTrue(rows)

    @unittest.skipUnless(ops.find_program("ctags"), "ctags niedostępny")
    def test_ctags_outline_and_symbol_for_other_languages(self):
        source = "function alpha() {\n  return 1;\n}\n\nclass Beta {\n  gamma() {\n    return 2;\n  }\n}\n"
        path = self.write("x.js", source)
        rows, method = ops.outline_for(path, source, source.split("\n"))
        self.assertEqual(method, "ctags")
        self.assertTrue(any("alpha" in label for _, _, _, label in rows))
        self.assertEqual(ops.find_symbol(path, source, source.split("\n"), "alpha"), (1, 3))
        self.assertEqual(ops.find_symbol(path, source, source.split("\n"), "Beta.gamma")[0], 6)

    def test_block_end_by_braces_and_indent(self):
        braces = ["fn a() {", "  if x {", "  }", "}", "fn b() {}"]
        self.assertEqual(ops.block_end(braces, 1), 4)
        indent = ["def a():", "    x = 1", "", "    y = 2", "def b():"]
        self.assertEqual(ops.block_end(indent, 1), 4)


class JsonTests(unittest.TestCase):
    DATA: ClassVar[dict] = {"a": {"b": [{"c": 1}, {"c": 2}]}, "k": "v"}

    def test_json_select_paths(self):
        self.assertEqual(ops.json_select(self.DATA, "a.b[1].c"), 2)
        self.assertEqual(ops.json_select(self.DATA, '$["k"]'), "v")
        self.assertEqual(ops.json_select(self.DATA, ""), self.DATA)
        for bad in ("a.x", "a.b[5]", "k.z"):
            with self.subTest(bad=bad), self.assertRaises(LookupError):
                ops.json_select(self.DATA, bad)

    def test_json_limit_depth(self):
        self.assertEqual(ops.json_limit_depth(self.DATA, 1), {"a": "{…1}", "k": "v"})
        self.assertEqual(ops.json_limit_depth(self.DATA, 2), {"a": {"b": "[…2]"}, "k": "v"})


class ImageTests(TempCase):
    def test_png_size_and_prepare_without_conversion(self):
        raw = png_bytes(7, 5)
        self.assertEqual(ops.image_size(raw), (7, 5))
        path = self.write("a.png", raw)
        prepared = ops.prepare_image(path, "image/png", 1_000_000, 2000)
        self.assertEqual((prepared["width"], prepared["height"], prepared["converted"]), (7, 5, False))
        self.assertEqual(prepared["data"], raw)

    def test_oversized_image_is_scaled_down_or_reported(self):
        path = self.write("big.png", png_bytes(40, 40))
        prepared = ops.prepare_image(path, "image/png", 1_000_000, 10)
        if ops.find_program("magick") or ops.find_program("convert"):
            self.assertTrue(prepared["converted"])
            self.assertLessEqual(max(prepared["width"], prepared["height"]), 10)
        else:
            self.assertIn("error", prepared)

    def test_jpeg_gif_webp_dimensions(self):
        gif = b"GIF89a" + struct.pack("<HH", 9, 4) + b"\x00" * 10
        self.assertEqual(ops.image_size(gif), (9, 4))
        jpeg = b"\xff\xd8\xff\xe0\x00\x04ab\xff\xc0\x00\x0b\x08" + struct.pack(">HH", 6, 8) + b"\x01\x01\x11\x00"
        self.assertEqual(ops.image_size(jpeg), (8, 6))
        webp = b"RIFF\x00\x00\x00\x00WEBPVP8X" + b"\x0a\x00\x00\x00" + b"\x00" * 4 + (4).to_bytes(3, "little") + (2).to_bytes(3, "little")
        self.assertEqual(ops.image_size(webp), (5, 3))


class PdfTests(TempCase):
    PDF = (b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n2 0 obj<</Type/Pages/Kids[3 0 R 5 0 R]/Count 2>>endobj\n"
           b"3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 200 200]/Contents 4 0 R/Resources<</Font<</F1 7 0 R>>>>>>endobj\n"
           b"4 0 obj<</Length 44>>stream\nBT /F1 12 Tf 20 100 Td (Strona pierwsza) Tj ET\nendstream endobj\n"
           b"5 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 200 200]/Contents 6 0 R/Resources<</Font<</F1 7 0 R>>>>>>endobj\n"
           b"6 0 obj<</Length 44>>stream\nBT /F1 12 Tf 20 100 Td (Strona druga) Tj ET\nendstream endobj\n"
           b"7 0 obj<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>endobj\ntrailer<</Root 1 0 R/Size 8>>\n%%EOF\n")

    def setUp(self) -> None:
        super().setUp()
        if not ops.find_program("pdftotext") or not ops.find_program("pdfinfo"):
            self.skipTest("pdftotext/pdfinfo niedostępne")
        self.path = self.write("a.pdf", self.PDF)

    def test_page_count_and_text_per_page(self):
        self.assertEqual(ops.pdf_page_count(self.path), 2)
        pages, error = ops.pdf_text(self.path, 1, 2)
        self.assertEqual(error, "")
        self.assertIn("Strona pierwsza", pages[0])
        self.assertIn("Strona druga", pages[1])

    def test_render_page_to_png(self):
        if not ops.find_program("pdftoppm"):
            self.skipTest("pdftoppm niedostępny")
        data = ops.pdf_render(self.path, 1, 50)
        self.assertTrue(data.startswith(b"\x89PNG"))


class NotebookTests(unittest.TestCase):
    def test_notebook_lines_summarise_outputs_without_dumping_them(self):
        notebook = json.dumps({"cells": [{"cell_type": "code", "id": "c1", "source": ["x = 1\n", "x"], "outputs": [{"output_type": "stream"}]},
                                         {"cell_type": "markdown", "source": "# Tytuł"}]})
        lines = ops.notebook_lines(notebook)
        self.assertEqual(lines[0], "[komórka 0 code id=c1]")
        self.assertIn("[wyjść: 1 (stream)]", lines)
        self.assertEqual(lines[-1], "# Tytuł")


class StateTests(TempCase):
    def test_record_and_get_read_roundtrip(self):
        path = self.write("a.txt", "x")
        self.assertIsNone(state.get_read("s1", path))
        state.record_read("s1", path, "ab" * 32, 12.5, size=1)
        entry = state.get_read("s1", path)
        self.assertEqual((entry["sha256"], entry["mtime"], entry["size"], entry["partial"]), ("ab" * 32, 12.5, 1, False))
        self.assertIsNone(state.get_read("inna-sesja", path))

    def test_registry_survives_new_process_memory_and_normalises_paths(self):
        path = self.write("d/a.txt", "x")
        state.record_read("s2", path, "cd" * 32, 1.0)
        state._MEMORY.clear()  # Nowy proces ma pustą pamięć i czyta z pliku.
        self.assertEqual(state.get_read("s2", os.path.join(self.root, "d", "..", "d", "a.txt"))["sha256"], "cd" * 32)

    def test_symlink_and_target_share_one_entry(self):
        target = self.write("t.txt", "x")
        link = self.root / "l.txt"
        link.symlink_to(target)
        state.record_read("s3", str(link), "ef" * 32, 2.0)
        self.assertEqual(state.get_read("s3", target)["sha256"], "ef" * 32)

    def test_partial_reads_accumulate_ranges_for_the_same_hash(self):
        path = self.write("a.txt", "x")
        state.record_read("s4", path, "aa", 1.0, partial=True, ranges=[[5, 8], [1, 2]])
        self.assertEqual(state.get_read("s4", path)["ranges"], [[1, 2], [5, 8]])
        state.record_read("s4", path, "aa", 1.0, partial=True, ranges=[[3, 4], [9, 9]])
        self.assertEqual(state.get_read("s4", path)["ranges"], [[1, 9]])
        state.record_read("s4", path, "aa", 1.0, partial=True, ranges=[])
        self.assertEqual(state.get_read("s4", path)["ranges"], [[1, 9]])

    def test_full_read_is_not_downgraded_and_new_hash_resets_ranges(self):
        path = self.write("a.txt", "x")
        state.record_read("s7", path, "aa", 1.0)
        state.record_read("s7", path, "aa", 1.0, partial=True, ranges=[[1, 2]])
        entry = state.get_read("s7", path)
        self.assertEqual((entry["partial"], entry["ranges"]), (False, None))
        state.record_read("s7", path, "bb", 2.0, partial=True, ranges=[[4, 5]])
        entry = state.get_read("s7", path)
        self.assertEqual((entry["sha256"], entry["partial"], entry["ranges"]), ("bb", True, [[4, 5]]))
        state.record_read("s7", path, "cc", 3.0)
        self.assertEqual(state.get_read("s7", path)["ranges"], None)

    def test_ranges_survive_restart_of_the_process(self):
        path = self.write("a.txt", "x")
        state.record_read("s8", path, "aa", 1.0, partial=True, ranges=[[2, 3]])
        state._MEMORY.clear()
        self.assertEqual(state.get_read("s8", path)["ranges"], [[2, 3]])

    def test_registry_file_is_private_and_bounded(self):
        path = self.write("a.txt", "x")
        state.record_read("s5", path, "aa", 1.0)
        files = list((self.root / "state" / "s5").glob("reads.json"))
        self.assertEqual(len(files), 1)
        self.assertEqual(files[0].stat().st_mode & 0o777, 0o600)
        with mock.patch.object(state, "MAX_ENTRIES", 3):
            for index in range(6):
                state.record_read("s5", self.write(f"f{index}.txt", "x"), "aa", float(index))
        data = json.loads(files[0].read_text(encoding="utf-8"))
        self.assertLessEqual(len(data), 3)

    def test_snapshot_roundtrip_and_size_limit(self):
        path = self.write("a.txt", "x")
        self.assertTrue(state.save_snapshot("s6", path, "aa", "treść", 1024))
        self.assertEqual(state.load_snapshot("s6", path), ("aa", "treść"))
        self.assertFalse(state.save_snapshot("s6", path, "bb", "x" * 2000, 1024))
        self.assertFalse(state.save_snapshot("s6", path, "bb", "x", 0))
        self.assertEqual(state.load_snapshot("s6", path), ("aa", "treść"))

    def test_snapshots_are_limited_per_session_dropping_the_oldest(self):
        paths = [self.write(f"f{index}.txt", "x") for index in range(5)]
        with mock.patch.object(state, "MAX_SNAPSHOTS", 3):
            for index, path in enumerate(paths):
                state.save_snapshot("s9", path, "aa", "t", 1024)
                stamp = 1000 + index
                os.utime(state._snapshot_path("s9", path), (stamp, stamp))
            state.save_snapshot("s9", self.write("last.txt", "x"), "aa", "t", 1024)
        remaining = list((self.root / "state" / "s9" / "snapshots").iterdir())
        self.assertEqual(len(remaining), 3)
        self.assertIsNone(state.load_snapshot("s9", paths[0]))


class GlobTests(TempCase):
    def build(self) -> None:
        for name in ("a.py", "b.txt", "src/c.py", "src/deep/d.py", "src/deep/e.md", ".hidden/f.py", "node_modules/m.js", ".git/config", "src/.env.py"):
            self.write(name, name)
        os.utime(self.root / "a.py", (100, 100))
        os.utime(self.root / "src/c.py", (300, 300))
        os.utime(self.root / "src/deep/d.py", (200, 200))

    def run_glob(self, pattern: str, protected=lambda p: False, **kwargs):
        options = search.GlobOptions(pattern=pattern, root=str(self.root), **kwargs)
        return search.glob_search(options, protected)

    def names(self, result) -> list[str]:
        return sorted(os.path.relpath(e["path"], self.root) for e in result.entries)

    def test_star_does_not_cross_directories_and_doublestar_does(self):
        self.build()
        self.assertEqual(self.names(self.run_glob("*.py")), ["a.py"])
        self.assertEqual(self.names(self.run_glob("**/*.py")), ["a.py", "src/c.py", "src/deep/d.py"])
        self.assertEqual(self.names(self.run_glob("src/**/*.py")), ["src/c.py", "src/deep/d.py"])
        self.assertEqual(self.names(self.run_glob("src/*.{py,md}")), ["src/c.py"])
        self.assertEqual(self.names(self.run_glob("**/*.{py,md}")), ["a.py", "src/c.py", "src/deep/d.py", "src/deep/e.md"])
        self.assertEqual(self.names(self.run_glob("?.txt")), ["b.txt"])
        self.assertEqual(self.names(self.run_glob("[ab].*")), ["a.py", "b.txt"])

    def test_hidden_entries_and_vcs_preset(self):
        self.build()
        self.assertNotIn(".hidden/f.py", self.names(self.run_glob("**/*.py")))
        found = self.names(self.run_glob("**/*.py", include_hidden=True))
        self.assertIn(".hidden/f.py", found)
        self.assertNotIn(".git/config", self.names(self.run_glob("**/*", include_hidden=True)))
        self.assertIn(".git/config", self.names(self.run_glob("**/*", include_hidden=True, presets=[])))
        self.assertEqual(self.names(self.run_glob(".hidden/*.py")), [".hidden/f.py"])  # Kropka we wzorcu zezwala na ukryty katalog.

    def test_deps_preset_and_exclude_patterns(self):
        self.build()
        self.assertIn("node_modules/m.js", self.names(self.run_glob("**/*.js")))
        skipped = self.run_glob("**/*.js", presets=["vcs", "deps"])
        self.assertEqual(self.names(skipped), [])
        self.assertEqual(skipped.excluded_by_preset, 1)
        self.assertEqual(self.names(self.run_glob("**/*.py", exclude=["deep"])), ["a.py", "src/c.py"])
        self.assertEqual(self.names(self.run_glob("**/*.py", exclude=["src/deep/*.py"])), ["a.py", "src/c.py"])

    def test_types_depth_and_filters(self):
        self.build()
        self.assertEqual(self.names(self.run_glob("*", types="d")), ["node_modules", "src"])
        self.assertEqual(self.names(self.run_glob("**/*.py", max_depth=1)), ["a.py"])
        self.assertEqual(self.names(self.run_glob("**/*.py", max_size=0)), [])
        self.assertEqual(self.names(self.run_glob("**/*.py", newer_than=150, older_than=250)), ["src/deep/d.py"])
        self.assertEqual(self.names(self.run_glob("**/*", name_regex=r"^c\.")), ["src/c.py"])

    def test_protected_entries_pruned_and_counted(self):
        self.build()
        self.write("src/.sekrety/key.py", "tajne")
        result = self.run_glob("**/*.py", protected=lambda p: ".sekrety" in p.split("/"), include_hidden=True)
        self.assertNotIn("src/.sekrety/key.py", self.names(result))
        self.assertGreaterEqual(result.hidden_by_policy, 1)

    def test_sorting_default_newest_first_and_name_size(self):
        self.build()
        ordered = [os.path.basename(e["path"]) for e in search.sort_entries(self.run_glob("**/*.py").entries, "mtime", "")]
        self.assertEqual(ordered, ["c.py", "d.py", "a.py"])
        self.assertEqual([os.path.basename(e["path"]) for e in search.sort_entries(self.run_glob("**/*.py").entries, "name", "")], ["a.py", "c.py", "d.py"])
        self.assertEqual([os.path.basename(e["path"]) for e in search.sort_entries(self.run_glob("**/*.py").entries, "mtime", "asc")],
                         ["a.py", "d.py", "c.py"])

    def test_tree_group_and_factor_views(self):
        self.build()
        paths = [e["path"] for e in self.run_glob("**/*.py").entries]
        tree = search.tree_lines(paths, str(self.root))
        self.assertIn("src/\t2", tree)
        self.assertIn("  deep/\t1", tree)
        self.assertEqual(search.group_counts(paths, str(self.root), "ext"), [(".py", 3)])
        self.assertEqual(dict(search.group_counts(paths, str(self.root), "dir", 1)), {".": 1, "src": 2})
        prefix, _rest = search.factor_paths(paths)
        self.assertEqual(prefix, str(self.root))

    def test_time_and_size_specs(self):
        self.assertEqual(search.parse_time_spec("2h", now=10000), 10000 - 7200)
        self.assertEqual(search.parse_time_spec("1970-01-02"), 86400)
        self.assertEqual(search.parse_size("10k"), 10240)
        self.assertEqual(search.parse_size("2M"), 2 * 1024 ** 2)
        for bad in ("jutro", ""):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                search.parse_time_spec(bad)
        with self.assertRaises(ValueError):
            search.parse_size("dużo")

    def test_brace_expansion_and_regex_translation(self):
        self.assertEqual(search.expand_braces("a.{b,c{d,e}}"), ["a.b", "a.cd", "a.ce"])
        self.assertTrue(search.glob_to_regex("**/test_*.py").match("a/b/test_x.py"))
        self.assertTrue(search.glob_to_regex("**/test_*.py").match("test_x.py"))
        self.assertFalse(search.glob_to_regex("*.py").match("a/b.py"))
        self.assertTrue(search.exclude_to_regex("node_modules").match("a/node_modules/x/y.js"))
        self.assertFalse(search.exclude_to_regex("src/gen").match("a/src/gen/x"))


@unittest.skipUnless(ops.find_program("rg"), "rg niedostępny")
class GrepTests(TempCase):
    def build(self) -> None:
        self.write("a.py", "import os\ndef alfa():\n    return 'cel'\n\ndef beta():\n    return 'cel'\n")
        self.write("b.txt", "nic\ncel tutaj\ncel i cel\n")
        self.write("c.py", "class K:\n    def m(self):\n        return 'cel'\n")
        self.write("src/.sekrety/key.txt", "cel tajny\n")
        self.write("src/.ssh/id_rsa", "cel prywatny\n")

    def run_rg(self, pattern: str, protected=lambda p: ".sekrety" in p or ".ssh" in p, **kwargs):
        options = search.GrepOptions(pattern=pattern, paths=[str(self.root)], exclusion_globs=kwargs.pop("exclusion_globs", []), **kwargs)
        return search.run_grep(options, protected)

    def test_counts_matches_files_and_line_numbers(self):
        self.build()
        found = self.run_rg("cel", exclusion_globs=["!**/.sekrety/**", "!**/.ssh/**"])
        self.assertEqual(found.matches_total, 6)
        self.assertEqual(len(found.order), 3)
        self.assertGreaterEqual(found.files_searched, 3)
        items = {os.path.basename(p): [(k, n) for k, n, _, _ in found.files[p]["items"]] for p in found.order}
        self.assertEqual(items["a.py"], [("m", 3), ("m", 6)])
        lines = search.grep_lines(found, "content", "text")
        self.assertIn(f"{self.root}/a.py:3:    return 'cel'", lines)

    def test_protected_files_never_in_result_even_without_command_exclusion(self):
        self.build()
        found = self.run_rg("cel")
        joined = json.dumps([found.order, [it for p in found.order for it in found.files[p]["items"]]])
        self.assertNotIn("tajny", joined)
        self.assertNotIn("prywatny", joined)

    def test_protected_hidden_files_counted_when_searched(self):
        self.build()
        found = search.run_grep(search.GrepOptions(pattern="cel", paths=[str(self.root)]), lambda p: ".sekrety" in p)
        self.assertEqual(found.hidden_by_policy, 0)
        direct = search.run_grep(search.GrepOptions(pattern="cel", paths=[str(self.root / "src" / ".sekrety")]), lambda p: ".sekrety" in p)
        self.assertEqual(direct.matches_total, 0)
        self.assertEqual(direct.hidden_by_policy, 1)

    def test_output_modes_compact_style_and_count_by(self):
        self.build()
        found = self.run_rg("cel", exclusion_globs=["!**/.sekrety/**", "!**/.ssh/**"])
        files = search.grep_lines(found, "files_with_matches", "text")
        self.assertEqual(sorted(os.path.basename(f) for f in files), ["a.py", "b.txt", "c.py"])
        counts = dict(line.rsplit(":", 1) for line in search.grep_lines(found, "count", "text"))
        self.assertEqual(counts[f"{self.root}/b.txt"], "3")
        compact = search.grep_lines(found, "content", "compact", sort="path")
        self.assertEqual(compact[0], f"{self.root}/a.py")
        self.assertEqual(compact[1], "  3:    return 'cel'")
        self.assertEqual(search.grep_lines(found, "content", "compact", count_by="ext")[0], ".py\t3")
        dedupe = search.grep_lines(found, "content", "text", dedupe=True)
        self.assertTrue(any("×3" in line for line in dedupe))

    def test_context_blocks_separated(self):
        self.write("ctx.txt", "a\nb\nCEL\nc\nd\ne\nf\ng\nCEL\nh\n")
        found = search.run_grep(search.GrepOptions(pattern="CEL", paths=[str(self.root / "ctx.txt")], before=1, after=1), lambda p: False)
        lines = search.grep_lines(found, "content", "text", context=True)
        self.assertTrue(lines[0].startswith(f"{self.root}/ctx.txt-2-"))  # To jest kontekst przed pierwszym trafieniem.
        self.assertIn("--", lines)
        self.assertEqual(sum(1 for line in lines if line.startswith(f"{self.root}/ctx.txt:")), 2)

    def test_options_ignore_case_fixed_multiline_glob_type_max_count(self):
        self.build()
        self.assertEqual(self.run_rg("CEL").matches_total, 0)
        self.assertEqual(self.run_rg("CEL", ignore_case=True, exclusion_globs=["!**/.sekrety/**", "!**/.ssh/**"]).matches_total, 6)
        self.assertEqual(self.run_rg("return 'cel'", fixed=True, glob="*.py").matches_total, 3)
        self.assertEqual(self.run_rg("def alfa.*\n.*cel", multiline=True).matches_total, 1)
        self.assertEqual(self.run_rg("cel", type="py").matches_total, 3)
        self.assertEqual(self.run_rg("cel", max_count=1, glob="b.txt").matches_total, 1)
        self.assertEqual(self.run_rg("cel", glob="*.py", only_matching=True).matches_total, 3)

    def test_invalid_pattern_reports_error_and_missing_backend_raises(self):
        self.build()
        self.assertTrue(self.run_rg("(").error)
        with self.assertRaises(FileNotFoundError):
            search.run_grep(search.GrepOptions(pattern="x", paths=[str(self.root)], backend="rg-missing"), lambda p: False)

    def test_files_without_match(self):
        self.build()
        found = self.run_rg("class", files_without_match=True, glob="*.{py,txt}")
        self.assertEqual(sorted(os.path.basename(p) for p in found.without_match), ["a.py", "b.txt"])

    def test_enclosing_symbols_for_python(self):
        self.build()
        found = self.run_rg("cel", glob="*.py")
        lines = search.grep_lines(found, "content", "text", enclosing=search.python_enclosing({}), sort="path")
        self.assertTrue(any(line.endswith("\t@alfa") for line in lines))
        self.assertTrue(any(line.endswith("\t@K.m") for line in lines))


class StatTests(TempCase):
    def test_stat_entry_columns_and_missing(self):
        path = self.write("a.txt", "a\nb\n")
        entry = search.stat_entry(path, ["type", "size", "sha256", "lines", "encoding", "eol", "account"])
        self.assertEqual((entry["type"], entry["size"], entry["lines"], entry["eol"], entry["encoding"]), ("f", 4, 2, "lf", "utf-8"))
        self.assertEqual(entry["sha256"], hashlib.sha256(b"a\nb\n").hexdigest())
        self.assertTrue(entry["account"])
        self.assertEqual(search.stat_entry(str(self.root / "missing"), ["type"]), {"path": str(self.root / "missing"), "exists": False})
        self.assertEqual(search.stat_entry(str(self.root), ["type"])["type"], "d")
        link = self.root / "l"
        link.symlink_to(path)
        self.assertEqual(search.stat_entry(str(link), ["symlink"])["symlink"], path)

    def test_stat_classifies_binary_encoding(self):
        path = self.write("b.bin", b"\x00\x01\x02\x03")
        self.assertEqual(search.stat_entry(path, ["encoding"])["encoding"], "binary")


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
