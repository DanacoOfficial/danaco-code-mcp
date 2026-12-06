# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           tools/header/producer_header.py
# Responsibility:   Rules and command of the three-line producer header (danaco-header --check, --apply).
# Dependencies:     python3 (standard library only)
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Reguły i polecenie trzywierszowego nagłówka producenta (`danaco-header`).

Moduł jest samodzielny: używa wyłącznie biblioteki standardowej i nie zależy od programów serwera MCP. Narzędzia zapisu plików
(`Write`, `Edit`, `NotebookEdit`) nagłówka nie wstawiają; nagłówek wstawia się świadomie tym poleceniem albo `tools/standard/add-headers.py`,
a jego brak zgłasza kontrola standardu projektu.

- `danaco-header --check ŚCIEŻKA…` wypisuje pliki bez nagłówka, ze starym oznaczeniem albo z parą Danaco Nurt; kod wyjścia 1, gdy takie są.
- `danaco-header --apply ŚCIEŻKA…` wstawia nagłówek albo migruje; zapis atomowy z zachowaniem kodowania, BOM i końców wierszy.

Pomijane są: pliki leżące pod katalogiem z listy `SKIP_DIRECTORIES` (także podane wprost; wyjątek: sam argument będący katalogiem z listy,
na przykład `build`, jest przetwarzany), pliki `*.min.*`, pliki blokad, pliki wygenerowane (także z polskimi znacznikami), pliki skompilowane
(pragma `@bytecode`), `LICENSE*`, `NOTICE*`, `COPYING*`, pliki binarne i niedekodowalne, dowiązania symboliczne oraz formaty bez komentarza.
Cudzy `Copyright` albo `SPDX-License-Identifier` w pierwszych 10 wierszach zostawia plik bez zmian.
"""
from __future__ import annotations

import argparse
import codecs
import collections
import contextlib
import dataclasses
import fnmatch
import os
import re
import stat
import sys
import tempfile
import time
from collections.abc import Iterator, Sequence
from typing import Literal

HASH_COMMENT = frozenset({".py", ".sh", ".bash", ".toml", ".yaml", ".yml", ".ini", ".cfg", ".conf"})
MARKUP_COMMENT = frozenset({".md", ".html", ".htm", ".xml", ".svg"})
SLASH_COMMENT = frozenset({".js", ".mjs", ".cjs", ".ts", ".mts", ".cts", ".jsx", ".tsx", ".scss", ".go", ".rs", ".c", ".h", ".cpp", ".java", ".kt", ".swift", ".php"})
DASH_COMMENT = frozenset({".sql", ".lua"})
MARK_SCAN_LINES = 10
CODING_LINE = re.compile(r"^[ \t\f]*#.*?coding[:=][ \t]*[-\w.]+")
LOCK_FILES = frozenset({"package-lock.json", "npm-shrinkwrap.json", "pnpm-lock.yaml", "cargo.lock"})
LICENSE_PREFIXES = ("license", "notice", "copying")
PRAGMA_BUN = re.compile(r"^//\s*@bun\b")
BYTECODE_LINE = re.compile(r"^\s*//.*@bytecode\b")
#: Stała zawiera znaczniki pliku wygenerowanego w komentarzu pierwszych wierszy (wielkość liter bez znaczenia, także po polsku).
GENERATED_LINE = re.compile(r"^\s*(?:#|//|/\*+|\*|<!--|--)\s*.*(?:@generated\b|Code generated .* DO NOT EDIT|Plik wygenerowany|"
                            r"Wygenerowano automatycznie|Wygenerowane przez|Nie edytować|Nie edytuj ręcznie)", re.IGNORECASE)
#: Katalogi, w których nagłówek nie jest ani wstawiany, ani zastępowany (kod zewnętrzny, wyniki budowy, dane testowe).
SKIP_DIRECTORIES = frozenset({".git", "node_modules", "vendor", "third_party", "target", "dist", "build", "__pycache__", ".venv",
                              "testdata", "fixtures", "golden", "corpus", "snapshots", "__snapshots__"})
#: Jedyne miejsce z treścią nagłówka producenta: trzy wiersze, wyłącznie ASCII; `{year}` to rok UTC pierwszego wstawienia.
HEADER_TEMPLATE = """Copyright (c) {year} Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
https://github.com/DanacoOfficial | support@danaco-group.pl"""
HEADER_OWNER = "Danaco Holding Group Sp. z o.o."
FOREIGN_MARKERS = ("Copyright", "SPDX-License-Identifier")
#: Dawne jednowierszowe oznaczenie agenta w komentarzu; polecenie zastępuje je nagłówkiem producenta.
LEGACY_MARK = "Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official"
PAIR_COPYRIGHT = re.compile(r"Copyright (?:\(c\) )?\d{4} Danaco Holding Group Sp\. z o\.o\.")
PAIR_LICENSE = "SPDX-License-Identifier: Apache-2.0"
DEFAULT_ENCODINGS = ("utf-8", "cp1250", "iso-8859-2")
BYTE_ORDER_MARKS = (
    (codecs.BOM_UTF32_LE, "utf-32-le"), (codecs.BOM_UTF32_BE, "utf-32-be"), (codecs.BOM_UTF16_LE, "utf-16-le"),
    (codecs.BOM_UTF16_BE, "utf-16-be"), (codecs.BOM_UTF8, "utf-8"),
)
BINARY_SAMPLE_BYTES = 8192
REASONS = {
    "directory": "katalog wyłączony",
    "minified": "plik zminimalizowany",
    "lock": "plik blokady",
    "generated": "plik wygenerowany",
    "compiled": "plik skompilowany",
    "license": "plik licencji",
    "binary": "plik binarny",
    "undecodable": "plik nie do zdekodowania",
    "no_comment": "format bez komentarza",
    "foreign": "cudzy nagłówek licencyjny",
    "symlink": "dowiązanie symboliczne",
    "error": "błąd odczytu albo zapisu",
}
KIND_LABELS = {"missing": "bez nagłówka", "legacy": "stare oznaczenie", "pair": "para Copyright i SPDX (Danaco Nurt)"}


