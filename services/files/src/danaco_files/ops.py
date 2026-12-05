# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/files/src/danaco_files/ops.py
# Responsibility:   Operacje na plikach wspólne dla narzędzi programu Files (czysta logika, tylko biblioteka standardowa, bez `mcp_core`).
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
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
import codecs
import csv
import difflib
import errno
import hashlib
import json
import os
import re
import shutil
import stat
import struct
import subprocess
import tempfile
import time
from collections.abc import Callable
from typing import Any, BinaryIO

from danaco_core import mcp_environment
from danaco_core import config

CHUNK = 1024 * 1024
HEAD_BYTES = 8192
DEFAULT_ENCODINGS = ("utf-8", "cp1250", "iso-8859-2")
PROGRAM_DIRS = ("/danaco-nexus/danaco-programs/bin", "/usr/local/bin", "/usr/bin")
BOMS = ((codecs.BOM_UTF32_LE, "utf-32", "utf-32le"), (codecs.BOM_UTF32_BE, "utf-32", "utf-32be"),
        (codecs.BOM_UTF8, "utf-8-sig", "utf-8"), (codecs.BOM_UTF16_LE, "utf-16", "utf-16le"),
        (codecs.BOM_UTF16_BE, "utf-16", "utf-16be"))
#: Argumenty ograniczają zasoby konwersji obrazu (`magick`): pamięć i dysk pomocniczy; stoją przed plikiem wejściowym.
IMAGE_RESOURCE_LIMITS = ("-limit", "memory", "512MiB", "-limit", "disk", "2GiB")
IMAGE_MIME = {"png": "image/png", "jpeg": "image/jpeg", "gif": "image/gif", "webp": "image/webp"}
CONVERTIBLE = {"bmp": "image/bmp", "tiff": "image/tiff", "ico": "image/x-icon"}


def find_program(name: str) -> str:
    """Zwraca ścieżkę programu, szukając w PATH, potem katalog programów Danaco, `/usr/local/bin`, `/usr/bin`; pusty napis, gdy brak."""
    if os.path.isabs(name):
        return name if os.access(name, os.X_OK) else ""
    found = shutil.which(name)
    if found:
        return found
    for directory in PROGRAM_DIRS:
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


class NotRegularFileError(OSError):
    """Ścieżka wskazuje obiekt inny niż plik zwykły (potok FIFO, urządzenie, gniazdo, katalog)."""


def opened_path(descriptor: int) -> str:
    """Ścieżka pliku otwartego pod deskryptorem (`/proc/self/fd`); pusty napis, gdy system jej nie udostępnia."""
    try:
        return os.readlink(f"/proc/self/fd/{descriptor}").removesuffix(" (deleted)")
    except OSError:
        return ""


def open_regular(path: str, verify: Callable[[str], None] | None = None) -> BinaryIO:
    """Plik zwykły otwarty do odczytu bez blokowania na potokach i bez podążania za dowiązaniem w ostatnim członie; obiekt inny niż
    plik zwykły daje NotRegularFileError.

    Typ sprawdza `fstat` na otwartym deskryptorze, więc podmiana pliku po wcześniejszej kontroli nie omija sprawdzenia. `verify`
    dostaje ścieżkę faktycznie otwartego pliku (po otwarciu) i zgłasza wyjątek, gdy odczyt nie jest dozwolony: zamyka okno
    między kontrolą polityki a otwarciem."""
    descriptor = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC | os.O_NOFOLLOW)
    try:
        if not stat.S_ISREG(os.fstat(descriptor).st_mode):
            raise NotRegularFileError(errno.EINVAL, "to nie jest plik zwykły", path)
        actual = opened_path(descriptor) if verify is not None else ""
        if verify is not None and actual:
            verify(actual)
        return os.fdopen(descriptor, "rb")
    except BaseException:
        os.close(descriptor)
        raise


