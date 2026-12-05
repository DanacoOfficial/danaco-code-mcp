# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           tests/support/isolated_environment.py
# Responsibility:   Pytest plugin that gives every test process its own scratch directory for the default state paths of the server.
# Dependencies:     pytest
# Author:           Danaco Official
# Version:          0.1.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Wtyczka pytest izolująca stan domyślny serwera od środowiska uruchomienia testów.

Serwer zapisuje dziennik aktywności, dziennik bezpieczeństwa, wyniki przelane do plików i pamięć podręczną w podkatalogu `danaco-tools`
katalogu z zmiennej `TMPDIR`, gdy zmienne `DANACO_TOOLS_CORE_*` nie wskazują innego miejsca. Test, który nie ustawia tych zmiennych, zostawiłby
te pliki w katalogu tymczasowym uruchamiającego. Wtyczka ustawia zmienną `TMPDIR` na własny katalog procesu testowego od konfiguracji pytest
(przed testami i przed przygotowaniem klas testowych) i usuwa ten katalog razem z zawartością po przebiegu. Katalogi tworzone przez sam test
przez moduł `tempfile` zostają tam, gdzie wskazuje pierwotny `TMPDIR`, więc ich przecieki nadal wykrywa kontrola `tests.leaves-no-files`.
Wtyczka nie zmienia zmiennych `DANACO_SESSION` ani innych zmiennych konfiguracji."""
from __future__ import annotations

import os
import shutil
import tempfile

import pytest

SCRATCH_PREFIX = "isolated-state-"
_STATE: dict[str, str | None] = {"scratch": "", "previous": None}


def pytest_configure(config: pytest.Config) -> None:
    """Ustawia `TMPDIR` na prywatny katalog tego procesu; moduł `tempfile` zachowuje pierwotny katalog tymczasowy."""
    tempfile.gettempdir()
    _STATE["previous"] = os.environ.get("TMPDIR")
    _STATE["scratch"] = tempfile.mkdtemp(prefix=SCRATCH_PREFIX)
    os.environ["TMPDIR"] = str(_STATE["scratch"])


def pytest_unconfigure(config: pytest.Config) -> None:
    """Przywraca poprzednią wartość `TMPDIR` i usuwa katalog prywatny procesu."""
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
