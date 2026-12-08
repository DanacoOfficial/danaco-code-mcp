# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/techniques/properties/settings.py
# Responsibility:   Settings of the property check read from DANACO_CODE_MCP_GIT_TEST_PROPERTIES_* variables with the run configuration as fallback.
# Dependencies:     python3 (standard library only)
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Ustawienia kontroli właściwości: liczba przykładów na funkcję (`MAX_EXAMPLES`), limit czasu jednego wywołania w sekundach (`CALL_SECONDS`), limit czasu przebiegu pliku
(`FILE_TIMEOUT`) i największa liczba plików w przebiegu (`MAX_FILES`); zmienne mają przedrostek `DANACO_CODE_MCP_GIT_TEST_PROPERTIES_`."""
from __future__ import annotations

from danaco_git_test.settings import read

PREFIX = "DANACO_CODE_MCP_GIT_TEST_PROPERTIES_"
DEFAULTS = {"max_examples": 50, "call_seconds": 1, "file_timeout": 120, "max_files": 40}


def value(config: dict, name: str) -> int:
    """Funkcja zwraca ustawienie liczbowe: zmienna środowiska, a gdy jej nie ma, pole konfiguracji, a potem wartość domyślna."""
    raw = read(PREFIX + name.upper())
    return int(raw) if raw else int(config.get(name, DEFAULTS[name]))

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
