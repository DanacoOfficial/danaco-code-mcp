# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/session/tests/stub_agents.py
# Responsibility:   Źródło zastępcze sekcji `agents` pulpitu sesji w testach.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Źródło zastępcze sekcji `agents` pulpitu sesji w testach: czytnik `read_state` zwraca listę ustawioną przez test.

Pulpit czyta sekcję przez moduł zadeklarowany w `ProgramInfo` programu agents; test programu Session nie importuje tego programu,
więc podstawia ten moduł pod nazwą sekcji (`session_summary.READER_MODULES`).
"""
from __future__ import annotations

ITEMS: list[dict] = []


def read_state(*_arguments: object) -> list[dict]:
    return [dict(item) for item in ITEMS]

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