class HeaderError(Exception):
    """Plik nie jest tekstem w znanym kodowaniu albo tekstu nie da się zapisać w kodowaniu pliku."""


@dataclasses.dataclass(frozen=True)
class HeaderState:
    """Opisuje nagłówek w pierwszych wierszach pliku: `missing` wymaga wstawienia, a `legacy` (wiersz `LEGACY_MARK`) i `pair`
    (para `Copyright … Danaco Holding Group` oraz `SPDX-License-Identifier: Apache-2.0` z projektu Danaco Nurt) wymagają zastąpienia
    wierszy `[start, end)`. Stany `present` i `foreign` (cudzy `Copyright` albo SPDX) nie zmieniają pliku, a `unsupported` oznacza
    format bez komentarza. Stan `skipped` oznacza plik wygenerowany albo skompilowany (powód w polu `reason`). Pole `redundant`
    oznacza, że nagłówek producenta już jest, więc wiersz `legacy` tylko znika."""

    kind: Literal["missing", "legacy", "pair", "present", "foreign", "unsupported", "skipped"]
    start: int = 0
    end: int = 0
    redundant: bool = False
    reason: str = ""


@dataclasses.dataclass
class TextDocument:
    """Klasa opisuje plik tekstowy: tekst roboczy (EOL CRLF sprowadzone do LF), kodowanie, BOM i styl końców wierszy."""

    text: str
    encoding: str
    byte_order_mark: bytes
    eol: str

    def encode(self, work: str) -> bytes:
        """Zwraca bajty pliku dla tekstu roboczego: EOL, kodowanie i BOM jak w pliku wejściowym."""
        body = work.replace("\n", "\r\n") if self.eol == "crlf" else work
        try:
            return self.byte_order_mark + body.encode(self.encoding)
        except UnicodeEncodeError as error:
            raise HeaderError(f"Tekst zawiera znaki niedostępne w kodowaniu {self.encoding}.") from error


