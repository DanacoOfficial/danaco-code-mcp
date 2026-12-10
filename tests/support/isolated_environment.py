# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           tests/support/isolated_environment.py
# Responsibility:   Pytest plugin that gives every test process its own scratch directory for the default state paths of the server.
# Dependencies:     pytest
# Author:           Danaco Official
# Version:          0.1.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Wtyczka pytest izolująca stan domyślny serwera od środowiska uruchomienia testów.

Serwer zapisuje dziennik aktywności, dziennik bezpieczeństwa, wyniki przelane do plików i pamięć podręczną w podkatalogu `danaco-tools`
katalogu z zmiennej `TMPDIR`, gdy zmienne `DANACO_CODE_MCP_CORE_*` nie wskazują innego miejsca. Test, który nie ustawia tych zmiennych, zostawiłby
te pliki w katalogu tymczasowym uruchamiającego. Wtyczka ustawia zmienną `TMPDIR` na własny katalog procesu testowego od konfiguracji pytest
(przed testami i przed przygotowaniem klas testowych) i usuwa ten katalog razem z zawartością po przebiegu. Katalogi tworzone przez sam test
przez moduł `tempfile` zostają tam, gdzie wskazuje pierwotny `TMPDIR`, więc ich przecieki nadal wykrywa kontrola `tests.leaves-no-files`.
Wtyczka usuwa też zmienne konfiguracji serwera i sesji (`SCRUBBED_PREFIXES`, `SCRUBBED_NAMES`) oraz wyłącza globalną konfigurację git na czas testów, więc wynik testów nie zależy od sesji ani od konta uruchamiającego."""
from __future__ import annotations

import os
import shutil
import tempfile

import pytest

SCRATCH_PREFIX = "isolated-state-"
#: Zmienne konfiguracji serwera i sesji, które test ustawia sam; wartości z sesji uruchamiającej nie mogą zmieniać wyniku testu.
SCRUBBED_PREFIXES = ("DANACO_CODE_MCP_",)
SCRUBBED_NAMES = ("DANACO_SESSION", "DANACO_CODE_MCP_ACCOUNT", "DANACO_CODE_MCP_ASSIGNMENT", "DANACO_CODE_MCP_CONFIG_ROOT", "CLAUDE_CODE_SESSION_ID",
                  "CLAUDE_CODE_MCP_AUTO_BACKGROUND_MS", "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS")
#: Konfiguracja git środowiska (podpisywanie commitów i tagów, tożsamość) nie obowiązuje w repozytoriach testowych.
GIT_ISOLATION = {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
#: Ustawienia serwera obowiązujące w testach: narzędzie Bash jest ukryte domyślnie, a większość testów programu shell go wywołuje; blokada budów na hoście jest wyłączona, bo testy działają w procesie testowym.
TEST_DEFAULTS = {"DANACO_CODE_MCP_SHELL_BASH": "1", "DANACO_CODE_MCP_GIT_TEST_EXECUTION_PLACE": "machine"}
_STATE: dict[str, object] = {"scratch": "", "previous": None, "removed": {}, "git": {}}


def pytest_configure(config: pytest.Config) -> None:
    """Ustawia `TMPDIR` na prywatny katalog tego procesu; moduł `tempfile` zachowuje pierwotny katalog tymczasowy."""
    tempfile.gettempdir()
    _STATE["previous"] = os.environ.get("TMPDIR")
    _STATE["scratch"] = tempfile.mkdtemp(prefix=SCRATCH_PREFIX)
    os.environ["TMPDIR"] = str(_STATE["scratch"])
    removed = {name: value for name, value in os.environ.items() if name.startswith(SCRUBBED_PREFIXES) or name in SCRUBBED_NAMES}
    for name in removed:
        del os.environ[name]
    _STATE["removed"] = removed
    os.environ.update(TEST_DEFAULTS)
    _STATE["git"] = {name: os.environ.get(name) for name in GIT_ISOLATION}
    os.environ.update(GIT_ISOLATION)


def pytest_unconfigure(config: pytest.Config) -> None:
    """Przywraca zmienne środowiska, w tym `TMPDIR`, i usuwa katalog prywatny procesu."""
    for name in TEST_DEFAULTS:
        os.environ.pop(name, None)
    os.environ.update(_STATE["removed"])  # type: ignore[arg-type]
    for name, value in _STATE["git"].items():  # type: ignore[attr-defined]
        if value is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = value
    previous = _STATE["previous"]
    if previous is None:
        os.environ.pop("TMPDIR", None)
    else:
        os.environ["TMPDIR"] = previous
    scratch = _STATE["scratch"]
    if scratch:
        shutil.rmtree(scratch, ignore_errors=True)
    _STATE["scratch"] = ""

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
