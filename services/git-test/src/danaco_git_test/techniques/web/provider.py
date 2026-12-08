# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/techniques/web/provider.py
# Responsibility:   The single entry point through which the web checks call the browser, Lighthouse, axe and other programs: the provider chain of the engine (local first, then the remote MCP server over HTTPS) with defaults of the browser environment taken from the settings.
# Dependencies:     services/git-test/src/danaco_git_test/techniques/compat.py, services/git-test/src/danaco_git_test/providers.py, services/git-test/src/danaco_git_test/settings.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Jedyne miejsce, w którym kontrole WWW (runtime, SEO) wywołują programy zewnętrzne. Programy uruchamia łańcuch dostawców bieżącego obszaru (`providers.ProviderChain`): najpierw
lokalny, a gdy programu lokalnie nie ma, dostawca zdalny serwera MCP Danaco po HTTPS (zmienne `DANACO_CODE_MCP_GIT_TEST_REMOTE_*`). Środowisko przeglądarki pochodzi z ustawień
(`settings.Settings`: NODE_MODULES, BROWSERS_PATH, AXE_PATH); gdy ustawienia są puste, wartości wynikają z programów dostawcy: `npm root -g`, `playwright install --dry-run` i katalog
axe-core w modułach node. Brak pracującego dostawcy to ProgramMissing, który kontrole zamieniają na jawne ustalenie `runtime.browser-missing`; żadna ścieżka serwera nie jest zapisana w kodzie."""
from __future__ import annotations

import glob
import os
import re
from collections.abc import Mapping

from danaco_git_test.providers import ProgramMissing, ProviderChain, ProviderError, RunResult
from danaco_git_test.settings import Settings
from danaco_git_test.techniques.compat import ToolFailure, current_chain

#: Programy uruchamiające przeglądarkę zapisują profile i artefakty w katalogu tymczasowym; dostają go z katalogu roboczego kroku, który jest usuwany po przebiegu.
BROWSER_PROGRAMS = ("node", "lighthouse")
INSTALL_LOCATION = re.compile(r"Install location:\s+(\S+)")


_DISCOVERED: dict[tuple[str, tuple[str, ...]], str] = {}


def _output(chain: ProviderChain, program: str, arguments: list[str], cwd: str) -> str:
    """Zwraca standardowe wyjście programu dostawcy lokalnego albo pusty napis, gdy programu lokalnie nie ma albo zakończył się błędem; wynik wykrycia jest pamiętany do końca procesu."""
    key = (program, tuple(arguments))
    if key not in _DISCOVERED:
        value = _run_discovery(chain, program, arguments, cwd)
        if not value:
            return ""
        _DISCOVERED[key] = value
    return _DISCOVERED[key]


def _run_discovery(chain: ProviderChain, program: str, arguments: list[str], cwd: str) -> str:
    """Uruchamia program wykrywania u dostawcy lokalnego."""
    if chain.locate(program) is None:
        return ""
    try:
        done = chain.local.run(program, arguments, cwd, env={"TMPDIR": cwd, "NODE_DISABLE_COMPILE_CACHE": "1"}, timeout=60)
    except (ProgramMissing, ProviderError):
        return ""
    return done.stdout if done.code == 0 else ""


def node_modules(chain: ProviderChain, cwd: str, settings: Settings | None = None) -> str:
    """Zwraca katalog globalnych modułów node: z ustawień, a gdy ich nie ma z `npm root -g`; pusty napis, gdy żaden nie istnieje."""
    value = (settings or Settings.from_environment()).node_modules
    return value or _output(chain, "npm", ["root", "-g"], cwd).strip()


def browsers_path(chain: ProviderChain, cwd: str, settings: Settings | None = None) -> str:
    """Zwraca katalog silników Playwrighta: z ustawień, a gdy ich nie ma katalog nadrzędny miejsca instalacji z `playwright install --dry-run chromium`."""
    value = (settings or Settings.from_environment()).browsers_path
    if value:
        return value
    match = INSTALL_LOCATION.search(_output(chain, "playwright", ["install", "--dry-run", "chromium"], cwd))
    return os.path.dirname(match.group(1)) if match else ""


def axe_path(chain: ProviderChain, cwd: str, settings: Settings | None = None) -> str:
    """Zwraca plik axe.min.js: z ustawień, a gdy ich nie ma pierwszy axe-core w katalogu modułów node lub w modułach zagnieżdżonych; pusty napis, gdy go nie ma."""
    value = (settings or Settings.from_environment()).axe_path
    if value:
        return value if os.path.isfile(value) else ""
    modules = node_modules(chain, cwd, settings)
    if not modules:
        return ""
    found = sorted(glob.glob(os.path.join(modules, "axe-core", "axe.min.js")) + glob.glob(os.path.join(modules, "*", "node_modules", "axe-core", "axe.min.js")))
    return found[0] if found else ""


def browser_environment(chain: ProviderChain, cwd: str) -> dict[str, str]:
    """Zwraca zmienne środowiska programu przeglądarki: NODE_PATH i PLAYWRIGHT_BROWSERS_PATH z ustawień albo z wykrycia, TMPDIR z katalogu roboczego kroku."""
    settings = Settings.from_environment()
    environment = {"TMPDIR": cwd}
    modules, browsers = node_modules(chain, cwd, settings), browsers_path(chain, cwd, settings)
    if modules:
        environment["NODE_PATH"] = modules
    if browsers:
        environment["PLAYWRIGHT_BROWSERS_PATH"] = browsers
    return environment


def execute(name: str, arguments: list[str], cwd: str, timeout: int, environment: Mapping[str, str] | None = None, files: Mapping[str, bytes] | None = None, remote_only: bool = False) -> RunResult:
    """Uruchamia program przez łańcuch dostawców (pliki wejściowe idą tylko na serwer zdalny) i zwraca wynik z plikami wynikowymi zdalnego uruchomienia.

    Brak programu w obu źródłach to ProgramMissing, przekroczenie limitu czasu to ToolFailure. `remote_only` pomija dostawcę lokalnego."""
    chain = current_chain()
    env = dict(browser_environment(chain, cwd) if name in BROWSER_PROGRAMS and not remote_only else {})
    env.update(environment or {})
    if remote_only:
        if chain.remote is None:
            raise ProgramMissing(name, ["dostawca zdalny nieskonfigurowany (DANACO_CODE_MCP_GIT_TEST_REMOTE_URL)"])
        return chain.remote.run(name, arguments, cwd, files=files, timeout=timeout)
    return chain.run(name, arguments, cwd, env=env, timeout=timeout, files=files)


def run_program(name: str, arguments: list[str], cwd: str, timeout: int, environment: dict[str, str] | None = None, files: Mapping[str, bytes] | None = None) -> tuple[int, str, str]:
    """Funkcja uruchamia program przez łańcuch dostawców i zwraca (kod, stdout, stderr); brak programu to ProgramMissing, przekroczenie czasu to ToolFailure."""
    done = execute(name, arguments, cwd, timeout, environment, files)
    return done.code, done.stdout, done.stderr


__all__ = ["ProgramMissing", "ProviderError", "ToolFailure", "axe_path", "browser_environment", "browsers_path", "execute", "node_modules", "run_program"]

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
