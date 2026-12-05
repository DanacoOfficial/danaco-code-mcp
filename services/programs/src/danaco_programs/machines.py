# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/programs/src/danaco_programs/machines.py
# Responsibility:   Skille maszyn spoza przydziału maszyn profilu (sekcja `vms` pliku DANACO_CODE_MCP_ASSIGNMENT).
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Skille maszyn spoza przydziału maszyn profilu (sekcja `vms` pliku DANACO_CODE_MCP_ASSIGNMENT).

Reguła przydziału jest ta sama co w programie Vm (`danaco_vm.zones`); programy nie importują się wzajemnie, więc jest tu powtórzona:
brak sekcji `vms` albo `all` równe true to wszystkie pule, plik nieczytelny to żadna, inaczej pule z listy `zones` (także nazwy grup).
"""
from __future__ import annotations

import json
import pathlib
from danaco_core import config


def allowed_pools(pools: list[str], groups: dict) -> set[str]:
    path = config.raw("DANACO_CODE_MCP_ASSIGNMENT")
    if not path:
        return set(pools)
    try:
        data = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return set()
    section = data.get("vms") if isinstance(data, dict) else {}
    if isinstance(data, dict) and section is None:
        return set(pools)
    if not isinstance(section, dict) or not isinstance(section.get("zones", []), list) or not isinstance(section.get("all", False), bool):
        return set()
    if section.get("all", False):
        return set(pools)
    wanted = {str(zone).strip().lower() for zone in section.get("zones", [])}
    for name, members in groups.items():
        if str(name).lower() in wanted:
            wanted.update(members)
    return {pool for pool in pools if pool in wanted}


def hidden_skills(vms_file: pathlib.Path) -> set[str]:
    """Katalogi skilli maszyn, których pul przydział maszyn nie obejmuje (skill wspólny maszyn, gdy żadna pula nie jest dostępna)."""
    try:
        data = json.loads(vms_file.read_text(encoding="utf-8"))
        machines = data["vms"]
        groups = data.get("groups") or {}
        if not isinstance(machines, dict) or not isinstance(groups, dict):
            return set()
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return set()
    allowed = allowed_pools(list(machines), groups)
    hidden = {str(m.get("skill")) for pool, m in machines.items() if pool not in allowed and isinstance(m, dict) and m.get("skill")}
    hidden -= {str(m.get("skill")) for pool, m in machines.items() if pool in allowed and isinstance(m, dict)}
    if not allowed and data.get("common_skill"):
        hidden.add(str(data["common_skill"]))
    return hidden

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
