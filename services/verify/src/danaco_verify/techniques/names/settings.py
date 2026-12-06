# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/verify/src/danaco_verify/techniques/names/settings.py
# Responsibility:   Settings of the name check: paths of the member dictionary, translations and exceptions from DANACO_CODE_MCP_VERIFY_NAMES_* variables.
# Dependencies:     python3 (standard library only)
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Ustawienia kontroli nazw: ścieżki plików słownika ze zmiennych `DANACO_CODE_MCP_VERIFY_NAMES_MEMBERS`, `DANACO_CODE_MCP_VERIFY_NAMES_TRANSLATIONS` i
`DANACO_CODE_MCP_VERIFY_NAMES_EXCEPTIONS`; gdy zmiennej nie ma, pole `members`, `translations` albo `exceptions` konfiguracji kontroli."""
from __future__ import annotations

from danaco_verify.settings import read

PREFIX = "DANACO_CODE_MCP_VERIFY_NAMES_"
FIELDS = ("members", "translations", "exceptions")


def dictionary_paths(config: dict) -> tuple[str, str, str] | None:
    """Funkcja zwraca ścieżki słownika (człony, tłumaczenia, wyjątki); None, gdy nie ustawiono ścieżki wykazu członów."""
    values = tuple(read(PREFIX + field.upper()) or str(config.get(field, "")) for field in FIELDS)
    return values if values[0] else None

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