@dataclasses.dataclass(frozen=True)
class Outcome:
    """Opisuje wynik dla jednej ścieżki: `changed` (nagłówek wstawiony), `migrated` (stare oznaczenie zastąpione), `unchanged` albo `skipped`."""

    path: str
    status: str
    kind: str = ""
    reason: str = ""


def current_year() -> int:
    return time.gmtime().tm_year


def detect_eol(text: str) -> str:
    """Zwraca styl końców wierszy: `lf`, `crlf`, `mixed` albo `none`."""
    crlf = text.count("\r\n")
    lf = text.count("\n") - crlf
    cr = text.count("\r") - crlf
    if not (crlf or lf or cr):
        return "none"
    if crlf and not lf and not cr:
        return "crlf"
    if lf and not crlf and not cr:
        return "lf"
    return "mixed"


def looks_binary(head: bytes) -> bool:
    """Czy początek pliku wygląda na dane binarne (bajt zerowy albo ponad 30% znaków sterujących); UTF-16 i UTF-32 z BOM są tekstem."""
    if any(head.startswith(mark) for mark, name in BYTE_ORDER_MARKS if name.startswith(("utf-16", "utf-32"))):
        return False
    if b"\x00" in head:
        return True
    if not head:
        return False
    odd = sum(1 for byte in head if byte < 9 or 13 < byte < 32 and byte != 27)
    return odd / len(head) > 0.30


def load_doc(raw: bytes) -> TextDocument:
    """Dekoduje bajty pliku: BOM wyznacza kodowanie, a bez BOM próbowane są kolejno `DEFAULT_ENCODINGS`; zgłasza `HeaderError`."""
    mark, encoding, body = b"", "", raw
    for candidate_mark, name in BYTE_ORDER_MARKS:
        if raw.startswith(candidate_mark):
            mark, encoding, body = candidate_mark, name, raw[len(candidate_mark):]
            break
    if not mark and b"\x00" in body[:BINARY_SAMPLE_BYTES]:
        raise HeaderError("Plik jest binarny.")
    for candidate in [encoding] if mark else list(DEFAULT_ENCODINGS):
        try:
            text = body.decode(candidate)
        except (UnicodeDecodeError, LookupError):
            continue
        eol = detect_eol(text)
        return TextDocument(text.replace("\r\n", "\n") if eol == "crlf" else text, candidate, mark, eol)
    raise HeaderError("Plik nie jest poprawnym tekstem w znanym kodowaniu (utf-8, cp1250, iso-8859-2).")


def comment_syntax(extension: str) -> tuple[str, str] | None:
    """(początek, koniec) komentarza jednowierszowego w składni rozszerzenia; None, gdy format nie ma komentarza."""
    if extension in HASH_COMMENT:
        return "# ", ""
    if extension in MARKUP_COMMENT:
        return "<!-- ", " -->"
    if extension in SLASH_COMMENT:
        return "// ", ""
    if extension == ".css":
        return "/* ", " */"
    if extension in DASH_COMMENT:
        return "-- ", ""
    return None


def header_lines(extension: str, year: int) -> list[str]:
    """Zwraca trzy wiersze nagłówka producenta, każdy jako osobny komentarz w składni rozszerzenia (pusta lista bez komentarza)."""
    syntax = comment_syntax(extension)
    if syntax is None:
        return []
    return [f"{syntax[0]}{text}{syntax[1]}" for text in HEADER_TEMPLATE.format(year=year).split("\n")]


def _comment_body(syntax: tuple[str, str], line: str) -> str:
    """Zwraca treść wiersza będącego komentarzem w danej składni (bez znaczników); pusty napis dla wiersza innego rodzaju."""
    opening, closing = syntax[0].strip(), syntax[1].strip()
    text = line.strip()
    if not text.startswith(opening) or not text.endswith(closing):
        return ""
    return text[len(opening):len(text) - len(closing)].strip()


