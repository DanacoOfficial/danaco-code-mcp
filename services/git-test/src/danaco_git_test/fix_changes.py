# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/fix_changes.py
# Responsibility:   Record the state of repository files before an area of the fix mode, find the files it changed with their diff, check syntax and restore a file safely.
# Dependencies:     git, danaco_git_test/sandbox.py, danaco_git_test/settings.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Zmiany plików wprowadzone przez obszar w trybie fix.

Stan przed obszarem to rozmiar i czas zmiany każdego pliku śledzonego i nieśledzonego (bez ignorowanych) oraz treść plików, które różnią się od indeksu
git; treść pozostałych plików śledzonych jest w indeksie. Zmiana to plik o innej treści po obszarze, nowy albo usunięty, z pominięciem pozostałości
uruchomień (`sandbox.generated_root`). Cofnięcie zapisuje treść sprzed obszaru tylko wtedy, gdy plik ma nadal treść po poprawce, więc nie nadpisuje
zmian wprowadzonych w międzyczasie przez użytkownika albo inny program."""
from __future__ import annotations

import ast
import difflib
import json
import os
import subprocess
import tomllib
from dataclasses import dataclass

from danaco_git_test.sandbox import generated_root
from danaco_git_test.settings import child_environment

DIFF_LINES = 120
DIFF_CHARACTERS = 20000


def _git(root: str, *arguments: str) -> bytes:
    """Funkcja uruchamia git w repozytorium i zwraca standardowe wyjście jako bajty."""
    return subprocess.run(["git", "-C", root, *arguments], capture_output=True, check=False, env=child_environment()).stdout


def listing(root: str) -> set[str]:
    """Funkcja zwraca istniejące pliki śledzone i nieśledzone repozytorium bez plików ignorowanych."""
    names = _git(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard").decode("utf-8", "replace").split("\0")
    return {name for name in names if name and os.path.isfile(os.path.join(root, name))}


def _stat(root: str, name: str) -> tuple[int, int] | None:
    """Funkcja zwraca rozmiar i czas zmiany pliku albo None, gdy pliku nie ma."""
    try:
        info = os.stat(os.path.join(root, name))
    except OSError:
        return None
    return info.st_size, info.st_mtime_ns


def read_bytes(root: str, name: str) -> bytes | None:
    """Funkcja zwraca treść pliku albo None, gdy pliku nie ma."""
    try:
        with open(os.path.join(root, name), "rb") as stream:
            return stream.read()
    except OSError:
        return None


@dataclass
class Change:
    """Klasa Change opisuje plik zmieniony przez obszar: ścieżkę względną oraz treść przed i po (None oznacza brak pliku)."""

    path: str
    before: bytes | None
    after: bytes | None

    @property
    def kind(self) -> str:
        """Zwraca rodzaj zmiany: added, deleted albo modified."""
        return "added" if self.before is None else "deleted" if self.after is None else "modified"

    def diff(self) -> str:
        """Zwraca różnicę w formacie unified (skróconą do DIFF_LINES wierszy), a dla pliku binarnego opis rozmiarów."""
        try:
            old = (self.before or b"").decode("utf-8").splitlines(keepends=True)
            new = (self.after or b"").decode("utf-8").splitlines(keepends=True)
        except UnicodeDecodeError:
            return f"plik binarny {self.path}: {len(self.before or b'')} B -> {len(self.after or b'')} B"
        lines = list(difflib.unified_diff(old, new, f"a/{self.path}", f"b/{self.path}"))
        text = "".join(lines[:DIFF_LINES]) + (f"… oraz {len(lines) - DIFF_LINES} kolejnych wierszy różnicy\n" if len(lines) > DIFF_LINES else "")
        return text[:DIFF_CHARACTERS]

    def stat(self) -> str:
        """Zwraca skrót zmiany: liczba dodanych i usuniętych wierszy."""
        lines = self.diff().splitlines()
        added = sum(1 for line in lines if line.startswith("+") and not line.startswith("+++"))
        removed = sum(1 for line in lines if line.startswith("-") and not line.startswith("---"))
        return f"+{added} −{removed}"


@dataclass
class Snapshot:
    """Klasa Snapshot zapisuje stan plików repozytorium przed obszarem i wyznacza zmiany po nim."""

    root: str
    stats: dict[str, tuple[int, int] | None]
    dirty: dict[str, bytes | None]

    @classmethod
    def take(cls, root: str) -> Snapshot:
        """Zapisuje stan plików: rozmiar i czas zmiany każdego pliku oraz treść plików różnych od indeksu i nieśledzonych."""
        stats = {name: _stat(root, name) for name in listing(root)}
        entries = _git(root, "status", "--porcelain=v1", "-z", "--untracked-files=all").decode("utf-8", "replace").split("\0")
        dirty = {entry[3:] for entry in entries if len(entry) > 3 and entry[2] == " " and (entry[1] != " " or entry.startswith("??"))}
        return cls(root, stats, {name: read_bytes(root, name) for name in dirty if name in stats})

    def before(self, path: str) -> bytes | None:
        """Zwraca treść pliku sprzed obszaru: zapisaną albo z indeksu git; None oznacza, że pliku nie było."""
        if path in self.dirty:
            return self.dirty[path]
        if path not in self.stats:
            return None
        return _git(self.root, "cat-file", "blob", f":{path}")

    def changes(self) -> list[Change]:
        """Zwraca pliki zmienione od zapisu stanu (inna treść, nowe i usunięte) bez pozostałości uruchomień."""
        now = listing(self.root)
        found = []
        for path in sorted(set(self.stats) | now):
            if generated_root(path) or self.stats.get(path) == (_stat(self.root, path) if path in now else None):
                continue
            before, after = self.before(path), read_bytes(self.root, path) if path in now else None
            if before != after:
                found.append(Change(path, before, after))
        return found


def syntax_error(path: str, data: bytes | None) -> str:
    """Funkcja zwraca opis błędu składni pliku Python, JSON albo TOML (pusty napis, gdy składnia jest poprawna, plik nie istnieje albo ma inny format)."""
    if data is None:
        return ""
    try:
        if path.endswith(".py"):
            ast.parse(data, path)
        elif path.endswith(".json"):
            json.loads(data.decode("utf-8"))
        elif path.endswith(".toml"):
            tomllib.loads(data.decode("utf-8"))
    except (SyntaxError, ValueError, UnicodeDecodeError) as error:
        return f"{type(error).__name__}: {error}"
    return ""


def restore(root: str, change: Change) -> bool:
    """Funkcja przywraca treść sprzed zmiany, gdy plik ma nadal treść po zmianie; zwraca fałsz, gdy plik zmienił się w międzyczasie (nic nie zapisuje)."""
    full = os.path.join(root, change.path)
    if read_bytes(root, change.path) != change.after:
        return False
    if change.before is None:
        os.remove(full)
        return True
    os.makedirs(os.path.dirname(full) or ".", exist_ok=True)
    temporary = f"{full}.git-test-restore.{os.getpid()}"
    with open(temporary, "wb") as stream:
        stream.write(change.before)
    if os.path.exists(full):
        os.chmod(temporary, os.stat(full).st_mode & 0o7777)
    os.replace(temporary, full)
    return True


def reapply(root: str, change: Change) -> None:
    """Funkcja zapisuje treść po zmianie (ponowne zastosowanie poprawki po próbie testów na treści sprzed poprawek)."""
    swapped = Change(change.path, change.after, change.before)
    if read_bytes(root, change.path) == change.before:
        restore(root, swapped)

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
