# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           src/lookup.py
# Responsibility:   Plik przypadku python-null-optional (wariant fixed) korpusu obszaru static-deep programu GitTest.
# Dependencies:     brak
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Search helpers."""
from __future__ import annotations


def find(items: list[str], key: str) -> str | None:
    for item in items:
        if item == key:
            return item
    return None


def first_upper(items: list[str], key: str) -> str:
    found = find(items, key)
    return found.upper() if found is not None else ""

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
