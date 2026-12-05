# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/verify/src/danaco_verify/techniques/headers/settings.py
# Responsibility:   Settings of the header check read from DANACO_CODE_MCP_VERIFY_HEADERS_* variables with the run configuration as fallback.
# Dependencies:     python3 (standard library only)
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Ustawienia kontroli nagłówków: zmienna `DANACO_CODE_MCP_VERIFY_HEADERS_ALLOW_DATE` (`1` dopuszcza datę w polu Version; domyślnie data jest ustaleniem)."""
from __future__ import annotations

import os

PREFIX = "DANACO_CODE_MCP_VERIFY_HEADERS_"


def allow_date(config: dict) -> bool:
    """Funkcja zwraca prawdę, gdy data w polu Version jest dozwolona (zmienna środowiska, a gdy jej nie ma, pole `allow_date` konfiguracji)."""
    raw = os.environ.get(PREFIX + "ALLOW_DATE")
    return raw.strip().lower() in ("1", "true", "yes", "tak") if raw is not None else bool(config.get("allow_date", False))

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
