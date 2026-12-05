# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/programs/src/danaco_programs/program.py
# Responsibility:   Deklaracja programu Programs dla serwera zagregowanego Danaco.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Deklaracja programu Programs dla serwera zagregowanego Danaco."""
from __future__ import annotations

from danaco_core import registry
from danaco_programs import prompts, server


def program() -> registry.ProgramInfo:
    capabilities = {"prompts": {"listChanged": True}} if prompts.enabled() else {}
    return registry.ProgramInfo(key="programs", title="Danaco Programs", server=server.SERVER, setup=server.setup,
                                methods=prompts.METHODS, capabilities=capabilities)

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
