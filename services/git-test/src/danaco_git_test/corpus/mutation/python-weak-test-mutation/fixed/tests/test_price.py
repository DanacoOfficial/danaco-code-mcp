# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           tests/test_price.py
# Responsibility:   Plik przypadku python-weak-test-mutation (wariant fixed) korpusu obszaru mutation programu GitTest.
# Dependencies:     brak
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
from price import price


def test_prices() -> None:
    assert price(0) == 0
    assert price(1) == 10
    assert price(2) == 20
    assert price(10) == 100
    assert price(11) == 99
    assert price(20) == 180

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
