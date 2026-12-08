#!/usr/bin/env python3
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/techniques/languages/rust_flow.py
# Responsibility:   Own concurrency and performance rules of the Rust suite: mutable statics, guards held across await, queries, regular expressions and string rebuilds in loops.
# Dependencies:     services/git-test/src/danaco_git_test/techniques/languages/rust_rules.py, services/git-test/src/danaco_git_test/techniques/languages/loop_blocks.py, services/git-test/src/danaco_git_test/techniques/compat.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Reguły współbieżności i wydajności zestawu Rust, oparte na analizie wierszy po usunięciu komentarzy i napisów: `rust.static-mut` (zmienna `static mut` dostępna
z wielu wątków bez synchronizacji), `rust.guard-across-await` (guard blokady standardowej trzymany przez `.await`), `rust.query-in-loop` (zapytanie z `.await` w pętli),
`rust.regex-in-loop` (kompilacja stałego wyrażenia w pętli) i `rust.format-concat-in-loop` (napis budowany od nowa przez `format!` albo `+` w pętli). Reguły podają plik, wiersz,
kolumnę i wyjaśnienie."""
from __future__ import annotations

import re

from danaco_git_test.techniques.compat import Finding
from danaco_git_test.techniques.languages import loop_blocks
from danaco_git_test.techniques.languages.loop_blocks import indent
from danaco_git_test.techniques.languages.rust_rules import clean

ECOSYSTEM = "rust"
TECHNIQUE = "rust-flow"
LOOP_START = re.compile(r"^\s*(?:'\w+:\s*)?(?:for|while|loop)\b")
STATIC_MUT = re.compile(r"^\s*(?:pub(?:\([^)]*\))?\s+)?static\s+mut\s+(\w+)")
GUARD = re.compile(r"\blet\s+(?:mut\s+)?(\w+)\s*=\s*[^;]*\.(?:lock|read|write)\(\)\s*\.(?:unwrap|expect)\(")
QUERY = re.compile(r"\.(?:fetch_one|fetch_optional|fetch_all|query_one|query_opt)\(.*\.await")
REGEX = re.compile(r"\bRegex::new\(\s*r?#*\"\"")
REBUILD = re.compile(r"^\s*(\w+)\s*=\s*(?:format!\(\s*\"\",\s*\1\b|\1\s*\+)")


def static_muts(path: str, lines: list[str]) -> list[Finding]:
    """Funkcja zwraca deklaracje `static mut`: każdy dostęp wymaga `unsafe`, a równoległe zapisy z wielu wątków są wyścigiem danych."""
    return [Finding("rust.static-mut", path, number + 1, indent(line) + 1, f"zmienna `static mut {match.group(1)}` nie jest synchronizowana: dostęp z wielu wątków to wyścig danych i niezdefiniowane zachowanie.",
                    "Użyj typu atomowego (`AtomicUsize`), `Mutex`, `RwLock` albo `OnceLock`.", TECHNIQUE, ECOSYSTEM)
            for number, line in enumerate(lines) for match in [STATIC_MUT.match(line)] if match]


def guard_awaits(lines: list[str], start: int, name: str) -> bool:
    """Funkcja zwraca prawdę, gdy po wierszu `start` guard `name` żyje do `.await`: zakres bloku nie skończył się i `drop(name)` nie został wywołany przed oczekiwaniem."""
    depth = 0
    for line in lines[start + 1:]:
        if re.search(rf"\bdrop\(\s*{re.escape(name)}\s*\)", line):
            return False
        if ".await" in line:
            return True
        depth += line.count("{") - line.count("}")
        if depth < 0:
            return False
    return False


def guards_across_await(path: str, lines: list[str]) -> list[Finding]:
    """Funkcja zwraca guardy `Mutex` i `RwLock` z biblioteki standardowej trzymane przez `.await`: zadanie zawieszone z blokadą może zablokować cały wykonawca albo dać zakleszczenie."""
    return [Finding("rust.guard-across-await", path, number + 1, indent(line) + 1, f"guard blokady `{match.group(1)}` żyje do `.await`: zawieszone zadanie trzyma blokadę, a drugie zadanie czeka na nią w wątku wykonawcy.",
                    "Zawęź zakres guarda blokiem `{ ... }` albo wywołaj `drop` przed `.await`, albo użyj `tokio::sync::Mutex`.", TECHNIQUE, ECOSYSTEM)
            for number, line in enumerate(lines) for match in [GUARD.search(line)] if match and guard_awaits(lines, number, match.group(1))]


def queries_in_loops(path: str, lines: list[str]) -> list[Finding]:
    """Funkcja zwraca zapytania odczytujące z `.await` w ciele pętli: każdy obrót czeka na osobną wymianę z bazą (wzorzec N+1)."""
    return [Finding("rust.query-in-loop", path, number + 1, indent(lines[number]) + 1, "zapytanie odczytujące z `.await` jest wykonywane w pętli: każdy obrót czeka na osobną wymianę z bazą (wzorzec N+1).",
                    "Pobierz dane jednym zapytaniem przed pętlą (`= ANY($1)`, złączenie) albo uruchom zapytania razem przez `futures::future::join_all`.", TECHNIQUE, ECOSYSTEM)
            for number in loop_blocks.lines_in_loops(lines, LOOP_START, QUERY)]


def regexes_in_loops(path: str, lines: list[str]) -> list[Finding]:
    """Funkcja zwraca kompilacje stałego wyrażenia (`Regex::new` z literałem) w ciele pętli: wzorzec jest przetwarzany w każdym obrocie, choć nie zależy od obrotu."""
    return [Finding("rust.regex-in-loop", path, number + 1, indent(lines[number]) + 1, "wyrażenie regularne o stałym wzorcu jest kompilowane w pętli: ten sam wzorzec jest przetwarzany w każdym obrocie.",
                    "Skompiluj wyrażenie raz, w `static` z `LazyLock` albo przed pętlą.", TECHNIQUE, ECOSYSTEM)
            for number in loop_blocks.lines_in_loops(lines, LOOP_START, REGEX)]


def rebuilds_in_loops(path: str, lines: list[str]) -> list[Finding]:
    """Funkcja zwraca przypisania `s = format!(\"{}..\", s, ..)` i `s = s + ..` w ciele pętli: każdy obrót buduje cały napis od nowa, więc koszt rośnie kwadratowo."""
    return [Finding("rust.format-concat-in-loop", path, number + 1, indent(lines[number]) + 1, "napis jest budowany od nowa w pętli (`format!` albo `+` z tą samą zmienną): każdy obrót kopiuje cały dotychczasowy napis.",
                    "Dopisuj do jednego `String` przez `push_str` albo `write!`.", TECHNIQUE, ECOSYSTEM)
            for number in loop_blocks.lines_in_loops(lines, LOOP_START, REBUILD)]


def analyze_source(path: str, text: str) -> list[Finding]:
    """Funkcja zwraca ustalenia reguł współbieżności i wydajności dla tekstu pliku Rust, posortowane po wierszu, kolumnie i regule."""
    lines = clean(text)
    found = static_muts(path, lines) + guards_across_await(path, lines) + queries_in_loops(path, lines) + regexes_in_loops(path, lines) + rebuilds_in_loops(path, lines)
    return sorted(found, key=lambda item: (item.line, item.column, item.rule))

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
