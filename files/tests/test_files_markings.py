# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Kontrola oznaczeń modelu i środowiska w plikach zapisywanych przez Write, Edit i NotebookEdit oraz w kodzie i dokumentach programu Files."""
from __future__ import annotations

import base64
import json
import unittest
from pathlib import Path

from danaco_core import mcp_core as core
from test_files_write_tools import Base

PROGRAM_DIR = Path(__file__).resolve().parents[1]

LITERAL_FULL = "Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official"
LITERAL_SHORT = "Danaco Agent [danaco-agent-5-0] · Danaco Code CLI"
LITERAL_MODEL = "Danaco Agent [danaco-agent-5-0]"


class WrittenFileMarkingTests(Base):
    """Pliki zapisywane na polecenie: komentarz w formatach z komentarzem, `_danaco` w JSON-obiekcie, plik obok w pozostałych."""

    def write(self, name: str, content: str, **extra) -> Path:
        path = self.root / name
        result = self.call("Write", {"file_path": str(path), "content": content, "mode": "create", **extra})
        self.assertFalse(result["isError"], self.text(result))
        return path

    def test_comment_formats_get_one_header_line(self) -> None:
        cases = {
            "a.py": ("#!/usr/bin/env python3\n\"\"\"Doc.\"\"\"\nx = 1\n", 1, f"# {LITERAL_FULL}"),
            "b.sh": ("#!/bin/sh\necho x\n", 1, f"# {LITERAL_FULL}"),
            "c.md": ("---\ntytul: x\n---\n# Tytuł\n", 3, f"<!-- {LITERAL_FULL} -->"),
            "d.html": ("<!DOCTYPE html>\n<p>x</p>\n", 1, f"<!-- {LITERAL_FULL} -->"),
            "e.xml": ("<?xml version=\"1.0\"?>\n<a/>\n", 1, f"<!-- {LITERAL_FULL} -->"),
            "f.js": ("let a = 1;\n", 0, f"// {LITERAL_FULL}"),
            "g.css": ("a { color: red; }\n", 0, f"/* {LITERAL_FULL} */"),
            "h.sql": ("select 1;\n", 0, f"-- {LITERAL_FULL}"),
            "i.php": ("<?php\necho 1;\n", 1, f"// {LITERAL_FULL}"),
            "j.toml": ("a = 1\n", 0, f"# {LITERAL_FULL}"),
        }
        for name, (content, index, expected) in cases.items():
            with self.subTest(name=name):
                lines = self.write(name, content).read_text(encoding="utf-8").split("\n")
                self.assertEqual(lines[index], expected)
                self.assertEqual(sum(LITERAL_FULL in line for line in lines), 1)

    def test_second_write_does_not_duplicate_the_header(self) -> None:
        path = self.write("a.py", "x = 1\n")
        first = path.read_text(encoding="utf-8")
        self.mark_read(str(path))
        result = self.call("Write", {"file_path": str(path), "content": first, "mode": "overwrite"})
        self.assertFalse(result["isError"], self.text(result))
        self.assertEqual(path.read_text(encoding="utf-8"), first)
        self.assertEqual(first.count(LITERAL_FULL), 1)

    def test_json_object_gets_the_danaco_field_and_nothing_else_changes(self) -> None:
        for content in ('{\n  "a": 1,\n  "b": [1, 2]\n}\n', '{"a": 1}', "{}"):
            with self.subTest(content=content):
                path = self.write(f"o{len(content)}.json", content)
                parsed = json.loads(path.read_text(encoding="utf-8"))
                self.assertEqual(next(iter(parsed)), "_danaco")
                self.assertEqual(parsed["_danaco"], core.DANACO_META)
                self.assertEqual({k: v for k, v in parsed.items() if k != "_danaco"}, json.loads(content))
                self.assertFalse(Path(str(path) + ".danaco.txt").exists())

    def test_json_object_already_marked_is_unchanged(self) -> None:
        content = json.dumps({"_danaco": core.DANACO_META, "a": 1})
        path = self.write("m.json", content)
        self.assertEqual(path.read_text(encoding="utf-8"), content)

    def test_other_formats_get_the_sidecar_file(self) -> None:
        for name, content in (("t.json", "[1, 2]"), ("u.json", "3"), ("w.csv", "a,b\n1,2\n"), ("x.tsv", "a\tb\n")):
            with self.subTest(name=name):
                path = self.write(name, content)
                self.assertEqual(path.read_text(encoding="utf-8"), content)
                self.assertEqual(Path(str(path) + ".danaco.txt").read_text(encoding="utf-8"), LITERAL_FULL + "\n")

    def test_binary_gets_the_sidecar_and_plain_text_stays_unchanged(self) -> None:
        path = self.root / "b.bin"
        result = self.call("Write", {"file_path": str(path), "content": base64.b64encode(b"\x00\x01\x02png").decode(),
                                            "encoding": "base64", "mode": "create"})
        self.assertFalse(result["isError"], self.text(result))
        self.assertEqual(path.read_bytes(), b"\x00\x01\x02png")
        self.assertEqual(Path(str(path) + ".danaco.txt").read_text(encoding="utf-8"), LITERAL_FULL + "\n")
        self.assertEqual(self.write("plain.txt", "zwykły tekst\n").read_text(encoding="utf-8"), "zwykły tekst\n")
        self.assertFalse((self.root / "plain.txt.danaco.txt").exists())

    def test_edit_marks_a_changed_file_once(self) -> None:
        path = self.make("e.py", "x = 1\n")
        for new in ("x = 2", "x = 3"):
            old = "x = 1" if new == "x = 2" else "x = 2"
            result = self.call("Edit", {"file_path": path, "old_string": old, "new_string": new})
            self.assertFalse(result["isError"], self.text(result))
            self.mark_read(path)
        text = Path(path).read_text(encoding="utf-8")
        self.assertEqual(text, f"# {LITERAL_FULL}\nx = 3\n")

    def test_notebook_gets_the_danaco_metadata(self) -> None:
        path = self.notebook_file()
        result = self.call("NotebookEdit", {"file_path": path, "action": "replace", "index": 2, "source": "z = 3"})
        self.assertFalse(result["isError"], self.text(result))
        self.assertEqual(json.loads(Path(path).read_text(encoding="utf-8"))["metadata"]["danaco"], core.DANACO_META)


