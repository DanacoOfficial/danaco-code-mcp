# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/vm/src/danaco_vm/zones.py
# Responsibility:   Przydział maszyn profilu.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Przydział maszyn profilu: sekcja `vms` pliku wskazanego przez DANACO_CODE_MCP_ASSIGNMENT.

    {"programs": {...}, "vms": {"zones": ["linux", "design-studio"], "all": false}}

Brak zmiennej albo brak sekcji `vms` oznacza wszystkie pule (jak dawne serwery pul, które przydziału nie czytały). Sekcja
z `all` równym true także otwiera wszystkie pule. Plik nieczytelny albo niepoprawny zamyka dostęp do wszystkich pul.
Plik jest czytany przy każdym zapytaniu, więc zmiana przydziału działa bez restartu.
"""
from __future__ import annotations

import json
from danaco_core import config


def allowed_pools(pools: tuple[str, ...], groups: dict[str, list[str]] | None = None) -> tuple[str, ...]:
    """Pule z `pools` objęte przydziałem maszyn profilu (w kolejności `pools`); `groups` to grupy pul z vms.json."""
    path = config.raw("DANACO_CODE_MCP_ASSIGNMENT")
    if not path:
        return pools
    try:
        with open(path, encoding="utf-8") as file:
            data = json.load(file)
    except (OSError, ValueError):
        return ()
    if not isinstance(data, dict):
        return ()
    section = data.get("vms")
    if section is None:
        return pools
    if not isinstance(section, dict):
        return ()
    everything, zones = section.get("all", False), section.get("zones", [])
    if not isinstance(everything, bool) or not isinstance(zones, list) or not all(isinstance(zone, str) for zone in zones):
        return ()
    if everything:
        return pools
    wanted = {zone.strip().lower() for zone in zones}
    for name, members in (groups or {}).items():  # Nazwa grupy (na przykład design-studio) obejmuje wszystkie jej pule.
        if name.lower() in wanted:
            wanted.update(members)
    return tuple(pool for pool in pools if pool in wanted)


def is_allowed(pool: str, pools: tuple[str, ...]) -> bool:
    return pool in allowed_pools(pools)

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
