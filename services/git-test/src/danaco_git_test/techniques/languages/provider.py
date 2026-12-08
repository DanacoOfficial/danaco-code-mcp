# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/techniques/languages/provider.py
# Responsibility:   The single point of access of the language suites to programs: availability and execution through the program provider.
# Dependencies:     services/git-test/src/danaco_git_test/techniques/compat.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Jedyne miejsce wywołań programów przez zestawy językowe: dostępność programu i jego uruchomienie przechodzą przez łańcuch dostawców bieżącego przebiegu,
ten sam co w pozostałych obszarach. Dostawca lokalny szuka programów w katalogach ze zmiennej `DANACO_CODE_MCP_GIT_TEST_PROGRAMS_DIR` i na PATH; gdy programu
lokalnie nie ma, a skonfigurowano serwer zdalny (`DANACO_CODE_MCP_GIT_TEST_REMOTE_URL` i `DANACO_CODE_MCP_GIT_TEST_REMOTE_TOKEN_FILE`), program działa zdalnie na kopii
plików śledzonych repozytorium. Katalog Android SDK wskazuje zmienna `DANACO_CODE_MCP_GIT_TEST_ANDROID_SDK`. Moduł nie zawiera ścieżek konkretnego serwera."""
from __future__ import annotations

import os

from danaco_git_test.settings import read
from danaco_git_test.techniques.compat import (
    ToolFailure,
    ToolMissing,
    current_chain,
    need,
    run_tool,
)

ANDROID_SDK_VARIABLE = "DANACO_CODE_MCP_GIT_TEST_ANDROID_SDK"
ANDROID_SDK = "android-sdk"

__all__ = ["ANDROID_SDK", "ANDROID_SDK_VARIABLE", "ToolFailure", "ToolMissing", "available", "execute", "resolve"]


def available(name: str) -> bool:
    """Funkcja zwraca prawdę, gdy program jest dostępny lokalnie albo u dostawcy zdalnego; nazwa `android-sdk` oznacza lokalny katalog SDK."""
    if name == ANDROID_SDK:
        return os.path.isdir(read(ANDROID_SDK_VARIABLE, "") or "")
    chain = current_chain()
    return chain.locate(name) is not None or chain.remote is not None


def resolve(name: str) -> str:
    """Funkcja zwraca ścieżkę programu lokalnego albo znacznik programu zdalnego; brak programu w każdym źródle to ToolMissing (jawny błąd z instrukcją)."""
    return need(name)


def execute(name: str, arguments: list[str], cwd: str, timeout: int, environment: dict[str, str] | None = None) -> tuple[int, str, str]:
    """Funkcja uruchamia program dostawcy (lokalnie albo zdalnie) i zwraca kod, standardowe wyjście i wyjście błędów."""
    return run_tool([resolve(name), *arguments], cwd, timeout, environment)

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
