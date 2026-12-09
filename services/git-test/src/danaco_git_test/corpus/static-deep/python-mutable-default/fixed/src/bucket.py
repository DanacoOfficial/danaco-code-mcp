# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           src/bucket.py
# Responsibility:   Plik przypadku python-mutable-default (wariant fixed) korpusu obszaru static-deep programu GitTest.
# Dependencies:     brak
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Bucket helpers."""
from __future__ import annotations


def append_to(value: int, bucket: list[int] | None = None) -> list[int]:
    result = [] if bucket is None else bucket
    result.append(value)
    return result

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