def scan_file(path: str, verify: Callable[[str], None] | None = None) -> dict:
    """Wykonuje jeden przebieg po pliku zwykłym i zwraca: sha256, rozmiar, mtime, liczniki końców wierszy i początek (do wykrycia typu)."""
    digest = hashlib.sha256()
    crlf = lf = cr = 0
    head = b""
    previous_cr = False
    size = 0
    last = b""
    with open_regular(path, verify) as stream:
        info = os.fstat(stream.fileno())
        while True:
            chunk = stream.read(CHUNK)
            if not chunk:
                break
            if not head:
                head = chunk[:HEAD_BYTES]
            digest.update(chunk)
            size += len(chunk)
            inside = chunk.count(b"\r\n")
            across = 1 if previous_cr and chunk.startswith(b"\n") else 0  # Para \r\n może być rozdzielona granicą porcji.
            crlf += inside + across
            lf += chunk.count(b"\n") - inside - across
            cr += chunk.count(b"\r") - inside
            if across:
                cr -= 1
            previous_cr = chunk.endswith(b"\r")
            last = chunk[-1:]
    ends_newline = size > 0 and (last in (b"\n", b"\r"))
    eol = eol_name(crlf, lf, cr)
    lines = crlf + lf + cr + (0 if ends_newline or size == 0 else 1)
    return {"sha256": digest.hexdigest(), "size": size, "mtime": info.st_mtime, "mtime_ns": info.st_mtime_ns, "head": head,
            "eol": eol, "lines": lines, "crlf": crlf, "lf": lf, "cr": cr}


def eol_name(crlf: int, lf: int, cr: int) -> str:
    kinds = [name for name, count in (("crlf", crlf), ("lf", lf), ("cr", cr)) if count]
    return "none" if not kinds else kinds[0] if len(kinds) == 1 else "mixed"


def iso_utc(timestamp: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(timestamp))


def detect_byte_order_mark(head: bytes) -> tuple[str, str]:
    """Zwraca parę (kodek Pythona, nazwa kodowania) dla BOM; ('', '') oznacza brak BOM."""
    for mark, codec, name in BOMS:
        if head.startswith(mark):
            return codec, name
    return "", ""


def guess_encoding(head: bytes, fallback=DEFAULT_ENCODINGS) -> str:
    """Zwraca nazwę kodowania na podstawie początku pliku (BOM, UTF-8, potem kodowania zapasowe)."""
    _, name = detect_byte_order_mark(head)
    if name:
        return name
    try:
        head.decode("utf-8")
        return "utf-8"
    except UnicodeDecodeError as error:
        if error.start >= len(head) - 3:  # Początek pliku uciął znak wielobajtowy.
            return "utf-8"
    return decode_bytes(head, "", fallback)[1]


def looks_binary(head: bytes) -> bool:
    if detect_byte_order_mark(head)[0] in ("utf-16", "utf-32"):
        return False
    if b"\x00" in head:
        return True
    if not head:
        return False
    odd = sum(1 for byte in head if byte < 9 or 13 < byte < 32 and byte != 27)
    return odd / len(head) > 0.30


BINARY_SIGNATURES = (
    (b"PK\x03\x04", "archiwum ZIP lub dokument pakowany"), (b"\x1f\x8b", "archiwum gzip"), (b"\x7fELF", "plik wykonywalny ELF"),
    (b"SQLite format 3", "baza SQLite"), (b"BZh", "archiwum bzip2"), (b"\xfd7zXZ", "archiwum xz"),
    (b"7z\xbc\xaf", "archiwum 7z"), (b"OggS", "dźwięk Ogg"), (b"ID3", "dźwięk MP3"), (b"fLaC", "dźwięk FLAC"),
)


def _image_mime(path: str, head: bytes) -> str:
    """Typ MIME obrazu rozpoznany po sygnaturze (BMP i ICO także po rozszerzeniu); pusty napis, gdy to nie obraz."""
    lowered = path.lower()
    signatures = (
        (head.startswith(b"\x89PNG\r\n\x1a\n"), IMAGE_MIME["png"]),
        (head.startswith(b"\xff\xd8\xff"), IMAGE_MIME["jpeg"]),
        (head.startswith((b"GIF87a", b"GIF89a")), IMAGE_MIME["gif"]),
        (head[:4] == b"RIFF" and head[8:12] == b"WEBP", IMAGE_MIME["webp"]),
        (head.startswith(b"BM") and len(head) > 14 and lowered.endswith(".bmp"), CONVERTIBLE["bmp"]),
        (head[:4] in (b"II*\x00", b"MM\x00*"), CONVERTIBLE["tiff"]),
        (head.startswith(b"\x00\x00\x01\x00") and lowered.endswith(".ico"), CONVERTIBLE["ico"]),
    )
    return next((mime for matched, mime in signatures if matched), "")


def classify(path: str, head: bytes) -> tuple[str, str]:
    """Zwraca parę (rodzaj, szczegół): ('image', mime), ('pdf', ''), ('notebook', ''), ('binary', opis), ('text', '')."""
    mime = _image_mime(path, head)
    if mime:
        return "image", mime
    if head.lstrip()[:5] == b"%PDF-":
        return "pdf", ""
    if path.lower().endswith(".ipynb") and not looks_binary(head):
        return "notebook", ""
    if looks_binary(head):
        return "binary", next((label for magic, label in BINARY_SIGNATURES if head.startswith(magic)), "dane binarne")
    return "text", ""


