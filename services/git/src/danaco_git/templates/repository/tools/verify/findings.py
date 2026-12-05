#!/usr/bin/env python3
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           tools/verify/findings.py
# Responsibility:   Common format of the findings of the verification: place, rule, explanation, expected value and reproduction.
# Dependencies:     python3 (standard library only)
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Wspólny format ustaleń pełnej weryfikacji: miejsce (ścieżka względem korzenia, wiersz, kolumna), identyfikator reguły, wyjaśnienie po polsku,
oczekiwana wartość, informacja o poprawce automatycznej oraz dla błędów dynamicznych minimalny przykład odtworzenia i ślad stosu."""
from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import asdict, dataclass, field


#: Narzędzia weryfikacji są identyczne w każdym repozytorium i nie są kodem projektu, więc techniki ich nie analizują.
TOOLING_PREFIXES = ("tools/standard/", "tools/verify/")


class ToolMissing(Exception):
    """Wyjątek ToolMissing oznacza brak programu potrzebnego do kontroli: kontrola jest niesprawdzona i nigdy nie zalicza się jako zaliczona."""

    def __init__(self, name: str) -> None:
        super().__init__(f"brak programu {name} na PATH")
        self.name = name


class ToolFailure(Exception):
    """Wyjątek ToolFailure oznacza, że program kontroli nie wykonał pracy (przekroczony czas, błąd uruchomienia, niezrozumiałe wyjście)."""


@dataclass(frozen=True)
class Finding:
    """Klasa Finding opisuje jedno ustalenie weryfikacji."""

    rule: str
    path: str
    line: int
    column: int
    message: str
    expected: str = ""
    technique: str = ""
    ecosystem: str = ""
    fix_applied: bool = False
    reproduction: str = ""
    stack: tuple[str, ...] = field(default_factory=tuple)

    def place(self) -> str:
        """Funkcja zwraca miejsce ustalenia w postaci ścieżka:wiersz:kolumna."""
        if not self.line:
            return self.path
        return f"{self.path}:{self.line}:{self.column}" if self.column else f"{self.path}:{self.line}"

    def render(self) -> str:
        """Funkcja zwraca ustalenie w jednym wierszu: reguła, miejsce, wyjaśnienie i oczekiwana wartość."""
        text = f"[{self.rule}] {self.place()}: {self.message}"
        if self.expected:
            text += f" Oczekiwane: {self.expected}"
        if self.reproduction:
            text += f" Odtworzenie: {self.reproduction}"
        if self.fix_applied:
            text += " Poprawiono automatycznie."
        return text

    def to_dict(self) -> dict:
        """Funkcja zwraca ustalenie jako słownik z polami rule, path, line, column, message, expected, fix_applied i polami dodatkowymi."""
        data = asdict(self)
        data["stack"] = list(self.stack)
        return data


@dataclass
class Step:
    """Klasa Step opisuje wynik jednego kroku weryfikacji: etap, nazwę, status (ok, fail, missing, unsupported, skipped, warn), czas, końcówkę wyjścia i ustalenia."""

    stage: str
    name: str
    status: str
    seconds: float = 0.0
    detail: list[str] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)

    def failed(self, strict_missing: bool) -> bool:
        """Zwraca prawdę, gdy krok jest niepowodzeniem; brak programu (niesprawdzone) liczy się tylko w trybie ścisłym."""
        return self.status == "fail" or (self.status == "missing" and strict_missing)


def need(name: str) -> str:
    """Funkcja zwraca ścieżkę programu z PATH (z katalogiem ze zmiennej DANACO_PROGRAMS_BIN na początku); brak programu to ToolMissing."""
    extra = os.environ.get("DANACO_PROGRAMS_BIN", "")
    found = shutil.which(name, path=os.pathsep.join(filter(None, [extra, os.environ.get("PATH", "")])))
    if found is None:
        raise ToolMissing(name)
    return found


def read_text(path: str) -> str:
    """Funkcja czyta plik tekstowy w UTF-8 i zamyka go."""
    with open(path, encoding="utf-8", errors="replace") as stream:
        return stream.read()


def local_program(name: str, directory: str, root: str) -> str:
    """Funkcja zwraca program z `node_modules/.bin` projektu (najbliższy katalogowi, w górę do korzenia), a gdy go nie ma, program z katalogu programów."""
    current = os.path.realpath(directory)
    stop = os.path.realpath(root)
    while True:
        candidate = os.path.join(current, "node_modules", ".bin", name)
        if os.path.exists(candidate):
            return candidate
        if current == stop or os.path.dirname(current) == current:
            break
        current = os.path.dirname(current)
    return need(name)


def relative(root: str, path: str) -> str:
    """Funkcja zwraca ścieżkę względem korzenia repozytorium (ścieżki spoza korzenia zostają bez zmian)."""
    if not os.path.isabs(path):
        return os.path.normpath(path)
    real_root, real_path = os.path.realpath(root), os.path.realpath(path)
    if real_path == real_root or real_path.startswith(real_root + os.sep):
        return os.path.relpath(real_path, real_root)
    return path


def run_tool(argv: list[str], cwd: str, timeout: int, environment: dict[str, str] | None = None) -> tuple[int, str, str]:
    """Funkcja uruchamia program z katalogu programów i zwraca kod, standardowe wyjście i wyjście błędów; przekroczenie czasu daje ToolFailure."""
    env = {name: value for name, value in os.environ.items() if not name.startswith("GIT_") or name == "GIT_INDEX_FILE"}
    env.update(environment or {})
    try:
        done = subprocess.run(argv, cwd=cwd, capture_output=True, text=True, timeout=timeout, env=env, check=False)
    except subprocess.TimeoutExpired as error:
        raise ToolFailure(f"przekroczono limit czasu {timeout} s: {' '.join(argv[:3])}") from error
    except OSError as error:
        raise ToolFailure(f"nie uruchomiono {argv[0]}: {error}") from error
    return done.returncode, done.stdout, done.stderr

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
