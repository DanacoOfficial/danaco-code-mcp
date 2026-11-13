# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Moduł próbny dla `syntax=symbols` (zarys symboli, postęp i odnośniki do źródeł w `Read`): 2 klasy, 3 funkcje i 1 metoda."""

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
