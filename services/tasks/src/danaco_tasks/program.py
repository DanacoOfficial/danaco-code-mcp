# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/tasks/src/danaco_tasks/program.py
# Responsibility:   Deklaracja programu Tasks (`ProgramInfo`) dla serwera zagregowanego Danaco.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Deklaracja programu Tasks (`ProgramInfo`) dla serwera zagregowanego Danaco."""
from __future__ import annotations

from danaco_core import registry
from danaco_tasks import tools


def program() -> registry.ProgramInfo:
    return registry.ProgramInfo(
        key="tasks",
        title="Danaco Tasks",
        server=tools.SERVER,
        setup=tools.register_resources,
        readers={"tasks": "danaco_tasks.store"},
        area=tools.AREA,
    )

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
