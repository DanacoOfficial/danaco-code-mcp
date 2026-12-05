#!/usr/bin/env python3
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           tools/verify/provider.py
# Responsibility:   The single entry point through which the verification calls external programs (browser, Lighthouse, axe, SEO tools): configuration only from DANACO_CODE_MCP_VERIFY_* variables.
# Dependencies:     tools/verify/findings.py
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

import glob
import os
import re
import shutil
import subprocess
import tempfile

from findings import ToolFailure, ToolMissing

PREFIX = "DANACO_CODE_MCP_VERIFY_"
#: Programy uruchamiające przeglądarkę zapisują profile i artefakty w katalogu tymczasowym; dostają go z katalogu roboczego kroku, który jest usuwany po przebiegu.
BROWSER_PROGRAMS = ("node", "lighthouse")


def setting(name: str, default: str = "") -> str:
    """Funkcja zwraca wartość zmiennej DANACO_CODE_MCP_VERIFY_<name> albo wartość domyślną."""
    return os.environ.get(PREFIX + name, default)


_DISCOVERED: dict[tuple[str, tuple[str, ...]], str] = {}


def _output(program: str, arguments: list[str]) -> str:
    """Funkcja zwraca standardowe wyjście programu z PATH albo pusty napis, gdy programu nie ma albo zakończył się błędem; wynik jest pamiętany do końca procesu."""
    key = (program, tuple(arguments))
    if key not in _DISCOVERED:
        value = _run_discovery(program, arguments)
        if not value:
            return ""
        _DISCOVERED[key] = value
    return _DISCOVERED[key]


def _run_discovery(program: str, arguments: list[str]) -> str:
    """Funkcja uruchamia program wykrywania."""
    found = shutil.which(program, path=os.pathsep.join(filter(None, [setting("PROGRAMS_BIN"), os.environ.get("PATH", "")])))
    if found is None:
        return ""
    try:
        with tempfile.TemporaryDirectory(prefix="provider-") as scratch:
            done = subprocess.run([found, *arguments], capture_output=True, text=True, check=False, timeout=60, cwd=scratch, env={**os.environ, "TMPDIR": scratch, "NODE_DISABLE_COMPILE_CACHE": "1"})
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return done.stdout if done.returncode == 0 else ""


def node_modules() -> str:
    """Funkcja zwraca katalog globalnych modułów node: ze zmiennej NODE_MODULES, a gdy jej nie ma z `npm root -g`."""
    return setting("NODE_MODULES") or _output("npm", ["root", "-g"]).strip()


def browsers_path() -> str:
    """Funkcja zwraca katalog silników Playwrighta: ze zmiennej BROWSERS_PATH, a gdy jej nie ma katalog nadrzędny miejsca instalacji z `playwright install --dry-run chromium`."""
    if setting("BROWSERS_PATH"):
        return setting("BROWSERS_PATH")
    match = re.search(r"Install location:\s+(\S+)", _output("playwright", ["install", "--dry-run", "chromium"]))
    return os.path.dirname(match.group(1)) if match else ""


def axe_path() -> str:
    """Funkcja zwraca plik axe.min.js: ze zmiennej AXE_PATH, a gdy jej nie ma pierwszy axe-core w katalogu modułów node albo w modułach zagnieżdżonych."""
    if setting("AXE_PATH"):
        return setting("AXE_PATH")
    modules = node_modules()
    found = sorted(glob.glob(os.path.join(modules, "axe-core", "axe.min.js")) + glob.glob(os.path.join(modules, "*", "node_modules", "axe-core", "axe.min.js"))) if modules else []
    return found[0] if found else ""


def locate(name: str) -> str:
    """Funkcja zwraca ścieżkę programu z PATH (z katalogiem DANACO_CODE_MCP_VERIFY_PROGRAMS_BIN na początku); brak programu to ToolMissing."""
    search = os.pathsep.join(filter(None, [setting("PROGRAMS_BIN"), os.environ.get("PATH", "")]))
    found = shutil.which(name, path=search)
    if found is None:
        raise ToolMissing(name)
    return found


def run_program(name: str, arguments: list[str], cwd: str, timeout: int, environment: dict[str, str] | None = None) -> tuple[int, str, str]:
    """Funkcja uruchamia program po nazwie i zwraca (kod, stdout, stderr); brak programu to ToolMissing, przekroczenie czasu to ToolFailure.

    Moduły node i silniki przeglądarek są przekazywane tylko wtedy, gdy zmienne `NODE_MODULES` i `BROWSERS_PATH` są ustawione."""
    if setting("PROVIDER_URL"):
        raise ToolFailure("tryb zdalny dostawcy programów (DANACO_CODE_MCP_VERIFY_PROVIDER_URL) czeka na interfejs wtyczek; ustaw tryb lokalny")
    program = locate(name)
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    if name in BROWSER_PROGRAMS:
        if node_modules():
            env["NODE_PATH"] = node_modules()
        if browsers_path():
            env["PLAYWRIGHT_BROWSERS_PATH"] = browsers_path()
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