def decode_bytes(raw: bytes, encoding: str = "", fallback=DEFAULT_ENCODINGS) -> tuple[str, str, bool]:
    """Zwraca krotkę (tekst, nazwa kodowania, czy był BOM). Jawne `encoding` ma pierwszeństwo (błędne bajty zamieniają się na U+FFFD); w przeciwnym razie funkcja próbuje
    BOM, a potem kolejne kodowania z `fallback`. Nazwa nieznana kończy się błędem LookupError."""
    codec, name = detect_byte_order_mark(raw[:4])
    if codec and not encoding:
        return raw.decode(codec, "replace"), name, True
    if encoding:
        codecs.lookup(encoding)
        text = raw.decode(encoding, "replace")
        return text.lstrip("\ufeff") if encoding.lower().replace("_", "-") in ("utf-8", "utf8") else text, encoding.lower(), bool(codec)
    for candidate in fallback:
        try:
            return raw.decode(candidate), candidate.lower(), False
        except (UnicodeDecodeError, LookupError):
            continue
    return raw.decode("utf-8", "replace"), "utf-8", False


def split_lines(text: str) -> list[str]:
    """Zwraca wiersze tekstu bez końców (\\n, \\r\\n i samotne \\r) i bez wiersza pustego po ostatnim końcu wiersza."""
    if "\r" in text:
        text = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    return lines


def truncate_line(line: str, max_columns: int) -> str:
    if max_columns > 0 and len(line) > max_columns:
        return f"{line[:max_columns]}…[+{len(line) - max_columns} zn.]"
    return line


def number_lines(numbered: list[tuple[int, str]], numbers: bool = True, indent: str = "") -> list[str]:
    """Zwraca wiersze w postaci `<numer>\\t<tekst>` albo samego tekstu."""
    return [f"{indent}{number}\t{text}" if numbers else f"{indent}{text}" for number, text in numbered]


def fit_lines(lines: list[str], max_chars: int) -> int:
    """Ile początkowych wierszy mieści się w `max_chars` (razem z separatorami); zawsze co najmniej jeden, gdy lista niepusta."""
    used = 0
    for index, line in enumerate(lines):
        used += len(line) + (1 if index else 0)
        if used > max_chars:
            return max(index, 1)
    return len(lines)


def parse_ranges(ranges, total: int, maximum: int = 50) -> list[tuple[int, int]]:
    """Zamienia listę [od, do] (1-based, włącznie) na scalone, posortowane zakresy w granicach pliku. Błąd zgłasza jako ValueError z komunikatem."""
    if not isinstance(ranges, list) or not ranges:
        raise ValueError("Pole ranges musi być niepustą listą par [od, do].")
    if len(ranges) > maximum:
        raise ValueError(f"Pole ranges przyjmuje najwyżej {maximum} zakresów; podano {len(ranges)}.")
    result: list[tuple[int, int]] = []
    for item in ranges:
        if not (isinstance(item, (list, tuple)) and len(item) == 2 and all(isinstance(x, int) and not isinstance(x, bool) for x in item)):
            raise ValueError("Każdy zakres w ranges musi być parą liczb całkowitych [od, do], np. [10, 40].")
        low, high = item
        if low < 1 or high < low:
            raise ValueError(f"Zakres [{low}, {high}] jest niepoprawny: wymagane 1 <= od <= do.")
        if low > total:
            continue
        result.append((low, min(high, total)))
    return merge_ranges(result)


def merge_ranges(ranges: list[tuple[int, int]]) -> list[tuple[int, int]]:
    merged: list[tuple[int, int]] = []
    for low, high in sorted(ranges):
        if merged and low <= merged[-1][1] + 1:
            merged[-1] = (merged[-1][0], max(merged[-1][1], high))
        else:
            merged.append((low, high))
    return merged


def around_ranges(lines: list[str], pattern: str, context: int = 3, maximum_matches: int = 50) -> tuple[list[tuple[int, int]], int]:
    """Zwraca parę (zakresy wokół wierszy pasujących do wyrażenia, liczba trafień). Błąd re.error zamienia na ValueError."""
    try:
        expression = re.compile(pattern)
    except re.error as error:
        raise ValueError(f"Wyrażenie around.pattern jest niepoprawne: {error}.") from None
    hits = [number for number, line in enumerate(lines, 1) if expression.search(line)]
    total = len(hits)
    ranges = [(max(1, n - context), min(len(lines), n + context)) for n in hits[:maximum_matches]]
    return merge_ranges(ranges), total


