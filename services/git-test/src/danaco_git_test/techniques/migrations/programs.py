# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/techniques/migrations/programs.py
# Responsibility:   Single entry point of the migration check to external programs and to its settings (environment variables DANACO_CODE_MCP_GIT_TEST_*).
# Dependencies:     services/git-test/src/danaco_git_test/techniques/findings.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Jedyne miejsce, w którym kontrola migracji uruchamia programy zewnętrzne (initdb, pg_ctl, psql, pg_dump) i czyta ustawienia. Reguły nie znają sposobu uruchamiania: funkcja
`run_program` jest punktem podmiany na dostawcę programów (lokalnego albo zdalnego przez serwer MCP). Ustawienia pochodzą ze zmiennych `DANACO_CODE_MCP_GIT_TEST_MIGRATIONS_<NAZWA>`;
słownik konfiguracji przebiegu jest wartością zapasową."""
from __future__ import annotations

import os

from danaco_git_test.techniques.compat import need, run_tool

PREFIX = "DANACO_CODE_MCP_GIT_TEST_MIGRATIONS_"


def run_program(name: str, arguments: list[str], cwd: str, timeout: int, environment: dict[str, str] | None = None) -> tuple[int, str, str]:
    """Funkcja uruchamia program po nazwie i zwraca kod wyjścia, standardowe wyjście i wyjście błędów; brak programu to ToolMissing, przekroczenie czasu ToolFailure."""
    return run_tool([need(name), *arguments], cwd, timeout, environment)


def option(config: dict, name: str, default: object) -> object:
    """Funkcja zwraca ustawienie: zmienna `DANACO_CODE_MCP_GIT_TEST_MIGRATIONS_<NAZWA>` (wiersze oddzielone przecinkami dla list), a gdy jej nie ma, wartość ze słownika, a potem domyślną."""
    raw = os.environ.get(PREFIX + name.upper())
    if raw is None:
        return config.get(name, default)
    if isinstance(default, bool):
        return raw.strip().lower() in ("1", "true", "yes", "tak")
    if isinstance(default, int):
        return int(raw)
    if isinstance(default, (tuple, list)):
        return tuple(item.strip() for item in raw.split(",") if item.strip())
    return raw

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
