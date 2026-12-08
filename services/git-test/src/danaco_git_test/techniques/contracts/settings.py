# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/techniques/contracts/settings.py
# Responsibility:   Settings of the contract check read from DANACO_CODE_MCP_GIT_TEST_CONTRACTS_* variables with the run configuration as fallback.
# Dependencies:     python3 (standard library only)
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Ustawienia kontroli kontraktów: `DANACO_CODE_MCP_GIT_TEST_CONTRACTS_CHECK_STATUS` (`0` wyłącza regułę kodów odpowiedzi) i `DANACO_CODE_MCP_GIT_TEST_CONTRACTS_MAX_FILE_BYTES`."""
from __future__ import annotations

from danaco_git_test.settings import read

PREFIX = "DANACO_CODE_MCP_GIT_TEST_CONTRACTS_"
DEFAULT_MAX_FILE_BYTES = 2_000_000


def check_status(config: dict) -> bool:
    """Funkcja zwraca prawdę, gdy reguła kodów odpowiedzi jest włączona (domyślnie tak)."""
    raw = read(PREFIX + "CHECK_STATUS")
    return raw.strip().lower() not in ("0", "false", "no", "nie") if raw is not None else bool(config.get("check_status", True))


def max_file_bytes(config: dict) -> int:
    """Funkcja zwraca największy rozmiar pliku czytanego przez kontrolę."""
    raw = read(PREFIX + "MAX_FILE_BYTES")
    return int(raw) if raw else int(config.get("max_file_bytes", DEFAULT_MAX_FILE_BYTES))

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
