# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Deklaracja programu cron dla serwera zagregowanego Danaco (kontrakt programu v1)."""
from __future__ import annotations

from danaco_core import mcp_core as core
from danaco_core import registry

from danaco_cron import tools

VERSION = "1.0.0"
AREA = "CRON"


def program() -> registry.ProgramInfo:
    server = core.Server("danaco-cron", VERSION, tools.tool_definitions, tools.instructions, area=AREA)
    return registry.ProgramInfo(key="cron", title="Danaco Cron", server=server, setup=tools.register_state, area=AREA)