def insert_position(extension: str, lines: list[str]) -> int:
    """Indeks wiersza, przed którym wchodzi oznaczenie: po shebangu i wierszu kodowania, frontmatter, DOCTYPE, `<?xml`, `<?php`."""
    first = lines[0] if lines else ""
    has_shebang = first.startswith("#!") and extension not in MARKUP_COMMENT and extension != ".css"
    index = 1 if has_shebang else 0
    line = lines[index] if index < len(lines) else ""
    if extension == ".py" and CODING_LINE.match(line):
        return index + 1
    if extension in SLASH_COMMENT and PRAGMA_BUN.match(line):
        return index + 1
    if extension == ".php" and line.lstrip().startswith("<?php"):
        return index + 1
    if extension == ".md" and first.strip() == "---":
        for position in range(1, len(lines)):
            if lines[position].strip() in ("---", "..."):
                return position + 1
        return 0
    if extension in (".html", ".htm") and first.lstrip().lower().startswith("<!doctype"):
        return 1
    if extension in (".xml", ".svg") and first.lstrip().startswith("<?xml"):
        return 1
    return index


def syntax_extension(extension: str, lines: list[str]) -> str:
    """Zwraca rozszerzenie rozstrzygające o składni komentarza: plik o rozszerzeniu z komentarzem `#`, którego treść jest XML-em
    (pierwszy niepusty wiersz zaczyna się od `<`), dostaje składnię XML."""
    first = next((line for line in lines if line.strip()), "")
    return ".xml" if extension in HASH_COMMENT and first.lstrip().startswith("<") else extension


def path_in_skipped_directory(path: str) -> bool:
    """Mówi, czy plik leży pod katalogiem z `SKIP_DIRECTORIES` (nazwa pliku nie jest sprawdzana)."""
    return any(part in SKIP_DIRECTORIES for part in os.path.normpath(os.path.dirname(path)).split(os.sep))


def name_skip_reason(name: str) -> str:
    """Zwraca powód pominięcia wynikający wyłącznie z nazwy pliku (`license`, `minified`, `lock`) albo pusty napis."""
    lower = name.lower()
    if lower.startswith(LICENSE_PREFIXES):
        return "license"
    if fnmatch.fnmatchcase(lower, "*.min.*"):
        return "minified"
    return "lock" if lower.endswith(".lock") or lower in LOCK_FILES else ""


def content_skip_reason(lines: list[str]) -> str:
    """Zwraca `generated` dla pliku wygenerowanego, `compiled` dla pliku z pragmą `@bytecode` i pusty napis dla pozostałych."""
    head = lines[:MARK_SCAN_LINES]
    if any(BYTECODE_LINE.match(line) for line in head):
        return "compiled"
    return "generated" if any(GENERATED_LINE.match(line) for line in head) else ""


def header_state(extension: str, lines: list[str]) -> HeaderState:
    """Ocenia nagłówek w pierwszych `MARK_SCAN_LINES` wierszach: cudzy `Copyright` albo SPDX zostaje nietknięty, własny nagłówek nie
    jest dublowany, a stare oznaczenie (`LEGACY_MARK`) oraz para z projektu Danaco Nurt podlegają zastąpieniu."""
    extension = syntax_extension(extension, lines)
    syntax = comment_syntax(extension)
    if syntax is None:
        return HeaderState("unsupported")
    skip = content_skip_reason(lines)
    if skip:
        return HeaderState("skipped", reason=skip)
    head = lines[:MARK_SCAN_LINES]
    bodies = [_comment_body(syntax, line) for line in head]
    legacy = next((i for i, body in enumerate(bodies) if body == LEGACY_MARK), None)
    pair = next((i for i in range(len(bodies) - 1) if PAIR_COPYRIGHT.fullmatch(bodies[i]) and bodies[i + 1] == PAIR_LICENSE), None)
    owned = {legacy} | ({pair, pair + 1} if pair is not None else set())
    others = [line for index, line in enumerate(head) if index not in owned]
    if any(HEADER_OWNER in line for line in others):
        return HeaderState("present") if legacy is None else HeaderState("legacy", legacy, legacy + 1, redundant=True)
    if any(marker in line for line in others for marker in FOREIGN_MARKERS):
        return HeaderState("foreign")
    if legacy is not None:
        return HeaderState("legacy", legacy, legacy + 1)
    if pair is not None:
        return HeaderState("pair", pair, pair + 2)
    index = insert_position(extension, lines)
    return HeaderState("missing", index, index)