def parse_pages(spec: str, total: int, maximum: int) -> list[int]:
    """Zamienia zapisy „3”, „1-5”, „2,5-7” na posortowaną listę stron w granicach dokumentu; ValueError dla niepoprawnej postaci."""
    pages: set[int] = set()
    for part in re.split(r"\s*,\s*", spec.strip()):
        match = re.fullmatch(r"(\d+)(?:\s*-\s*(\d+))?", part)
        if not match:
            raise ValueError(f"Pole pages ma niepoprawną postać {spec!r}; przykłady: 3, 1-5, 2,5-7.")
        low = int(match.group(1))
        high = int(match.group(2) or low)
        if low < 1 or high < low:
            raise ValueError(f"Zakres stron {part} jest niepoprawny.")
        pages.update(range(low, min(high, total) + 1))
    if not pages:
        raise ValueError(f"Dokument ma {total} stron; pages wskazuje strony poza dokumentem.")
    result = sorted(pages)
    if len(result) > maximum:
        raise ValueError(f"Jedno wywołanie czyta najwyżej {maximum} stron PDF; pages wskazuje {len(result)}.")
    return result


def _python_signature(node) -> str:
    if isinstance(node, ast.ClassDef):
        bases = ", ".join(ast.unparse(base) for base in node.bases)
        return f"class {node.name}({bases})" if bases else f"class {node.name}"
    prefix = "async def" if isinstance(node, ast.AsyncFunctionDef) else "def"
    arguments = ast.unparse(node.args)
    if len(arguments) > 80:
        arguments = arguments[:77] + "…"
    return f"{prefix} {node.name}({arguments})"


def _python_nodes(tree) -> list[tuple[int, int, int, str, str, str]]:
    """Zwraca krotki (początek, koniec, głębokość, rodzaj, podpis, nazwa kwalifikowana) dla klas i funkcji."""
    found: list[tuple[int, int, int, str, str, str]] = []

    def walk(body, depth: int, scope: str) -> None:
        for node in body:
            if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                start = min([node.lineno] + [d.lineno for d in node.decorator_list])
                qualified = f"{scope}.{node.name}" if scope else node.name
                found.append((start, node.end_lineno or node.lineno, depth, "class" if isinstance(node, ast.ClassDef) else "def",
                              _python_signature(node), qualified))
                walk(node.body, depth + 1, qualified)

    walk(tree.body, 0, "")
    return found


def python_outline(text: str) -> list[tuple[int, int | None, int, str]]:
    """(początek, koniec, głębokość, podpis); SyntaxError przechodzi do wywołującego."""
    return [(s, e, d, sig) for s, e, d, _, sig, _ in _python_nodes(ast.parse(text))]


_REGEX_OUTLINE = re.compile(
    r"^\s*(?:export\s+)?(?:default\s+)?(?:public\s+|private\s+|protected\s+|static\s+|async\s+|abstract\s+|final\s+)*"
    r"(?:(?:def|class|function|func|fn|fun|interface|struct|enum|trait|impl|module|namespace|type|object|record)\s+[\w$.<>]+"
    r"|(?:const|let|var)\s+[\w$]+\s*=\s*(?:async\s*)?(?:\([^)]*\)|[\w$]+)\s*=>)")


def regex_outline(lines: list[str]) -> list[tuple[int, int | None, int, str]]:
    result: list[tuple[int, int | None, int, str]] = []
    for number, line in enumerate(lines, 1):
        if _REGEX_OUTLINE.match(line):
            indent = (len(line) - len(line.lstrip())) // 4
            result.append((number, None, min(indent, 6), line.strip()[:120]))
    return result


def markdown_outline(lines: list[str]) -> list[tuple[int, int | None, int, str]]:
    result: list[tuple[int, int | None, int, str]] = []
    fenced = False
    for number, line in enumerate(lines, 1):
        if line.lstrip().startswith(("```", "~~~")):
            fenced = not fenced
        match = None if fenced else re.match(r"^(#{1,6})\s+(.*\S)\s*$", line)
        if match:
            result.append((number, None, len(match.group(1)) - 1, f"{match.group(1)} {match.group(2)}"[:120]))
    return result


def json_outline(text: str) -> list[tuple[int, int | None, int, str]]:
    """Klucze najwyższego poziomu JSON z typem i rozmiarem (numer „wiersza” to kolejność klucza)."""
    data = json.loads(text)
    rows: list[tuple[int, int | None, int, str]] = []
    if isinstance(data, dict):
        for index, (key, value) in enumerate(data.items(), 1):
            rows.append((index, None, 0, f"{key}: {_shape(value)}"))
    else:
        rows.append((1, None, 0, _shape(data)))
    return rows


