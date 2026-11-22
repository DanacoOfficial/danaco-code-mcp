# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Polecenie `danaco-header`: kontrola i wstawianie nagłówka producenta w plikach repozytorium.

Używa tych samych funkcji co narzędzia zapisu (`write_tools.apply_header`, `atomic_write`): ten sam nagłówek, te same składnie komentarzy,
ta sama pozycja wstawienia i ta sama migracja starych oznaczeń.

- `danaco-header --check ŚCIEŻKA…` wypisuje pliki bez nagłówka, ze starym oznaczeniem albo z parą Danaco Nurt; kod wyjścia 1, gdy takie są.
- `danaco-header --apply ŚCIEŻKA…` wstawia nagłówek albo migruje; zapis atomowy z zachowaniem kodowania, BOM i końców wierszy.

Ścieżka może wskazywać plik albo katalog. Katalogi z listy `SKIP_DIRECTORIES` leżące pod katalogiem argumentu są pomijane; sam katalog
wskazany w argumencie (na przykład `build`) jest przetwarzany. Pomijane są też pliki `*.min.*`, pliki blokad, pliki wygenerowane, `LICENSE*`,
`NOTICE*`, `COPYING*`, pliki binarne i niedekodowalne, dowiązania symboliczne oraz formaty bez komentarza.
"""
from __future__ import annotations

import argparse
import collections
import dataclasses
import fnmatch
import os
import re
import sys
from collections.abc import Iterator, Sequence

from danaco_core import mcp_core as core
from danaco_files import ops
from danaco_files import write_tools as tools

SKIP_DIRECTORIES = frozenset({".git", "node_modules", "vendor", "third_party", "target", "dist", "build", "__pycache__", ".venv"})
LOCK_FILES = frozenset({"package-lock.json", "cargo.lock"})
LICENSE_PREFIXES = ("license", "notice", "copying")
GENERATED_LINE = re.compile(r"^\s*(?:#|//|/\*+|\*|<!--|--)\s*.*(?:@generated\b|Code generated .* DO NOT EDIT)")
REASONS = {
    "directory": "katalog wyłączony",
    "minified": "plik zminimalizowany",
    "lock": "plik blokady",
    "generated": "plik wygenerowany",
    "license": "plik licencji",
    "binary": "plik binarny",
    "undecodable": "plik nie do zdekodowania",
    "no_comment": "format bez komentarza",
    "foreign": "cudzy nagłówek licencyjny",
    "symlink": "dowiązanie symboliczne",
    "error": "błąd odczytu albo zapisu",
}
KIND_LABELS = {"missing": "bez nagłówka", "legacy": "stare oznaczenie", "pair": "para Copyright i SPDX (Danaco Nurt)"}


@dataclasses.dataclass(frozen=True)
class Outcome:
    """Opisuje wynik dla jednej ścieżki: `changed` (nagłówek wstawiony), `migrated` (stare oznaczenie zastąpione), `unchanged` albo `skipped`."""

    path: str
    status: str
    kind: str = ""
    reason: str = ""


def name_reason(name: str) -> str:
    """Powód pominięcia wynikający wyłącznie z nazwy pliku; pusty napis, gdy nazwa nie wyklucza pliku."""
    lower = name.lower()
    if lower.startswith(LICENSE_PREFIXES):
        return "license"
    if fnmatch.fnmatchcase(lower, "*.min.*"):
        return "minified"
    if lower.endswith(".lock") or lower in LOCK_FILES:
        return "lock"
    return ""


def candidates(argument: str) -> Iterator[tuple[str, str]]:
    """Zwraca pary (ścieżka, powód pominięcia lub pusty napis) dla pliku albo dla katalogu przeglądanego w porządku alfabetycznym."""
    if not os.path.isdir(argument) or os.path.islink(argument):
        yield argument, "symlink" if os.path.islink(argument) else name_reason(os.path.basename(argument))
        return
    for directory, subdirectories, files in os.walk(argument):
        subdirectories.sort()
        for name in [name for name in subdirectories if name in SKIP_DIRECTORIES or os.path.islink(os.path.join(directory, name))]:
            subdirectories.remove(name)
            yield os.path.join(directory, name), "symlink" if os.path.islink(os.path.join(directory, name)) else "directory"
        for name in sorted(files):
            path = os.path.join(directory, name)
            yield path, "symlink" if os.path.islink(path) else name_reason(name)


def is_generated(lines: list[str]) -> bool:
    return any(GENERATED_LINE.match(line) for line in lines[:tools.MARK_SCAN_LINES])


def inspect(path: str, apply: bool) -> Outcome:
    """Ocenia plik i, przy `apply`, zapisuje go atomowo z nagłówkiem; nie zmienia pliku pominiętego ani zgodnego."""
    try:
        with open(path, "rb") as stream:
            raw = stream.read()
    except OSError:
        return Outcome(path, "skipped", reason="error")
    if ops.looks_binary(raw[:8192]):
        return Outcome(path, "skipped", reason="binary")
    extension = os.path.splitext(path)[1].lower()
    if tools.comment_syntax(extension) is None:
        return Outcome(path, "skipped", reason="no_comment")
    try:
        doc = tools.load_doc(raw)
    except core.ToolError:
        return Outcome(path, "skipped", reason="undecodable")
    if is_generated(doc.text.split("\n")):
        return Outcome(path, "skipped", reason="generated")
    state, text = tools.apply_header(extension, doc.text, tools.current_year())
    if state.kind == "present":
        return Outcome(path, "unchanged")
    if state.kind == "foreign":
        return Outcome(path, "skipped", reason="foreign")
    status = "changed" if state.kind == "missing" else "migrated"
    if apply:
        try:
            tools.atomic_write(path, doc.encode(text), os.stat(path))
        except (OSError, core.ToolError):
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
