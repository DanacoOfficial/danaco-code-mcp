# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           tests/test_limit.py
# Responsibility:   Plik przypadku python-weak-test-limit (wariant fixed) korpusu obszaru mutation programu GitTest.
# Dependencies:     brak
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
from limit import reduced


def test_values() -> None:
    assert reduced(0) == 0
    assert reduced(5) == 5
    assert reduced(99) == 99
    assert reduced(100) == 99
    assert reduced(101) == 100
    assert reduced(500) == 499

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