def _shape(value) -> str:
    if isinstance(value, dict):
        return f"obiekt({len(value)})"
    if isinstance(value, list):
        return f"lista({len(value)})"
    return type(value).__name__ if value is not None else "null"


def csv_outline(lines: list[str], delimiter: str) -> list[tuple[int, int | None, int, str]]:
    if not lines:
        return []
    header = next(csv.reader([lines[0]], delimiter=delimiter), [])
    return [(1, None, 0, f"kolumny({len(header)}): " + ", ".join(header)[:300]), (len(lines), None, 0, f"wierszy danych: {max(len(lines) - 1, 0)}")]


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


def python_symbol_rows(text: str) -> list[str]:
    """Wiersze `<wiersz>: <rodzaj> <Klasa.metoda>(<argumenty>)` dla klas i funkcji Pythona (ten sam parser `ast` co zarys), bez treści;
    SyntaxError przechodzi do wywołującego."""
    rows: list[str] = []
    for start, _end, _depth, _kind, signature, qualified in _python_nodes(ast.parse(text)):
        head, bracket, tail = signature.partition("(")
        name = qualified.rsplit(".", 1)[-1]
        rows.append(f"{start}: {head[:len(head) - len(name)]}{qualified}{bracket}{tail}")
    return rows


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


def format_outline(rows: list[tuple[int, int | None, int, str]]) -> list[str]:
    return [f"{start}-{end}\t{'  ' * depth}{label}" if end and end != start else f"{start}\t{'  ' * depth}{label}"
            for start, end, depth, label in rows]


def block_end(lines: list[str], start: int) -> int:
    """Zwraca koniec bloku rozpoczętego w wierszu `start` (1-based), wykrywany po nawiasach klamrowych albo wcięciu. To heurystyka dla języków bez parsera."""
    first = lines[start - 1]
    depth, seen = 0, False
    if "{" in first or (start < len(lines) and lines[start].strip().startswith("{")):
        for number in range(start, len(lines) + 1):
            for char in lines[number - 1]:
                if char == "{":
                    depth += 1
                    seen = True
                elif char == "}":
                    depth -= 1
            if seen and depth <= 0:
                return number
        return len(lines)
    indent = len(first) - len(first.lstrip())
    end = start
    for number in range(start + 1, len(lines) + 1):
        line = lines[number - 1]
        if line.strip() and len(line) - len(line.lstrip()) <= indent:
            break
        if line.strip():
            end = number
    return end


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


_JSON_TOKEN = re.compile(r"\.?([^.\[\]]+)|\[(\d+)\]|\[\"([^\"]*)\"\]|\['([^']*)'\]")


def json_select(data, path: str):
    """Wybiera element po ścieżce `a.b[0].c`; LookupError z opisem, gdzie ścieżka się urywa."""
    position, current = 0, data
    path = path.strip()
    if path in ("", "$"):
        return data
    path = path.removeprefix("$")
    walked = "$"
    while position < len(path):
        match = _JSON_TOKEN.match(path, position)
        if not match or match.end() == position:
            raise LookupError(f"Ścieżka json_path ma niepoprawną składnię w pozycji {position}: {path!r}.")
        position = match.end()
        key, index, double, single = match.groups()
        if index is not None:
            if not isinstance(current, list) or int(index) >= len(current):
                raise LookupError(f"Ścieżka json_path urywa się w {walked}: brak elementu [{index}].")
            current, walked = current[int(index)], f"{walked}[{index}]"
        else:
            name = key if key is not None else double if double is not None else single
            if not isinstance(current, dict) or name not in current:
                available = ", ".join(list(current)[:10]) if isinstance(current, dict) else ""
                raise LookupError(f"Ścieżka json_path urywa się w {walked}: brak klucza {name}." + (f" Dostępne: {available}." if available else ""))
            current, walked = current[name], f"{walked}.{name}"
    return current


def json_limit_depth(value, depth: int):
    """Zastępuje poddrzewa głębsze niż `depth` krótkimi znacznikami."""
    if depth < 0:
        return value
    if isinstance(value, dict):
        return {k: json_limit_depth(v, depth - 1) for k, v in value.items()} if depth > 0 else f"{{…{len(value)}}}"
    if isinstance(value, list):
        return [json_limit_depth(v, depth - 1) for v in value] if depth > 0 else f"[…{len(value)}]"
    return value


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