def apply_header(extension: str, text: str, year: int) -> tuple[HeaderState, str]:
    """Zwraca stan i tekst po zmianie: wstawia nagłówek albo zastępuje nim stare oznaczenie; w pozostałych stanach tekst bez zmian."""
    lines = text.split("\n")
    state = header_state(extension, lines)
    if state.kind not in ("missing", "legacy", "pair"):
        return state, text
    sample = lines[state.start:state.end] or lines[max(state.start - 1, 0):state.start + 1]
    carriage = "\r" if sample and sample[0].endswith("\r") else ""  # Przy mieszanych końcach wierszy nowe wiersze dostają taki koniec jak sąsiednie.
    header = [] if state.redundant else [line + carriage for line in header_lines(syntax_extension(extension, lines), year)]
    lines[state.start:state.end] = header
    return state, "\n".join(lines)


def stamp_header(extension: str, data: bytes) -> bytes:
    """Zwraca bajty pliku z nagłówkiem producenta albo z nagłówkiem w miejscu starego oznaczenia; idempotentnie, z zachowaniem
    kodowania, BOM i końców wierszy. Inne formaty, pliki binarne, niedekodowalne, wygenerowane i skompilowane wracają bez zmian."""
    if comment_syntax(extension) is None:
        return data
    try:
        doc = load_doc(data)
        _, text = apply_header(extension, doc.text, current_year())
        return data if text == doc.text else doc.encode(text)
    except HeaderError:
        return data


def write_atomically(path: str, data: bytes) -> None:
    """Zapisuje plik przez plik tymczasowy w tym samym katalogu i `os.replace`, z zachowaniem praw, konta i grupy pliku."""
    existing = os.stat(path)
    directory = os.path.dirname(path) or "."
    descriptor, temporary = tempfile.mkstemp(prefix=".danaco-header-", dir=directory)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        with contextlib.suppress(OSError):
            os.chown(temporary, existing.st_uid, existing.st_gid)
        os.chmod(temporary, stat.S_IMODE(existing.st_mode))
        os.replace(temporary, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temporary)
        raise


def candidates(argument: str) -> Iterator[tuple[str, str]]:
    """Zwraca pary (ścieżka, powód pominięcia lub pusty napis) dla pliku albo dla katalogu przeglądanego w porządku alfabetycznym."""
    if os.path.islink(argument):
        yield argument, "symlink"
        return
    if not os.path.isdir(argument):
        in_skipped = path_in_skipped_directory(argument)
        yield argument, "directory" if in_skipped else name_skip_reason(os.path.basename(argument))
        return
    for directory, subdirectories, files in os.walk(argument):
        subdirectories.sort()
        for name in [name for name in subdirectories if name in SKIP_DIRECTORIES or os.path.islink(os.path.join(directory, name))]:
            subdirectories.remove(name)
            yield os.path.join(directory, name), "symlink" if os.path.islink(os.path.join(directory, name)) else "directory"
        for name in sorted(files):
            path = os.path.join(directory, name)
            yield path, "symlink" if os.path.islink(path) else name_skip_reason(name)


