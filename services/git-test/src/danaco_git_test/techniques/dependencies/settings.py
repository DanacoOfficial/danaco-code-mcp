# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/techniques/dependencies/settings.py
# Responsibility:   Settings of the dependency check read from DANACO_CODE_MCP_GIT_TEST_DEPENDENCIES_* variables with the run configuration as fallback.
# Dependencies:     python3 (standard library only)
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Ustawienia kontroli zależności. Zmienna `DANACO_CODE_MCP_GIT_TEST_DEPENDENCIES_IGNORE` (nazwy pakietów po przecinku) pomija wskazane pakiety w regułach brakujących i nieużywanych
zależności; `DANACO_CODE_MCP_GIT_TEST_DEPENDENCIES_MAX_FILE_BYTES` ogranicza rozmiar czytanych plików."""
from __future__ import annotations

from danaco_git_test.settings import read

PREFIX = "DANACO_CODE_MCP_GIT_TEST_DEPENDENCIES_"
DEFAULT_MAX_FILE_BYTES = 2_000_000
#: Moduły dostarczane przez program-gospodarza (Blender), a nie przez manifest projektu; import takiego modułu nie jest zależnością niezadeklarowaną.
HOST_PROVIDED = frozenset({"bpy", "bmesh", "mathutils", "bpy-extras", "bpy-types", "bgl", "blf", "gpu", "gpu-extras", "idprop", "bl-math", "aud"})


def ignored(config: dict) -> set[str]:
    """Funkcja zwraca nazwy pakietów pomijanych w kontroli (zmienna środowiska, a gdy jej nie ma, pole `ignore` konfiguracji)."""
    raw = read(PREFIX + "IGNORE")
    items = raw.split(",") if raw is not None else list(config.get("ignore", ()))
    return {item.strip().lower() for item in items if item.strip()} | HOST_PROVIDED


def max_file_bytes(config: dict) -> int:
    """Funkcja zwraca największy rozmiar pliku czytanego przez kontrolę."""
    raw = read(PREFIX + "MAX_FILE_BYTES")
    return int(raw) if raw else int(config.get("max_file_bytes", DEFAULT_MAX_FILE_BYTES))

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
