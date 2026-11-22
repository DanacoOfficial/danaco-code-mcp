# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Moduł próbny dla `syntax=symbols` (PW-30): 2 klasy, 3 funkcje i 1 metoda."""

BODY_MARKER = "tekst, który nie może trafić do wykazu symboli"


class A:
    """Dokumentacja klasy, której nie ma w wykazie."""

    def m(self, x):
        return BODY_MARKER + str(x)


class B:
    pass


def f(a, b=1):
    return a + b


def g():
    return None


async def h(*items, key=None):
    return items