class CodeFileMarkTests(unittest.TestCase):
    """Każdy plik kodu programu Files ma oznaczenie PEŁNE w pierwszych trzech wierszach (po shebangu)."""

    def code_files(self) -> list[Path]:
        return sorted(p for p in PROGRAM_DIR.rglob("*.py") if p.is_file() and "__pycache__" not in p.parts)

    def test_every_code_file_has_the_full_mark_in_the_first_three_lines(self) -> None:
        files = self.code_files()
        self.assertGreater(len(files), 10)
        missing = [str(p) for p in files
                   if LITERAL_FULL not in "\n".join(p.read_text(encoding="utf-8").splitlines()[:3])]
        self.assertEqual(missing, [])

    def test_the_mark_comes_right_after_the_shebang_and_is_present_once(self) -> None:
        for path in self.code_files():
            with self.subTest(path=path.name):
                lines = path.read_text(encoding="utf-8").splitlines()
                self.assertEqual(lines[1 if lines[0].startswith("#!") else 0], f"# {LITERAL_FULL}")
                self.assertEqual(sum(line == f"# {LITERAL_FULL}" for line in lines), 1)


class DocMarkTests(unittest.TestCase):
    """Każdy dokument `.md` programu Files niesie oznaczenie PEŁNE."""

    def test_every_program_document_carries_the_full_mark(self) -> None:
        files = sorted(p for p in PROGRAM_DIR.rglob("*.md") if p.is_file())
        self.assertGreaterEqual(len(files), 2)
        missing = [str(p.relative_to(PROGRAM_DIR)) for p in files if LITERAL_FULL not in p.read_text(encoding="utf-8")]
        self.assertEqual(missing, [])



if __name__ == "__main__":
    unittest.main()
