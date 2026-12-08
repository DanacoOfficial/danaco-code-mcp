# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/techniques/headers/settings.py
# Responsibility:   Settings of the header check read from DANACO_CODE_MCP_GIT_TEST_HEADERS_* variables with the run configuration as fallback.
# Dependencies:     python3 (standard library only)
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Ustawienia kontroli nagłówków.

`DANACO_CODE_MCP_GIT_TEST_HEADERS_ALLOW_DATE` (pole `allow_date`): `1` dopuszcza datę w polu Version, `0` zgłasza ją jako ustalenie; domyślnie `1`,
bo standard projektu zapisuje w nagłówku `wersja, data`. `DANACO_CODE_MCP_GIT_TEST_HEADERS_COMMENT_LANGUAGE` (pole `comment_language`): język zgodności
komentarzy formalnych funkcji i klas, `pl` albo `en`; domyślnie `pl`."""
from __future__ import annotations

from danaco_git_test.settings import read

PREFIX = "DANACO_CODE_MCP_GIT_TEST_HEADERS_"
LANGUAGES = ("pl", "en")
DEFAULT_LANGUAGE = "pl"


def allow_date(config: dict) -> bool:
    """Funkcja zwraca prawdę, gdy data w polu Version jest dozwolona (zmienna środowiska, a gdy jej nie ma, pole `allow_date` konfiguracji)."""
    raw = read(PREFIX + "ALLOW_DATE")
    return raw.strip().lower() in ("1", "true", "yes", "tak") if raw is not None else bool(config.get("allow_date", True))


def comment_language(config: dict) -> str:
    """Funkcja zwraca język zgodności komentarzy formalnych (`pl` albo `en`): zmienna środowiska, pole `comment_language` konfiguracji, wartość domyślna.

    Wartość spoza `LANGUAGES` zgłasza ValueError z nazwą źródła."""
    raw = read(PREFIX + "COMMENT_LANGUAGE")
    source = PREFIX + "COMMENT_LANGUAGE" if raw is not None else "pole comment_language sekcji areas.headers"
    value = (raw if raw is not None else str(config.get("comment_language") or DEFAULT_LANGUAGE)).strip().lower()
    if value not in LANGUAGES:
        raise ValueError(f"{source} ma wartość {value!r}; dozwolone {list(LANGUAGES)}")
    return value

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