def inspect(path: str, apply: bool) -> Outcome:
    """Ocenia plik i, przy `apply`, zapisuje go atomowo z nagłówkiem; nie zmienia pliku pominiętego ani zgodnego."""
    try:
        with open(path, "rb") as stream:
            raw = stream.read()
    except OSError:
        return Outcome(path, "skipped", reason="error")
    if looks_binary(raw[:BINARY_SAMPLE_BYTES]):
        return Outcome(path, "skipped", reason="binary")
    extension = os.path.splitext(path)[1].lower()
    if comment_syntax(extension) is None:
        return Outcome(path, "skipped", reason="no_comment")
    try:
        doc = load_doc(raw)
    except HeaderError:
        return Outcome(path, "skipped", reason="undecodable")
    state, text = apply_header(extension, doc.text, current_year())
    if state.kind == "skipped":
        return Outcome(path, "skipped", reason=state.reason)
    if state.kind == "present":
        return Outcome(path, "unchanged")
    if state.kind == "foreign":
        return Outcome(path, "skipped", reason="foreign")
    status = "changed" if state.kind == "missing" else "migrated"
    if apply:
        try:
            write_atomically(path, doc.encode(text))
        except (OSError, HeaderError):
            return Outcome(path, "skipped", reason="error")
    return Outcome(path, status, kind=state.kind)


def scan(arguments: Sequence[str], apply: bool) -> list[Outcome]:
    outcomes = []
    for argument in arguments:
        for path, reason in candidates(argument):
            outcomes.append(Outcome(path, "skipped", reason=reason) if reason else inspect(path, apply))
    return outcomes


def summary(outcomes: Sequence[Outcome], apply: bool) -> str:
    """Zwraca wiersz z liczbami plików zmienionych, zmigrowanych, bez zmian i pominiętych według powodu."""
    counts = collections.Counter(outcome.status for outcome in outcomes)
    reasons = collections.Counter(outcome.reason for outcome in outcomes if outcome.status == "skipped")
    skipped = ", ".join(f"{REASONS[reason]}: {number}" for reason, number in sorted(reasons.items()))
    labels = ("Zmienione", "zmigrowane") if apply else ("Do wstawienia", "do migracji")
    return (f"{labels[0]}: {counts['changed']}; {labels[1]}: {counts['migrated']}; bez zmian: {counts['unchanged']}; "
            f"pominięte: {counts['skipped']}" + (f" ({skipped})" if skipped else ""))


def report(outcomes: Sequence[Outcome], apply: bool, quiet: bool) -> None:
    if not quiet:
        for outcome in outcomes:
            if outcome.status == "skipped":
                print(f"pominięty ({REASONS[outcome.reason]}): {outcome.path}")
            elif outcome.status != "unchanged":
                print(f"{'zapisany' if apply else 'wymaga zmiany'} ({KIND_LABELS[outcome.kind]}): {outcome.path}")
    print(summary(outcomes, apply))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="danaco-header", description="Kontrola i wstawianie nagłówka producenta Danaco Official.")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true", help="wypisz pliki wymagające zmiany; kod wyjścia 1, gdy są")
    mode.add_argument("--apply", action="store_true", help="wstaw nagłówek albo zmigruj stare oznaczenie")
    parser.add_argument("--quiet", action="store_true", help="wypisz wyłącznie wiersz z liczbami")
    parser.add_argument("paths", nargs="+", metavar="ŚCIEŻKA", help="plik albo katalog")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    arguments = build_parser().parse_args(argv)
    missing = [path for path in arguments.paths if not os.path.lexists(path)]
    if missing:
        print("danaco-header: ścieżka nie istnieje: " + ", ".join(missing), file=sys.stderr)
        return 2
    outcomes = scan(arguments.paths, arguments.apply)
    report(outcomes, arguments.apply, arguments.quiet)
    if arguments.apply:
        return 1 if any(outcome.reason == "error" for outcome in outcomes) else 0
    return 1 if any(outcome.status in ("changed", "migrated") for outcome in outcomes) else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
