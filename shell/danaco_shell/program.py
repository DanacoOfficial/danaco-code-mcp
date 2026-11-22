# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Deklaracja programu Shell dla serwera Danaco (kontrakt `docs/contracts/program-v1.md`)."""
from __future__ import annotations

from danaco_core import registry
from danaco_shell import tools


def program() -> registry.ProgramInfo:
    return registry.ProgramInfo(key="shell", title="Danaco Shell", server=tools.SERVER, setup=tools.register_resources,
                                readers={"jobs": "danaco_shell.jobs"})
