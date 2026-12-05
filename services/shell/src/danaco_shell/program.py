# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/shell/src/danaco_shell/program.py
# Responsibility:   Deklaracja programu Shell dla serwera Danaco (kontrakt `docs/architecture/program-contract-v1.md`).
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Deklaracja programu Shell dla serwera Danaco (kontrakt `docs/architecture/program-contract-v1.md`)."""
from __future__ import annotations

from danaco_core import registry
from danaco_shell import tools


def program() -> registry.ProgramInfo:
    return registry.ProgramInfo(key="shell", title="Danaco Shell", server=tools.SERVER, setup=tools.register_resources,
                                readers={"jobs": "danaco_shell.jobs"})

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
