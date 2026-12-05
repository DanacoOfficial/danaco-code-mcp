# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/vm/src/danaco_vm/program.py
# Responsibility:   Deklaracja programu Vm dla serwera zagregowanego Danaco.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Deklaracja programu Vm dla serwera zagregowanego Danaco."""
from __future__ import annotations

from danaco_core import registry
from danaco_vm import catalog, pools


def program() -> registry.ProgramInfo:
    return registry.ProgramInfo(key="vm", title="Danaco Vm", server=pools.SERVER, setup=catalog.register_resources)

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
