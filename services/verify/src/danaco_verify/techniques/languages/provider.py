#!/usr/bin/env python3
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/verify/src/danaco_verify/techniques/languages/provider.py
# Responsibility:   The single point of access of the language suites to programs: availability and execution through the program provider.
# Dependencies:     services/verify/src/danaco_verify/techniques/compat.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Jedyne miejsce wywołań programów przez zestawy językowe: dostępność programu i jego uruchomienie przechodzą przez dostawcę programów. Dostawca lokalny szuka
programów na PATH i w katalogach ze zmiennej `DANACO_CODE_MCP_VERIFY_PROGRAMS_PATH`; dostawca zdalny (serwer MCP Danaco po HTTPS) wybiera zmienna
`DANACO_CODE_MCP_VERIFY_PROVIDER` o wartości `remote` i adresie w `DANACO_CODE_MCP_VERIFY_PROVIDER_URL`. Interfejs wtyczek dostawcy jest publikowany osobno, więc do
jego opublikowania dostawca zdalny zgłasza jawny błąd, a nie cichy brak programu. Moduł nie zawiera ścieżek konkretnego serwera."""
from __future__ import annotations

import os
import shutil

from danaco_verify.techniques.compat import ToolFailure, ToolMissing, run_tool

PROVIDER_VARIABLE = "DANACO_CODE_MCP_VERIFY_PROVIDER"
PROVIDER_URL_VARIABLE = "DANACO_CODE_MCP_VERIFY_PROVIDER_URL"
PROGRAMS_PATH_VARIABLE = "DANACO_CODE_MCP_VERIFY_PROGRAMS_PATH"
ANDROID_SDK_VARIABLE = "DANACO_CODE_MCP_VERIFY_ANDROID_SDK"


def provider_kind() -> str:
    """Funkcja zwraca rodzaj dostawcy programów z zmiennej środowiska: `local` (domyślny) albo `remote`."""
    kind = os.environ.get(PROVIDER_VARIABLE, "local")
    if kind not in ("local", "remote"):
        raise ToolFailure(f"zmienna {PROVIDER_VARIABLE} ma wartość {kind!r}, dozwolone: local, remote")
    return kind


def _remote_unavailable() -> ToolFailure:
    return ToolFailure(f"dostawca zdalny ({PROVIDER_VARIABLE}=remote) wymaga adresu w {PROVIDER_URL_VARIABLE} i interfejsu wtyczek dostawcy, który nie jest jeszcze podłączony")


def available(name: str) -> bool:
    """Funkcja zwraca prawdę, gdy dostawca ma program o podanej nazwie (nazwa `android-sdk` oznacza katalog SDK)."""
    if provider_kind() == "remote":
        raise _remote_unavailable()
    if name == "android-sdk":
        return os.path.isdir(os.environ.get(ANDROID_SDK_VARIABLE, ""))
    search = os.pathsep.join(filter(None, [os.environ.get(PROGRAMS_PATH_VARIABLE, ""), os.environ.get("PATH", "")]))
    return shutil.which(name, path=search) is not None


def resolve(name: str) -> str:
    """Funkcja zwraca ścieżkę programu od dostawcy; brak programu to ToolMissing (jawny błąd, nigdy pominięcie)."""
    if provider_kind() == "remote":
        raise _remote_unavailable()
    search = os.pathsep.join(filter(None, [os.environ.get(PROGRAMS_PATH_VARIABLE, ""), os.environ.get("PATH", "")]))
    found = shutil.which(name, path=search)
    if found is None:
        raise ToolMissing(name, ("PATH",))
    return found


def execute(name: str, arguments: list[str], cwd: str, timeout: int, environment: dict[str, str] | None = None) -> tuple[int, str, str]:
    """Funkcja uruchamia program dostawcy i zwraca kod, standardowe wyjście i wyjście błędów (jedyne miejsce uruchamiania programów zestawów językowych)."""
    return run_tool([resolve(name), *arguments], cwd, timeout, environment)

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
