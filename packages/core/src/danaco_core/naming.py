# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           packages/core/src/danaco_core/naming.py
# Responsibility:   Reguły nazw narzędzi serwera Danaco (taksonomia nazw).
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Reguły nazw narzędzi serwera Danaco (taksonomia nazw): budowa nazwy, słownik rodzin, lista „bare” i kontrola unikalności.

Nazwa w programie to słowa rozdzielone spacją (`Agent Start`); nazwa po zbudowaniu to PascalCase bez separatora (`AgentStart`); pełna
nazwa w sesji to `mcp__Danaco__<nazwa>`. Ta sama logika działa w `services/server/src/check_tool_names.py` i przy starcie serwera (`registry`).
"""
from __future__ import annotations

import re
from collections.abc import Iterable, Mapping

SERVER_NAME = "Danaco"
PREFIX = f"mcp__{SERVER_NAME}__"
MAX_LENGTH = 64 - len(PREFIX)
NAME_PATTERN = re.compile(r"^[A-Z][A-Za-z0-9]*$")

#: Zamknięty słownik wymienia rodziny pojęciowe (B.3.2); każda jest pierwszym członem nazwy.
FAMILIES: tuple[str, ...] = ("Search", "Task", "Agent", "Vm", "Programs", "Cron", "Git")
#: Zamknięta lista zawiera nazwy bez rodziny (B.3.3).
BARE: tuple[str, ...] = ("Read", "Write", "Edit", "Stat", "NotebookEdit", "Bash", "Jobs", "PowerShell", "Fetch", "Report", "Status",
                         "Monitor", "Lsp", "Nurt")

#: Klucz macierzy pól wspólnych rdzenia (`COMMON_MATRIX`) dla nazw po zbudowaniu; zachowuje zachowanie pól wspólnych z rewizji źródłowej.
LEGACY_SHORT: dict[str, str] = {
    "Read": "read", "Write": "write", "Edit": "edit", "NotebookEdit": "notebook_edit", "Stat": "stat",
    "SearchFile": "glob", "SearchContent": "grep", "Bash": "shell", "PowerShell": "shell", "Jobs": "shell_job",
    "Monitor": "shell_job", "Fetch": "web_fetch", "SearchWeb": "web_search", "TaskCreate": "task_create", "TaskGet": "task_get",
    "TaskList": "task_list", "TaskUpdate": "task_update", "Report": "report", "Status": "status",
}


class NamingError(ValueError):
    """Naruszenie reguł nazw; serwer odmawia startu."""


def build_name(words: str) -> str:
    """`Agent Start` na `AgentStart`; fragment zaczynający się cyfrą zachowuje małe litery (`Programs 3d` na `Programs3d`)."""
    parts = [part for part in re.split(r"[\s_\-]+", words.strip()) if part]
    return "".join(part if part[0].isdigit() else part[0].upper() + part[1:] for part in parts)


def full_name(name: str) -> str:
    return PREFIX + name


def family(name: str) -> str:
    """Zwraca rodzinę nazwy (`Search`, `Task`…) albo pusty napis dla nazwy „bare” i nazwy spoza słownika."""
    for candidate in sorted(FAMILIES, key=len, reverse=True):
        if name.startswith(candidate) and (len(name) == len(candidate) or not name[len(candidate)].islower()):
            return candidate
    return ""


def legacy_short(name: str) -> str:
    """Zwraca klucz macierzy pól wspólnych: nazwa źródłowa bez `danaco_` albo odwzorowanie nazwy po zbudowaniu."""
    if name.startswith("danaco_"):
        return name.removeprefix("danaco_")
    return LEGACY_SHORT.get(name, name)


def problems(name: str) -> list[str]:
    """Zwraca listę naruszeń jednej nazwy po zbudowaniu (pusta lista oznacza nazwę poprawną)."""
    found: list[str] = []
    if not NAME_PATTERN.match(name):
        found.append(f"{name}: nazwa musi pasować do {NAME_PATTERN.pattern}")
    if "danaco" in name.lower():
        found.append(f"{name}: nazwa nie może zawierać słowa Danaco")
    if len(name) > MAX_LENGTH:
        found.append(f"{name}: nazwa dłuższa niż {MAX_LENGTH} znaków")
    if name not in BARE and not family(name):
        found.append(f"{name}: pierwszy człon spoza słownika rodzin ({', '.join(FAMILIES)}) i nazwa spoza listy bare")
    return found


def check(names_by_program: Mapping[str, Iterable[str]]) -> list[str]:
    """Zwraca naruszenia zbioru nazw wszystkich programów: reguły pojedynczej nazwy oraz kolizje między programami (B.5)."""
    owners: dict[str, list[str]] = {}
    found: list[str] = []
    for program, names in names_by_program.items():
        for name in names:
            owners.setdefault(name, []).append(program)
            found.extend(problems(name))
    for name, programs in sorted(owners.items()):
        if len(programs) > 1:
            found.append(f"{name}: kolizja nazw w programach {', '.join(programs)}")
    return found


def require(names_by_program: Mapping[str, Iterable[str]]) -> None:
    """Sprawdza nazwy narzędzi wszystkich programów i zgłasza NamingError z wykazem naruszeń, gdy jakiekolwiek wystąpi."""
    found = check(names_by_program)
    if found:
        raise NamingError("Naruszenia reguł nazw narzędzi:\n" + "\n".join(f"- {item}" for item in found))

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
