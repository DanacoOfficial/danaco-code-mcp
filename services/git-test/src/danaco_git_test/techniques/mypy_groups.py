# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/techniques/mypy_groups.py
# Responsibility:   Split Python files into mypy invocations without duplicate module names, so independent examples with the same file name are checked separately.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Podział plików Pythona na grupy wywołań mypy bez powtórzonej nazwy modułu.

Niezależne przykłady i projekty z plikami o tej samej nazwie modułu (dwa pliki `agent.py`) trafiają do osobnych wywołań, więc mypy nie zgłasza błędu
wywołania „Duplicate module named”, który wynika ze sposobu wywołania, a nie z kodu projektu."""
from __future__ import annotations


def module_name(path: str) -> str:
    """Funkcja zwraca nazwę modułu, pod którą mypy z opcją --explicit-package-bases rozpozna plik.

    Nazwa to kropkowane katalogi o poprawnych nazwach identyfikatorów, licząc od pliku w górę do pierwszego katalogu, którego nazwa nie jest
    identyfikatorem; plik `agent.py` w katalogu `gemini-python` daje nazwę `agent`."""
    parts = path[:-3].split("/") if path.endswith(".py") else path.split("/")
    if parts[-1] == "__init__":
        parts = parts[:-1]
    kept: list[str] = []
    for part in reversed(parts):
        if not part.isidentifier():
            break
        kept.insert(0, part)
    return ".".join(kept)


def mypy_groups(targets: list[str]) -> list[list[str]]:
    """Funkcja dzieli pliki na grupy wywołań mypy, w których żadna nazwa modułu się nie powtarza.

    Plik trafia do pierwszej grupy bez jego nazwy modułu; kolejność plików w grupie jest kolejnością wejścia."""
    groups: list[tuple[set[str], list[str]]] = []
    for name in targets:
        key = module_name(name)
        bucket = next((group for group in groups if key not in group[0]), None)
        if bucket is None:
            bucket = (set(), [])
            groups.append(bucket)
        bucket[0].add(key)
        bucket[1].append(name)
    return [names for _keys, names in groups]

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
