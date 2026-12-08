# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/vm/src/danaco_vm/arguments.py
# Responsibility:   Argument helpers of the Vm tools: text, number, flag and path fields, job identifier, studio profile and clipped results.
# Dependencies:     danaco_core, danaco_vm/pool_table.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Odczyt pól wejścia narzędzi Vm: napisy, liczby, flagi i ścieżki z kontrolą polityki, identyfikator zadania, profil studia i skracanie wyniku."""
from __future__ import annotations

import pathlib
import secrets
import tempfile
import time

from danaco_core import config, mcp_environment, mcp_guard
from danaco_vm import legacy_names as legacy
from danaco_vm.pool_table import RESULT_LIMIT, ArgumentError


def unique_path(pool: str, label: str, extension: str) -> pathlib.Path:
    """Nowa nazwa pliku w $TMPDIR (wspólnym dla sesji konta): znacznik czasu i losowy sufiks, więc równoległe operacje nie nadpisują się."""
    directory = pathlib.Path(config.raw("TMPDIR") or tempfile.gettempdir())
    return directory / f"danaco-vm-{pool}-{label}-{int(time.time())}-{secrets.token_hex(4)}.{extension}"


def clip_result(text: str, pool: str, label: str) -> str:
    """Zwraca wynik skrócony do `RESULT_LIMIT` znaków ze ścieżką pliku z całością w $TMPDIR; krótszy wynik zwraca bez zmian."""
    if len(text) <= RESULT_LIMIT:
        return text
    path = unique_path(pool, label, "txt")
    try:
        path.write_text(text, encoding="utf-8")
    except OSError:
        return text[:RESULT_LIMIT] + "\n[wynik skrócony; zapis pełnego wyniku nie powiódł się]"
    return text[:RESULT_LIMIT] + f"\n[wynik skrócony do {RESULT_LIMIT} znaków; całość: {path}]"


def text_arg(arg: dict, name: str, required: bool = False, high: int = 4096) -> str:
    """Zwraca napis pola `name` (pusty napis bez wartości); brak pola wymaganego, inny typ albo długość ponad `high` to ArgumentError."""
    value = arg.get(name)
    if value is None or value == "":
        if required:
            raise ArgumentError(f"Pole {name} jest wymagane.")
        return ""
    if not isinstance(value, str):
        raise ArgumentError(f"Pole {name} musi być napisem.")
    if len(value) > high:
        raise ArgumentError(f"Pole {name} może mieć najwyżej {high} znaków; podano {len(value)}.")
    return value


def int_arg(arg: dict, name: str, default, low: int, high: int):
    """Zwraca liczbę całkowitą pola `name` (także z napisu cyfr) albo `default`; wartość spoza przedziału `low`–`high` to ArgumentError."""
    value = arg.get(name, default)
    if value is None:
        return None
    if isinstance(value, str) and value.strip().lstrip("-").isdigit():
        value = int(value)
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise ArgumentError(f"Pole {name} musi być liczbą całkowitą od {low} do {high}.")
    return value


def bool_arg(arg: dict, name: str, default: bool = False) -> bool:
    """Zwraca wartość logiczną pola `name` albo `default`; wartość innego typu to ArgumentError."""
    value = arg.get(name, default)
    if not isinstance(value, bool):
        raise ArgumentError(f"Pole {name} musi mieć wartość true albo false.")
    return value


def path_arg(value, name: str) -> str:
    """Zwraca ścieżkę z pola `name`; pusty napis, inny typ albo ścieżka zaczynająca się od „-” to ArgumentError."""
    if not isinstance(value, str) or not value.strip():
        raise ArgumentError(f"Pole {name} musi zawierać niepuste napisy.")
    if value.startswith("-"):
        raise ArgumentError(f"Pole {name}: ścieżka nie może zaczynać się od „-”.")
    return value


def server_path(value, name: str, operation: str) -> str:
    """Zwraca ścieżkę po stronie serwera (`path_arg`) po kontroli polityki ścieżek: `read` dla źródła wysyłki, `write` dla celu zapisu.

    Wynikiem jest ścieżka rozwiązana przez kontrolę (bez `..` i dowiązań symbolicznych), więc klient maszyny dostaje tę samą ścieżkę, którą sprawdziła polityka."""
    path = path_arg(value, name)
    try:
        return mcp_guard.check_path(operation, path, tool="Vm")
    except mcp_guard.PolicyDenied:
        raise ArgumentError(f"Pole {name}: ścieżka chroniona, dostęp odrzucony przez politykę. Nie należy szukać obejścia.") from None


def job_id(arg: dict) -> str:
    """Identyfikator zadania: pole `job`, a bez niego 8 pierwszych znaków identyfikatora sesji Code CLI (konwencja zadań studia)."""
    job = text_arg(arg, "job", high=120)
    return job or (mcp_environment.code_cli_session_id() or config.raw("CLAUDE_CODE_SESSION_ID") or "")[:8]


def job_prefix(arg: dict) -> list[str]:
    """Zwraca argumenty `--zadanie ID` polecenia danaco-vm albo pustą listę, gdy identyfikatora zadania nie ma."""
    job = job_id(arg)
    return [legacy.FLAG_JOB, job] if job else []


def profile_args(arg: dict) -> list[str]:
    """Zwraca argumenty `--profil P` sandboxa studia (tylko design-studio)."""
    profile = text_arg(arg, "profile", high=40)
    if not profile:
        return []
    if profile not in legacy.STUDIO_PROFILES:
        raise ArgumentError(f"Pole profile przyjmuje wyłącznie wartości: {', '.join(legacy.STUDIO_PROFILES)}; podano {profile!r}.")
    return [legacy.FLAG_PROFILE, legacy.STUDIO_PROFILES[profile]]

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
