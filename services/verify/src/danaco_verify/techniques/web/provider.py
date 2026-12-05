#!/usr/bin/env python3
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/verify/src/danaco_verify/techniques/web/provider.py
# Responsibility:   The single entry point through which the verification calls external programs (browser, Lighthouse, axe, SEO tools): configuration only from DANACO_CODE_MCP_VERIFY_* variables.
# Dependencies:     services/verify/src/danaco_verify/techniques/compat.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Jedyne miejsce, w którym weryfikacja wywołuje programy zewnętrzne (przeglądarka, Lighthouse, axe, narzędzia SEO). Moduł nie zakłada żadnych ścieżek serwera: wszystko
wynika ze zmiennych środowiska `DANACO_CODE_MCP_VERIFY_*`. Reguły (`runtime`, `seo`, `design`, `frontend`, `optimize`) wołają wyłącznie `run_program` i `setting`, więc
sposób uruchamiania (lokalny albo zdalny przez dostawcę programów) zmienia się w tym jednym pliku.

Zmienne:
  DANACO_CODE_MCP_VERIFY_PROGRAMS_BIN      katalog z programami dodawany na początek PATH (tryb lokalny),
  DANACO_CODE_MCP_VERIFY_NODE_MODULES      katalog globalnych modułów node (Playwright) przekazywany jako NODE_PATH,
  DANACO_CODE_MCP_VERIFY_BROWSERS_PATH     katalog silników przeglądarek Playwright (PLAYWRIGHT_BROWSERS_PATH),
  DANACO_CODE_MCP_VERIFY_AXE_PATH          plik axe.min.js wstrzykiwany do stron,
  DANACO_CODE_MCP_VERIFY_PROVIDER_URL      adres dostawcy programów po HTTPS (tryb zdalny); do czasu publikacji interfejsu wtyczek tryb zdalny kończy się jawnym błędem."""
from __future__ import annotations

import os
import shutil
import subprocess

from danaco_verify.techniques.compat import ToolFailure, ToolMissing

PREFIX = "DANACO_CODE_MCP_VERIFY_"
#: Programy uruchamiające przeglądarkę zapisują profile i artefakty w katalogu tymczasowym; dostają go z katalogu roboczego kroku, który jest usuwany po przebiegu.
BROWSER_PROGRAMS = ("node", "lighthouse")


def setting(name: str, default: str = "") -> str:
    """Funkcja zwraca wartość zmiennej DANACO_CODE_MCP_VERIFY_<name> albo wartość domyślną."""
    return os.environ.get(PREFIX + name, default)


def locate(name: str) -> str:
    """Funkcja zwraca ścieżkę programu z PATH (z katalogiem DANACO_CODE_MCP_VERIFY_PROGRAMS_BIN na początku); brak programu to ToolMissing."""
    search = os.pathsep.join(filter(None, [setting("PROGRAMS_BIN"), os.environ.get("PATH", "")]))
    found = shutil.which(name, path=search)
    if found is None:
        raise ToolMissing(name, ("PATH",))
    return found


def run_program(name: str, arguments: list[str], cwd: str, timeout: int, environment: dict[str, str] | None = None) -> tuple[int, str, str]:
    """Funkcja uruchamia program po nazwie i zwraca (kod, stdout, stderr); brak programu to ToolMissing, przekroczenie czasu to ToolFailure.

    Moduły node i silniki przeglądarek są przekazywane tylko wtedy, gdy zmienne `NODE_MODULES` i `BROWSERS_PATH` są ustawione."""
    if setting("PROVIDER_URL"):
        raise ToolFailure("tryb zdalny dostawcy programów (DANACO_CODE_MCP_VERIFY_PROVIDER_URL) czeka na interfejs wtyczek; ustaw tryb lokalny")
    program = locate(name)
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    if setting("NODE_MODULES"):
        env["NODE_PATH"] = setting("NODE_MODULES")
    if setting("BROWSERS_PATH"):
        env["PLAYWRIGHT_BROWSERS_PATH"] = setting("BROWSERS_PATH")
    if name in BROWSER_PROGRAMS:
        env["TMPDIR"] = cwd
    env.update(environment or {})
    try:
        done = subprocess.run([program, *arguments], cwd=cwd, capture_output=True, text=True, check=False, env=env, timeout=timeout)
    except subprocess.TimeoutExpired as error:
        raise ToolFailure(f"program {name} przekroczył limit {timeout} s") from error
    return done.returncode, done.stdout, done.stderr

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
