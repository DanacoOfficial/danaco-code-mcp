# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/files/src/danaco_files/ops.py
# Responsibility:   Operacje na plikach wspólne dla narzędzi programu Files (czysta logika, tylko biblioteka standardowa, bez `mcp_core`).
# Dependencies:     services/files/src/danaco_files/file_text.py, services/files/src/danaco_files/outline.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Operacje na plikach wspólne dla narzędzi programu Files (czysta logika, tylko biblioteka standardowa, bez `mcp_core`).

Zakres: skan pliku (sha256, końce wierszy, BOM), wykrywanie typu (tekst, binarka, obraz, PDF, notatnik), dekodowanie ze znanymi
kodowaniami, podział na wiersze, wybór zakresów (offset/limit, `ranges`, `tail`, `around`), mieszczenie wierszy w limicie znaków,
zarys pliku (`ast`, nagłówki Markdown, klucze JSON, CSV, `ctags` albo wzorce) i odczyt ciała symbolu, wycinek JSON po ścieżce,
wymiary obrazów, dostęp do programów katalogu (`pdftotext`, `pdfinfo`, `pdftoppm`, `magick`, `ctags`) przez podproces.

Moduł nie zna zasad ochrony ścieżek: wywołujący sprawdza je w `mcp_guard.check_path` przed użyciem funkcji z tego modułu.
"""
from __future__ import annotations

import ast
import difflib
import json
import os
import re
import shutil
import struct
import subprocess
import tempfile
from typing import Any

from danaco_core import mcp_environment
from danaco_core import config
from danaco_files.file_text import (BOMS, CHUNK, CONVERTIBLE, DEFAULT_ENCODINGS, HEAD_BYTES, IMAGE_MIME, NotRegularFileError,  # noqa: F401 — nazwy udostępniane przez ops
                                    around_ranges, classify, decode_bytes, detect_byte_order_mark, eol_name, fit_lines, guess_encoding,
                                    iso_utc, looks_binary, merge_ranges, number_lines, open_regular, opened_path, parse_pages,
                                    parse_ranges, scan_file, split_lines, truncate_line)
from danaco_files.outline import (_python_nodes, block_end, csv_outline, format_outline, json_limit_depth, json_outline,  # noqa: F401 — nazwy udostępniane przez ops
                                  json_select, markdown_outline, python_outline, python_symbol_rows, regex_outline)

SYSTEM_PROGRAM_DIRS = ("/usr/local/bin", "/usr/bin")
#: Argumenty ograniczają zasoby konwersji obrazu (`magick`): pamięć i dysk pomocniczy; stoją przed plikiem wejściowym.
IMAGE_RESOURCE_LIMITS = ("-limit", "memory", "512MiB", "-limit", "disk", "2GiB")


def find_program(name: str) -> str:
    """Zwraca ścieżkę programu, szukając w PATH, potem katalog programów Danaco, `/usr/local/bin`, `/usr/bin`; pusty napis, gdy brak."""
    if os.path.isabs(name):
        return name if os.access(name, os.X_OK) else ""
    found = shutil.which(name)
    if found:
        return found
    for directory in (os.path.join(mcp_environment.programs_root(), "bin"), *SYSTEM_PROGRAM_DIRS):
        candidate = os.path.join(directory, name)
        if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
    return ""


def run_program(name: str, args: list[str], timeout: float = 60, stdin: bytes | None = None) -> tuple[int, bytes, str]:
    """Zwraca krotkę (kod, stdout, stderr) programu uruchomionego bez powłoki; -1 oznacza brak programu, -2 przekroczenie czasu."""
    program = find_program(name)
    if not program:
        return -1, b"", f"program {name} niedostępny"
    temp_root = mcp_environment.temp_dir()
    environment = {"PATH": config.raw("PATH", "/usr/bin:/bin"), "LC_ALL": "C.UTF-8", "HOME": config.raw("HOME", temp_root),
                   "TMPDIR": temp_root}
    try:
        done = subprocess.run([program, *args], input=stdin, capture_output=True, timeout=timeout, env=environment, check=False)
        return done.returncode, done.stdout, done.stderr.decode("utf-8", "replace")[:2000]
    except subprocess.TimeoutExpired:
        return -2, b"", f"program {name} przekroczył limit {timeout}s"
    except OSError as error:
        return -1, b"", f"program {name}: {error}"


def ctags_symbols(path: str) -> list[dict] | None:
    """Symbole z Universal Ctags (JSON); None, gdy program niedostępny albo zawiódł."""
    code, out, _ = run_program("ctags", ["--output-format=json", "--fields=+neKs", "-f", "-", path], timeout=20)
    if code != 0:
        return None
    result = []
    for line in out.decode("utf-8", "replace").splitlines():
        try:
            tag = json.loads(line)
        except ValueError:
            continue
        if tag.get("_type") == "tag" and "line" in tag:
            result.append(tag)
    return result


def ctags_outline(path: str) -> list[tuple[int, int | None, int, str]] | None:
    tags = ctags_symbols(path)
    if tags is None:
        return None
    rows = []
    for tag in sorted(tags, key=lambda t: t["line"]):
        depth = tag.get("scope", "").count(".") + (1 if tag.get("scope") else 0)
        rows.append((tag["line"], tag.get("end"), min(depth, 6), f"{tag.get('kind', '')} {tag.get('name', '')}".strip()))
    return rows


def outline_for(path: str, text: str, lines: list[str]) -> tuple[list[tuple[int, int | None, int, str]], str]:
    """Zwraca zarys według rozszerzenia: (wiersze, użyta metoda: ast|markdown|json|csv|ctags|wzorce)."""
    suffix = os.path.splitext(path)[1].lower()
    if suffix in (".py", ".pyi"):
        try:
            return python_outline(text), "ast"
        except SyntaxError:
            pass
    elif suffix in (".md", ".markdown", ".rst"):
        return markdown_outline(lines), "markdown"
    elif suffix == ".json":
        try:
            return json_outline(text), "json"
        except ValueError:
            pass
    elif suffix in (".csv", ".tsv"):
        return csv_outline(lines, "\t" if suffix == ".tsv" else ","), "csv"
    tags = ctags_outline(path) if os.path.isfile(path) else None
    if tags:
        return tags, "ctags"
    return regex_outline(lines), "wzorce"


def symbols_for(path: str, text: str, lines: list[str]) -> tuple[list[str], str]:
    """Wykaz symboli (`syntax=symbols`): plik Pythona daje wiersze symboli, każdy inny plik dokładnie wynik zarysu (`outline_for`).
    Zwraca (wiersze, metoda: ast albo metoda zarysu)."""
    if os.path.splitext(path)[1].lower() in (".py", ".pyi"):
        try:
            return python_symbol_rows(text), "ast"
        except SyntaxError:
            pass
    rows, method = outline_for(path, text, lines)
    return format_outline(rows), method


def _symbol_candidates(path: str, text: str, lines: list[str]) -> list[tuple[int, int, str]]:
    """Zwraca krotki (początek, koniec, nazwa kwalifikowana) symboli pliku: z AST dla Pythona, z Universal Ctags dla pozostałych."""
    if os.path.splitext(path)[1].lower() in (".py", ".pyi"):
        return [(start, end, qualified) for start, end, _, _, _, qualified in _python_nodes(ast.parse(text))]
    candidates: list[tuple[int, int, str]] = []
    for tag in ctags_symbols(path) or []:
        qualified = f"{tag['scope']}.{tag['name']}" if tag.get("scope") else tag["name"]
        start = tag["line"]
        candidates.append((start, tag.get("end") or block_end(lines, start), qualified))
    return candidates


def find_symbol(path: str, text: str, lines: list[str], name: str) -> tuple[int, int]:
    """Zwraca zakres wierszy (początek, koniec) symbolu `Klasa.metoda` lub `funkcja`; przy braku symbolu zgłasza LookupError z listą bliskich nazw."""
    candidates = _symbol_candidates(path, text, lines)
    exact = [c for c in candidates if c[2] == name] or [c for c in candidates if c[2].split(".")[-1] == name]
    if exact:
        return exact[0][0], exact[0][1]
    near = sorted({c[2] for c in candidates if name.lower() in c[2].lower()})[:8]
    raise LookupError(f"Symbol {name} nie istnieje w pliku." + (f" Podobne: {', '.join(near)}." if near else ""))


def _webp_size(raw: bytes) -> tuple[int, int] | None:
    kind = raw[12:16]
    if kind == b"VP8X":
        return 1 + int.from_bytes(raw[24:27], "little"), 1 + int.from_bytes(raw[27:30], "little")
    if kind == b"VP8L":
        bits = int.from_bytes(raw[21:25], "little")
        return (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
    if kind == b"VP8 ":
        width, height = struct.unpack("<HH", raw[26:30])
        return width & 0x3FFF, height & 0x3FFF
    return None


def _jpeg_size(raw: bytes) -> tuple[int, int] | None:
    """Zwraca wymiary z pierwszego znacznika ramki (SOFn) w strumieniu JPEG."""
    position = 2
    while position + 9 < len(raw):
        if raw[position] != 0xFF:
            position += 1
            continue
        marker = raw[position + 1]
        if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
            position += 2
            continue
        length = struct.unpack(">H", raw[position + 2:position + 4])[0]
        if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            height, width = struct.unpack(">HH", raw[position + 5:position + 9])
            return width, height
        position += 2 + length
    return None


def image_size(raw: bytes) -> tuple[int, int] | None:
    """Zwraca parę (szerokość, wysokość) dla PNG, GIF, JPEG i WebP; None oznacza format nierozpoznany."""
    try:
        if raw.startswith(b"\x89PNG\r\n\x1a\n"):
            width, height = struct.unpack(">II", raw[16:24])
        elif raw.startswith((b"GIF87a", b"GIF89a")):
            width, height = struct.unpack("<HH", raw[6:10])
        elif raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
            return _webp_size(raw)
        elif raw.startswith(b"\xff\xd8"):
            return _jpeg_size(raw)
        else:
            return None
    except (struct.error, IndexError):
        return None
    return width, height


def _convert_image(path: str, mime: str, max_bytes: int, max_dim: int, converter: str) -> dict[str, Any]:
    """Zmniejsza obraz programem `magick` (do 4 prób, za każdym razem o 30 % mniejszy bok); {data, mime, width, height, ...} albo {error}."""
    target_png = mime == IMAGE_MIME["png"]
    dim = max_dim
    for _ in range(4):
        args = (list(IMAGE_RESOURCE_LIMITS) + [path + "[0]", "-resize", f"{dim}x{dim}>", "-strip"]
                + (["png:-"] if target_png else ["-background", "white", "-flatten", "-quality", "85", "jpeg:-"]))
        code, out, error = run_program(converter, args, timeout=60)
        if code != 0 or not out:
            return {"error": f"Konwersja obrazu nie powiodła się: {error or 'brak danych'}."}
        if len(out) <= max_bytes:
            dims = image_size(out) or (0, 0)
            return {"data": out, "mime": IMAGE_MIME["png"] if target_png else IMAGE_MIME["jpeg"], "width": dims[0], "height": dims[1],
                    "converted": True}
        dim = int(dim * 0.7)
        target_png = False
    return {"error": "Obraz po skalowaniu nadal przekracza limit rozmiaru."}


def prepare_image(path: str, mime: str, max_bytes: int, max_dim: int) -> dict[str, Any]:
    """Obraz gotowy do bloku `image`: {data, mime, width, height, converted} albo {error}. Obraz poza limitami lub w formacie
    spoza PNG/JPEG/GIF/WebP jest przeskalowany/przekonwertowany programem `magick` (katalog programów)."""
    with open(path, "rb") as stream:
        raw = stream.read(max_bytes + 1)
    size = image_size(raw) if mime in IMAGE_MIME.values() else None
    width, height = size if size else (0, 0)
    if size is not None and max(size) <= max_dim and len(raw) <= max_bytes:
        return {"data": raw, "mime": mime, "width": width, "height": height, "converted": False}
    converter = "magick" if find_program("magick") else "convert" if find_program("convert") else ""
    if not converter:
        return {"error": "Obraz przekracza limity albo ma format spoza PNG/JPEG/GIF/WebP, a program magick jest niedostępny.",
                "width": width, "height": height}
    converted = _convert_image(path, mime, max_bytes, max_dim, converter)
    if "error" in converted:
        return {**converted, "width": width, "height": height}
    return {**converted, "original": f"{width}x{height}" if size else ""}


def pdf_page_count(path: str) -> int:
    code, out, _ = run_program("pdfinfo", [path], timeout=30)
    if code != 0:
        return 0
    match = re.search(r"^Pages:\s+(\d+)", out.decode("utf-8", "replace"), re.MULTILINE)
    return int(match.group(1)) if match else 0


def pdf_text(path: str, first: int, last: int, layout: bool = True) -> tuple[list[str], str]:
    """Zwraca strony `first`…`last` jako listę tekstów stron; drugi element to komunikat błędu (pusty, gdy wszystko jest w porządku)."""
    args = (["-layout"] if layout else []) + ["-enc", "UTF-8", "-f", str(first), "-l", str(last), path, "-"]
    code, out, error = run_program("pdftotext", args, timeout=120)
    if code != 0:
        return [], error or "pdftotext zakończył się błędem"
    pages = out.decode("utf-8", "replace").split("\f")
    if pages and not pages[-1].strip():
        pages.pop()
    return pages, ""


def pdf_render(path: str, page: int, dpi: int = 100) -> bytes:
    """Zwraca stronę PDF jako PNG (pdftoppm); przy błędzie zwraca puste bajty."""
    with tempfile.TemporaryDirectory() as directory:
        root = os.path.join(directory, "p")
        code, _, _ = run_program("pdftoppm", ["-png", "-r", str(dpi), "-f", str(page), "-l", str(page), "-singlefile", path, root], timeout=120)
        try:
            with open(root + ".png", "rb") as stream:
                return stream.read() if code == 0 else b""
        except OSError:
            return b""


def notebook_lines(text: str) -> list[str]:
    """Zwraca komórki notatnika .ipynb jako wiersze tekstu: nagłówek komórki, źródło, liczba wyjść (bez zawartości wyjść i obrazów)."""
    data = json.loads(text)
    if not isinstance(data, dict) or not isinstance(data.get("cells", []), list) \
            or not all(isinstance(cell, dict) for cell in data.get("cells", [])):
        raise ValueError("brak obiektu notatnika z listą komórek")  # Wywołujący zamienia ValueError na błąd argumentu.
    rows: list[str] = []
    for index, cell in enumerate(data.get("cells", [])):
        kind = cell.get("cell_type", "?")
        source = cell.get("source", "")
        source = "".join(source) if isinstance(source, list) else str(source)
        identifier = cell.get("id", "")
        rows.append(f"[komórka {index} {kind}" + (f" id={identifier}" if identifier else "") + "]")
        rows.extend(source.split("\n") if source else [])
        outputs = cell.get("outputs") or []
        if outputs:
            kinds = sorted({o.get("output_type", "?") for o in outputs})
            rows.append(f"[wyjść: {len(outputs)} ({', '.join(kinds)})]")
    return rows


def unified_diff(old: str, new: str, label: str) -> list[str]:
    return list(difflib.unified_diff(old.split("\n"), new.split("\n"), f"a/{label}", f"b/{label}", lineterm="", n=2))

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
