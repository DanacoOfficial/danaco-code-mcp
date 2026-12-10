# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/files/tests/test_files_ops_gaps.py
# Responsibility:   Luki testów modułu `ops` wskazane przez testy mutacyjne.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Luki testów modułu `ops` wskazane przez testy mutacyjne: uruchamianie programów, wyszukiwanie programów, dekodowanie, rozpoznawanie
typów i wymiarów obrazów, konwersja obrazów, odczyt PDF, wycinek JSON i notatniki."""
from __future__ import annotations

import json
import os
import stat
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from typing import ClassVar
from unittest import mock


from danaco_files import ops
import test_files_read_tools as read_tests


def write_script(directory: str, name: str, body: str) -> str:
    path = os.path.join(directory, name)
    with open(path, "w", encoding="utf-8") as stream:
        stream.write("#!/bin/sh\n" + body + "\n")
    os.chmod(path, stat.S_IRWXU)
    return path


class ProgramTests(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.dir = os.path.realpath(directory.name)

    def test_find_program_by_absolute_path_depends_on_the_execute_bit(self):
        runnable = write_script(self.dir, "run-me", "true")
        plain = os.path.join(self.dir, "plain")
        Path(plain).write_text("x", encoding="utf-8")
        self.assertEqual(ops.find_program(runnable), runnable)
        self.assertEqual(ops.find_program(plain), "")
        self.assertEqual(ops.find_program(os.path.join(self.dir, "missing")), "")

    def test_find_program_searches_the_catalogue_directories_after_path(self):
        catalogue = os.path.join(self.dir, "bin")
        os.mkdir(catalogue)
        write_script(catalogue, "only-in-catalogue", "true")
        with mock.patch.object(ops, "SYSTEM_PROGRAM_DIRS", ()), mock.patch.object(ops.shutil, "which", return_value=None), \
                mock.patch.dict(os.environ, {"DANACO_CODE_MCP_PROGRAMS_ROOT": self.dir}):
            self.assertEqual(ops.find_program("only-in-catalogue"), os.path.join(catalogue, "only-in-catalogue"))
            self.assertEqual(ops.find_program("absent-program"), "")
        with mock.patch.object(ops.shutil, "which", return_value="/usr/bin/from-path"):
            self.assertEqual(ops.find_program("anything"), "/usr/bin/from-path")

    def test_run_program_missing_program_gives_minus_one(self):
        self.assertEqual(ops.run_program(os.path.join(self.dir, "missing"), []), (-1, b"", f"program {os.path.join(self.dir, 'missing')} niedostępny"))

    def test_run_program_returns_output_code_and_clips_stderr(self):
        script = write_script(self.dir, "noisy", "printf out; head -c 5000 /dev/zero | tr '\\0' e >&2; exit 3")
        code, out, error = ops.run_program(script, [])
        self.assertEqual((code, out, len(error)), (3, b"out", 2000))

    def test_run_program_passes_stdin_and_a_minimal_environment(self):
        script = write_script(self.dir, "env-dump", 'cat; echo "|$LC_ALL|$TMPDIR|$HOME|${SECRET_PROBE-unset}"')
        with mock.patch.dict(os.environ, {"SECRET_PROBE": "value", "HOME": "/home/probe"}), mock.patch.object(ops.mcp_environment, "temp_dir", return_value="/tmp/probe"):  # nosec B108 - wartość zwracana przez mock temp_dir, nie operacja na pliku
            code, out, _ = ops.run_program(script, [], stdin="wejście".encode())
        self.assertEqual((code, out.decode("utf-8")), (0, "wejście|C.UTF-8|/tmp/probe|/home/probe|unset\n"))

    def test_run_program_reports_timeout_and_os_errors(self):
        script = write_script(self.dir, "slow", "sleep 5")
        code, out, error = ops.run_program(script, [], timeout=0.2)
        self.assertEqual((code, out), (-2, b""))
        self.assertIn("przekroczył limit 0.2s", error)
        with mock.patch.object(ops.subprocess, "run", side_effect=OSError("brak zasobów")):
            self.assertEqual(ops.run_program(script, []), (-1, b"", f"program {script}: brak zasobów"))


class DecodeTests(unittest.TestCase):
    def test_explicit_encoding_beats_the_byte_order_mark_and_strips_it_for_utf8(self):
        self.assertEqual(ops.decode_bytes(b"\xef\xbb\xbfabc", "utf-8"), ("abc", "utf-8", True))
        self.assertEqual(ops.decode_bytes("zażółć".encode("cp1250"), "CP1250"), ("zażółć", "cp1250", False))

    def test_unknown_encoding_name_raises_lookup_error(self):
        with self.assertRaises(LookupError):
            ops.decode_bytes(b"abc", "no-such-codec")

    def test_fallback_order_decides_between_equally_valid_codecs(self):
        raw = "żółć".encode("iso-8859-2")
        self.assertEqual(ops.decode_bytes(raw, "", ("iso-8859-2", "cp1250"))[1], "iso-8859-2")
        self.assertEqual(ops.decode_bytes(raw, "", ("cp1250", "iso-8859-2"))[1], "cp1250")

    def test_undecodable_bytes_fall_back_to_utf8_with_replacement(self):
        self.assertEqual(ops.decode_bytes(b"a\xffb", "", ("utf-8",)), ("a�b", "utf-8", False))

    def test_utf16_byte_order_mark_is_used_without_explicit_encoding(self):
        self.assertEqual(ops.decode_bytes("zażółć".encode("utf-16"))[1:], ("utf-16le", True))


class ClassifyTests(unittest.TestCase):
    def test_images_by_signature_and_extension(self):
        cases = ((b"RIFF\x00\x00\x00\x00WEBPVP8 ", "a.webp", "image/webp"), (b"II*\x00rest", "a.tif", "image/tiff"),
                 (b"MM\x00*rest", "a.tif", "image/tiff"), (b"\x00\x00\x01\x00" + b"x" * 8, "icon.ico", "image/x-icon"),
                 (b"BM" + b"x" * 20, "a.bmp", "image/bmp"), (b"GIF89a....", "a.gif", "image/gif"), (b"\xff\xd8\xff\xe0", "a.jpg", "image/jpeg"))
        for head, name, mime in cases:
            with self.subTest(name=name):
                self.assertEqual(ops.classify(name, head), ("image", mime))
        self.assertEqual(ops.classify("a.bin", b"BM" + b"x" * 20)[0], "text")
        self.assertEqual(ops.classify("a.bin", b"\x00\x00\x01\x00" + b"x" * 8)[0], "binary")

    def test_pdf_with_leading_whitespace_and_notebook_rules(self):
        self.assertEqual(ops.classify("a.pdf", b"  \n%PDF-1.4"), ("pdf", ""))
        self.assertEqual(ops.classify("n.ipynb", b'{"cells": []}'), ("notebook", ""))
        self.assertEqual(ops.classify("n.ipynb", b"\x00\x01\x02")[0], "binary")
        self.assertEqual(ops.classify("n.txt", b'{"cells": []}'), ("text", ""))

    def test_binary_signatures_have_descriptions(self):
        expected = {b"PK\x03\x04": "archiwum ZIP lub dokument pakowany", b"\x1f\x8b": "archiwum gzip", b"\x7fELF": "plik wykonywalny ELF",
                    b"SQLite format 3": "baza SQLite", b"BZh": "archiwum bzip2", b"\xfd7zXZ": "archiwum xz", b"7z\xbc\xaf": "archiwum 7z",
                    b"OggS": "dźwięk Ogg", b"ID3": "dźwięk MP3", b"fLaC": "dźwięk FLAC"}
        for magic, label in expected.items():
            with self.subTest(label=label):
                self.assertEqual(ops.classify("x.dat", magic + b"\x00" * 16), ("binary", label))
        self.assertEqual(ops.classify("x.dat", b"\x00random"), ("binary", "dane binarne"))

    def test_looks_binary_threshold(self):
        self.assertFalse(ops.looks_binary(b""))
        self.assertFalse(ops.looks_binary("zażółć".encode("utf-16")))
        self.assertTrue(ops.looks_binary(b"\x01" * 4 + b"a" * 6))
        self.assertFalse(ops.looks_binary(b"\x01" * 3 + b"a" * 7))


class ImageSizeTests(unittest.TestCase):
    def test_webp_variants(self):
        header = b"RIFF\x00\x00\x00\x00WEBP"
        vp8x = header + b"VP8X" + b"\x0a\x00\x00\x00" + b"\x00" * 4 + (299).to_bytes(3, "little") + (199).to_bytes(3, "little")
        self.assertEqual(ops.image_size(vp8x), (300, 200))
        bits = (63) | (31 << 14)
        vp8l = header + b"VP8L" + b"\x00" * 4 + b"\x2f" + bits.to_bytes(4, "little")
        self.assertEqual(ops.image_size(vp8l), (64, 32))
        vp8 = header + b"VP8 " + b"\x00" * 10 + struct.pack("<HH", 640 | 0x4000, 480)
        self.assertEqual(ops.image_size(vp8), (640, 480))
        self.assertIsNone(ops.image_size(header + b"XXXX" + b"\x00" * 20))

    def test_gif_png_and_unknown(self):
        self.assertEqual(ops.image_size(b"GIF89a" + struct.pack("<HH", 11, 7)), (11, 7))
        self.assertEqual(ops.image_size(read_tests.png_bytes(6, 4)), (6, 4))
        self.assertIsNone(ops.image_size(b"not an image"))
        self.assertIsNone(ops.image_size(b"\x89PNG\r\n\x1a\n"))

    def test_jpeg_uses_the_first_frame_marker_and_skips_tables(self):
        table = b"\xff\xc4" + struct.pack(">H", 6) + b"\x00" * 4
        frame = b"\xff\xc2" + struct.pack(">H", 17) + b"\x08" + struct.pack(">HH", 120, 90) + b"\x03" + b"\x00" * 9
        self.assertEqual(ops.image_size(b"\xff\xd8" + table + frame), (90, 120))
        self.assertIsNone(ops.image_size(b"\xff\xd8\xff\xdb"))

    def test_jpeg_skips_restart_markers_and_stray_bytes(self):
        frame = b"\xff\xc0" + struct.pack(">H", 17) + b"\x08" + struct.pack(">HH", 20, 30) + b"\x03" + b"\x00" * 9
        self.assertEqual(ops.image_size(b"\xff\xd8" + b"\x00\x00" + b"\xff\xd0" + b"\xff\x01" + frame), (30, 20))


class PrepareImageTests(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = os.path.join(directory.name, "a.png")
        Path(self.path).write_bytes(read_tests.png_bytes(30, 30))

    def prepare(self, **limits):
        return ops.prepare_image(self.path, "image/png", limits.get("max_bytes", 10**6), limits.get("max_dim", 10))

    def test_image_within_limits_is_returned_unchanged(self):
        result = ops.prepare_image(self.path, "image/png", 10**6, 100)
        self.assertEqual((result["converted"], result["width"], result["height"], result["mime"]), (False, 30, 30, "image/png"))

    def test_missing_converter_is_reported_with_dimensions(self):
        with mock.patch.object(ops, "find_program", return_value=""):
            result = self.prepare()
        self.assertIn("magick jest niedostępny", result["error"])
        self.assertEqual((result["width"], result["height"]), (30, 30))

    def test_png_is_converted_to_png_and_reports_the_original_size(self):
        smaller = read_tests.png_bytes(10, 10)
        with mock.patch.object(ops, "find_program", side_effect=lambda name: "/bin/magick" if name == "magick" else ""), \
                mock.patch.object(ops, "run_program", return_value=(0, smaller, "")) as run:
            result = self.prepare()
        self.assertEqual((result["converted"], result["mime"], result["width"], result["original"]), (True, "image/png", 10, "30x30"))
        self.assertEqual(run.call_args.args[0], "magick")
        self.assertIn("10x10>", run.call_args.args[1])
        self.assertEqual(run.call_args.args[1][-1], "png:-")
        self.assertEqual(tuple(run.call_args.args[1][:6]), ops.IMAGE_RESOURCE_LIMITS)

    def test_other_formats_become_jpeg_and_the_side_shrinks_by_thirty_percent_per_try(self):
        self.path = self.path.replace("a.png", "a.bmp")
        Path(self.path).write_bytes(b"BM" + b"x" * 40)
        results = [(0, b"x" * 500, ""), (0, b"x" * 400, ""), (0, read_tests.png_bytes(2, 2), "")]
        with mock.patch.object(ops, "find_program", return_value="/bin/convert"), mock.patch.object(ops, "run_program", side_effect=results) as run:
            result = ops.prepare_image(self.path, "image/bmp", 300, 100)
        self.assertEqual(result["mime"], "image/jpeg")
        self.assertEqual([call.args[1][call.args[1].index("-resize") + 1] for call in run.call_args_list], ["100x100>", "70x70>", "49x49>"])
        self.assertEqual(run.call_args.args[1][-1], "jpeg:-")

    def test_conversion_failures_are_reported(self):
        with mock.patch.object(ops, "find_program", return_value="/bin/magick"):
            with mock.patch.object(ops, "run_program", return_value=(1, b"", "zły plik")):
                self.assertIn("Konwersja obrazu nie powiodła się: zły plik.", self.prepare()["error"])
            with mock.patch.object(ops, "run_program", return_value=(0, b"", "")):
                self.assertIn("brak danych", self.prepare()["error"])
            with mock.patch.object(ops, "run_program", return_value=(0, b"x" * 2000, "")):
                self.assertIn("nadal przekracza limit", self.prepare(max_bytes=100)["error"])


class PdfTests(unittest.TestCase):
    def test_pdf_text_passes_page_range_and_flags_and_drops_the_empty_last_page(self):
        with mock.patch.object(ops, "run_program", return_value=(0, b"A\fB\f", "")) as run:
            pages, error = ops.pdf_text("/x.pdf", 2, 3)
        self.assertEqual((pages, error), (["A", "B"], ""))
        self.assertEqual(run.call_args.args[:2], ("pdftotext", ["-layout", "-enc", "UTF-8", "-f", "2", "-l", "3", "/x.pdf", "-"]))
        with mock.patch.object(ops, "run_program", return_value=(0, b"A", "")) as run:
            ops.pdf_text("/x.pdf", 1, 1, layout=False)
        self.assertEqual(run.call_args.args[1][:2], ["-enc", "UTF-8"])

    def test_pdf_text_reports_the_program_error(self):
        with mock.patch.object(ops, "run_program", return_value=(1, b"", "zaszyfrowany")):
            self.assertEqual(ops.pdf_text("/x.pdf", 1, 1), ([], "zaszyfrowany"))
        with mock.patch.object(ops, "run_program", return_value=(1, b"", "")):
            self.assertEqual(ops.pdf_text("/x.pdf", 1, 1)[1], "pdftotext zakończył się błędem")

    def test_page_count_comes_from_the_pages_line(self):
        with mock.patch.object(ops, "run_program", return_value=(0, b"Title: x\nPages:          12\n", "")):
            self.assertEqual(ops.pdf_page_count("/x.pdf"), 12)
        with mock.patch.object(ops, "run_program", return_value=(0, b"Title: x\n", "")):
            self.assertEqual(ops.pdf_page_count("/x.pdf"), 0)
        with mock.patch.object(ops, "run_program", return_value=(1, b"Pages: 3", "")):
            self.assertEqual(ops.pdf_page_count("/x.pdf"), 0)

    def test_render_returns_empty_bytes_on_failure(self):
        with mock.patch.object(ops, "run_program", return_value=(1, b"", "")):
            self.assertEqual(ops.pdf_render("/x.pdf", 1), b"")
        with mock.patch.object(ops, "run_program", return_value=(0, b"", "")):
            self.assertEqual(ops.pdf_render("/x.pdf", 1), b"")


class JsonAndNotebookTests(unittest.TestCase):
    DATA: ClassVar[dict] = {"a": {"b": [{"c": 1}, {"c": 2, "d x": 3}]}, "k": "v"}

    def test_json_path_forms(self):
        for path, expected in (("$", self.DATA), ("", self.DATA), ("$.k", "v"), ("a.b[1].c", 2), ('a["b"][0]', {"c": 1}), ("a['b'][1]['d x']", 3)):
            with self.subTest(path=path):
                self.assertEqual(ops.json_select(self.DATA, path), expected)

    def test_json_path_errors_say_where_the_path_breaks(self):
        with self.assertRaises(LookupError) as caught:
            ops.json_select(self.DATA, "a.x")
        self.assertIn("urywa się w $.a: brak klucza x. Dostępne: b.", str(caught.exception))
        with self.assertRaises(LookupError) as caught:
            ops.json_select(self.DATA, "a.b[5]")
        self.assertIn("urywa się w $.a.b: brak elementu [5]", str(caught.exception))
        with self.assertRaises(LookupError) as caught:
            ops.json_select(self.DATA, "a..")
        self.assertIn("niepoprawną składnię w pozycji", str(caught.exception))

    def test_depth_limit_replaces_deeper_subtrees(self):
        self.assertEqual(ops.json_limit_depth(self.DATA, 1), {"a": "{…1}", "k": "v"})
        self.assertEqual(ops.json_limit_depth(self.DATA, 0), "{…2}")
        self.assertEqual(ops.json_limit_depth([1, [2]], 1), [1, "[…1]"])
        self.assertEqual(ops.json_limit_depth(self.DATA, -1), self.DATA)

    def test_notebook_lines_show_cells_sources_and_output_counts(self):
        notebook = {"cells": [{"cell_type": "markdown", "source": ["# Tytuł\n", "tekst"]},
                              {"cell_type": "code", "id": "c1", "source": "x = 1\ny = 2", "outputs": [{"output_type": "stream"}, {"output_type": "stream"},
                                                                                              {"output_type": "display_data"}]}, {"cell_type": "raw"}]}
        lines = ops.notebook_lines(json.dumps(notebook))
        self.assertEqual(lines[0], "[komórka 0 markdown]")
        self.assertEqual(lines[1:3], ["# Tytuł", "tekst"])
        self.assertEqual(lines[3], "[komórka 1 code id=c1]")
        self.assertEqual(lines[4:6], ["x = 1", "y = 2"])
        self.assertIn("[wyjść: 3 (display_data, stream)]", lines)
        self.assertIn("[komórka 2 raw]", lines)
        self.assertEqual(ops.notebook_lines('{"cells": []}'), [])

    def test_notebook_lines_reject_json_without_notebook_structure(self):
        for text in ("[1, 2]", '"tekst"', '{"cells": {"a": 1}}', '{"cells": [1]}'):
            with self.subTest(text=text), self.assertRaises(ValueError):
                ops.notebook_lines(text)


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
