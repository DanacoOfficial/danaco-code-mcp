# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/files/src/danaco_files/file_text.py
# Responsibility:   Odczyt pliku zwykłego i jego tekstu dla programu Files: skan, rodzaj pliku, kodowanie, wiersze i zakresy wierszy.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Odczyt pliku zwykłego i jego tekstu dla narzędzi programu Files (czysta logika, tylko biblioteka standardowa).

Zakres: otwarcie pliku zwykłego bez podążania za dowiązaniem, skan (sha256, końce wierszy, BOM), wykrywanie rodzaju (tekst, binarka,
obraz, PDF, notatnik), dekodowanie ze znanymi kodowaniami, podział na wiersze, wybór zakresów (`ranges`, `around`, strony PDF) i mieszczenie
wierszy w limicie znaków. Moduł `ops` udostępnia te same nazwy."""
from __future__ import annotations

import codecs
import errno
import hashlib
import os
import re
import stat
import time
from collections.abc import Callable
from typing import BinaryIO

CHUNK = 1024 * 1024
HEAD_BYTES = 8192
DEFAULT_ENCODINGS = ("utf-8", "cp1250", "iso-8859-2")
BOMS = ((codecs.BOM_UTF32_LE, "utf-32", "utf-32le"), (codecs.BOM_UTF32_BE, "utf-32", "utf-32be"),
        (codecs.BOM_UTF8, "utf-8-sig", "utf-8"), (codecs.BOM_UTF16_LE, "utf-16", "utf-16le"),
        (codecs.BOM_UTF16_BE, "utf-16", "utf-16be"))
IMAGE_MIME = {"png": "image/png", "jpeg": "image/jpeg", "gif": "image/gif", "webp": "image/webp"}
CONVERTIBLE = {"bmp": "image/bmp", "tiff": "image/tiff", "ico": "image/x-icon"}


class NotRegularFileError(OSError):
    """Ścieżka wskazuje obiekt inny niż plik zwykły (potok FIFO, urządzenie, gniazdo, katalog)."""


def opened_path(descriptor: int) -> str:
    """Ścieżka pliku otwartego pod deskryptorem (`/proc/self/fd`); pusty napis, gdy system jej nie udostępnia."""
    try:
        return os.readlink(f"/proc/self/fd/{descriptor}").removesuffix(" (deleted)")
    except OSError:
        return ""


def open_regular(path: str, verify: Callable[[str], None] | None = None) -> BinaryIO:
    """Funkcja otwiera plik zwykły do odczytu bez blokowania na potokach i bez podążania za dowiązaniem w ostatnim członie.

    Obiekt inny niż plik zwykły daje NotRegularFileError.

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
    """Funkcja zwraca rodzaj końców wierszy: `crlf`, `lf`, `cr`, `mixed` albo `none`, gdy plik nie ma końca wiersza."""
    kinds = [name for name, count in (("crlf", crlf), ("lf", lf), ("cr", cr)) if count]
    return "none" if not kinds else kinds[0] if len(kinds) == 1 else "mixed"


def iso_utc(timestamp: float) -> str:
    """Funkcja zwraca czas epoki w zapisie ISO 8601 UTC (`RRRR-MM-DDTGG:MM:SSZ`)."""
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
    """Funkcja zwraca prawdę, gdy początek pliku ma bajt zerowy albo ponad 30% znaków sterujących; tekst UTF-16 i UTF-32 z BOM nie jest binarką."""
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
    """Funkcja zwraca krotkę (tekst, nazwa kodowania, czy był BOM).

    Jawne `encoding` ma pierwszeństwo (błędne bajty zamieniają się na U+FFFD); w przeciwnym razie funkcja próbuje BOM, a potem kolejne
    kodowania z `fallback`. Nazwa nieznana kończy się błędem LookupError."""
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
    """Funkcja skraca wiersz do `max_columns` znaków i dopisuje liczbę pominiętych znaków; wartość 0 wyłącza skracanie."""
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
    """Funkcja zwraca posortowane zakresy wierszy, w których zakresy nachodzące i sąsiadujące są scalone."""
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

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
