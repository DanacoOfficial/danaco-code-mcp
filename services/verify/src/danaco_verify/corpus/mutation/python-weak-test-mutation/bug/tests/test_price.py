from price import price


def test_small() -> None:
    assert price(2) == 20
